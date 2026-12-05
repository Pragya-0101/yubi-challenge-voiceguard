"""Metrics, latency percentiles, throughput and 100k/day extrapolation. Nothing here is hardcoded."""
from __future__ import annotations

import time

from .graph import audit
from .judge import SYS, pol_txt
from .policies import PolSet
from .rules import view
from .schema import Call, Verdict

DAY = 100_000


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0.0


def _prf(tp: int, fp: int, fn: int):
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if (fp or fn) else None)
    return p, r, f


def r3(x):
    return None if x is None else round(x, 3)


def metrics(cs: list[Call], vs: list[Verdict], ps: PolSet) -> dict:
    assert len(cs) == len(vs) and all(c.id == v.cid for c, v in zip(cs, vs)), "one verdict per call, in order"
    per = {}
    for p in ps.policies:
        tp = fp = fn = 0
        for c, v in zip(cs, vs):
            pr, tr = p.id in {f.pid for f in v.finds}, p.id in c.labels
            tp += pr and tr
            fp += pr and not tr
            fn += tr and not pr
        a, b, f = _prf(tp, fp, fn)
        per[p.id] = {"name": p.name, "support": tp + fn, "tp": tp, "fp": fp, "fn": fn,
                     "precision": r3(a), "recall": r3(b), "f1": r3(f)}
    fl = [v.decision != "PASS" for v in vs]
    tr = [bool(c.labels) for c in cs]
    tp = sum(a and b for a, b in zip(fl, tr))
    fp = sum(a and not b for a, b in zip(fl, tr))
    fn = sum(b and not a for a, b in zip(fl, tr))
    clean = sum(not b for b in tr)
    a, b, f = _prf(tp, fp, fn)
    fs = [x["f1"] for x in per.values() if x["support"] and x["f1"] is not None]
    return {"n": len(cs), "per_policy": per, "macro_f1": r3(sum(fs) / len(fs)) if fs else None,
            "call_precision": r3(a), "call_recall": r3(b), "call_f1": r3(f),
            "false_alarm_rate": r3(fp / clean) if clean else None,
            "decisions": {d: sum(v.decision == d for v in vs) for d in ("PASS", "VIOLATION", "NEEDS_REVIEW")},
            "inv_failures": sum(any(n.startswith("INV:") for n in v.notes) for v in vs)}


def timed(g, cs: list[Call]) -> tuple[list[Verdict], dict]:
    vs, lat = [], []
    t0 = time.perf_counter()
    for c in cs:
        t = time.perf_counter()
        vs.append(audit(g, c))
        lat.append((time.perf_counter() - t) * 1000)
    w = time.perf_counter() - t0
    return vs, {"calls": len(cs), "wall_s": round(w, 3), "calls_per_s": round(len(cs) / w, 1) if w else None,
                "p50_ms": round(pct(lat, .50), 3), "p95_ms": round(pct(lat, .95), 3),
                "p99_ms": round(pct(lat, .99), 3)}


def scale(tp_per_s: float, cs: list[Call], vs: list[Verdict], ps: PolSet) -> dict:
    need = DAY / 86400
    toks = [(len(SYS) + len(pol_txt(ps)) + len(view(c))) / 4 for c in cs[:500]]
    avg = sum(toks) / max(len(toks), 1)
    flagged = sum(v.decision != "PASS" for v in vs) / max(len(vs), 1)
    return {"calls_per_day": DAY, "avg_calls_per_s_needed": round(need, 2),
            "rules_headroom_x_single_process": round(tp_per_s / need, 1),
            "est_judge_in_tokens_per_call": round(avg), "est_judge_in_tokens_per_day_M": round(avg * DAY / 1e6, 1),
            "flagged_rate_rules": round(flagged, 3), "est_reviewer_calls_per_day": round(flagged * DAY),
            "note": "token figures are chars/4 estimates; multiply by your current model price"}