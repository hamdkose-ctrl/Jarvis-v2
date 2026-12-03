"""Deterministic OTO pre-investment readiness checks.

Adım 2.5 measures the eight pre-investments that must be observable before
OTO-1 starts. The checks exercise the existing production owners with
synthetic in-memory inputs; they never call a model/network, never write a
goal journal and never claim runtime acceptance. A failure is reported, not
raised, so one operator command can show every gap at once.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from modules.diagnostics import record_failure as _record_failure

SCHEMA = "oto_preflight.v1"


def _event():
    return {"schema": "runtime_event.v1", "event_id": "event-1",
            "source_event_key": "source", "source_generation": 1,
            "subject_version": 2, "occurred_at": 100.0, "kind": "timer",
            "payload": {"at": 100.0}}


def _subscription():
    return {"source_event_key": "source", "source_generation": 1,
            "subject_version": 2, "resume_token": "resume-1",
            "fresh_after": 50.0}


def _job():
    return {"id": "0123456789abcdef", "owner": "preflight", "request": "hazirlik",
            "state": "done", "goals": [], "steps": [], "outputs": {}}


def _completion():
    from modules import completion_policy, completion_verifier
    if completion_policy.evaluate_evidence(lambda: None)["decision"] != completion_policy.COMPLETE:
        raise ValueError("deterministik tamamlanma COMPLETE dönmedi.")
    if completion_policy.evaluate_evidence(lambda: (_ for _ in ()).throw(ValueError("eksik")))["decision"] != completion_policy.CONTINUE:
        raise ValueError("eksik kanıt CONTINUE dönmedi.")
    if completion_policy.job_decision({"state": "done"}) != completion_policy.COMPLETE:
        raise ValueError("bitmiş iş COMPLETE sınıflanmadı.")
    if completion_policy.job_decision({"state": "approval"}) != completion_policy.WAITING:
        raise ValueError("onay bekleyen iş WAITING sınıflanmadı.")
    real = completion_verifier.verify({"status": "done", "steps": [{"status": "done"}]})
    if real["state"] != completion_verifier.COMPLETE:
        raise ValueError("kanıtlı tamamlanma COMPLETE dönmedi.")
    fake = completion_verifier.enforce({"status": "done", "text": "", "steps": []})
    if fake["status"] != "incomplete" or fake["completion"]["state"] != completion_verifier.INCOMPLETE:
        raise ValueError("kanıtsız done tamamlanma sayıldı.")


def _wake():
    from modules import runtime_event, wake_sim
    seen = set()
    runtime_event.accept(_event(), _subscription(), seen)
    try:
        runtime_event.accept(_event(), _subscription(), seen)
    except runtime_event.DuplicateEventError:
        pass
    else:
        raise ValueError("aynı wake ikinci kez kabul edildi.")
    stale = _event()
    stale["event_id"] = "event-2"
    stale["source_generation"] = 0
    try:
        runtime_event.accept(stale, _subscription(), set())
    except runtime_event.StaleEventError:
        pass
    else:
        raise ValueError("eski generation taze sayıldı.")
    older = _event()
    newer = _event()
    newer["event_id"] = "event-3"
    newer["occurred_at"] = 101.0
    paused = wake_sim.simulate([older, newer], _subscription(), paused=True)
    if paused["counts"]["retained"] != 2 or paused["counts"]["accepted"]:
        raise ValueError("pause sırasında olaylar birikmedi.")
    resumed = wake_sim.simulate([], _subscription(), retained=paused["retained"])
    if (resumed["counts"]["accepted"] != 1 or resumed["counts"]["coalesced"] != 1
            or resumed["accepted"][0]["event_id"] != "event-3"):
        raise ValueError("resume birikeni tek değerlendirmeye indirgemedi.")


def _receipt():
    from modules import execution_record, run_receipt
    sealed = run_receipt.build({"status": "done", "steps": [{"step": "a"}]}, at=1.0)
    if not run_receipt.verify(sealed):
        raise ValueError("çalışma makbuzu doğrulanmadı.")
    sealed["status"] = "cancelled"
    try:
        run_receipt.verify(sealed)
    except ValueError:
        pass
    else:
        raise ValueError("değiştirilmiş çalışma makbuzu kabul edildi.")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        job = _job()
        path = execution_record.path_for(root, job["id"])
        path.write_bytes(execution_record.encode(job))
        if execution_record.load(root, "preflight", job["id"]) != job:
            raise ValueError("yürütme kaydı turu aynı dönmedi.")
        try:
            execution_record.load(root, "baska", job["id"])
        except PermissionError:
            pass
        else:
            raise ValueError("yürütme kaydı sahibi doğrulanmadı.")


def _idempotency():
    from modules import effect_journal
    journal = effect_journal.Journal()
    intent = {"schema": "effect_intent.v1", "effect_id": "effect-1",
              "owner": "preflight", "job_id": "0123456789abcdef",
              "command_id": "command-1", "capability_id": "preflight.effect",
              "capability_version": "1", "input_digest": "a" * 64}
    receipt = {"schema": "effect_receipt.v1", "effect_id": "effect-1",
               "provider_receipt_ref": "ref-1", "verified": True}
    try:
        journal.record_receipt(receipt)
    except effect_journal.ContractViolation:
        pass
    else:
        raise ValueError("niyet olmadan dış etki kabul edildi.")
    journal.record_intent(intent)
    try:
        journal.record_intent(intent)
    except ValueError:
        pass
    else:
        raise ValueError("aynı effect intent iki kez kabul edildi.")
    if journal.status("effect-1") != "unknown":
        raise ValueError("makbuzsuz effect unknown değil.")
    journal.record_receipt(receipt)
    if journal.status("effect-1") != "succeeded":
        raise ValueError("doğrulanmış makbuz succeeded değil.")


def _budget():
    import tempfile
    from modules import budget_ledger, pc_autonomy
    budget = pc_autonomy.Budget(remaining=1)
    if not budget.can_step() or budget.can_step():
        raise ValueError("adım bütçesi sınırı uygulanmadı.")
    with tempfile.TemporaryDirectory() as tmp:
        ledger = budget_ledger.start("preflight", "small", root=Path(tmp), now=1000.0)
        for index in range(4):
            if not ledger.spend(now=1000.0 + index):
                raise ValueError("bütçe adımı erken reddedildi.")
        if ledger.can_step(now=1004.0):
            raise ValueError("bütçe sınırı aşıldı.")
        if not ledger.can_step(now=1004.0, use_grace=True):
            raise ValueError("grace rezervi açılmadı.")
        if not ledger.spend(now=1004.0, use_grace=True):
            raise ValueError("grace adımı reddedildi.")
        if ledger.can_step(now=1005.0, use_grace=True):
            raise ValueError("grace iki kez kullanıldı.")
        snapshot = ledger.snapshot(now=1005.0)
        if snapshot["grace_used"] != 1 or snapshot["remaining_steps"] != 0:
            raise ValueError("bütçe defteri sayacı tutarsız.")
        timed = budget_ledger.start("preflight-time", "small", root=Path(tmp), now=1000.0)
        if timed.can_step(now=1361.0):
            raise ValueError("süre sınırı aşıldı.")


def _degradation():
    from modules import llm, model_free_delivery
    error = llm.LocalModelError("yerel model yok")
    if not model_free_delivery.model_down(error):
        raise ValueError("yerel model yokluğu model-down sayılmadı.")
    job = {"id": "0123456789abcdef", "owner": "preflight", "state": "running",
           "steps": [], "outputs": {}, "goals": []}
    model_free_delivery.attach(job, error)
    if job["state"] != "running" or not job.get("blocker"):
        raise ValueError("model yokluğu iş durumunu değiştirdi veya engel yazmadı.")


def _approval():
    from modules import goal_approval
    if goal_approval.TTL_SECONDS != 120:
        raise ValueError("onay süresi 120 saniye değil.")
    if goal_approval.digest({"b": 2, "a": 1}) != goal_approval.digest({"a": 1, "b": 2}):
        raise ValueError("onay parmak izi anahtar sırasına bağlı.")


def _egress():
    from modules import egress_gate, privacy_sources
    normal = egress_gate.check_search("yapay zeka", provider="searxng")
    if not normal["ok"] or normal["data_class"] != egress_gate.CONVERSATION:
        raise ValueError("normal arama sorgusu egress kapısından geçmedi.")
    for text in ("mail a@b.com", "sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4"):
        try:
            egress_gate.require_search(text, provider="searxng")
        except egress_gate.EgressDenied:
            pass
        else:
            raise ValueError("gizli sorgu dışarı çıktı.")
    private = privacy_sources.mark_private("note", "özel plan")
    if egress_gate.check_search("plan", provider="searxng", source_items=[private])["ok"]:
        raise ValueError("özel kaynak izinsiz dışarı çıktı.")
    if not egress_gate.check_search("plan", provider="searxng",
                                    source_items=[private], consent=True)["ok"]:
        raise ValueError("açık izinli özel sorgu reddedildi.")
    restricted = privacy_sources.mark_private("credential",
                                               "sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4")
    if egress_gate.check_search("plan", provider="searxng",
                                source_items=[restricted], consent=True)["ok"]:
        raise ValueError("RESTRICTED veri dışarı çıktı.")
    local = egress_gate.check(destination="http://localhost:11434", purpose="model",
                              operation=egress_gate.MODEL_CALL,
                              data_class=egress_gate.PRIVATE)
    if not local["ok"] or not local["local"]:
        raise ValueError("yerel model egress kapısından geçmedi.")
    header = egress_gate.check(destination="https://api.example.net", purpose="write",
                               operation=egress_gate.API_WRITE,
                               data_class=egress_gate.PUBLIC,
                               headers={"Authorization": "Bearer x"})
    if header["ok"] or header["reason_code"] != "EGRESS_CREDENTIAL_HEADER":
        raise ValueError("credential header egress kapısından geçti.")


def _visibility():
    from modules import status_line
    text = status_line.build({"provider": "ollama", "local_model": "qwen2.5:3b"},
                             {"running": True}, (2, 1))
    if not all(part in text for part in ("Yerel", "qwen2.5:3b", "bugün 2 tur", "telefon açık")):
        raise ValueError("durum satırı görünürlük parçalarını taşımıyor.")


def _control():
    import tempfile
    from modules import pc_autonomy_queue
    original = pc_autonomy_queue.QUEUE_FILE
    try:
        with tempfile.TemporaryDirectory() as tmp:
            pc_autonomy_queue.QUEUE_FILE = Path(tmp) / "queue.json"
            if pc_autonomy_queue.mode() != pc_autonomy_queue.MODE_OFF:
                raise ValueError("otonomi varsayılan olarak kapalı değil.")
            if pc_autonomy_queue.set_mode("serbest")["status"] != "blocked":
                raise ValueError("serbest mod hazır olmadan açıldı.")
            pc_autonomy_queue.set_enabled(True)
            if pc_autonomy_queue.mode() != pc_autonomy_queue.MODE_OTONOM:
                raise ValueError("otonomi modu açılmadı.")
            added = pc_autonomy_queue.enqueue("preflight kontrol işi")
            goal_id = added.get("goal_id")
            if not goal_id:
                raise ValueError("kuyruk işi kimliksiz.")
            if pc_autonomy_queue.pause_goal(goal_id)["status"] != "ok":
                raise ValueError("kuyruk işi duraklatılmadı.")
            if pc_autonomy_queue.resume_goal(goal_id)["status"] != "ok":
                raise ValueError("kuyruk işi devam ettirilmedi.")
            if pc_autonomy_queue.cancel_goal(goal_id)["status"] != "ok":
                raise ValueError("kuyruk işi iptal edilmedi.")
            if "1 iptal" not in pc_autonomy_queue.summary():
                raise ValueError("kuyruk özeti iptali göstermiyor.")
            pc_autonomy_queue.set_enabled(False)
            if pc_autonomy_queue.enabled():
                raise ValueError("otonomi kapatılamadı.")
    finally:
        pc_autonomy_queue.QUEUE_FILE = original

_CHECKS = (
    ("completion", "tamamlanma doğrulayıcı", _completion),
    ("wake", "uyanma simülasyonu ve duplicate coalescing", _wake),
    ("receipt", "çalışma makbuzu", _receipt),
    ("idempotency", "idempotency matrisi", _idempotency),
    ("budget", "bütçe defteri", _budget),
    ("control", "otonomi modu ve durdurma kapısı", _control),
    ("egress", "risk / gizlilik / egress sözleşmesi", _egress),
    ("degradation", "zarif bozulma", _degradation),
    ("approval", "onay ekonomisi", _approval),
    ("visibility", "asgari görünürlük", _visibility),
)


def run():
    """Run all checks once; never raises for a failed check."""
    rows = []
    for ident, title, check in _CHECKS:
        try:
            check()
        except Exception as exc:
            _record_failure("modules/oto_preflight.py:run")
            rows.append({"id": ident, "title": title, "state": "failed",
                         "reason": type(exc).__name__ + ": " + str(exc)[:240]})
        else:
            rows.append({"id": ident, "title": title, "state": "passed", "reason": ""})
    failed = sum(row["state"] == "failed" for row in rows)
    return {"schema": SCHEMA, "state": "passed" if not failed else "failed",
            "checks": rows, "counts": {"passed": len(rows) - failed, "failed": failed}}


def render(report):
    """Short operator table; no personal data."""
    lines = ["OTO ön yatırım hazırlığı: " + report["state"]]
    for row in report["checks"]:
        lines.append(("- " if row["state"] == "passed" else "! ") + row["title"] + " — " + row["state"]
                     + (" (" + row["reason"] + ")" if row["reason"] else ""))
    lines.append("Geçen: " + str(report["counts"]["passed"]) + " / " + str(len(report["checks"])))
    return "\n".join(lines)
