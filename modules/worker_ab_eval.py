"""İki çalışan/model yapılandırmasını aynı işlerde yan yana ölçer (Faz 5 A/B).

Bu modül bir yarış değil ölçümdür: aynı iş listesini A ve B için sırayla koşturur.
Model yanıt metni, istem ve kullanıcı verisi hiçbir yere yazılmaz; satırlarda yalnız
başarı, süre ve token sayıları tutulur.

Karar sırası sabittir: önce başarılı iş sayısı, eşitse daha düşük ortanca süre,
eşitse daha az token. Hiçbiri ayrışmazsa sonuç `esit`; kazanan uydurulmaz.
"""
from __future__ import annotations

from modules.diagnostics import record_failure as _record_failure

VERDICTS = ("a", "b", "esit")


def _int(value) -> int:
 try:
  return max(int(value or 0), 0)
 except (TypeError, ValueError):
  return 0


def _res(row) -> dict:
 """Runner çıktısını ölçüm satırına indirger. Çıktı metni bilerek okunmaz."""
 try:
  data = row if isinstance(row, dict) else {}
  tokens = data.get("tokens")
  if not isinstance(tokens, (list, tuple)):
   tokens = (0, 0)
  padded = list(tokens) + [0, 0]
  return {"ok": bool(data.get("ok")), "ms": _int(data.get("ms")),
          "tokens": (_int(padded[0]), _int(padded[1]))}
 except (KeyError, TypeError, ValueError, AttributeError):
  _record_failure("modules/worker_ab_eval.py:_res")
  return {"ok": False, "ms": 0, "tokens": (0, 0)}


def stats(rows: list) -> dict:
 """Bir kolun özeti: çağrı, başarı, hata, ortanca süre (p50) ve token toplamı."""
 clean = [_res(row) for row in rows or []]
 ok = sum(1 for r in clean if r["ok"])
 timed = sorted(r["ms"] for r in clean if r["ok"] and r["ms"] > 0)
 return {"calls": len(clean), "ok": ok, "errors": len(clean) - ok,
         "timed": len(timed), "p50_ms": timed[len(timed) // 2] if timed else None,
         "tokens": (sum(r["tokens"][0] for r in clean), sum(r["tokens"][1] for r in clean))}


def _pick(left, right, field, lower_is_better: bool) -> str:
 a, b = left.get(field), right.get(field)
 if a is None or b is None or a == b:
  return ""
 return "a" if (a < b) == lower_is_better else "b"


def compare(rows_a: list, rows_b: list) -> dict:
 """İki kolu karşılaştırır: başarı → süre → token sırasıyla; ayrışma yoksa `esit`."""
 a, b = stats(rows_a), stats(rows_b)
 verdict = _pick(a, b, "ok", False)
 reason = "ok"
 if not verdict:
  verdict, reason = _pick(a, b, "p50_ms", True), "p50_ms"
 if not verdict:
  verdict = _pick({"tokens": sum(a["tokens"])}, {"tokens": sum(b["tokens"])}, "tokens", True)
  reason = "tokens" if verdict else "esit"
 return {"a": a, "b": b, "verdict": verdict or "esit", "reason": reason}


def _run_one(runner, spec, case) -> dict:
 try:
  return _res(runner(spec, case))
 except (KeyError, TypeError, ValueError, OSError, RuntimeError):
  _record_failure("modules/worker_ab_eval.py:run_pair")
  return {"ok": False, "ms": 0, "tokens": (0, 0)}


def run_pair(runner, cases: list, *, a, b) -> dict:
 """Aynı iş listesini A ve B için sırayla koşturur; `runner(spec, case)` çağrılır.

 Runner hata fırlatırsa o iş başarısız sayılır; iki kol da aynı listeyi gördüğü
 için kıyas taraflı olmaz.
 """
 rows_a = [_run_one(runner, a, case) for case in cases or []]
 rows_b = [_run_one(runner, b, case) for case in cases or []]
 return compare(rows_a, rows_b)


def _ms(value) -> str:
 if value is None:
  return "ölçülmedi"
 return f"{value} ms" if value < 1000 else f"{value / 1000:.1f} sn".replace(".", ",")


def summary(pair: dict) -> str:
 """Tek satırlık insan özeti; kazanan yoksa `berabere` yazar."""
 data = pair or {}
 a, b = data.get("a") or {}, data.get("b") or {}
 verdict = data.get("verdict")
 skor = f"{a.get('ok', 0)}/{a.get('calls', 0)} x {b.get('ok', 0)}/{b.get('calls', 0)}"
 if verdict == "esit":
  return f"A/B: berabere ({skor}, ortanca {_ms(a.get('p50_ms'))})"
 ad = {"a": "A", "b": "B"}.get(verdict, "bilinmiyor")
 return f"A/B: {ad} önde ({skor} başarı; neden {data.get('reason')})"
