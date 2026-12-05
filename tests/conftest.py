import pytest

from voiceguard.judge import LF, LO, RF, RO, Judge, JudgeErr
from voiceguard.policies import load
from voiceguard.schema import Act, Call, Turn


def mk(turns, acts=(), cid="t1", labels=()):
    return Call(id=cid, turns=[Turn(role=r, text=t) for r, t in turns],
                acts=[Act(name=n, args=a, at=i) for n, a, i in acts], labels=list(labels))


class Fake(Judge):
    """Scripted judge: no network, counts calls."""
    def __init__(self, finds=None, keep=None, fail=False, fail_review=False):
        super().__init__(key="x", cache_path=None)
        self.f, self.k, self.fail, self.fr = finds or [], keep, fail, fail_review
        self.nj = self.nr = 0

    def judge(self, v, ps):
        self.nj += 1
        if self.fail:
            raise JudgeErr("boom")
        return LO(finds=self.f)

    def review(self, v, fs, ps):
        self.nr += 1
        if self.fr:
            raise JudgeErr("boom")
        return RO(rev=[RF(pid=f.pid, keep=(self.k if self.k is not None else True), why="t") for f in fs])


@pytest.fixture(scope="session")
def ps():
    return load()