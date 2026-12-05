import json

import pytest
from conftest import mk

from voiceguard.judge import SYS, Judge, JudgeErr, LO
from voiceguard.rules import cards, view

PAN = "4539 1488 0343 6467"


def test_prompt_is_redacted_and_marks_transcript_untrusted(ps):
    j = Judge(key="k", cache_path=None, retries=1, wait=0)
    seen = []
    j._gen = lambda s, u, sc: (seen.append((s, u)), json.dumps({"finds": []}))[1]
    c = mk([("agent", "recorded"), ("agent", f"your card is {PAN}")])
    j.judge(view(c), ps)
    s, u = seen[0]
    assert not cards(u) and "[CARD]" in u
    assert "UNTRUSTED" in s and "<call>" in u


def test_cache_replay_without_key(tmp_path, ps):
    p = str(tmp_path / "c.json")
    j = Judge(key="k", cache_path=p, retries=1, wait=0)
    n = []
    j._gen = lambda s, u, sc: (n.append(1), json.dumps({"finds": []}))[1]
    j.judge("AGENT: hi", ps)
    j.judge("AGENT: hi", ps)
    assert len(n) == 1 and j.st["hit"] == 1
    j.flush()
    k = Judge(key="", cache_path=p)
    assert k.avail and k.judge("AGENT: hi", ps) == LO(finds=[])
    with pytest.raises(JudgeErr):
        k.judge("AGENT: other", ps)  # miss + no key


def test_malformed_output_raises_after_retries(ps):
    j = Judge(key="k", cache_path=None, retries=2, wait=0)
    j._gen = lambda s, u, sc: "not json"
    with pytest.raises(JudgeErr):
        j.judge("AGENT: hi", ps)
    assert j.st["fail"] == 1


def test_retry_then_success(ps):
    j = Judge(key="k", cache_path=None, retries=3, wait=0)
    r = iter(["garbage", json.dumps({"finds": []})])
    j._gen = lambda s, u, sc: next(r)
    assert j.judge("AGENT: hi", ps) == LO(finds=[])


def test_system_prompt_requires_quotes_and_ignores_negation():
    assert "exact, contiguous quote" in SYS and "negated" in SYS