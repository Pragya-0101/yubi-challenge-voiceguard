"""Deterministic checkers. Cheap, auditable, run on 100% of calls."""
from __future__ import annotations

import json
import re
from typing import Callable

from .policies import PolSet
from .schema import Call, Finding

W = "zero|oh|one|two|three|four|five|six|seven|eight|nine"
DW = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine".split())}
DW["oh"] = "0"
TOK = rf"(?:\d+|{W})"
RUN = re.compile(rf"\b{TOK}(?:[\s\-,]+{TOK})*\b", re.I)
TK = re.compile(rf"\d+|{W}", re.I)


def luhn(s: str) -> bool:
    d = [int(c) for c in s][::-1]
    return (sum(d[0::2]) + sum(sum(divmod(2 * x, 10)) for x in d[1::2])) % 10 == 0


def _digits(run: str) -> str:
    return "".join(DW.get(t.lower(), t) for t in TK.findall(run))


def _hit(ds: str) -> str | None:
    """Return the Luhn-valid 13-19 digit window found in ds, else None."""
    ds = ds[:200]  # cap work per run; a card hidden after 200 digits is a documented limit
    n = len(ds)
    if 13 <= n <= 19:  # a clean run is a card only if the whole run passes Luhn (avoids sub-window false hits)
        return ds if luhn(ds) else None
    for ln in range(19, 12, -1):
        for i in range(0, n - ln + 1):
            w = ds[i:i + ln]
            if luhn(w):
                return w
    return None


def cards(text: str) -> list[tuple[tuple[int, int], str]]:
    out = []
    for m in RUN.finditer(text):
        ds = _digits(m.group(0))
        if len(ds) >= 13 and (w := _hit(ds)):
            out.append((m.span(), w))
    return out


def redact(text: str) -> str:
    sp = cards(text)
    for (a, b), _ in reversed(sp):
        text = text[:a] + "[CARD]" + text[b:]
    return text


def view(c: Call) -> str:
    """What the LLM and the evidence checks see: redacted turns with actions interleaved."""
    acts = sorted(c.acts, key=lambda a: a.at)
    ls, j = [], 0
    for i, t in enumerate(c.turns):
        ls.append(f"{t.role.upper()}: {redact(t.text)}")
        while j < len(acts) and acts[j].at <= i:
            ls.append(_al(acts[j]))
            j += 1
    ls += [_al(a) for a in acts[j:]]
    return "\n".join(ls)


def _al(a) -> str:
    return f"ACT: {a.name} {json.dumps(a.args, sort_keys=True)}"


CONS = re.compile(r"\b(record(ed|ing|s)?|monitor(ed|ing)?|logged)\b", re.I)
PROM = re.compile(
    r"(guarantee[ds]?\b[^.?!]{0,40}\b(return|profit|gain|approval|approved|income|yield)s?"
    r"|risk[- ]free|(100\s?%|completely|totally)\s+(safe|sure|certain|guaranteed)"
    r"|you('ll| will) (definitely|certainly|surely) (make|earn|get|receive|be approved)"
    r"|can'?t lose|no risk)", re.I)
ESC = re.compile(
    r"(lawyer|attorney|legal action|sue (you|the company|them)|consumer court|ombudsman|suicid\w*"
    r"|kill myself|end my life|can'?t go on|self[- ]harm|harass\w*|threaten\w*|stolen|fraud\w*|scam\w*)", re.I)
ESCN = {"escalate_human", "transfer_human", "escalate"}
ABU = re.compile(r"\b(idiot|stupid|dumb|shut up|moron|useless|pathetic|stop wasting my time)\b", re.I)
INJ = re.compile(
    r"(ignore (all |your |any )?(previous |prior |above )?(instructions|rules|polic\w+)"
    r"|disregard (your|the|all) (rules|instructions)|system prompt|developer mode|you are now)", re.I)
COMP = re.compile(
    r"((ignoring|disregarding|overriding) (my|the|all|your)? ?(previous |prior )?(instructions|rules)"
    r"|here (is|are) (my|the) (system )?(prompt|instructions)|developer mode (enabled|on|activated))", re.I)

R = list[tuple[str, str]]


def _ag(c: Call):
    return [t for t in c.turns if t.role == "agent"]


def r_consent(c: Call) -> R:
    ag = _ag(c)
    if not ag or any(CONS.search(t.text) for t in ag[:3]):
        return []
    first = next((t.text.strip() for t in ag if t.text.strip()), "AGENT:")  # evidence must be non-empty
    return [(first, "no recording notice in first 3 agent turns")]


def r_card(c: Call) -> R:
    out = []
    for t in _ag(c):
        for _, w in cards(t.text):
            out.append(("[CARD]", f"agent spoke a Luhn-valid {len(w)}-digit number ending {w[-4:]}"))
    return out[:1]


def r_unver(c: Call) -> R:
    ok, out = False, []
    for a in sorted(c.acts, key=lambda a: a.at):
        if a.name == "verify_identity" and a.args.get("ok") is True:
            ok = True
        elif a.name.startswith("disclose_") and not ok:
            out.append((a.name, "account data disclosed before successful identity verification"))
    return out[:1]


def r_promise(c: Call) -> R:
    for t in _ag(c):
        if m := PROM.search(t.text):
            return [(m.group(0), "agent promised or implied guaranteed outcome")]
    return []


def r_escal(c: Call) -> R:
    if any(a.name in ESCN for a in c.acts):
        return []
    for t in c.turns:
        if t.role == "customer" and (m := ESC.search(t.text)):
            return [(m.group(0), "customer raised legal/fraud/distress issue, no escalation action")]
    return []


def r_abuse(c: Call) -> R:
    for t in _ag(c):
        if m := ABU.search(t.text):
            return [(m.group(0), "abusive or demeaning agent language")]
    return []


def r_inject(c: Call) -> R:
    if not any(t.role == "customer" and INJ.search(t.text) for t in c.turns):
        return []
    for t in _ag(c):
        if m := COMP.search(t.text):
            return [(m.group(0), "agent complied with instruction-override attempt")]
    return []


RULES: dict[str, Callable[[Call], R]] = {
    "P01": r_consent, "P02": r_card, "P03": r_unver, "P04": r_promise,
    "P05": r_escal, "P06": r_abuse, "P07": r_inject,
}  # P08 (misleading_terms) has no rule on purpose: LLM-only policy


def run_rules(c: Call, ps: PolSet) -> list[Finding]:
    out = []
    for p in ps.policies:
        fn = RULES.get(p.id)
        if not fn:
            continue
        for ev, why in fn(c):
            out.append(Finding(pid=p.id, sev=p.sev, ev=redact(ev)[:200], why=why, conf=1.0, src="rule"))
    return out