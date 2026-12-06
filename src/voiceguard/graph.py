"""LangGraph wiring. Every node is a plain function; the graph only adds routing.
audit_plain() runs the same steps sequentially (used in tests to prove parity)."""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from .invariants import enforce, grounded
from .judge import Judge, JudgeErr
from .policies import PolSet
from .rules import run_rules, view
from .schema import Call, Finding, Verdict


class S(TypedDict, total=False):
    call: Call
    vw: str
    rf: list[Finding]
    lf: list[Finding]
    ok: Any  # None / True / False
    notes: list[str]
    out: Verdict


def s_rules(s: S, ps: PolSet) -> dict:
    c = s["call"]
    return {"vw": view(c), "rf": run_rules(c, ps), "lf": [], "ok": None, "notes": []}


def s_judge(s: S, ps: PolSet, J: Judge) -> dict:
    notes = list(s["notes"])
    try:
        o = J.judge(s["vw"], ps)
    except JudgeErr as e:
        return {"ok": False, "notes": notes + [f"judge_failed: {e}"[:200]]}
    lf = []
    for f in o.finds:
        p = ps.get(f.pid)
        if not p:
            notes.append(f"dropped unknown policy {f.pid}")
        elif not grounded(f.ev, s["vw"]):
            notes.append(f"dropped ungrounded {f.pid}")  # hallucination guard
        else:
            cf = f.conf if 0 <= f.conf <= 1 else 0.5
            lf.append(Finding(pid=p.id, sev=p.sev, ev=f.ev.strip(), why=f.why[:300], conf=cf, src="llm"))
    return {"ok": True, "lf": lf, "notes": notes}


def cand_rules(s: S, ps: PolSet) -> list[Finding]:
    """Soft rule findings the judge did not raise itself: the reviewer adjudicates them."""
    have = {f.pid for f in s["lf"]}
    return [f for f in s["rf"] if f.pid not in ps.hard_ids and f.pid not in have]


def s_review(s: S, ps: PolSet, J: Judge) -> dict:
    notes, lf = list(s["notes"]), []
    cands = s["lf"] + cand_rules(s, ps)
    try:
        r = J.review(s["vw"], cands, ps)
    except JudgeErr as e:
        notes.append(f"review_failed: {e}"[:200])
        return {"lf": [f.model_copy(update={"conf": min(f.conf, 0.5)}) for f in cands], "notes": notes}
    keep = {x.pid for x in r.rev if x.keep}
    seen = {x.pid for x in r.rev}
    for f in cands:
        if f.pid in keep:
            lf.append(f)
        elif f.pid in seen:
            notes.append(f"reviewer rejected {f.pid}")
        else:  # reviewer silent on a candidate: demote, do not trust
            lf.append(f.model_copy(update={"conf": min(f.conf, 0.5)}))
    return {"lf": lf, "notes": notes}


def s_final(s: S, ps: PolSet) -> dict:
    return {"out": enforce(s["call"], ps, s["rf"], s["lf"], s["ok"], s["notes"])}


def build(ps: PolSet, J: Judge | None):
    has = J is not None and J.avail
    g = StateGraph(S)
    g.add_node("rules", lambda s: s_rules(s, ps))
    g.add_node("judge", lambda s: s_judge(s, ps, J))
    g.add_node("review", lambda s: s_review(s, ps, J))
    g.add_node("final", lambda s: s_final(s, ps))
    g.add_edge(START, "rules")
    g.add_conditional_edges("rules", lambda s: "judge" if has else "final", {"judge": "judge", "final": "final"})
    g.add_conditional_edges("judge", lambda s: "review" if s.get("ok") and (s["lf"] or cand_rules(s, ps)) else "final",
                            {"review": "review", "final": "final"})
    g.add_edge("review", "final")
    g.add_edge("final", END)
    return g.compile()


def audit(g, c: Call) -> Verdict:
    return g.invoke({"call": c})["out"]


def audit_plain(c: Call, ps: PolSet, J: Judge | None) -> Verdict:
    s: dict = {"call": c}
    s.update(s_rules(s, ps))
    if J is not None and J.avail:
        s.update(s_judge(s, ps, J))
        if s.get("ok") and (s["lf"] or cand_rules(s, ps)):
            s.update(s_review(s, ps, J))
    return s_final(s, ps)["out"]