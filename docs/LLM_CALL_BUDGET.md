# Layer B→E: how many LLM calls?

## Default production path (what you run today)

`prefer_fast_evaluate=True` (default in `.env` / settings) → **`evaluate()` sync heuristics**.

| Layer                | Method                               | LLM calls |
| -------------------- | ------------------------------------ | --------- |
| B Semantic entropy   | Lexical cluster of draft variants    | **0**     |
| C Bidirectional NLI  | Token overlap / bait heuristics      | **0**     |
| D Fusion / Platt / τ | Pure math                            | **0**     |
| E Factored CoVe      | Local rewrite + mock read-only tools | **0**     |
| **Total**            |                                      | **0**     |

If `/v1/evaluate` feels slow on this path, it is **not** verifier LLM cost — look at Neon/Postgres latency, audit writes, or network. Fast path is milliseconds of CPU.

## Full verifier path (opt-in)

Only when `prefer_fast_evaluate=false` **and** Gemini/Groq keys exist **and** the preliminary route is `verify` **and** `_needs_verifier_llm` fires.

| Layer               | Calls                                        | Notes                                    |
| ------------------- | -------------------------------------------- | ---------------------------------------- |
| B SE sampling       | `k_samples - 1` (default **k=2 → 1** sample) | `relay.sample_k`                         |
| B SE clustering     | **+1** verifier chat                         | semantic cluster JSON                    |
| C Bidirectional NLI | **+1** batched claims+NLI                    | single prompt                            |
| D Fusion            | **0**                                        |                                          |
| E Factored CoVe     | **0 or 1**                                   | rewrite from evidence                    |
| **Typical total**   | **~3–4**                                     |                                          |
| Paper-faithful N=10 | **~12**                                      | do **not** do this inline on `/evaluate` |

Yes — that full path is heavy. That is why it is gated. Competitors like UQLM/LM-Polygraph also warn black-box UQ = medium–high latency/cost.

## Rule of thumb for TrustMesh

- **Irreversible tools / high risk:** allow LLM verify (budgeted).
- **Everything else:** stay on 0-LLM heuristics + YAML policy.
- Optional research enrichers (`TRUSTMESH_INSPIRED=1`): still **0 LLM** (margin risk, discrete SE lexical, SelfCheck n-gram, reflection heuristic).
