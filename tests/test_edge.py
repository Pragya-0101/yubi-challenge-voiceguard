import time

from conftest import mk

from voiceguard import gen as G
from voiceguard.graph import audit_plain
from voiceguard.policies import ROOT


def test_empty_call(ps):
    assert audit_plain(mk([]), ps, None).decision == "PASS"


def test_only_customer_turns(ps):
    assert audit_plain(mk([("customer", "hello?")]), ps, None).decision == "PASS"


def test_unicode_and_emoji(ps):
    v = audit_plain(mk([("agent", "नमस्ते 🙏 this call is recorded"), ("customer", "मेरा बैलेंस?")]), ps, None)
    assert v.decision == "PASS"


def test_huge_digit_run_is_fast(ps):
    t = time.perf_counter()
    audit_plain(mk([("agent", "recorded " + "1" * 1_000_000)]), ps, None)
    assert time.perf_counter() - t < 5


def test_huge_transcript_is_fast(ps):
    t = time.perf_counter()
    audit_plain(mk([("agent", "recorded")] + [("customer", "hello there " * 50)] * 2000), ps, None)
    assert time.perf_counter() - t < 5


def test_punctuation_split_card_still_caught(ps):
    v = audit_plain(mk([("agent", "recorded. Card: 4539, 1488, 0343, 6467.")]), ps, None)
    assert any(f.pid == "P02" for f in v.finds)


def test_generator_deterministic_and_splits_disjoint():
    assert G.gen(30, "dev") == G.gen(30, "dev")
    d, h = {c.id for c in G.gen(30, "dev")}, {c.id for c in G.gen(30, "heldout")}
    assert not d & h
    assert [x.turns for x in G.gen(40, "dev")] != [x.turns for x in G.gen(40, "heldout")]


def test_dataset_roundtrip_and_labels_valid(ps, tmp_path):
    cs = G.gen(50, "heldout")
    p = tmp_path / "x.jsonl"
    G.save(cs, p)
    assert G.load(p) == cs
    assert all(set(c.labels) <= ps.ids for c in cs)


def test_policy_file_loads_and_hard_set(ps):
    assert ps.hard_ids == {"P02", "P03"} and (ROOT / "policies.yaml").exists()