"""Makbuz kapsamı: dış etki niyetlerinin kaçında doğrulanmış makbuz var.

Efekt günlüğü iş başına tutulur (<kök>/<iş>.effects.json). Bu modül yalnız
okur: hiçbir etkiyi yürütmez, yeniden denemez veya onarmaz. Bozuk dosya
sayılır ama tüm taramayı düşürmez.
"""
from pathlib import Path

from modules import effect_journal
from modules.diagnostics import record_failure as _record_failure


def _paths(owner):
    from modules import goal_executor
    root = goal_executor._root(owner)
    if not isinstance(root, Path) or not root.is_dir() or root.is_symlink():
        return []
    return sorted(p for p in root.glob("*.effects.json") if not p.is_symlink())


def scan(owner):
    """İş başına makbuz kapsamı; bozuk dosyalar ayrı sayılır."""
    totals = {"jobs": 0, "intents": 0, "receipts": 0, "broken": 0}
    pending = []
    for path in _paths(owner):
        try:
            journal = effect_journal.PersistentJournal(path)
        except ValueError:
            totals["broken"] += 1
            _record_failure("modules/receipt_coverage.py:scan")
            continue
        intents = journal.intents()
        missing = [row["effect_id"] for row in intents
                   if journal.status(row["effect_id"]) != "succeeded"]
        totals["jobs"] += 1
        totals["intents"] += len(intents)
        totals["receipts"] += len(intents) - len(missing)
        if missing:
            pending.append({"job": path.name[:-len(".effects.json")], "pending": len(missing)})
    totals["pending"] = pending
    totals["ratio"] = (totals["receipts"] / totals["intents"]) if totals["intents"] else None
    return totals


def total_ek(totals):
    return sum(item["pending"] for item in totals.get("pending", ()))


def line(owner):
    """Sağlık raporu için tek satır; hiç dış etki yoksa None."""
    totals = scan(owner)
    if not totals["intents"]:
        return None
    yuzde = round(totals["ratio"] * 100)
    ek = (", " + str(total_ek(totals)) + " bekliyor") if totals["pending"] else ""
    bozuk = (" (" + str(totals["broken"]) + " bozuk dosya)") if totals["broken"] else ""
    return ("Makbuz kapsamı: " + str(totals["intents"]) + " dış etki niyetinden "
            + str(totals["receipts"]) + " tanesinde doğrulanmış makbuz var (%" + str(yuzde) + ")" + ek + bozuk + ".")
