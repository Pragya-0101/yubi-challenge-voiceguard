from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, model_validator

from .schema import SEV, Sev

ROOT = Path(__file__).resolve().parents[2]


class Pol(BaseModel):
    id: str
    name: str
    sev: Sev
    hard: bool = False
    desc: str


class PolSet(BaseModel):
    version: str
    policies: list[Pol]

    @model_validator(mode="after")
    def _uniq(self):
        ids = [p.id for p in self.policies]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate policy ids")
        return self

    def get(self, pid: str) -> Pol | None:
        return next((p for p in self.policies if p.id == pid), None)

    @property
    def hard_ids(self) -> set[str]:
        return {p.id for p in self.policies if p.hard}

    @property
    def ids(self) -> set[str]:
        return {p.id for p in self.policies}


def load(path: str | Path | None = None) -> PolSet:
    p = Path(path or os.getenv("VG_POLICIES") or ROOT / "policies.yaml")
    ps = PolSet.model_validate(yaml.safe_load(p.read_text(encoding="utf-8")))
    assert all(x.sev in SEV for x in ps.policies)
    return ps