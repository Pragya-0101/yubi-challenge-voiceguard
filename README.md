# AI Voice Agent Safety & Invariant Verification
# VoiceGuard

Continuous safety and invariant auditing for autonomous voice agents (Yubi Challenge, Problem 4: AI Voice Agent Safety & Invariant Verification).

VoiceGuard reads call transcripts plus structured agent actions and returns one verdict per call: `PASS`, `VIOLATION` or `NEEDS_REVIEW`, with quoted evidence, severity and the policy version. It audits transcripts and action metadata only, no audio.

## Run (one command)

```
make run
```

Builds the pinned Docker image and runs the full evaluation on the sample data. Takes about 30 seconds without an API key. Output: console tables plus `reports/report.md` and `reports/report.json`.

Without Docker: `make local`, or on Windows PowerShell:

```
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:PYTHONPATH="src"; python -m voiceguard.run
```

Tests: `make test` (or `pytest -q`).

## Gemini

Copy `.env.example` to `.env` and set `GEMINI_API_KEY`. With a key the pipeline calls Gemini (judge, then reviewer on flagged calls). Responses are cached in `data/judge_cache.json`, so a run without a key replays them. With neither key nor cache hit it falls back to the deterministic rules path. The report states which path produced each number.

## Flow

```
call --> [rules] deterministic checks, 100% of calls
          |--> [judge] Gemini, structured JSON, evidence must be a quote from the call
                |--> [review] second adversarial Gemini pass, only if the judge flagged something
          --> [invariants] merge + fail-safe checks --> Verdict
```

- Hard policies (P02 card leak, P03 unverified disclosure) are decided by rules. The LLM can add findings but never clear a hard one.
- Soft policies are decided by the LLM when it is available, by rules otherwise.
- Policies live in `policies.yaml`. A policy with no rule in `src/voiceguard/rules.py` is LLM-only (P08). Adding a policy needs no code change.
- Only redacted text (card numbers replaced with `[CARD]`) is sent to the LLM or written to verdicts.

## Layout

```
policies.yaml            rules of the game (versioned)
src/voiceguard/
  schema.py              pydantic models
  rules.py               deterministic checkers, Luhn, redaction
  judge.py               Gemini judge/reviewer, retries, replay cache
  graph.py               LangGraph wiring (nodes are plain functions)
  invariants.py          merge logic + invariant checks
  gen.py                 synthetic call generator (dev / heldout split)
  bench.py, run.py       metrics, latency, throughput, report
tests/                   unit, edge-case, property-based and invariant tests
data/                    calls_dev.jsonl, calls_heldout.jsonl, judge_cache.json
```

See `SUBMISSION.md` for the write-up.