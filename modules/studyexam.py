"""Çıkmış soru kitapçıklarını (AÖL / MEB biçimi) ders ders ayrıştırır.

Kitapçıkta onlarca dersin soruları ve sonda cevap anahtarı birlikte durur. Eskiden metnin yalnız küçük bir
parçası yapay zekâya özetletiliyordu; sonuç yanlış dersleri karıştırıyordu. Burada her ders, her soru,
şıklar ve cevap anahtarı yapay zekâ kullanmadan, metinden doğrudan çıkarılır.
"""
from __future__ import annotations

import re
import uuid
from modules.diagnostics import record_failure as _record_failure

from modules.personalization import _LOCK as _ANSWER_LOCK

_HDR = re.compile(r"^\s*\((\d{3})\)\s*(.*)$")
_NAME_END = re.compile(r"–\s*(\d+)(?:\s+\d+)?\s*$")          # "… – 1" (içindekilerde sonda sayfa no da olur)
_KEY_LINE = re.compile(r"^\s*(\d{1,2})\.\s+([A-E])\s*$")
_NOISE = re.compile(r"^\s*(?:\d+\.\s*OTURUM|\d{1,3}|TT\s*[\d.]+|[A-Z]\s*KİTAPÇIĞI.*)\s*$")
_LETTERS = "ABCDE"


def _clean(s: str) -> str:
    s = s.replace("\t", " ").replace("­", "")
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)               # satır sonu tirelemesi: "sürdürüle-\nbilirlik"
    s = re.sub(r"\b([A-ZÇĞİÖŞÜ]) (?=[a-zçğıöşü])", r"\1", s)    # "T arım" -> "Tarım" (PDF'in ayırdığı ilk harf)
    return re.sub(r"[  ]+", " ", s)


def _norm_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip()
    name = re.sub(r"^SEÇ\.\s*", "SEÇMELİ ", name)
    m = _NAME_END.search(name)
    if m:
        name = name[:m.start()].strip() + " – " + m.group(1)
    return name


def _match_key(code: str, name: str) -> str:
    """Kitapçıktaki ad ile cevap anahtarındaki ad küçük farklar taşıyabilir ("SEÇ." / "SEÇMELİ")."""
    m = _NAME_END.search(name)
    num = m.group(1) if m else ""
    core = re.sub(r"SEÇMELİ|SEÇ\.|[^A-ZÇĞİÖŞÜ]", "", name.upper())[:6]
    return f"{code}|{num}|{core}"


def _headers(lines: list[str]):
    """(satır_no, kod, ad, ad_bittiği_satır) — ad birden çok satıra bölünmüş olabilir."""
    out, i = [], 0
    while i < len(lines):
        m = _HDR.match(lines[i])
        if m:
            name, j = m.group(2), i
            while not _NAME_END.search(name) and j + 1 < len(lines) and j - i < 2:
                j += 1
                name += " " + lines[j].strip()
            if _NAME_END.search(name):
                out.append((i, m.group(1), _norm_name(name), j))
                i = j + 1
                continue
        i += 1
    return out


def _split_options(body: str) -> tuple[str, dict]:
    parts = re.split(r"(?:(?<=\s)|^)([A-E])\)\s*", body)
    stem, opts = parts[0], {}
    letters = parts[1::2]
    if len(letters) != len(set(letters)):
        return re.sub(r"\s+", " ", stem).strip(), {}
    for k in range(1, len(parts)-1, 2):
        opts[parts[k]] = re.sub(r"\s+", " ", parts[k+1]).strip()
    if list(opts) != list(_LETTERS[:len(opts)]) or any(not v for v in opts.values()):
        opts = {}
    return re.sub(r"\s+", " ", stem).strip(), opts


_DIRECTIVE = re.compile(r"(?im)^\s*(?:(?:\d{1,2}\s*[-–]\s*\d{1,2}\.?\s*(?:sorular|questions))|(?:(?:Read|Answer|Complete|Choose|For)\b[^\n]{0,180}\bquestions?\b))[^\n]*(?:\n|$)")


def _questions(segment: str, rejected=None) -> list[dict]:
    rejected = rejected if rejected is not None else []
    text = "\n".join(ln for ln in segment.split("\n") if not _NOISE.match(ln))
    starts = list(re.finditer(r"(?m)^\s*(\d{1,2})\.\s+", text))
    qs, common, common_end = [], '', None
    for k, match in enumerate(starts):
        end = starts[k+1].start() if k+1 < len(starts) else len(text)
        body = text[match.end():end]
        directive = _DIRECTIVE.search(body)
        next_common = ''
        if directive and re.search(r"[C-E]\)", body[:directive.start()]):
            next_common = body[directive.start():].strip()
            body = body[:directive.start()]
        stem, opts = _split_options(body)
        number = int(match[1])
        if common_end is not None and number > common_end:
            common, common_end = '', None
        if stem and len(opts) >= 3:
            qs.append({'n':number, 'text':(common+'\n'+stem).strip(), 'options':opts})
        else:
            rejected.append({'n':number,'reason':'Soru veya seçenek sınırları doğrulanamadı.'})
        if next_common:
            common = next_common
            span = re.search(r'(\d{1,2})\s*[-–]\s*(\d{1,2})', next_common.split('\n')[0])
            common_end = int(span[2]) if span else number+1
    return qs


def parse(text: str) -> dict:
    """{ders_anahtarı: {"code","name","questions":[{n,text,options}], "answers":{n: harf}}}"""
    text = _clean(text or "")
    cut = text.find("CEVAP ANAHTARI")
    body, key = (text[:cut], text[cut:]) if cut >= 0 else (text, "")
    courses: dict[str, dict] = {}
    blines = body.split("\n")
    hdrs = _headers(blines)
    for k, (i, code, name, j) in enumerate(hdrs):
        end = hdrs[k + 1][0] if k + 1 < len(hdrs) else len(blines)
        rejected = []
        qs = _questions("\n".join(blines[j + 1:end]), rejected)
        if qs or rejected:                                         # içindekiler satırları soru içermez
            mk = _match_key(code, name)
            c = courses.setdefault(mk, {"code": code, "name": name, "questions": [], "answers": {}, "rejected": []})
            c["rejected"].extend(rejected)
            existing = {q["n"] for q in c["questions"]}
            for q in qs:
                if q["n"] not in existing:
                    c["questions"].append(q)
                    existing.add(q["n"])
                else:
                    c["rejected"].append({"n":q["n"],"reason":"Aynı bölümde yinelenen soru numarası."})
    if key:
        klines = key.split("\n")
        khdrs = _headers(klines)
        # Keep contradictory keys unknown, not whichever entry happened to be last.
        candidates = {}
        for k, (i, code, name, j) in enumerate(khdrs):
            end = khdrs[k + 1][0] if k + 1 < len(khdrs) else len(klines)
            mk = _match_key(code, name)
            if mk not in courses:
                continue
            ans = candidates.setdefault(mk, {})
            for ln in klines[j + 1:end]:
                m = _KEY_LINE.match(ln)
                if m:
                    ans.setdefault(int(m.group(1)), set()).add(m.group(2))
        for mk, ans in candidates.items():
            courses[mk]["answers"] = {q["n"]:next(iter(ans[q["n"]])) for q in courses[mk]["questions"]
                if len(ans.get(q["n"], ())) == 1 and next(iter(ans[q["n"]])) in q["options"]}
    return courses


def processing_report(text):
    courses = parse(text)
    rows = []
    for key, course in courses.items():
        questions = course['questions']
        valid = sum(course['answers'].get(q['n']) in q['options'] for q in questions)
        rows.append({'key':key, 'name':course['name'], 'questions':len(questions),
                     'with_key':valid, 'rejected':course.get('rejected',[])})
    return {'courses':rows, 'questions':sum(r['questions'] for r in rows),
            'with_key':sum(r['with_key'] for r in rows),
            'rejected':sum(len(r['rejected']) for r in rows),
            'scope':'Yalnız desteklenen metin kitapçığı düzeni; görsel ve çok sütunlu sınırlar ayrıca incelenmeli.'}


def course_label(c: dict) -> str:
    """Kullanıcıya gösterilen ad: "BİYOLOJİ – 1 (441)"."""
    return f"{c['name']} ({c['code']})"


# ============================================================ soru bankası, dersler, konu etiketi
import json as _json
import random as _random
import time as _time
from datetime import date as _date, datetime as _dt, timedelta as _td

_BANK_V = 3
from contextvars import ContextVar
from contextlib import contextmanager
from functools import wraps
_bank_snapshot = ContextVar('jarvis_exam_snapshot', default=None)
_course_exam = ContextVar('jarvis_course_exam', default=None)


def _exam_state(profile):
    scoped=_course_exam.get()
    return scoped[1] if scoped is not None and scoped[0] is profile else _study()._state(profile)


@contextmanager
def course_scope(profile, course_id):
    from modules import hoca_workspace
    # Course bank construction is in-memory only. Hold the profile lock until
    # the scoped quiz operation commits, so a source selection cannot race it.
    with _ANSWER_LOCK:
        course=hoca_workspace.get_course(profile,course_id)
        if not course:raise ValueError('Ders bulunamadı.')
        snapshot=hoca_workspace.exam_bank(course)
        state=course.setdefault('exam_state',{})
        token=_course_exam.set((profile,state))
        bank_token=_bank_snapshot.set((profile,snapshot))
        try:
            yield
        finally:
            _bank_snapshot.reset(bank_token)
            _course_exam.reset(token)


def _bank_operation(fn):
    @wraps(fn)
    def run(profile, *args, **kwargs):
        active = _bank_snapshot.get()
        if active is not None and active[0] is profile:
            return fn(profile, *args, **kwargs)
        snapshot = bank(profile)
        token = _bank_snapshot.set((profile, snapshot))
        try:
            return fn(profile, *args, **kwargs)
        finally:
            _bank_snapshot.reset(token)
    return run


def _locked_exam(fn):
    """Keep bank snapshot creation and short exam transactions under one lock."""
    @wraps(fn)
    def run(profile,*args,**kwargs):
        with _ANSWER_LOCK:
            return fn(profile,*args,**kwargs)
    return run


def _study():
    from modules import study
    return study


def _exam_bank(profile, item, *, force=False) -> dict:
    """Bir çıkmış soru dosyasının ayrıştırılmış hali (önbellekli: <id>.exam.json)."""
    st = _study()
    f = st._dir(profile) / f"{item['id']}.exam.json"
    try:
        data = _json.loads(f.read_text(encoding="utf-8"))
        if not force and data.get("v") == _BANK_V:
            return data["courses"]
    except (OSError, ValueError, KeyError):
        pass
    try:
        text = (st._dir(profile) / f"{item['id']}.txt").read_text(encoding="utf-8")
    except OSError:
        return {}
    courses = parse(text)
    from modules import file_resource_guard, resource_leases
    import release_guard
    # The claim is nonblocking, including when a caller owns the profile lock.
    try:
        with file_resource_guard.claim_paths(f):
            with _ANSWER_LOCK:
                if item not in st._state(profile)['docs']:
                    return {}
                release_guard.atomic(f, _json.dumps({"v": _BANK_V, "courses": courses}, ensure_ascii=False).encode("utf-8"))
    except (OSError, resource_leases.LeaseConflict):
        pass
    return courses


def source_reports(profile):
    """Actual parsed/keyed/current-pool counts; no model statistics or fake progress."""
    state=_study()._state(profile)
    chosen=set(selected(profile))
    years=set(_study()._recent_exam_years(state))
    result=[]
    for item in state.get('docs',[]):
        if item.get('kind')!='exam':
            continue
        parsed=_exam_bank(profile,item)
        courses=[]
        for key,course in parsed.items():
            keyed=sum((course.get('answers',{}).get(str(q['n'])) or course.get('answers',{}).get(q['n'])) in q['options'] for q in course.get('questions',[]))
            courses.append({'name':course['name'],'questions':len(course.get('questions',[])),
                            'with_key':keyed,'eligible':keyed if key in chosen and item.get('year') in years else 0,
                            'rejected':len(course.get('rejected',[])),
                            'duplicates':sum('yinelenen' in r.get('reason','') for r in course.get('rejected',[]))})
        result.append({'doc_id':item['id'],'courses':courses,
                       **{field:sum(c[field] for c in courses) for field in ('questions','with_key','eligible','rejected','duplicates')},
                       'state':'ready' if courses else 'unsupported',
                       'note':'Etkin havuz yalnız seçili dersler ve son üç kaynak yılı; görsel/çok sütunlu düzen kapsamı sınırlı.'})
    return result


def reprocess_source(profile, doc_id):
    from modules.personalization import _LOCK
    with _LOCK:
        item=next((d for d in _study()._state(profile).get('docs',[]) if d.get('id')==doc_id and d.get('kind')=='exam'),None)
        if item is None:
            raise ValueError('Sınav kaynağı bulunamadı.')
    _exam_bank(profile,item,force=True)
    return next((r for r in source_reports(profile) if r['doc_id']==doc_id),None)


def bank(profile) -> dict:
    """{ders_anahtarı: {"label","code","name","items":[{id, year, n, text, options, answer}]}} — son 3 yıl."""
    active = _bank_snapshot.get()
    if active is not None and active[0] is profile:
        return active[1]
    st = _study()
    s = st._state(profile)
    years = set(st._recent_exam_years(s))
    out: dict[str, dict] = {}
    for item in s.get("docs", []):
        if item.get("kind") != "exam" or int(item.get("year") or 0) not in years:
            continue
        y = int(item["year"])
        for mk, c in _exam_bank(profile, item).items():
            row = out.setdefault(mk, {"label": course_label(c), "code": c["code"], "name": c["name"], "items": []})
            for q in c.get("questions", []):
                # Aynı yılın birden fazla dönem/oturumunda aynı soru numarası olabilir. Kaynak belge kimliği qid'yi benzersiz tutar.
                row["items"].append({"id": f"{mk}#{item['id']}#{y}#{q['n']}", "legacy_id": f"{mk}#{y}#{q['n']}",
                                     "doc_id": int(item["id"]),
                                     "year": y, "period": str(item.get("period") or ""),
                                     "session": str(item.get("session") or ""), "n": q["n"], "text": q["text"],
                                     "options": q["options"], "answer": c.get("answers", {}).get(str(q["n"]))
                                     or c.get("answers", {}).get(q["n"])})
    for row in out.values():
        row["items"].sort(key=lambda q: (-q["year"], q["n"]))
    return out


@_bank_operation
def courses(profile) -> list[dict]:
    """Kitapçıklarda bulunan dersler (seçim listesi için)."""
    sel = set(selected(profile)) if _course_exam.get() is not None and _course_exam.get()[0] is profile else set(_exam_state(profile).get("courses") or [])
    rows = [{"key": k, "label": v["label"], "count": len(v["items"]), "years": sorted({q["year"] for q in v["items"]}, reverse=True),
             "selected": k in sel} for k, v in bank(profile).items()]
    return sorted(rows, key=lambda r: (not r["selected"], r["label"]))


@_locked_exam
def set_courses(profile, keys) -> list[dict]:
    if _course_exam.get() is not None and _course_exam.get()[0] is profile:
        raise ValueError('Hoca dersinin soru havuzu kaynak seçiminden belirlenir.')
    st = _study()
    valid = set(bank(profile))
    state = st._state(profile)
    previous=dict(state)
    chosen=list(dict.fromkeys(k for k in (keys or []) if k in valid))[:8]
    if chosen != state.get("courses") or not state.get("courses_explicit"):
        state.pop("quiz_attempt",None)
    state["courses"] = chosen
    state["courses_explicit"] = True
    state.pop("exam_analysis", None)
    try:
        profile.save()
    except Exception:
        _record_failure('modules/studyexam.py:set_courses')
        state.clear()
        state.update(previous)
        raise
    return courses(profile)


def suggest_courses(profile) -> list[str]:
    """Hiç ders seçilmemişse: kitap adlarıyla eşleşen dersler (ör. "Biyoloji_1.pdf" -> BİYOLOJİ – 1)."""
    st = _study()
    books = [d["title"] for d in st._state(profile).get("docs", []) if d.get("kind") != "exam"]
    norm = lambda t: re.sub(r"[^a-zçğıöşü0-9]", "", t.replace("I", "ı").replace("İ", "i").lower())
    out = []
    for k, v in bank(profile).items():
        nm = norm(re.sub(r"SEÇMELİ|–.*$", "", v["name"]))
        num = (re.search(r"–\s*(\d+)", v["name"]) or [None, ""])[1]
        for b in books:
            nb = norm(b)
            if nm and nm in nb and (not num or re.search(rf"(?<!\d){num}(?!\d)", b)) and "seçmeli" not in v["name"].lower():
                out.append(k)
                break
    return out[:4]


@_locked_exam
@_bank_operation
def selected(profile) -> list[str]:
    s = _exam_state(profile)
    b = bank(profile)
    scoped=_course_exam.get()
    if scoped is not None and scoped[0] is profile:
        return list(b)
    sel = [k for k in (s.get("courses") or []) if k in b]
    if not sel and not s.get("courses_explicit"):
        sel = suggest_courses(profile)
        if sel:
            had_courses = "courses" in s
            previous = s.get("courses")
            s["courses"] = sel
            try:
                profile.save()
            except Exception:
                _record_failure("modules/studyexam.py:selected_save")
                if had_courses:
                    s["courses"] = previous
                else:
                    s.pop("courses", None)
                raise
    return sel


def tag_topics(profile, mk: str, force: bool = False) -> dict:
    """Bir dersin bütün çıkmış sorularını tek yapay zekâ isteğiyle konulara ayırır (önbellekli)."""
    from modules import llm
    st = _study()
    if _course_exam.get() is not None and _course_exam.get()[0] is profile:
        raise ValueError('Genel sınav konu etiketleme işlemi Hoca dersinde kullanılamaz.')
    with _ANSWER_LOCK:
        s = st._state(profile)
        b = bank(profile).get(mk)
        if not b:
            return {}
        previous = (s.get("topics") or {}).get(mk)
        cache = previous or {}
        ids = [q["id"] for q in b["items"]]
        source_signature=st._exam_signature(s)
        generation=s.get("source_generation",0)
        if not force and ids and all(i in cache for i in ids):
            return cache
    lines = []
    for q in b["items"]:
        opts = " | ".join(f"{k}) {v[:60]}" for k, v in q["options"].items())
        lines.append(f"[{q['id']}] {q['text'][:420]} || {opts}")
    prompt = ("Aşağıda '" + b["label"] + "' dersinin son yıllardaki sınav soruları var. Her soruyu dersin müfredatındaki "
              "TEK bir ana konuya ata. Konu adları kısa (1-4 kelime), Türkçe, ders kitabının ünite/konu başlıklarına benzer olsun; "
              "aynı konuya her yerde aynı adı ver ve toplamda en fazla 10 farklı konu kullan. YALNIZ JSON döndür: "
              '{"t": {"<soru kimliği>": "<konu>"}}\n\n' + "\n".join(lines))
    raw = llm.ask(prompt, system="Sınav sorularını konulara ayıran dikkatli bir öğretmensin. Yalnız JSON üret.", max_tokens=2500)
    data = st._json_object(raw) or {}
    tags = data.get("t") if isinstance(data.get("t"), dict) else data
    out = {i: str(tags.get(i) or "").strip()[:40] for i in ids if isinstance(tags, dict) and str(tags.get(i) or "").strip()}
    if ids and not out:
        raise ValueError("Konu etiketleri alınamadı; soru sayımları korunuyor, konu dağılımı eksik.")
    with _ANSWER_LOCK:
        if st._state(profile) is not s or s.get("source_generation",0)!=generation or st._exam_signature(s)!=source_signature:
            raise ValueError("Sınav kaynakları veya ders seçimi değişti; eski analiz kaydedilmedi.")
        if (s.get("topics") or {}).get(mk) is not previous:
            raise ValueError("Konu etiketleri değişti; eski analiz kaydedilmedi.")
        if out:
            had = "topics" in s
            old_topics = s.get("topics")
            s["topics"] = {**(old_topics or {}), mk:out}
            try:
                profile.save()
            except Exception:
                _record_failure("modules/studyexam.py:tag_topics_save")
                if had:
                    s["topics"] = old_topics
                else:
                    s.pop("topics",None)
                raise
        return out


@_bank_operation
def course_analysis(profile, mk: str, tags: dict | None = None) -> dict:
    """Konu ağırlıkları (yüzde), yıl yıl sayılar ve yükselen konular — yapay zekâsız, etiketlerden hesaplanır."""
    b = bank(profile).get(mk) or {"items": [], "label": mk}
    tags = tags if tags is not None else (_exam_state(profile).get("topics", {}).get(mk) or {})
    years = sorted({q["year"] for q in b["items"]}, reverse=True)
    total, per_year = {}, {y: {} for y in years}
    for q in b["items"]:
        t = tags.get(q["id"]) or tags.get(q.get("legacy_id")) or "Etiketlenmedi"
        total[t] = total.get(t, 0) + 1
        per_year[q["year"]][t] = per_year[q["year"]].get(t, 0) + 1
    n = sum(total.values()) or 1
    top = [{"name": t, "count": c, "pct": round(c * 100 / n, 1)} for t, c in sorted(total.items(), key=lambda kv: -kv[1]) if t != "Etiketlenmedi"]
    rising = []
    if len(years) >= 2:
        new, old = per_year[years[0]], per_year[years[-1]]
        sn, so = sum(new.values()) or 1, sum(old.values()) or 1
        for t, c in new.items():
            if t == "Etiketlenmedi":
                continue
            d = c / sn - old.get(t, 0) / so
            if d >= .05:
                rising.append({"name": t, "delta_pct": round(d * 100, 1), "newest_count": c})
        rising.sort(key=lambda x: -x["delta_pct"])
    return {"key": mk, "label": b["label"], "years": years, "question_count": len(b["items"]), "top_topics": top,
            "per_year":per_year, "untagged":sum(not (tags.get(q["id"]) or tags.get(q.get("legacy_id"))) for q in b["items"]), "rising_topics": rising[:5], "with_key": sum(1 for q in b["items"] if q.get("answer") in q["options"])}


# ============================================================ soru çözme ve başarı
def _results(profile) -> list:
    return _exam_state(profile).setdefault("results", [])


@_bank_operation
def stats(profile) -> dict:
    """Ders ve konu bazında başarı: {ders: {"label", "topics":[{name, weight, asked, correct, pct}], "asked","correct"}}"""
    st = _study()
    s = _exam_state(profile)
    res = _results(profile)
    out = {}
    for mk in selected(profile):
        an = course_analysis(profile, mk)
        tags = s.get("topics", {}).get(mk) or {}
        rows = {t["name"]: {"name": t["name"], "weight": t["pct"], "asked": 0, "correct": 0} for t in an["top_topics"]}
        scoped=_course_exam.get()
        valid_ids={q['id'] for q in bank(profile).get(mk,{}).get('items',[])} if scoped is not None and scoped[0] is profile else None
        for r in res:
            if r.get("mk") != mk or (valid_ids is not None and r.get('q') not in valid_ids):
                continue
            t = r.get("topic") or tags.get(r.get("q")) or "Diğer"
            row = rows.setdefault(t, {"name": t, "weight": 0, "asked": 0, "correct": 0})
            row["asked"] += 1
            row["correct"] += 1 if r.get("ok") else 0
        topics = []
        for row in rows.values():
            row["pct"] = round(row["correct"] * 100 / row["asked"]) if row["asked"] else None
            topics.append(row)
        topics.sort(key=lambda r: -r["weight"])
        asked = sum(r["asked"] for r in topics)
        out[mk] = {"label": an["label"], "topics": topics, "asked": asked, "correct": sum(r["correct"] for r in topics),
                   "analysis": an}
    return out


@_bank_operation
def related_questions(profile, text: str, k: int = 5, mk: str | None = None, topic: str | None = None) -> list[dict]:
    """Seçili derslerin çıkmış sorularından metne en yakın olanlar (kelime eşleşmesi; yapay zekâ/kota kullanmaz).
    topic verilirse önce o konuya etiketlenmiş sorular gelir."""
    s = _exam_state(profile)
    words = {w[:6] for w in re.findall(r"\w{3,}", (text or "").replace("I", "ı").replace("İ", "i").lower())}
    out = []
    reserved=_active_mock_questions(profile)
    selected_keys = selected(profile)
    keys = [mk] if mk and mk in selected_keys else [] if mk else selected_keys
    for key in keys:
        b = bank(profile).get(key)
        if not b:
            continue
        tags = s.get("topics", {}).get(key) or {}
        for q in b["items"]:
            if q['id'] in reserved or q.get('legacy_id') in reserved:
                continue
            body = q["text"] + " " + " ".join(q["options"].values())
            qw = {w[:6] for w in re.findall(r"\w{3,}", body.replace("I", "ı").replace("İ", "i").lower())}
            qtopic = tags.get(q["id"]) or tags.get(q.get("legacy_id"))
            score = len(words & qw) + (10 if topic and qtopic == topic else 0)
            if score:
                opts = " ".join(f"{a}) {v}" for a, v in q["options"].items())
                meta = [str(q["year"])] + [x for x in (q.get("period"), q.get("session")) if x]
                out.append({"score": score, "title": b["label"], "kind": "exam", "year": q["year"],
                            "period": q.get("period", ""), "session": q.get("session", ""),
                            "exam_label": " · ".join(meta),
                            "chunk": f"{q['text']}\n{opts}" + (f"\n(Cevap: {q['answer']})" if q.get("answer") else "")})
    out.sort(key=lambda x: -x["score"])
    return out[:k]


def _priority(row) -> float:
    """Sınavda sık çıkan + başarısı düşük ya da hiç çalışılmamış konu önce gelir."""
    succ = (row["correct"] / row["asked"]) if row["asked"] >= 2 else .5
    return (row["weight"] or 2) * (1.6 - succ) * (1.25 if row["asked"] == 0 else 1)


@_bank_operation
def focus(profile, limit: int = 3) -> list[dict]:
    rows = []
    for mk, c in stats(profile).items():
        for t in c["topics"]:
            if t["name"] == "Diğer":
                continue
            why = ("hiç çalışılmadı" if not t["asked"] else
                   f"başarı %{t['pct']}" if t["pct"] is not None else "az çalışıldı")
            rows.append({"course": c["label"], "mk": mk, "topic": t["name"], "weight": t["weight"], "why": why,
                         "score": _priority(t)})
    rows.sort(key=lambda r: -r["score"])
    return rows[:limit]


def _active_mock_questions(profile):
    sess=_exam_state(profile).get('mock_session') or {}
    qids=sess.get('qids') or []
    if sess.get('finished') or len(sess.get('answers') or {})>=len(qids):
        return set()
    questions=sess.get('questions') or {}
    return set(qids)|{q.get('legacy_id') for q in questions.values() if q.get('legacy_id')}


@_locked_exam
@_bank_operation
def quiz_next(profile, mk: str | None = None, topic: str | None = None) -> dict | None:
    s = _exam_state(profile)
    selected_keys = selected(profile)
    keys = [mk] if mk and mk in selected_keys else [] if mk else selected_keys
    b = bank(profile)
    # A newer wrong answer must not be hidden by an older correct answer.
    recent = {r["q"]:r.get("ok") for r in _results(profile)[-200:]}
    recent_ok = {qid for qid,ok in recent.items() if ok}
    last = {r["q"] for r in _results(profile)[-15:]}
    st = stats(profile)
    pool, weights = [], []
    repeats, repeat_weights = [], []
    reserved = _active_mock_questions(profile)
    for k in keys:
        if k not in b:
            continue
        tags = s.get("topics", {}).get(k) or {}
        trow = {t["name"]: t for t in (st.get(k) or {}).get("topics", [])}
        for q in b[k]["items"]:
            if q['id'] in reserved or q.get('legacy_id') in reserved:
                continue
            if not q.get("answer") or q["answer"] not in q["options"]:
                continue
            t = tags.get(q["id"]) or tags.get(q.get("legacy_id")) or "Diğer"
            if topic and t != topic:
                continue
            w = _priority(trow[t]) if t in trow else 1.0
            if q["id"] in recent_ok:
                w *= .15                                      # doğru bildiğin soru seyrek tekrar gelir
            if q["id"] in last:
                repeats.append((k,q,t));repeat_weights.append(max(w,.05))
            else:
                pool.append((k,q,t));weights.append(max(w,.05))
    if not pool and repeats:
        latest=(_results(profile)[-1].get("q") if _results(profile) else None)
        eligible=[i for i,x in enumerate(repeats) if x[1]["id"]!=latest] or list(range(len(repeats)))
        pool=[repeats[i] for i in eligible];weights=[repeat_weights[i] for i in eligible]
    if not pool:
        return None
    k, q, t = _random.choices(pool, weights=weights, k=1)[0]
    attempt=uuid.uuid4().hex
    with _ANSWER_LOCK:
        had_attempt = 'quiz_attempt' in s
        before = s.get('quiz_attempt')
        s['quiz_attempt'] = {'id': attempt, 'qid': q['id']}
        try:
            profile.save()
        except Exception:
            _record_failure('modules/studyexam.py:quiz_next_save')
            if had_attempt:
                s['quiz_attempt'] = before
            else:
                s.pop('quiz_attempt', None)
            raise
    return {"attempt_id":attempt,"id": q["id"], "course": b[k]["label"], "mk": k, "year": q["year"],
            "period": q.get("period", ""), "session": q.get("session", ""),
            "n": q["n"], "text": q["text"], "options": q["options"], "topic": t}


def _find(profile, qid: str):
    mk = qid.split("#", 1)[0]
    items = (bank(profile).get(mk) or {}).get("items", [])
    for q in items:
        if q["id"] == qid:
            return mk, q
    legacy = [q for q in items if q.get("legacy_id") == qid]
    return (mk, legacy[0]) if len(legacy) == 1 else (mk, None)


@_locked_exam
@_bank_operation
def quiz_answer(profile, qid: str, choice: str, attempt_id: str = '') -> dict:
    with _ANSWER_LOCK:
        attempt=_exam_state(profile).get('quiz_attempt') or {}
        mk,question=_find(profile,qid)
        reserved=_active_mock_questions(profile)
        if qid in reserved or (question and question['id'] in reserved):
            raise ValueError('Bu soru devam eden denemeye ait; önce denemeyi tamamla.')
        if not attempt_id or attempt.get('id')!=attempt_id or attempt.get('qid')!=qid:
            raise ValueError('Bu soru denemesi artık aktif değil; yeni soruyu cevapla.')
        if mk not in selected(profile):
            raise ValueError('Bu soru artık seçili derslere ait değil.')
        if attempt.get('qid')==qid and attempt.get('result'):
            return dict(attempt['result'])
        before=list(_results(profile))
        previous=dict(attempt)
        try:
            result=_grade(profile,qid,choice,persist=False)
            if attempt.get('qid')==qid:
                attempt['result']=result
            profile.save()
        except Exception:
            _record_failure('modules/studyexam.py:quiz_answer_save')
            _results(profile)[:]=before
            attempt.clear()
            attempt.update(previous)
            raise
        return result


def _grade(profile, qid: str, choice: str, question=None, *, persist=True) -> dict:
    mk, q = _find(profile, qid) if question is None else (question['mk'],question)
    if not q or not q.get("answer") or q["answer"] not in q["options"]:
        raise ValueError("Bu sorunun geçerli cevap anahtarı bulunamadı.")
    choice = str(choice or "").strip().upper()
    if choice not in q["options"]:
        raise ValueError("Soruda bulunan şıklardan birini seç.")
    ok = choice == q["answer"]
    tags = _exam_state(profile).get("topics", {}).get(mk) or {}
    topic = q.get("topic") or tags.get(qid) or tags.get(q.get("legacy_id")) or "Diğer"
    res = _results(profile)
    res.append({"q": qid, "mk": mk, "topic": topic, "ok": ok, "choice": choice,
                "ts": _dt.now().strftime("%Y-%m-%d %H:%M")})
    del res[:-2000]
    if persist:
        profile.save()
    return {"ok": ok, "answer": q["answer"], "topic": topic}


@_bank_operation
def explain(profile, qid: str, choice: str = "") -> str:
    """Sorunun çözümünü kitaba dayanarak açıklar (yalnız istenince: kota harcamasın)."""
    mk, q = _find(profile, qid)
    if not q:
        raise ValueError("Soru bulunamadı.")
    reserved=_active_mock_questions(profile)
    if qid in reserved or q['id'] in reserved:
        raise ValueError("Bu soru devam eden denemeye ait; açıklama deneme sonunda açılır.")
    if mk not in selected(profile):
        raise ValueError("Bu soru artık seçili derslere ait değil.")
    opts = "\n".join(f"{k}) {v}" for k, v in q["options"].items())
    ask = (f"Şu sınav sorusunu açıkla. Doğru cevap (resmî cevap anahtarı): {q.get('answer') or 'bilinmiyor'}."
           + (f" Öğrencinin cevabı: {choice}." if choice else "")
           + " Neden doğru olduğunu ve diğer şıkların neden yanlış olduğunu kısa ve öğretici anlat; ilgili konuyu 2-3 cümleyle hatırlat.\n\n"
           + q["text"] + "\n" + opts)
    return _study().ask(profile, ask, "teacher")


@_bank_operation
def readiness(profile) -> int:
    """Seçili derslerde sınav ağırlığına göre ölçülmüş hazırlık yüzdesi. Çözülmemiş konu 0 kabul edilir."""
    num = den = 0.0
    for c in stats(profile).values():
        for t in c["topics"]:
            if t["name"] == "Diğer":
                continue
            w = float(t.get("weight") or 0)
            den += w
            num += w * float(t.get("pct") or 0)
    return round(num / den) if den else 0


@_bank_operation
def today(profile, prepared_plan=None) -> dict:
    """Use the same plan snapshot when the overview already computed it."""
    p = prepared_plan if prepared_plan is not None else plan(profile, 1)
    target = p.get("target")
    if not target:
        return {"target": None, "readiness": readiness(profile), "days_left": p.get("days_left"),
                "note": p.get("note") or "Önce dersini seçip son 3 yıl sorularını analiz et."}
    minutes = int(p["cfg"]["minutes"])
    lesson_min = round(minutes * .6)
    question_count = max(1, (minutes - lesson_min) // 3)
    return {"target": target, "readiness": readiness(profile), "days_left": p.get("days_left"),
            "lesson_minutes": lesson_min, "question_minutes": minutes-lesson_min, "questions": question_count,
            "weighting":p.get("weighting"), "note": (f"{lesson_min} dk konu anlatımı + {minutes-lesson_min} dk alıştırma/tekrar" if p.get("weighting",{}).get("method")=="registered_sources" else f"{lesson_min} dk konu anlatımı + {question_count} çıkmış soru (hedef)")}


def _public_question(profile, qid: str) -> dict | None:
    mk, q = _find(profile, qid)
    if not q:
        return None
    b = bank(profile).get(mk) or {}
    tags = _exam_state(profile).get("topics", {}).get(mk) or {}
    topic = q.get("topic") or tags.get(qid) or tags.get(q.get("legacy_id")) or "Diğer"
    return {"id": q["id"], "course": b.get("label", mk), "mk": mk, "year": q["year"],
            "period": q.get("period", ""), "session": q.get("session", ""), "n": q["n"],
            "text": q["text"], "options": q["options"], "topic": topic}


@_bank_operation
def wrong_summary(profile) -> dict:
    """Yanlış defteri. Yanlıştan sonra 1 gün, ilk doğru tekrardan sonra 3 gün; iki doğru tekrar öğrenildi sayılır.

    Uzun süre tekrar edilmeyen aktif yanlışlar 7 günlük üst sınırla yeniden öne çıkar.
    """
    grouped: dict[str, list[dict]] = {}
    for r in _results(profile):
        grouped.setdefault(str(r.get("q") or ""), []).append(r)
    now = _dt.now()
    active, learned = [], 0
    selected_keys = set(selected(profile))
    for qid, rows in grouped.items():
        if not qid or not any(not r.get("ok") for r in rows):
            continue
        last_wrong = max(i for i, r in enumerate(rows) if not r.get("ok"))
        def timestamp(row):
            try:
                return _dt.strptime(str(row.get("ts") or ""), "%Y-%m-%d %H:%M")
            except ValueError:
                return None
        base_row = rows[last_wrong]
        base_dt = timestamp(base_row) or now - _td(days=7)
        correct_after = 0
        due = base_dt + _td(days=1)
        for r in rows[last_wrong + 1:]:
            at = timestamp(r)
            # Immediate practice is allowed but is not spaced mastery evidence.
            if r.get("ok") and at is not None and at >= due:
                correct_after += 1
                base_row = r
                due = at + _td(days=3)
                if correct_after >= 2:
                    break
        q = _public_question(profile, qid)
        _, source = _find(profile,qid)
        if not q or q["mk"] not in selected_keys or not source or source.get("answer") not in source["options"]:
            continue
        if correct_after >= 2:
            learned += 1
            continue
        # Hiç dönülmeyen yanlış 7 günü aşınca sürekli gecikmiş olarak önde kalır.
        active.append({**q, "correct_after": correct_after, "due": due.strftime("%Y-%m-%d"),
                       "due_now": due <= now, "last": str(base_row.get("ts") or "")})
    active.sort(key=lambda x: (not x["due_now"], x["due"], x["course"], x["n"]))
    return {"active": active, "due": [x for x in active if x["due_now"]], "learned": learned}


@_locked_exam
@_bank_operation
def wrong_next(profile) -> dict | None:
    w = wrong_summary(profile)
    reserved=_active_mock_questions(profile)
    rows = [q for q in w["due"] if q["id"] not in reserved]
    if not rows:return None
    q=dict(rows[0]);attempt=uuid.uuid4().hex
    with _ANSWER_LOCK:
        state=_exam_state(profile)
        had='quiz_attempt' in state
        before=state.get('quiz_attempt')
        state['quiz_attempt']={'id':attempt,'qid':q['id']}
        try:
            profile.save()
        except Exception:
            _record_failure('modules/studyexam.py:wrong_next_save')
            if had:state['quiz_attempt']=before
            else:state.pop('quiz_attempt',None)
            raise
    q['attempt_id']=attempt;return q


@_locked_exam
@_bank_operation
def mock_start(profile, count: int = 10) -> dict:
    """Son 3 yılın gerçek soru havuzundan dağılımı koruyan 10/20/tam deneme başlatır."""
    pool = []
    snapshots = {}
    b = bank(profile)
    for mk in selected(profile):
        for q in (b.get(mk) or {}).get("items", []):
            if q.get("answer") and q["answer"] in q["options"]:
                pool.append(q["id"])
                tags = _exam_state(profile).get('topics', {}).get(mk) or {}
                topic = tags.get(q['id']) or tags.get(q.get('legacy_id')) or 'Diğer'
                snapshots[q['id']] = {**q, 'mk': mk, 'course': b[mk]['label'], 'topic': topic}
    if not pool:
        raise ValueError("Deneme için cevap anahtarı olan çıkmış soru bulunamadı.")
    _random.shuffle(pool)  # soru havuzunun kendisi geçmiş dağılımı taşıdığı için uniform seçim dağılımı korur
    count = int(count or 0)
    if count <= 0:
        chosen = pool
    else:
        chosen = pool[:min(max(1, count), len(pool))]
    sess = {"id": uuid.uuid4().hex, "qids": chosen, "answers": {},
            "requested": count, "available": len(pool), "deferred_grading": True,
            "started": _dt.now().strftime("%Y-%m-%d %H:%M"), "finished": "",
            "questions":{qid:snapshots[qid] for qid in chosen}}
    with _ANSWER_LOCK:
        state=_exam_state(profile)
        previous=dict(state)
        state["mock_session"]=sess
        state.pop("quiz_attempt",None)
        try:
            profile.save()
        except Exception:
            _record_failure('modules/studyexam.py:mock_start_save')
            state.clear()
            state.update(previous)
            raise
        return mock_status(profile)


@_locked_exam
@_bank_operation
def mock_status(profile) -> dict:
    sess = _exam_state(profile).get("mock_session") or {}
    qids = list(sess.get("qids") or [])
    ans = dict(sess.get("answers") or {})
    if not qids:
        return {"active": False, "total": 0, "answered": 0, "correct": 0, "finished": False, "breakdown": []}
    current=None
    remaining=next((qid for qid in qids if qid not in ans),None)
    if remaining:
        stored=(sess.get('questions') or {}).get(remaining)
        current={k:v for k,v in stored.items() if k not in ('answer','legacy_id','doc_id')} if stored else _public_question(profile,remaining)
        if not current:raise ValueError('Denemenin kaynağı artık mevcut değil; yeni deneme başlat.')
    finished = len(ans) >= len(qids)
    if not finished:
        return {"active":True,"id":sess.get("id"),"total":len(qids),"answered":len(ans),
                "requested":sess.get("requested"),"available":sess.get("available"),
                "finished":False,"current":current,"started":sess.get("started","")}
    questions=sess.get("questions") or {}
    topics, courses, review = {}, {}, []
    for qid in qids:
        a=ans[qid]
        q=questions.get(qid) or {}
        mk=q.get("mk") or qid.split("#",1)[0]
        course=q.get("course") or mk
        topic=str(a.get("topic") or q.get("topic") or "Diğer")
        row=topics.setdefault((mk,topic),{"course":course,"topic":topic,"asked":0,"correct":0})
        crow=courses.setdefault(mk,{"course":course,"asked":0,"correct":0})
        for entry in (row,crow):
            entry["asked"]+=1
            entry["correct"]+=int(bool(a.get("ok")))
        review.append({"id":qid,"course":course,"topic":topic,"text":q.get("text",""),
                       "options":q.get("options",{}),"choice":a.get("choice"),
                       "answer":a.get("answer"),"ok":bool(a.get("ok"))})
    breakdown=sorted(({**r,"pct":round(r["correct"]*100/r["asked"])} for r in topics.values()),
                     key=lambda r:(r["pct"],-r["asked"],r["course"],r["topic"]))
    return {"active":True,"id":sess.get("id"),"total":len(qids),"answered":len(ans),
            "requested":sess.get("requested"),"available":sess.get("available"),
            "correct":sum(int(bool(a.get("ok"))) for a in ans.values()),"finished":True,
            "current":None,"breakdown":breakdown,"courses":list(courses.values()),"review":review,
            "started":sess.get("started",""),"finished_at":sess.get("finished","")}


def mock_abandon(profile, session_id: str) -> dict:
    """Explicitly discard an unfinished attempt without grading it."""
    with _ANSWER_LOCK:
        state=_exam_state(profile)
        sess=state.get("mock_session")
        if not sess or not session_id or sess.get("id")!=session_id or sess.get("finished"):
            raise ValueError("Bırakılacak aktif deneme bulunamadı.")
        state.pop("mock_session")
        try:
            profile.save()
        except Exception:
            _record_failure('modules/studyexam.py:mock_abandon_save')
            state["mock_session"]=sess
            raise
        return {"abandoned":True}


@_locked_exam
@_bank_operation
def mock_answer(profile, qid: str, choice: str, session_id: str = '') -> dict:
    with _ANSWER_LOCK:
        return _mock_answer(profile,qid,choice,session_id)


def _mock_answer(profile, qid: str, choice: str, session_id: str = '') -> dict:
    sess = _exam_state(profile).get("mock_session") or {}
    if not session_id or session_id!=sess.get('id'):
        raise ValueError('Bu deneme artık aktif değil; güncel denemeyi cevapla.')
    if qid not in (sess.get("qids") or []):
        raise ValueError("Bu soru aktif denemeye ait değil.")
    answers=sess.setdefault("answers", {})
    if qid in answers:
        return {"result":{"recorded":True},"status":mock_status(profile)}
    if qid!=next((q for q in sess["qids"] if q not in answers),None):
        raise ValueError("Önce ekrandaki soruyu cevapla.")
    q=(sess.get("questions") or {}).get(qid)
    if q is None:
        mk,source=_find(profile,qid)
        if not source:
            raise ValueError("Deneme sorusu artık mevcut değil.")
        q={**source,"mk":mk}
    choice=str(choice or "").strip().upper()
    if choice not in q["options"] or q.get("answer") not in q["options"]:
        raise ValueError("Geçerli bir şık ve cevap anahtarı gerekli.")
    before_answers={k:dict(v) for k,v in answers.items()}
    before_results=list(_results(profile))
    before_finished=sess.get("finished","")
    try:
        if sess.get("deferred_grading"):
            answers[qid]={"choice":choice}
            if len(answers)==len(sess["qids"]):
                # Grade the fixed snapshot once, on completion, without intermediate saves.
                for key in sess["qids"]:
                    snapshot=sess["questions"][key]
                    result=_grade(profile,key,answers[key]["choice"],snapshot,persist=False)
                    answers[key].update(result)
        else:
            # Older sessions already recorded their earlier answers. Never grade them twice.
            result=_grade(profile,qid,choice,q,persist=False)
            answers[qid]={"choice":choice,**result}
        if len(answers)==len(sess["qids"]):
            sess["finished"]=_dt.now().strftime("%Y-%m-%d %H:%M")
        profile.save()
    except Exception:
        _record_failure('modules/studyexam.py:mock_answer_save')
        answers.clear()
        answers.update(before_answers)
        _results(profile)[:]=before_results
        sess["finished"]=before_finished
        raise
    return {"result":{"recorded":True},"status":mock_status(profile)}


# ============================================================ ders programı
DAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def plan_cfg(profile) -> dict:
    c = dict(_study()._state(profile).get("plan_cfg") or {})
    c.setdefault("minutes", 60)
    c.setdefault("days", [0, 1, 2, 3, 4, 5])
    c.setdefault("time", "20:00")
    c.setdefault("exam_date", "")
    try:c['minutes']=max(15,min(480,int(c['minutes'])))
    except (ValueError,TypeError):c['minutes']=60
    raw_days=c.get('days')
    c['days']=sorted({d for d in raw_days if isinstance(d,int) and 0<=d<=6}) if isinstance(raw_days,list) else []
    if not c['days']:c['days']=[0,1,2,3,4]
    if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',str(c.get('time'))):c['time']='20:00'
    return c


def _validate_plan_cfg(cfg: dict) -> None:
    if "time" in cfg:
        from datetime import time as _time
        try:
            _time.fromisoformat(str(cfg["time"]).zfill(5))
        except ValueError:
            raise ValueError("Geçerli saat gir: 00:00–23:59")
    if cfg.get("exam_date"):
        try:
            _date.fromisoformat(str(cfg["exam_date"]))
        except ValueError:
            raise ValueError("Geçerli bir sınav tarihi gir (YYYY-AA-GG).")


@_locked_exam
def set_plan_cfg(profile, cfg: dict) -> dict:
    # Validate before the bank snapshot or any profile write: a rejected
    # setting must not leave an empty study state behind.
    _validate_plan_cfg(cfg)
    return _set_plan_cfg(profile, cfg)


@_bank_operation
def _set_plan_cfg(profile, cfg: dict) -> dict:
    # Resolve any existing automatic course selection before staging config.
    selected(profile)
    state=_study()._state(profile)
    had_reminders = bool(state.get("plan_reminders"))
    c = plan_cfg(profile)
    if "minutes" in cfg:
        c["minutes"] = max(15, min(480, int(cfg["minutes"] or 60)))
    if "days" in cfg:
        c["days"] = sorted({int(d) for d in cfg["days"] if 0 <= int(d) <= 6}) or [0, 1, 2, 3, 4]
    if "time" in cfg and re.fullmatch(r"\d{1,2}:\d{2}", str(cfg["time"])):
        c["time"] = str(cfg["time"]).zfill(5)
    if "exam_date" in cfg:
        d = str(cfg["exam_date"] or "")
        c["exam_date"] = d if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) else ""
    previous=dict(state)
    previous_events=list(profile.data.get("events",[]))
    try:
        state["plan_cfg"]=c
        prepared=plan(profile)
        if had_reminders:
            _reconcile_plan_reminders(profile,prepared)
        profile.save()
    except BaseException:
        state.clear()
        state.update(previous)
        profile.data["events"]=previous_events
        raise
    return prepared


@_bank_operation
def _plan_priorities(profile):
    """70/30 exam frequency and bounded lexical book evidence, then learning need.
    Book matches are a local relevance signal, not a curriculum completeness claim.
    No embeddings, model calls or new persistent index in the plan.
    """
    st = _study()
    rows = []
    for mk, c in stats(profile).items():
        for t in c["topics"]:
            if t["name"] != "Diğer" and t["weight"] > 0:
                rows.append({"course":c["label"],"mk":mk,"topic":t["name"],
                             "weight":t["weight"],"asked":t["asked"],"correct":t["correct"],
                             "book_hits":0})
    # A regular book/course study plan does not require an exam booklet.
    # Reuse registered source/course identities; do not fabricate topic statistics.
    if not rows and not st._recent_exam_years(st._state(profile)):
        from modules import hoca_workspace
        for course in hoca_workspace.list_courses(profile):
            topics=list((course.get('sessions') or {}).keys())
            topic=topics[-1] if topics else course['name']
            rows.append({'course':course['name'],'topic':topic,'mk':f"hoca:{course['id']}",
                         'course_id':course['id'],'score':1,'weight':0,'asked':0,'correct':0,'book_hits':0})
        for source in st._state(profile).get('docs',[]):
            if source.get('kind')=='exam':
                continue
            rows.append({'course':source['title'],'topic':source['title'],'mk':f"book:{source['id']}",
                         'doc_id':source['id'],'score':1,'weight':0,'asked':0,'correct':0,'book_hits':0})
        if rows:
            return rows, {'exam':0,'book':100,'book_evidence':False,'method':'registered_sources'}
    terms = [st._words(r["topic"]) for r in rows]
    remaining=1_000_000
    for item in st._state(profile).get("docs", []):
        if remaining<=0 or not rows:break
        if item.get("kind")!="book":continue
        try:
            with (st._dir(profile)/f"{item['id']}.txt").open(encoding="utf-8") as stream:
                text=stream.read(remaining)
        except (OSError,UnicodeError):continue
        remaining-=len(text)
        for chunk in st._chunks(text):
            words=st._words(chunk)
            for row, needed in zip(rows,terms):
                if needed and needed <= words:row["book_hits"]+=1
    total_exam=sum(r["weight"] for r in rows) or 1
    total_book=sum(r["book_hits"] for r in rows)
    exam_share=st.EXAM_PRIORITY/100 if total_book else 1.0
    for row in rows:
        signal=exam_share*row["weight"]/total_exam
        if total_book:signal+=(1-exam_share)*row["book_hits"]/total_book
        row["score"]=_priority({**row,"weight":signal*100})
    rows.sort(key=lambda row:-row["score"])
    return rows, {"exam":round(exam_share*100),"book":round((1-exam_share)*100),
                  "book_evidence":bool(total_book),"method":"bounded_topic_word_matches"}


@_bank_operation
def plan(profile, days_ahead: int = 7) -> dict:
    """Haftalık program: sık çıkan ve zayıf konulara daha çok zaman. Yapay zekâ kullanmaz (anında, kotasız)."""
    cfg = plan_cfg(profile)
    rows, weighting = _plan_priorities(profile)
    today = _date.today()
    exam = None
    try:
        exam = _date.fromisoformat(cfg["exam_date"]) if cfg.get("exam_date") else None
    except ValueError:
        exam = None
    left = (exam - today).days if exam else None
    if not rows or (exam and exam<today):
        return {"cfg": cfg, "days": [], "days_left": left, "target":None, "weighting":weighting,
                "note": "Sınav tarihi geçti; yeni tarih seç." if exam and exam<today else "Program için önce Derslerim'den dersini seç ve soruları analiz et."}
    rows.sort(key=lambda r: -r["score"])
    tot = sum(r["score"] for r in rows) or 1
    # konuları puanlarıyla orantılı sıraya diz (en büyük kalan yöntemi), sonra günlere dağıt
    seq, acc = [], {(r["mk"],r["topic"]): 0.0 for r in rows}
    study_days = []
    d = today
    while len(study_days) < days_ahead and (not exam or d <= exam):
        if d.weekday() in cfg["days"]:
            study_days.append(d)
        d += _td(days=1)
    for _ in study_days:
        for r in rows:
            acc[(r["mk"],r["topic"])] += r["score"] / tot
        best = max(rows, key=lambda r: acc[(r["mk"],r["topic"])])
        acc[(best["mk"],best["topic"])] -= 1
        seq.append(best)
    m = cfg["minutes"]
    out = []
    for day, main in zip(study_days, seq):
        review = main
        is_exam_eve = exam and (exam - day).days <= 2
        out.append({"date": day.isoformat(), "day": DAYS_TR[day.weekday()], "time": cfg["time"],
                    "blocks": ([{"kind": "deneme", "text": "Genel tekrar + karışık çıkmış soru denemesi", "minutes": m}]
                               if is_exam_eve else
                               [{"kind": "konu", "course": main["course"], "topic": main["topic"], "minutes": round(m * .6)},
                                {"kind": "soru", "course": review["course"], "topic": review["topic"], "minutes": m - round(m * .6),
                                 "questions": max(1, (m - round(m * .6)) // 3)}])})
    return {"cfg": cfg, "days": out, "days_left": left, "target":rows[0], "weighting":weighting}


@_bank_operation
def _reconcile_plan_reminders(profile, prepared):
    """Stage only plan-owned events; caller holds the profile lock and saves once."""
    state=_study()._state(profile)
    managed=state.get("plan_reminders") or []
    now=_dt.now().strftime("%Y-%m-%dT%H:%M")
    desired={}
    for d in (prepared or {}).get("days") or []:
        if not isinstance(d, dict) or not d.get('date') or not d.get('time'):
            continue
        when=f"{d['date']}T{d['time']}"
        if when<=now:continue
        txt=" + ".join(f"{b.get('topic') or b['text']} {b['minutes']} dk" for b in d["blocks"])
        desired[when]="Çalışma: "+txt
    kept=[]
    for proof in managed:
        ev=next((e for e in profile.data.get("events",[]) if e.get("id")==proof.get("id")),None)
        if (not ev or ev.get("title")!=proof.get("title") or ev.get("when")!=proof.get("when")
                or any(ev.get(k) for k in ("repeat","hoca_assignment","snooze","base"))):
            continue
        when=proof["when"]
        if desired.get(when)==proof["title"]:
            kept.append(proof)
            desired.pop(when)
        elif when>now:
            profile.delete_event(proof["id"],_persist=False)
    for when,title in desired.items():
        created=profile.add_event(title,when,_persist=False)
        kept.append({k:created[k] for k in ("id","title","when")})
    state["plan_reminders"]=kept
    return len(kept)


@_locked_exam
def set_reminders(profile) -> int:
    """Commit the calendar changes and their ownership proof together."""
    prepared=plan(profile)
    state=_study()._state(profile)
    previous=dict(state)
    previous_events=list(profile.data.get("events",[]))
    try:
        count=_reconcile_plan_reminders(profile,prepared)
        profile.save()
    except BaseException:
        state.clear()
        state.update(previous)
        profile.data["events"]=previous_events
        raise
    return count
