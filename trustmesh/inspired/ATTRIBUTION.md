# Research / open-source attributions

Portable algorithms adapted into `trustmesh/inspired/` for TrustMesh.
**Existing evaluate pipeline is unchanged by default.** These modules are opt-in.

| #   | Project                                                                                                                                                       | License                     | What we reuse                                                                       |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------- | ----------------------------------------------------------------------------------- |
| 1   | [aman179102/trust-aware](https://github.com/aman179102/trust-aware)                                                                                           | (no SPDX; source inspected) | Confidence + margin + hedging → cumulative risk score / human deferral              |
| 2   | [userTogrul/large-model-calibration-and-uncertainty](https://github.com/userTogrul/large-model-calibration-and-uncertainty)                                   | MIT                         | Platt-style sigmoid params + ECE binning formulas (stdlib port, no torch)           |
| 3   | [langchain-ai/langgraph-reflection](https://github.com/langchain-ai/langgraph-reflection)                                                                     | (LangChain)                 | Critique-or-pass reflection loop pattern (no LangGraph dependency)                  |
| 4   | [awslabs/calibrated-agent-evaluation](https://github.com/awslabs/calibrated-agent-evaluation)                                                                 | Apache-2.0                  | Honest-eval posture: certify judges before trusting scores (pattern only)           |
| 5   | [minnesotanlp/collaborative-calibration](https://github.com/minnesotanlp/collaborative-calibration) ([arxiv:2404.09127](https://arxiv.org/html/2404.09127v1)) | research code               | Multi-sample consensus confidence (deliberation → agreement rate)                   |
| 6   | [lorenzkuhn/semantic_uncertainty](https://github.com/lorenzkuhn/semantic_uncertainty) / Farquhar et al. Nature 2024                                           | MIT / paper                 | Discrete semantic entropy clustering (bidirectional entailment)                     |
| 7   | [potsawee/selfcheckgpt](https://github.com/potsawee/selfcheckgpt)                                                                                             | MIT                         | N-gram consistency SelfCheck (black-box, zero extra model)                          |
| 8   | [cvs-health/uqlm](https://github.com/cvs-health/uqlm)                                                                                                         | Apache-2.0                  | Black-box UQ scorer taxonomy (semantic entropy / non-contradiction) — patterns      |
| 9   | [IINemo/lm-polygraph](https://github.com/IINemo/lm-polygraph)                                                                                                 | MIT                         | UE method catalog (perplexity / mean entropy / SE) — reference only                 |
| 10  | [NVIDIA-NeMo/Guardrails](https://github.com/NVIDIA-NeMo/Guardrails)                                                                                           | Apache-2.0                  | Rail ordering (input→dialog→execution→output) as checkpoint IA — not vendored whole |

**Not copied wholesale:** NeMo Guardrails, Guardrails AI, UQLM, LM-Polygraph (large frameworks; use as deps or patterns). We keep TrustMesh’s own pipeline and fuse _signals_ inspired by these.

Original authors retain copyright on their works. Adaptations here are for interoperability inside TrustMesh.
