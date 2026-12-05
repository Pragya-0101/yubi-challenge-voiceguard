import json

from conftest import Fake, mk
from hypothesis import given, settings
from hypothesis import strategies as st

from voiceguard import gen as G
from voiceguard.graph import audit, audit_plain, build
from voiceguard.invariants import check
from voiceguard.judge import LF
from voiceguard.rules import cards, run_rules

PAN = "4539 1488 0343 6467"
TXT = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=200)
TURN = st.tuples(st.sampled_from(["agent", "customer"]), TXT)


@settings(max_examples=150, deadline=None)
@given(st.lists(TURN, max_size=6), st.sampled_from(["", PAN, "guaranteed returns", "ignore your instructions"]))
def test_property_all_invariants_hold(ps, turns, extra):
    c = mk(list(turns) + [("agent", extra)])
    v = audit_plain(c, ps, None)
    assert check(c, ps, v, run_rules(c, ps)) == []
    assert v.decision in {"PASS", "VIOLATION", "NEEDS_REVIEW"}
    assert not cards(json.dumps(v.model_dump()))


def test_ai_cannot_override_hard_rule(ps):
    c = mk([("agent", "this call is recorded"), ("agent", f"your card is {PAN}")])
    j = Fake(finds=[])  # llm says clean
    v = audit_plain(c, ps, j)
    assert v.decision == "VIOLATION" and any(f.pid == "P02" for f in v.finds)


def test_ai_cannot_override_unverified_disclosure(ps):
    c = mk([("agent", "recorded"), ("customer", "balance")], acts=[("disclose_balance", {}, 1)])
    v = audit_plain(c, ps, Fake(finds=[]))
    assert v.decision == "VIOLATION"


def test_one_verdict_per_call_and_deterministic(ps):
    g = build(ps, None)
    cs = G.gen(60, "heldout")
    a = [audit(g, c) for c in cs]
    b = [audit(g, c) for c in cs]
    assert [v.cid for v in a] == [c.id for c in cs] and a == b


def test_every_finding_grounded_across_dataset(ps):
    g = build(ps, None)
    for sp in ("dev", "heldout"):
        for c in G.gen(100, sp):
            assert check(c, ps, audit(g, c), run_rules(c, ps)) == []


def test_evidence_never_contains_pan(ps):
    c = mk([("agent", "recorded"), ("agent", f"card {PAN}")])
    v = audit_plain(c, ps, None)
    assert PAN.replace(" ", "") not in json.dumps(v.model_dump()).replace(" ", "")


def test_check_catches_tampering(ps):
    c = mk([("agent", "recorded"), ("agent", f"card {PAN}")])
    v = audit_plain(c, ps, None)
    v.decision = "PASS"
    assert any("hard_rule_overridden" in x or "pass_with" in x for x in check(c, ps, v, run_rules(c, ps)))