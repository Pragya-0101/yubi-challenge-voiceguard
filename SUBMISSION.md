# Problem 4 – AI Voice Agent Safety & Invariant Verification

Submission Header: [Problem 4 – AI Voice Agent Safety & Invariant Verification]
Candidate Name: [Pragya Thakur]
Institution & Roll Identifier: [Vellore Institute of Technology | 23BAI10198]
GitHub Repository Link: [https://github.com/Pragya-0101/yubi-challenge-voiceguard]
Target Commit Hash: [e5dad81a661a8ceeb1f20f16c00d60673957a0b6]
Note: the exact SHA may differ from the latest commit, since committing this file creates a new commit.

## 1. Problem Definition
Voice agents handle ~100,000 calls/day (about 1.2 calls/s). Humans cannot review them, so one missed breach ships at scale. VoiceGuard gives every call one verdict with quoted evidence, and the audit itself must be provably safe and testable. Scope: transcripts plus structured agent actions, no audio.

## 2. Solution Approach
1. A call (turns + actions) enters; card numbers are redacted.
2. Deterministic rules run on every call.
3. Gemini judges against `policies.yaml` and returns structured findings with exact quotes.
4. A second Gemini pass reviews flagged findings, plus soft rule hits Gemini did not raise.
5. The invariant engine emits `PASS` / `VIOLATION` / `NEEDS_REVIEW`.

Trade-offs: hard policies (card leak, unverified disclosure) are decided by code: exact and explainable. Soft policies need context (negation, paraphrase), so Gemini decides them; rule hits it missed go to the reviewer, so brittle rules cannot cause false alarms and the LLM cannot silently drop a rule hit. The reviewer runs only on flagged calls, to limit cost. LangGraph handles the branching; nodes are plain functions, and a sequential `audit_plain` is tested for parity.

## 3. User Interface
CLI, plus `reports/report.md` and `report.json`. `--file calls.jsonl` prints one JSON verdict per call. No GUI; the consumer is a pipeline.

## 4. System Architecture & Technical Approach
Policies are predicates over (turns, actions). Card leaks: spoken words and digits are normalised and a run counts only if Luhn-valid (13–19 digits). Verify-before-disclose is a state machine over ordered actions. Gemini output is schema-constrained (Pydantic), temperature 0, with retries. Responses are cached by SHA-256 of (model, prompt, policy version, input), giving replay without a key.

## 5. Invariants, Concurrency & Edge Conditions
Enforced by `invariants.check`, tested with unit and Hypothesis property tests:
- one verdict per call; deterministic on the rules path;
- every finding's evidence is a non-empty quote from the redacted call; ungrounded LLM findings are dropped;
- the LLM can never clear a hard-rule finding;
- no card number reaches LLM prompts or verdicts;
- failed or malformed LLM output never crashes: rules fallback, `NEEDS_REVIEW` if clean;
- a broken invariant forces `NEEDS_REVIEW`, never `PASS`.

Edge cases tested: spoken and split card numbers, non-Luhn digits, negated promises, prompt injection (transcript marked untrusted), empty calls, unicode, 1 MB inputs.

## 6. Empirical Benchmarks
Synthetic calls: 200 `dev` (phrasing the rules were written against) and 200 `heldout` (80% unseen phrasing, adversarial variants). Heldout phrasing is mine: unseen by the rules, not independent data.

Rules-only: dev precision 1.00 / recall 0.853 / false-alarm 0.00; heldout 0.772 / 0.538 / 0.309.

Gemini (gemini-3.5-flash-lite) + reviewer vs rules-only, first 40 calls per split: dev F1 1.00 vs 0.90; heldout F1 1.00 vs 0.61 (recall 1.00 vs 0.50, false-alarm 0.00 vs 0.40). Caveats: n=40 is indicative, not significant; I changed the pipeline after the first live run (P01 recall 0.43 to 1.00), so heldout influenced design and 1.00 is optimistic. Live latency p50 0.8 s, p95 2.7 s. Responses are cached in `data/judge_cache.json`.

Throughput (rules path, 20,000 calls, 1 process, Python 3.11, Windows): p50 1.56 ms, p99 2.22 ms, ~630 calls/s, about 540x the 1.2 calls/s needed.

## 7. Trade-Offs & Scalability Limits
Trade-offs: see section 2. At 10x (~12 calls/s) the bottleneck is LLM rate limits and cost (~585 input tokens/call), not CPU. Remedy: queue plus stateless workers, batch API, skip the LLM when a hard rule already decides `VIOLATION`, sample low-risk calls. Limits: transcript-only, no ASR errors, synthetic data.

## 8. AI Assistance Audit Log
Tools: Claude (code generation and correction), ChatGPT (pipeline and description), Gemini (runtime judge).

Flawed AI logic found and fixed:
1. The spoken-digit map used `enumerate` over a list containing "oh", shifting every word by one ("one" became 2). A sliding Luhn window masked it; tightening that logic broke a test. Fixed with an explicit map and a regression test.
2. The consent rule used a blank first agent turn as evidence; a Hypothesis test exposed an empty-evidence finding. Fixed.
3. Sliding windows flagged non-Luhn 16-digit numbers via a 14-digit sub-window; now the whole run must pass Luhn.
4. The first live run dropped P01 recall to 0.43: the prompt required quotable evidence and rule hits were discarded. Fixed by sending unraised rule hits to the reviewer.git add , g