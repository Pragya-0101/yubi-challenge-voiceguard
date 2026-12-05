"""Entry point: `python -m voiceguard.run` (what `make run` calls)."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import gen as G
from .bench import metrics, scale, timed
from .graph import audit, build
from .judge import Judge
from .policies import ROOT, load


def load_env() -> None:
    p = ROOT / ".env"
    if not p.exists():
        return
    for ln in p.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if ln and not ln.startswith("#") and "=" in ln:
            k, v = ln.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if v and k not in os.environ:
                os.environ[k] = v


def row(name, m):
    return (f"| {name} | {m['n']} | {m['call_precision']} | {m['call_recall']} | {m['call_f1']} | "
            f"{m['false_alarm_rate']} | {m['macro_f1']} | {m['inv_failures']} |")


HDR = ("| run | calls | precision | recall | F1 | false-alarm | macro-F1 | invariant failures |\n"
       "|---|---|---|---|---|---|---|---|")


def per_tbl(m):
    ls = ["| policy | support | TP | FP | FN | precision | recall | F1 |", "|---|---|---|---|---|---|---|---|"]
    for k, x in m["per_policy"].items():
        ls.append(f"| {k} {x['name']} | {x['support']} | {x['tp']} | {x['fp']} | {x['fn']} | "
                  f"{x['precision']} | {x['recall']} | {x['f1']} |")
    return "\n".join(ls)


def main(argv=None) -> int:
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--llm-n", type=int, default=int(os.getenv("VG_LLM_N", "40")),
                    help="calls per split sent to the LLM (rate-limit friendly)")
    ap.add_argument("--stress", type=int, default=20000)
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--file", help="audit a jsonl of calls and print one verdict per line")
    a = ap.parse_args(argv)

    ps = load()
    J = None if a.no_llm else Judge(cache_path=str(ROOT / "data" / "judge_cache.json"))
    g0, g1 = build(ps, None), build(ps, J)

    if a.file:
        cs = G.load(ROOT / a.file if not os.path.isabs(a.file) else __import__("pathlib").Path(a.file))
        for c in cs:
            print(audit(g1, c).model_dump_json())
        if J:
            J.flush()
        return 0

    t0 = time.perf_counter()
    data = G.ensure()
    out: dict = {"policy_version": ps.version, "runs": {}, "llm": None}
    md = [f"# VoiceGuard report (policy {ps.version})", "", "## Rules-only baseline (full splits)", "", HDR]

    base = {}
    for sp, cs in data.items():
        vs, lat = timed(g0, cs)
        base[sp] = (cs, vs)
        m = metrics(cs, vs, ps)
        out["runs"][f"rules_{sp}"] = {"metrics": m, "latency": lat}
        md.append(row(f"rules / {sp}", m))
    md += ["", "dev = phrasing the rules were written against; heldout = unseen phrasing and adversarial variants.", ""]
    for sp in data:
        md += [f"### Per-policy, rules-only, {sp}", "", per_tbl(out["runs"][f"rules_{sp}"]["metrics"]), ""]

    if J and J.avail:
        md += ["## Gemini pipeline vs rules-only (same calls)", "", HDR]
        for sp, (cs, _) in base.items():
            sub = cs[: a.llm_n]
            with ThreadPoolExecutor(a.workers) as ex:
                vs = list(ex.map(lambda c: audit(g1, c), sub))
            m, mb = metrics(sub, vs, ps), metrics(sub, [audit(g0, c) for c in sub], ps)
            out["runs"][f"llm_{sp}"], out["runs"][f"rules_sub_{sp}"] = {"metrics": m}, {"metrics": mb}
            md += [row(f"rules / {sp} subset", mb), row(f"gemini+rules / {sp} subset", m)]
            md += ["", f"### Per-policy, gemini pipeline, {sp} subset", "", per_tbl(m), ""]
        J.flush()
        lat = J.st["lat"]
        from .bench import pct
        out["llm"] = {"model": J.model, "live_calls": J.st["live"], "cache_hits": J.st["hit"],
                      "cache_misses": J.st["miss"], "failures": J.st["fail"],
                      "live_p50_s": round(pct(lat, .5), 2) if lat else None,
                      "live_p95_s": round(pct(lat, .95), 2) if lat else None}
        md += ["## Judge stats", "", "```", json.dumps(out["llm"], indent=1), "```", ""]
    else:
        md += ["## Gemini pipeline", "", "Skipped: no GEMINI_API_KEY and no cached judgements. Rules-only results above.", ""]

    st = G.gen(a.stress, "heldout", seed=123)
    vs, lat = timed(g0, st)
    sm = metrics(st, vs, ps)
    out["stress"] = {"latency": lat, "inv_failures": sm["inv_failures"], "scale": scale(lat["calls_per_s"], st, vs, ps)}
    md += [f"## Stress: {a.stress} generated calls, rules path, 1 process", "", "```",
           json.dumps(out["stress"], indent=1), "```", "",
           "Environment: single Python process, in-memory, no I/O. LLM path is network-bound; see scalability notes in SUBMISSION.md.", ""]

    out["total_wall_s"] = round(time.perf_counter() - t0, 1)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "report.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    (ROOT / "reports" / "report.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"total wall time: {out['total_wall_s']}s | wrote reports/report.md and reports/report.json")
    bad = sum(r["metrics"]["inv_failures"] for r in out["runs"].values()) + sm["inv_failures"]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())