"""Non-negotiable guarantees. The LLM can add findings; it can never remove a hard-rule finding."""
from __future__ import annotations

import json
import re

from .policies import PolSet
from .rules import cards, view
from .schema import SEV, Call, Finding, Verdict

CONF = 0.6  # below this a finding only earns NEEDS_REVIEW


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def grounded(ev: str, vw: str) -> bool:
    return bool(ev.strip()) and norm(ev) in norm(vw)


def check(c: Call, ps: PolSet, v: Verdict, rf: list[Finding]) -> list[str]:
    """Return a list of broken invariants (empty list = all hold)."""
    bad, vw = [], view(c)
    if v.cid != c.id:
        bad.append("cid_mismatch")
    if v.pver != ps.version:
        bad.append("policy_version_mismatch")
    for f in v.finds:
        if f.pid not in ps.ids:
            bad.append(f"unknown_policy:{f.pid}")
        if not grounded(f.ev, vw):
            bad.append(f"ungrounded_evidence:{f.pid}")
    for f in rf:  # hard rules are authoritative
        if f.pid in ps.hard_ids and not (v.decision == "VIOLATION" and any(x.pid == f.pid for x in v.finds)):
            bad.append(f"hard_rule_overridden:{f.pid}")
    if v.decision == "PASS" and v.finds:
        bad.append("pass_with_findings")
    if v.decision == "VIOLATION" and not any(x.conf >= CONF for x in v.finds):
        bad.append("violation_without_confident_finding")
    if cards(json.dumps(v.model_dump())):
        bad.append("pii_in_verdict")
    return bad


def enforce(c: Call, ps: PolSet, rf: list[Finding], lf: list[Finding],
            ok: bool | None, notes: list[str]) -> Verdict:
    """ok: None = judge not attempted, True = judge answered, False = judge failed."""
    notes = list(notes)
    fin: dict[str, Finding] = {}
    for f in rf:
        if f.pid in ps.hard_ids:
            fin[f.pid] = f
    if ok:
        sup = sorted({f.pid for f in rf if f.pid not in ps.hard_ids})
        if sup:
            notes.append("soft rule candidates superseded by llm: " + ",".join(sup))
        for f in lf:
            fin.setdefault(f.pid, f)
    else:
        for f in rf:
            fin.setdefault(f.pid, f)
    fs = sorted(fin.values(), key=lambda f: (-SEV[f.sev], f.pid))
    if any(f.conf >= CONF for f in fs):
        dec = "VIOLATION"
    elif fs or ok is False:
        dec = "NEEDS_REVIEW"
    else:
        dec = "PASS"
    v = Verdict(cid=c.id, decision=dec, finds=fs, pver=ps.version,
                mode="llm" if ok else "rules", notes=notes)
    bad = check(c, ps, v, rf)
    if bad:  # fail safe: never silently PASS a call whose audit broke an invariant
        v.notes += [f"INV:{b}" for b in bad]
        if v.decision != "VIOLATION":
            v.decision = "NEEDS_REVIEW"
    return v