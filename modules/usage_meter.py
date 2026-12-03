"""Model çağrısı sayacı: neyin kota harcadığını kanıtla göstermek için.

Her gerçek sağlayıcı çağrısı (Gemini, Groq, Ollama, Cloudflare, ücretli, gömme, ses)
kullanıcıya özel `~/.jarvis/kota/<kullanıcı>.jsonl` dosyasına bir satır yazar: zaman, sağlayıcı, model,
çağıran yer (modül.fonksiyon), giden/gelen karakter ve sonuç (ok, 429, hata kodu). İstem veya cevap
metni yazılmaz. Karakter sayısı token değildir; yaklaşık büyüklük içindir. Sağlayıcı yanıtında token sayısı
bildirirse (Gemini usage_metadata, Groq usage, Ollama eval_count) satıra `ti`/`to` olarak eklenir. Groq'un
yanıt başlıklarındaki kalan istek/token sınırı `<kullanıcı>.limits.json` dosyasına son görülen değer olarak
yazılır. Sayaç hata verirse çağrı etkilenmez. `kota durumu` komutu modele gitmeden bugünün özetini verir.
"""
from __future__ import annotations
from contextlib import contextmanager
from contextvars import ContextVar

import json
import os
import re
import sys
import time
import tempfile
import threading
import uuid
from collections import Counter
from collections.abc import Mapping

_ATTEMPT = ContextVar('router_usage_attempt',default=None)


@contextmanager
def capture_attempt(owner,request_id,attempt_id):
    capture={'owner':owner,'request_id':request_id,'attempt_id':attempt_id,'usage':{},'finish_reason':None,
             'started':time.monotonic()}
    token=_ATTEMPT.set(capture)
    try:yield capture
    finally:_ATTEMPT.reset(token)


def response_usage(data):
    """Provider-reported values only. Missing counters remain unknown, including cache/reasoning."""
    if isinstance(data,dict):
        result=data.get('result')
        usage=data.get('usage') or (result.get('usage') if isinstance(result,dict) else None) or {}
        source=usage if isinstance(usage,dict) else {}
        total=source.get('total_tokens')
        pair=(source.get('prompt_tokens',source.get('input_tokens',data.get('prompt_eval_count'))),
              source.get('completion_tokens',source.get('output_tokens',data.get('eval_count'))))
        output_details=source.get('completion_tokens_details') or source.get('output_tokens_details') or {}
        input_details=source.get('prompt_tokens_details') or source.get('input_tokens_details') or {}
        reasoning=output_details.get('reasoning_tokens') if isinstance(output_details,dict) else None
        cached=input_details.get('cached_tokens') if isinstance(input_details,dict) else None
    else:
        meta=getattr(data,'usage_metadata',None)
        total=getattr(meta,'total_token_count',None)
        pair=(getattr(meta,'prompt_token_count',None),getattr(meta,'candidates_token_count',None))
        reasoning=getattr(meta,'thoughts_token_count',None)
        cached=getattr(meta,'cached_content_token_count',None)
    return {key:value if type(value) is int and value>=0 else None for key,value in
                      zip(('input_tokens','output_tokens','reasoning_tokens','cached_tokens','total_tokens'),(*pair,reasoning,cached,total))}


def observe_response(data, *, finish_reason=None):
    capture=_ATTEMPT.get()
    if capture is None:return
    capture['usage']=response_usage(data)
    reason=getattr(finish_reason,'name',finish_reason)
    capture['finish_reason']=reason if isinstance(reason,str) else None
from datetime import datetime, timedelta, timezone
from pathlib import Path

from modules.diagnostics import record_failure as _record_failure

_LOCK = threading.Lock()
_TR = timezone(timedelta(hours=3))
_MAX_BYTES = 2_000_000          # dolan günlük parçası benzersiz arşive taşınır; eski parçalar ezilmez
_SKIP = ('modules/llm.py', 'modules/usage_meter.py', 'modules/smart_router.py', 'modules/model_wait.py',
         'modules/provider_protocols.py')


def _dir():
    from config import DATA_DIR
    path = DATA_DIR / 'kota'
    path.mkdir(parents=True, exist_ok=True)
    return path


def _owner():
    try:
        from modules import llm
        return llm.current_user() or 'default'
    except Exception:
        _record_failure('modules/usage_meter.py:_owner')
        return 'default'


def _slug(owner):
    return re.sub(r'[^\w-]', '_', str(owner or 'default'))[:64] or 'default'


_ROOT = str(Path(__file__).resolve().parents[1]).replace('\\', '/').casefold() + '/'


_CALLER_SCOPE: ContextVar[str | None] = ContextVar('usage_caller', default=None)


@contextmanager
def caller_scope(label: str):
    """Çağrı etiketini **açıkça** sabitler; yığın taramasına düşmez.

    Canlı ölçüm (26 Kasım): isteklerin **%23,8'i** "bilinmiyor" görünüyordu, yani hangi
    adımın kotayı yaktığı bilinmiyordu. Yığın taraması iç içe/lambda yollarda çözülemiyor;
    bu yüzden çağrı sahibi kendi etiketini verir, tarama yalnız yedek kalır.
    """
    token = _CALLER_SCOPE.set(str(label or '')[:80] or None)
    try:
        yield
    finally:
        _CALLER_SCOPE.reset(token)


def caller() -> str:
    """Çağrıyı başlatan ilk Jarvis kodu: 'router.classify', 'goal_executor._plan' gibi."""
    forced = _CALLER_SCOPE.get()
    if forced:
        return forced
    frame, fallback = sys._getframe(1), None
    while frame is not None:
        name = frame.f_code.co_filename.replace('\\', '/')
        low = name.casefold()
        if low.startswith(_ROOT) and not name.endswith(_SKIP) and '/.venv' not in low \
                and '/site-packages/' not in low:
            label = name.rsplit('/', 1)[-1].removesuffix('.py') + '.' + frame.f_code.co_name
            if not frame.f_code.co_name.startswith('<'):
                return label
            fallback = fallback or label   # lambda/iç ifade: dışındaki adlı fonksiyon daha açıklayıcı
        frame = frame.f_back
    return fallback or 'bilinmiyor'


_RECENT: list[tuple[float, str, int]] = []
_RECENT_MAX = 600


def note_recent(model: str, tokens: int) -> None:
    """Son dakikadaki istek/token sayımı için hafif kayıt (dosya okumaz)."""
    import time as _time
    _RECENT.append((_time.monotonic(), str(model or ''), int(tokens or 0)))
    if len(_RECENT) > _RECENT_MAX:
        del _RECENT[: len(_RECENT) - _RECENT_MAX]


def recent_usage(model: str, *, seconds: float = 60.0) -> tuple[int, int]:
    """Son `seconds` saniyede bu model için (istek, token). Hız freni bu sayıyı okur."""
    import time as _time
    now = _time.monotonic()
    key = str(model or '')
    rows = [row for row in _RECENT if now - row[0] <= seconds and row[1] == key]
    return len(rows), sum(row[2] for row in rows)


def outcome(error) -> str:
    """Hatayı kısa sonuç etiketine çevirir: '429', '503', 'baglanti', 'hata'."""
    code = getattr(error, 'code', None) or getattr(error, 'status_code', None)
    if code is None:
        code = getattr(getattr(error, 'response', None), 'status_code', None)
    if isinstance(code, int):
        return str(code)
    text = str(error)
    match = re.search(r'\b(4\d\d|5\d\d)\b', text)
    if match:
        return match.group(1)
    if 'Connection' in type(error).__name__ or 'Timeout' in type(error).__name__:
        return 'baglanti'
    return 'hata'


def _atomic_write(path: Path, content: bytes) -> None:
    """Yarım yazılan geçici dosya hiçbir zaman geçerli kayıt dosyasının yerine geçmez."""
    fd, name = tempfile.mkstemp(prefix='.' + path.name + '-', suffix='.tmp', dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


_KEEP_DAYS = 14                 # eski arşivler sonsuza dek birikmesin; kota durumu yalnız bugünü sorar


def _prune_archives(path: Path) -> None:
    """Rotasyon anında KEEP_DAYS'ten eski arşiv parçalarını siler (aktif dosya ve yeni arşivlere dokunmaz)."""
    cutoff = datetime.now().timestamp() - _KEEP_DAYS * 86400
    for old in path.parent.glob(path.name + '.archive-*'):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            _record_failure('modules/usage_meter.py:_prune_archives')


def _label(text) -> str:
    """Çağrı etiketini maskeler: sayaç satırına kullanıcı metni yazılmaz."""
    try:
        from modules import privacy
        return privacy.redact(str(text or ''), force=True)[:80]
    except Exception:
        _record_failure('modules/usage_meter.py:_label')
        return ''


def record(provider: str, model: str = '', chars_in: int = 0, chars_out: int = 0, result: str = 'ok',
           source: str | None = None, owner: str | None = None, tokens: tuple | None = None) -> None:
    try:
        now = datetime.now(_TR)
        row = {'t': now.isoformat(timespec='seconds'), 'p': provider, 'm': str(model or '')[:60],
               's': _label(source or caller()), 'i': int(chars_in or 0), 'o': int(chars_out or 0),
               'r': str(result)[:20]}
        note_recent(str(model or ''), int((tokens[0] if tokens else chars_in) or 0))
        capture=_ATTEMPT.get()
        if capture is not None and capture['owner']==(owner or _owner()):
            row.update(request_id=capture['request_id'],attempt_id=capture['attempt_id'])
            try:
                from modules import requests_state
                parent = requests_state.parent_of(capture['owner'], capture['request_id'])
                if parent:
                    row['parent'] = parent  # alt istek ana tura bagli (T133)
            except Exception:
                _record_failure('modules/usage_meter.py:parent')
            row['usage']=dict(capture['usage'])
            started=capture.get('started')
            if type(started) is float:
                # Deneme basindan bu satira kadar gecen sure: hangi model ne kadar yavas.
                row['ms']=max(int((time.monotonic()-started)*1000),0)
        if tokens and all(type(x) is int and x >= 0 for x in tokens[:2]) and len(tokens) == 2:
            row['ti'], row['to'] = tokens        # sağlayıcının bildirdiği token; tahmin yazılmaz
        path = _dir() / (_slug(owner or _owner()) + '.jsonl')
        with _LOCK:
            if path.exists() and path.stat().st_size > _MAX_BYTES:
                # Eski .1 yedeği de korunur. Arşiv sonrası kesinti olursa rows arşivi okuyabilir.
                path.replace(path.with_name(path.name + '.archive-' + uuid.uuid4().hex))
                _prune_archives(path)
            previous = path.read_bytes() if path.exists() else b''
            # Eski sürümden kalmış yarım satır yeni geçerli satırı yutmasın.
            separator = b'\n' if previous and not previous.endswith(b'\n') else b''
            encoded = (json.dumps(row, ensure_ascii=False) + '\n').encode('utf-8')
            _atomic_write(path, previous + separator + encoded)
    except Exception:
        _record_failure('modules/usage_meter.py:record')  # sayaç hatası çağrıyı etkilemez


def tokens_from(data) -> tuple | None:
    """Sağlayıcı yanıtından (giden, gelen) token sayısı; bildirilmemişse None."""
    try:
        usage = data.get('usage') if isinstance(data, dict) else None
        if isinstance(usage, dict):                                   # Groq / OpenAI uyumlu
            pair = usage.get('prompt_tokens',usage.get('input_tokens')), usage.get('completion_tokens',usage.get('output_tokens'))
        elif isinstance(data, dict):                                  # Ollama /api/chat
            pair = data.get('prompt_eval_count'), data.get('eval_count')
        else:                                                         # Gemini GenerateContentResponse
            meta = getattr(data, 'usage_metadata', None)
            pair = getattr(meta, 'prompt_token_count', None), getattr(meta, 'candidates_token_count', None)
            if type(pair[0]) is int and pair[1] is None:
                pair = pair[0], 0
        return pair if all(type(x) is int and x >= 0 for x in pair) else None
    except Exception:
        _record_failure('modules/usage_meter.py:tokens_from')
        return None


_LIMIT_HEADERS = {'limit-requests': 'req_limit', 'remaining-requests': 'req_left', 'reset-requests': 'req_reset',
                  'limit-tokens': 'tok_limit', 'remaining-tokens': 'tok_left', 'reset-tokens': 'tok_reset'}


def observe_limits(provider: str, model: str, headers, owner: str | None = None, *, credential: str | None = None) -> None:
    """Sağlayıcının yanıt başlığında bildirdiği sınırı (x-ratelimit-*) son görülen değer olarak saklar.

    Groq bu başlıkları verir: istek sınırı günlük, token sınırı dakikalıktır. Başlık yoksa hiçbir şey yazılmaz.
    """
    try:
        if not isinstance(headers, Mapping):
            return
        seen = {}
        for name, key in _LIMIT_HEADERS.items():
            value = headers.get('x-ratelimit-' + name)
            if value is None:
                continue
            value = str(value).strip()[:20]
            seen[key] = int(value) if value.isdigit() else value
        if not seen:
            return
        seen['t'] = datetime.now(_TR).isoformat(timespec='seconds')
        if credential is not None:
            seen['credential'] = credential
        path = _dir() / (_slug(owner or _owner()) + '.limits.json')
        with _LOCK:
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(data, dict):
                    data = {}
            except (OSError, ValueError):
                data = {}
            data.setdefault(str(provider), {})[str(model or '')[:60]] = seen
            _atomic_write(path, json.dumps(data, ensure_ascii=False).encode('utf-8'))
    except Exception:
        _record_failure('modules/usage_meter.py:observe_limits')


def limits(owner: str | None = None) -> dict:
    """Son görülen sağlayıcı sınırları: {sağlayıcı: {model: {...}}}."""
    path = _dir() / (_slug(owner or _owner()) + '.limits.json')
    try:
        with _LOCK:
            data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        _record_failure('modules/usage_meter.py:limits')
        return {}


_RESET_UNIT_SECONDS = {'ms':.001, 's':1., 'm':60., 'h':3600., 'd':86400.}
_RESET_DURATION = re.compile(r'(\d+(?:\.\d+)?)(ms|s|m|h|d)')


def _reset_duration_seconds(raw) -> float | None:
    """Parse only a provider duration (e.g. 50s, 2m35s); never guess an absolute reset."""
    if not isinstance(raw, str) or not (1 <= len(raw) <= 20):
        return None
    parts = list(_RESET_DURATION.finditer(raw))
    if not parts or ''.join(match.group() for match in parts) != raw:
        return None
    seconds = sum(float(m.group(1)) * _RESET_UNIT_SECONDS[m.group(2)] for m in parts)
    return seconds if 0 < seconds <= 2 * 86400 else None


def observed_exhaustion(owner: str, provider: str, model: str, *, now: float | None = None,
                        credential: str | None = None) -> dict | None:
    """Extra *deny-only* gate from fresh provider rate-limit headers.

    A locally saved zero remaining with parseable reset may postpone another
    call. Missing, malformed or stale headers never grant quota, change free-tier
    evidence, or establish an official limit. This is NOT an atomic reservation.
    """
    provider_rows = limits(owner).get(provider)
    if not isinstance(provider_rows, dict):
        return None
    row = provider_rows.get(model)
    if not isinstance(row, dict) or (credential is not None and row.get('credential') != credential):
        return None
    try:
        observed = datetime.fromisoformat(str(row['t']))
        if observed.tzinfo is None:
            return None
        recorded = observed.timestamp()
    except (KeyError, ValueError, TypeError, OverflowError):
        return None
    current = time.time() if now is None else now
    if current < recorded - 60 or current - recorded > 2 * 86400:
        return None
    active = []
    for left, reset, kind in (('req_left','req_reset','requests'),
                              ('tok_left','tok_reset','tokens')):
        seconds = _reset_duration_seconds(row.get(reset))
        if type(row.get(left)) is int and row[left] == 0 and seconds is not None:
            remaining = int(max(0, recorded + seconds - current) + .999)
            if remaining:
                active.append((remaining, kind))
    if not active:
        return None
    seconds, kind = max(active)  # wait until every observed exhausted limit resets
    return {'seconds':seconds,'kind':kind}


_LOW = 0.1          # kalan sınır %10'un altına inerse uyarı satırı


def _limit_lines(owner, day) -> list[str]:
    out = []
    for provider, models in limits(owner).items():
        for model, seen in (models or {}).items():
            if not isinstance(seen, dict) or not str(seen.get('t', '')).startswith(day):
                continue
            parts, low = [], False
            for left, total, label in (('req_left', 'req_limit', 'istek (günlük)'), ('tok_left', 'tok_limit', 'token (dakikalık)')):
                if type(seen.get(left)) is int and type(seen.get(total)) is int and seen[total] > 0:
                    parts.append(f'kalan {seen[left]:,}/{seen[total]:,} {label}'.replace(',', '.'))
                    low = low or seen[left] < seen[total] * _LOW
            if parts:
                out.append(f'- {_LABEL.get(provider, provider)} · {model}: ' + ', '.join(parts) +
                           f' (son görülme {str(seen["t"])[11:16]})' + (' · sınıra yakın' if low else ''))
    return out


def size(*parts) -> int:
    """Giden metnin karakter sayısı; sohbet geçmişi (genai Content/sözlük listesi) dahil."""
    total = 0
    for part in parts:
        if isinstance(part, str):
            total += len(part)
        elif isinstance(part, dict):
            total += size(part.get('content'))
        elif isinstance(part, (list, tuple)):
            total += sum(size(item) for item in part)
        elif part is not None:
            for item in getattr(part, 'parts', None) or []:
                total += len(getattr(item, 'text', None) or '')
    return total


def _read_rows(owner: str | None = None, day: str | None = None) -> tuple[list[dict], bool]:
    day = day or datetime.now(_TR).date().isoformat()
    base = _dir() / (_slug(owner or _owner()) + '.jsonl')
    out, partial = [], False
    with _LOCK:
        paths = [base.with_suffix('.jsonl.1'), *sorted(base.parent.glob(base.name + '.archive-*')), base]
        for path in paths:
            try:
                with open(path, 'rb') as handle:
                    for line in handle:
                        try:
                            row = json.loads(line)
                            valid = (isinstance(row, dict) and
                                     all(isinstance(row.get(k), str) for k in ('t', 'p', 's', 'r')) and
                                     all(type(row.get(k)) is int for k in ('i', 'o')))
                            if not valid:
                                raise ValueError('Geçersiz sayaç kaydı')
                        except (ValueError, UnicodeError):
                            partial = True
                            continue
                        if row['t'].startswith(day):
                            out.append(row)
                            # Eski sürüm .1 dosyasını ezmiş olabilir; geçmiş toplam geri getirilemez.
                            if path == base.with_suffix('.jsonl.1'):
                                partial = True
            except FileNotFoundError:
                if path not in (base, base.with_suffix('.jsonl.1')):
                    partial = True
            except OSError:
                partial = True
    return out, partial


def rows(owner: str | None = None, day: str | None = None) -> list[dict]:
    return _read_rows(owner, day)[0]


def tokens_by_request(owner: str | None = None, day: str | None = None) -> dict[str, tuple[int, int, int]]:
    """Sağlayıcının bildirdiği token'ı **tur kimliğine** göre toplar: {rid: (çağrı, giriş, çıkış)}.

    Yalnız sağlayıcının bildirdiği sayılar kullanılır; tahmin ve para karşılığı yoktur.
    Tur kimliği taşımayan çağrılar hiçbir tura yazılmaz.
    """
    out: dict[str, tuple[int, int, int]] = {}
    try:
        for row in rows(owner, day):
            rid = row.get('request_id')
            if not isinstance(rid, str) or not rid:
                continue
            usage = row.get('usage') if isinstance(row.get('usage'), dict) else {}
            tin, tout = usage.get('input_tokens'), usage.get('output_tokens')
            if type(tin) is not int:
                tin = row.get('ti')
            if type(tout) is not int:
                tout = row.get('to')
            if type(tin) is not int and type(tout) is not int:
                continue
            calls, total_in, total_out = out.get(rid, (0, 0, 0))
            out[rid] = (calls + 1, total_in + (tin or 0), total_out + (tout or 0))
    except Exception:
        _record_failure('modules/usage_meter.py:tokens_by_request')
        return {}
    return out


_LABEL = {'gemini': 'Gemini', 'groq': 'Groq', 'ollama': 'Ollama (yerel)', 'cloudflare': 'Cloudflare',
          'openai': 'OpenAI', 'anthropic': 'Claude', 'gemini-embed': 'Gemini gömme',
          'gemini-ses': 'Gemini ses çevirme'}


def _ms(value: int) -> str:
    if value < 1000:
        return f'{value} ms'
    return f'{value / 1000:.1f} sn'.replace('.', ',')


def trace(owner: str | None = None, day: str | None = None) -> dict:
    """Model bazinda LLM izi: cagri, ok/hata, olculen ortanca sure (ms) ve token.

    Sure yalniz yakalanan denemede yazilir; olculmeyen cagri ortancaya girmez.
    Anahtar 'saglayici|model'. Kayit yoksa bos sozluk.
    """
    out: dict[str, dict] = {}
    try:
        for row in rows(owner, day):
            key = str(row.get('p') or '') + '|' + str(row.get('m') or '')
            entry = out.setdefault(key, {'calls': 0, 'ok': 0, 'errors': 0, 'timed': 0,
                                         'latencies': [], 'tokens': [0, 0]})
            entry['calls'] += 1
            if row.get('r') == 'ok':
                entry['ok'] += 1
            else:
                entry['errors'] += 1
            if type(row.get('ms')) is int:
                entry['timed'] += 1
                entry['latencies'].append(row['ms'])
            if type(row.get('ti')) is int and type(row.get('to')) is int:
                entry['tokens'][0] += row['ti']
                entry['tokens'][1] += row['to']
    except Exception:
        _record_failure('modules/usage_meter.py:trace')
        return {}
    for entry in out.values():
        values = sorted(entry.pop('latencies'))
        entry['p50_ms'] = values[len(values) // 2] if values else None
        entry['tokens'] = tuple(entry['tokens'])
    return out


def summary(owner: str | None = None, day: str | None = None) -> str:
    data, partial = _read_rows(owner, day)
    day = day or datetime.now(_TR).date().isoformat()
    if not data:
        if partial:
            return (f'{day} için okunabilen kayıtlı model çağrısı yok. '
                    'Sayaç kısmi: okunamayan veya yarım kayıt var; toplam doğrulanamadı.')
        return f'{day} için kayıtlı model çağrısı yok. Sayaç yalnız bu sürümden sonraki çağrıları sayar.'
    lines = [f'Kota sayacı · {day} · toplam {len(data)} çağrı, giden ~{sum(r["i"] for r in data):,} karakter'
             .replace(',', '.')]
    providers = Counter(r['p'] for r in data)
    lines.append('')
    lines.append('Sağlayıcıya göre:')
    for name, count in providers.most_common():
        mine = [r for r in data if r['p'] == name]
        limited = sum(1 for r in mine if r['r'] == '429')
        failed = sum(1 for r in mine if r['r'] not in ('ok', '429'))
        extra = ', '.join(x for x in (f'{limited} kez 429' if limited else '', f'{failed} hata' if failed else '') if x)
        counted = [r for r in mine if type(r.get('ti')) is int and type(r.get('to')) is int]
        tokens = ''
        if counted:
            used = sum(r['ti'] + r['to'] for r in counted)
            tokens = ', ' + f'{used:,}'.replace(',', '.') + ' token' + ('' if len(counted) == len(mine) else
                                                                f' ({len(counted)} çağrıda bildirildi)')
        timed = sorted(r['ms'] for r in mine if type(r.get('ms')) is int)
        latency = f', ortanca {_ms(timed[len(timed) // 2])}' if timed else ''
        lines.append(f'- {_LABEL.get(name, name)}: {count} çağrı{tokens}{latency}' + (f' ({extra})' if extra else ''))
    # Önbellek: sağlayıcı cached_tokens bildirdiyse giriş token'ının ne kadarı
    # önbellekten geldi. Bildirim yoksa satır yazılmaz (tahmin üretilmez).
    cache_rows = [r['usage'] for r in data
                  if isinstance(r.get('usage'), dict)
                  and type(r['usage'].get('cached_tokens')) is int and r['usage']['cached_tokens'] > 0]
    if cache_rows:
        cached = sum(r['cached_tokens'] for r in cache_rows)
        # Payda, önbellek bildiren çağrılar değil **giriş token'ı bildiren tüm çağrılar**:
        # yalnız önbellekli çağrılara bölmek oranı şişirirdi.
        inputs = sum(u['input_tokens'] for u in (r.get('usage') for r in data)
                     if isinstance(u, dict) and type(u.get('input_tokens')) is int)
        share = f' (bildirilen girişin %{round(cached * 100 / inputs)})' if inputs else ''
        lines.append('')
        lines.append(('Önbellek: ' + f'{len(cache_rows)} çağrıda {cached:,} giriş token sağlayıcı '
                      f'önbelleğinden okundu{share}.').replace(',', '.'))
    try:
        from modules import price_book
        maliyet = price_book.cost_line(data)
    except Exception:
        _record_failure('modules/usage_meter.py:maliyet')
        maliyet = None
    if maliyet:
        lines.append('')
        lines.append(maliyet)
    lines.append('')
    lines.append('En çok çağıran yerler:')
    for source, count in Counter(r['s'] for r in data).most_common(8):
        chars = sum(r['i'] for r in data if r['s'] == source)
        lines.append(f'- {source}: {count} çağrı, ~{chars:,} karakter'.replace(',', '.'))
    limit_lines = _limit_lines(owner, day)
    if limit_lines:
        lines.append('')
        lines.append('Sağlayıcının bildirdiği sınırlar:')
        lines.extend(limit_lines)
    lines.append('')
    lines.append('Token sayısı yalnız sağlayıcı bildirdiğinde yazılır; karakter sayısı token değildir. '
                 'Gemini kalan kotayı bildirmez, yalnız 429 sayısı görülür.')
    if partial:
        lines.append('Sayaç kısmi: eski rotasyon geçmişi eksik olabilir veya okunamayan/yarım kayıtlar var; '
                     'gösterilen toplam yalnız okunabilen çağrılardır.')
    return '\n'.join(lines)


_COMMANDS = {'kota durumu', 'kota raporu', 'kota sayaci', 'kota sayacı', 'model kullanimi', 'model kullanımı',
             'bugun ne kadar kota harcadim', 'bugün ne kadar kota harcadım', 'kota ne durumda'}


def handle(owner, command):
    text = ' '.join(str(command or '').casefold().replace('i̇', 'i').split()).strip(' .!?')
    text = re.sub(r'^jarvis[, ]+', '', text)
    if text in _COMMANDS:
        return summary(owner)
    return None

