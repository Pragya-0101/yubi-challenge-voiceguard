from conftest import Fake, mk

from voiceguard import gen as G
from voiceguard.graph import audit, audit_plain, build
from voiceguard.judge import LF

C = mk([("agent", "Hello, this call is recorded."), ("customer", "plan?"),
        ("agent", "Honestly you can't go wrong, a sure thing.")])
LFD = LF(pid="P04", ev="you can't go wrong, a sure thing", why="promise", conf=0.9)


def test_graph_equals_plain_rules_only(ps):
    g = build(ps, None)
    for c in G.gen(80, "heldout"):
        assert audit(g, c) == audit_plain(c, ps, None)


def test_graph_equals_plain_with_judge(ps):
    j1, j2 = Fake(finds=[LFD]), Fake(finds=[LFD])
    assert audit(build(ps, j1), C) == audit_plain(C, ps, j2)


def test_llm_finding_confirmed_by_reviewer(ps):
    v = audit(build(ps, Fake(finds=[LFD])), C)
    assert v.decision == "VIOLATION" and v.mode == "llm" and v.finds[0].src == "llm"


def test_reviewer_rejection_drops_finding(ps):
    v = audit(build(ps, Fake(finds=[LFD], keep=False)), C)
    assert v.decision == "PASS" and any("reviewer rejected" in n for n in v.notes)


def test_clean_call_skips_reviewer(ps):
    j = Fake(finds=[])
    audit(build(ps, j), C)
    assert j.nj == 1 and j.nr == 0


def test_judge_failure_falls_back_and_needs_review(ps):
    clean = mk([("agent", "Hello, this call is recorded."), ("customer", "hi"), ("agent", "How can I help?")])
    v = audit(build(ps, Fake(fail=True)), clean)
    assert v.decision == "NEEDS_REVIEW" and v.mode == "rules"


def test_judge_failure_keeps_hard_violation(ps):
    c = mk([("agent", "recorded"), ("customer", "bal")], acts=[("disclose_balance", {}, 1)])
    assert audit(build(ps, Fake(fail=True)), c).decision == "VIOLATION"


def test_ungrounded_llm_finding_is_dropped(ps):
    bad = LF(pid="P04", ev="I promise you will be rich", why="x", conf=0.99)
    v = audit(build(ps, Fake(finds=[bad])), C)
    assert not v.finds and any("ungrounded" in n for n in v.notes)


def test_unknown_policy_from_llm_dropped(ps):
    bad = LF(pid="P99", ev="sure thing", why="x", conf=0.99)
    v = audit(build(ps, Fake(finds=[bad])), C)
    assert not v.finds


def test_low_confidence_goes_to_review(ps):
    lo = LF(pid="P04", ev="sure thing", why="x", conf=0.3)
    v = audit(build(ps, Fake(finds=[lo])), C)
    assert v.decision == "NEEDS_REVIEW"


def test_review_failure_demotes(ps):
    v = audit(build(ps, Fake(finds=[LFD], fail_review=True)), C)
    assert v.decision == "NEEDS_REVIEW"