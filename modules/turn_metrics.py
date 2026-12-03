"""Tur ölçümü: her kullanıcı isteğinin ne kadar sürdüğünü ve nasıl bittiğini kaydeder.

Kota sayacı (modules/usage_meter.py) model çağrılarını sayar; bu modül **kullanıcı turunu**
ölçer: istek kuyruğa alındığı an ile yanıtın yazıldığı an arasındaki süre, kaynak
(yazı/ses/fotoğraf) ve sonuç (ok/iptal/hata) ile kısa neden. **Mesaj metni yazılmaz.**

Kayıt kullanıcıya özel `~/.jarvis/tur/<kullanıcı>.jsonl` dosyasına bir satır olarak düşer;
dosya iki megabaytı geçince arşive taşınır ve 14 günden eski arşivler silinir. Ölçüm hatası
turu asla etkilemez. `bugün kaç tur` komutu modele gitmeden bugünün özetini verir.

Süre, sesin hoparlörden duyulduğu an değildir: yanıtın üretildiği andır. Ses gecikmesi
voice_runtime'ın kendi `speech_pace` satırında ölçülür.
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from modules.diagnostics import record_failure as _record_failure

_LOCK = threading.Lock()
_STARTS: dict[str, tuple[float, str, str, str]] = {}
# Tur içinde çalışan eylem (niyet) sayısı: "kaç araç çalıştı" ölçümü. rid -> adet.
_ACTS: dict[str, int] = {}
_TRAJ: dict[str, list[str]] = {}
_TRAJ_MAX = 20
_TRAJ_KEEP = 500
_ACTS_MAX = 999
_TR = timezone(timedelta(hours=3))
_MAX_BYTES = 2_000_000
_KEEP_DAYS = 14
_ARCHIVE_KEEP = 3


def _dir() -> Path:
    from config import DATA_DIR
    path = DATA_DIR / 'tur'
    path.mkdir(parents=True, exist_ok=True)
    return path


def _slug(owner) -> str:
    return re.sub(r'[^\w-]', '_', str(owner or 'default'))[:64] or 'default'


def _key(rid) -> str:
    return str(rid or '')[:64]


def _clean(value, limit: int) -> str:
    """Kaynak/neden etiketini maskeler: ölçüm dosyasına kullanıcı metni yazılmaz.

    Etiketler normalde kod sabitidir ('yazi', 'SPECIALIST_...'); yine de bir çağıran
    kullanıcı metnini geçirirse kimlik/IBAN/telefon/e-posta şekilleri maskelenir.
    Maskeleme yapılamazsa etiket hiç yazılmaz: ham metni saklamaktansa sus.
    """
    try:
        from modules import privacy
        return privacy.redact(str(value or ''), force=True)[:limit]
    except Exception:
        _record_failure('modules/turn_metrics.py:_clean')
        return ''


def start(rid, owner: str = '', source: str = '', *, parent='') -> None:
    """Turun başladığını işaretler. Aynı rid ikinci kez gelirse ilk an korunur.

    `parent` verilirse bu tur bir alt iştir: kayıt ana turun kimliğini `par` alanında taşır.
    """
    try:
        key = _key(rid)
        with _LOCK:
            if key in _STARTS:
                return
            _STARTS[key] = (time.monotonic(), str(owner or ''), _clean(source, 12), _key(parent))
        # Hata satırları tur kimliğini taşısın: günlükte ERROR ile tur eşleşir (Faz 5 korelasyon).
        from modules import diagnostics
        diagnostics.set_request_id(key)
    except Exception:
        _record_failure('modules/turn_metrics.py:start')   # ölçüm hatası turu etkilemez


def note_action(rid, name: str = '') -> None:
    """Tur içinde bir eylemin (niyetin) çalıştığını sayar. Kimlik yoksa hiçbir şey yazılmaz."""
    try:
        key = _key(rid)
        if not key:
            return
        with _LOCK:
            _ACTS[key] = min(_ACTS.get(key, 0) + 1, _ACTS_MAX)
            # Trajectory: eylemlerin adı ve sırası; sayaç 999'a kadar, sıra 20 adım.
            if key not in _TRAJ and len(_TRAJ) >= _TRAJ_KEEP:
                _TRAJ.pop(next(iter(_TRAJ)), None)   # bitmemiş turlar belleği şişirmesin
            order = _TRAJ.setdefault(key, [])
            if len(order) < _TRAJ_MAX:
                order.append(_clean(name, 32))
    except Exception:
        _record_failure('modules/turn_metrics.py:note_action')   # ölçüm hatası turu etkilemez


def finish(rid, outcome: str = 'ok', note: str = '') -> None:
    """Turu kapatır: başlangıç yoksa (süreç yeniden başladı) kayıt yazılmaz."""
    try:
        key = _key(rid)
        with _LOCK:
            began = _STARTS.pop(key, None)
            actions = _ACTS.pop(key, 0)
            trajectory = _TRAJ.pop(key, [])
        if began is None:
            return
        from modules import diagnostics
        diagnostics.set_request_id('')
        started, owner, source, parent = began
        row = {
            't': datetime.now(_TR).isoformat(timespec='seconds'),
            'rid': key,
            'src': source,
            'ms': max(int((time.monotonic() - started) * 1000), 0),
            'r': str(outcome or 'ok')[:12],
        }
        if parent:
            row['par'] = parent         # alt işin bağlı olduğu ana tur kimliği
        if actions:
            row['n'] = actions          # tur içinde çalışan eylem (niyet) sayısı
        if trajectory:
            row['traj'] = trajectory    # eylemlerin sırası (trajectory), en çok 20 adım
        if note:
            row['not'] = _clean(note, 60)
        record(row, owner)
    except Exception:
        _record_failure('modules/turn_metrics.py:finish')


def record(row: dict, owner: str = '') -> None:
    try:
        path = _dir() / (_slug(owner) + '.jsonl')
        encoded = (json.dumps(row, ensure_ascii=False) + '\n').encode('utf-8')
        with _LOCK:
            if path.exists() and path.stat().st_size > _MAX_BYTES:
                path.replace(path.with_name(path.name + '.archive-' + datetime.now(_TR).strftime('%Y%m%d%H%M%S%f')))
                _prune(path)
            with path.open('ab') as handle:
                handle.write(encoded)
                handle.flush()
                import os
                os.fsync(handle.fileno())
    except Exception:
        _record_failure('modules/turn_metrics.py:record')


def _prune(path: Path) -> None:
    cutoff = datetime.now().timestamp() - _KEEP_DAYS * 86400
    try:
        archives = sorted(path.parent.glob(path.name + '.archive-*'))
        for old in archives[:-_ARCHIVE_KEEP]:
            try:
                if old.stat().st_mtime < cutoff or len(archives) > _ARCHIVE_KEEP:
                    old.unlink()
            except OSError:
                _record_failure('modules/turn_metrics.py:_prune')
    except OSError:
        _record_failure('modules/turn_metrics.py:_prune')


def rows(owner: str = '', day: str | None = None) -> list[dict]:
    day = day or datetime.now(_TR).date().isoformat()
    path = _dir() / (_slug(owner) + '.jsonl')
    if not path.exists():
        return []
    result, partial = [], False
    try:
        text = path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        _record_failure('modules/turn_metrics.py:rows')
        return []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            partial = True
            continue
        if isinstance(row, dict) and str(row.get('t', ''))[:10] == day and type(row.get('ms')) is int:
            result.append(row)
    if partial:
        _LAST_PARTIAL[owner or ''] = True
    return result


_LAST_PARTIAL: dict[str, bool] = {}


def _partial(owner: str) -> bool:
    return bool(_LAST_PARTIAL.pop(owner or '', False))


def _duration(ms: int) -> str:
    if ms < 1000:
        return f'{ms} ms'
    if ms < 60_000:
        return f'{ms / 1000:.1f} sn'.replace('.', ',')
    return f'{ms // 60_000} dk {(ms % 60_000) / 1000:.0f} sn'


def _efficiency(data: list[dict], per_turn: dict) -> dict:
    """Eylem basina ve eylemsiz tur basina token; eslesen kayit yoksa bos sozluk."""
    known = {str(row.get('rid')) for row in data}
    matched = {rid: value for rid, value in per_turn.items() if rid in known}
    if not matched:
        return {}
    actions = action_turns = action_tokens = plain_turns = plain_tokens = missing = 0
    for row in data:
        count = row.get('n')
        value = matched.get(str(row.get('rid')))
        if type(count) is int and count > 0:
            if value is None:
                missing += 1
                continue
            action_turns += 1
            actions += count
            action_tokens += value[1] + value[2]
        elif value is not None:
            plain_turns += 1
            plain_tokens += value[1] + value[2]
    return {'actions': actions, 'action_turns': action_turns, 'action_tokens': action_tokens,
            'per_action': (action_tokens / actions) if actions else None,
            'plain_turns': plain_turns, 'plain_tokens': plain_tokens,
            'per_plain_turn': (plain_tokens / plain_turns) if plain_turns else None,
            'action_turns_without_tokens': missing}


def efficiency(owner: str = '', day: str | None = None) -> dict:
    """Tur basina harcanan token'i uretilen eyleme boler; olcum yoksa bos sozluk."""
    data = rows(owner, day)
    if not data:
        return {}
    try:
        from modules import usage_meter
        per_turn = usage_meter.tokens_by_request(owner, day)
    except Exception:
        _record_failure('modules/turn_metrics.py:efficiency')
        return {}
    return _efficiency(data, per_turn)


def _num(value) -> str:
    return f'{round(value):,}'.replace(',', '.')


def summary(owner: str = '', day: str | None = None) -> str:
    day = day or datetime.now(_TR).date().isoformat()
    data = rows(owner, day)
    if not data:
        return (f'{day} için kayıtlı tur yok. Ölçüm bu sürümden sonraki turları sayar; '
                'sohbet ettiysen ve hâlâ boşsa ölçüm yazamıyor demektir.')
    durations = sorted(row['ms'] for row in data)
    total = sum(durations)
    median = durations[len(durations) // 2]
    lines = [f'Tur ölçümü · {day} · {len(data)} tur, toplam {_duration(total)}, '
             f'ortalama {_duration(total // len(data))} (ortanca {_duration(median)}, en uzun {_duration(durations[-1])})']
    sources: dict[str, int] = {}
    for row in data:
        name = row.get('src') or 'bilinmiyor'
        sources[name] = sources.get(name, 0) + 1
    lines.append('Kaynak: ' + ', '.join(f'{name} {count} tur' for name, count in sorted(sources.items(), key=lambda x: -x[1])))
    outcomes: dict[str, int] = {}
    for row in data:
        name = row.get('r') or 'ok'
        outcomes[name] = outcomes.get(name, 0) + 1
    label = {'ok': 'cevap', 'iptal': 'iptal', 'hata': 'hata'}
    lines.append('Sonuç: ' + ', '.join(f'{count} {label.get(name, name)}' for name, count in sorted(outcomes.items(), key=lambda x: -x[1])))
    counted = [(row['n'], row.get('src') or 'bilinmiyor') for row in data if type(row.get('n')) is int and row['n'] > 0]
    if counted:
        total_actions = sum(n for n, _ in counted)
        busiest = max(counted)[1]
        average = f'{total_actions / len(counted):.1f}'.replace('.', ',')
        lines.append(f'Eylem: {len(counted)} turda toplam {total_actions} eylem, ortalama '
                     f'{average} eylem/tur (en çok {max(n for n, _ in counted)}; en yoğun kaynak {busiest}).')
    parents = [row for row in data if row.get('par')]
    if parents:
        roots = {str(row['par']) for row in parents}
        names = sorted({row.get('src') or 'bilinmiyor' for row in parents})
        lines.append(f'Alt iş: {len(parents)} alt iş, {len(roots)} ana tura bağlı; kaynak {", ".join(names)}.')
    try:
        from modules import usage_meter
        per_turn = usage_meter.tokens_by_request(owner, day)
    except Exception:
        _record_failure('modules/turn_metrics.py:summary')   # kota okunamazsa tur özeti yine yazılır
        per_turn = {}
    if per_turn:
        known = {str(row.get('rid')) for row in data}
        matched = {rid: value for rid, value in per_turn.items() if rid in known}
        if matched:
            calls = sum(value[0] for value in matched.values())
            tin = sum(value[1] for value in matched.values())
            tout = sum(value[2] for value in matched.values())
            lines.append(f'Token: {len(matched)} turda {tin:,} giriş + {tout:,} çıkış'.replace(',', '.') +
                         f' ({calls} sağlayıcı çağrısı, sağlayıcı bildirimi; para karşılığı hesaplanmıyor).')
            eff = _efficiency(data, per_turn)
            parts = []
            if eff.get('per_action'):
                parts.append(f"eylemli {eff['action_turns']} turda {eff['actions']} eylem, "
                             f"eylem başına {_num(eff['per_action'])} token")
            if eff.get('per_plain_turn'):
                parts.append(f"eylemsiz {eff['plain_turns']} turda tur başına {_num(eff['per_plain_turn'])} token")
            if parts:
                line = 'Token verimliliği: ' + '; '.join(parts) + '.'
                if eff.get('action_turns_without_tokens'):
                    line += f" {eff['action_turns_without_tokens']} eylemli turda token kaydı yok."
                lines.append(line)
    failures = [row for row in data if row.get('r') == 'hata' and row.get('not')]
    if failures:
        lines.append('Hata nedenleri: ' + ', '.join(sorted({row['not'] for row in failures})))
    if _partial(owner):
        lines.append('Ölçüm kısmi: okunamayan ya da yarım kalmış kayıt var; toplam doğrulanamadı.')
    lines.append('Süre, isteğin alındığı an ile yanıtın yazıldığı an arasındadır; sesin duyulduğu an değildir.')
    return '\n'.join(lines)


_COMMANDS = {'tur olcumu', 'tur ölçümü', 'olcum durumu', 'ölçüm durumu', 'tur durumu',
             'bugun kac tur', 'bugün kaç tur', 'bugun kac tur attim', 'bugün kaç tur attım'}


def handle(owner, command):
    text = ' '.join(str(command or '').casefold().replace('i̇', 'i').split()).strip(' .!?')
    text = re.sub(r'^jarvis[, ]+', '', text)
    if text in _COMMANDS:
        return summary(owner)
    return None
