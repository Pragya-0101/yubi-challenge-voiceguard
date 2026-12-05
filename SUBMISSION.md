# Problem 4 – AI Voice Agent Safety & Invariant Verification

Candidate Name: 
Institution & Roll Identifier: [FILL: , Bhopal | roll number]
GitHub Repository Link: [FILL: URL]
Target Commit Hash: [FILL: git rev-parse HEAD]


Submission Header: [Problem 4 – AI Voice Agent Safety & Invariant Verification]
Candidate Name: [Pragya Thakur]
Institution & Roll Identifier: [Vellore Institute of Technology | 23BAI10198]
GitHub Repository Link: [https://github.com/Pragya-0101/yubi-challenge-voiceguard]
Target Commit Hash: [Exact 7-to-40 character SHA]

## 1. Problem Definition
Voice agents handle ~100,000 calls/day (about 1.2 calls/s). Humans cannot review them, so one missed breach (leaked card number, disclosure before identity checks, mis-selling) ships at scale. VoiceGuard gives every call one verdict with quoted evidence, and the audit itself must be provably safe and testable. Scope: transcripts plus structured agent actions, no audio.

## 2. Solution Approach
1. A call (turns + actions) enters; card numbers are redacted.
2. Deterministic rules run on 100% of calls.
3. Gemini judges against `policies.yaml` and returns structured findings with exact quotes.
4. A second adversarial Gemini pass reviews only flagged findings.
5. Invariant engine merges and emits `PASS` / `VIOLATION` / `NEEDS_REVIEW`.

Trade-offs: hard policies (card leak, unverified disclosure) are decided by code because they must be exact and explainable; soft policies need context (negation, paraphrase), so the LLM decides them and supersedes brittle rules. The reviewer runs only on flagged calls, to limit cost. LangGraph handles the branching (skip LLM, skip reviewer, fall back on failure); nodes are plain functions, and a sequential `audit_plain` is tested for parity.

## 3. User Interface
CLI, plus `reports/report.md` and `report.json`. `--file calls.jsonl` prints one JSON verdict per call. No GUI; the consumer is a pipeline.

## 4. System Architecture & Technical Approach
Each policy is a predicate over (turns, actions). Card leaks: spoken words and digits are normalised, a run passes only if Luhn-valid (13–19 digits), so look-alike numbers are not flagged. Verify-before-disclose is a state machine over ordered actions. Gemini output is schema-constrained (Pydantic), temperature 0, with retries and backoff. Responses are cached by SHA-256 of (model, policy version, input), which gives replay without a key. Pydantic gives typed contracts; no database, since verdicts are stateless per call.

## 5. Invariants, Concurrency & Edge Conditions
Guaranteed by `invariants.check` and tested (unit + Hypothesis property tests):
- one verdict per call, deterministic on the rules path;
- every finding's evidence is a non-empty quote found in the (redacted) call: ungrounded LLM findings are dropped;
- the LLM can never clear a hard-rule finding;
- no card number appears in LLM prompts or verdicts;
- malformed or failed LLM output never crashes: falls back to rules, `NEEDS_REVIEW` if the call looked clean;
- a broken invariant forces `NEEDS_REVIEW`, never a silent `PASS`.

Edge/adversarial tests: spoken and split card numbers, non-Luhn digits, negated promises, prompt injection (transcript marked untrusted), empty calls, unicode, 1 MB inputs, LLM retries, cache replay.

## 6. Empirical Benchmarks
Synthetic calls: 200 `dev` (phrasing the rules were written against) and 200 `heldout` (80% unseen phrasing, adversarial variants). Seeded, reproducible. Heldout phrasing is mine: unseen by the rules, not independent data.

Rules-only, call level: dev precision 1.00 / recall 0.853 / false-alarm 0.00; heldout 0.772 / 0.538 / 0.309. P08 has no rule by design. The dev-to-heldout gap shows rule brittleness.

Gemini (gemini-3.5-flash-lite) + reviewer vs rules, first 40 calls per split: heldout F1 0.951 vs 0.612 (recall 0.967 vs 0.500, false-alarm 0.20 vs 0.40); dev F1 0.909 vs 0.898, false-alarm 0.00 to 0.23. Failed Gemini calls fall back to NEEDS_REVIEW and inflate false alarms. Known weakness: recording-notice (P01) recall is 0.43-0.50, because the judge only reports violations it can quote. n=40 per split, so differences are indicative, not significant. Live latency p50 0.89 s, p95 1.73 s.

Throughput (rules path, 20,000 calls, 1 process, Python 3.11, Windows): p50 0.80 ms, p95 0.93 ms, p99 1.15 ms, ~1,210 calls/s, about 1,050x the 1.2 calls/s needed.

## 7. Trade-Offs & Scalability Limits
Trade-offs: see section 2.

At 10x (1M calls/day, ~12 calls/s): the bottleneck is LLM rate limits and cost (~585 input tokens/call estimated, chars/4), not CPU. Remedy: queue plus stateless workers, batch API, skip the LLM when a hard rule already makes the call a `VIOLATION`, risk-weighted sampling of low-risk calls, and rules verdicts sent immediately with LLM verdicts as async upgrades.

Limits: transcript-only, ASR errors not modelled, synthetic data, cards hidden after 200 contiguous digits are missed.

## 8. AI Assistance Audit Log
Tools: Claude (code generation and correction), ChatGPT(pipeline and description), Gemini (runtime judge)

Flawed AI logic found and fixed:
1. Spoken-digit map was built with `enumerate` over a word list that also contained "oh", shifting every word by one ("one" → 2). It was masked because a sliding Luhn window sometimes still matched. Found when tightening the window logic broke a test; fixed with an explicit map plus a regression test.
2. The consent rule used the first agent turn as evidence even when blank; a Hypothesis test produced an empty-evidence finding that violated the grounding invariant. Fixed with non-empty evidence.
3. Sliding windows flagged non-Luhn 16-digit numbers via a 14-digit sub-window; fixed by requiring the whole run to pass Luhn.