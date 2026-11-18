# Decision log

## 2026-11-17 - fresh incremental replay

- The [Xi’an clocked replay benchmark](../experiments/results/replay-benchmark-v1/README.md) verified direct/cache parity and identical fresh bulk and incremental answers. Incremental refresh at each tick used 68.1% fewer forecast writes. Keep it as the replay default and show delays as a benchmark comparison.

## 2026-11-17 - source-only classroom forecast retained

- The [Xi’an v1 local-calibration run](../experiments/results/transformer-local-calibration-v1/README.md) passed coverage, long-trip coverage and selection-volume guardrails. It exceeded the preset Brier and interval-width limits at minute 8. Keep the source-only transformer as the demo default and present the intervention as exploratory evidence.

## 2026-11-17 - implementation begins

- [Roadmap and UI concept](ROADMAP.md) are the working references. Implementation can proceed with available contributors, and teammates can pick up compatible issues as they join.
- The first shared [forecast contract](DATA_CONTRACT.md) fixes the arrival event to recorded start + 13 minutes. Its Xi'an fixture uses the pinned source transformer and the same SQL store as the cohort CLI.
- The final class experiment proceeds under the [exploratory local-calibration protocol](../experiments/transformer-local-calibration-v1.md) for the previously inspected Xi'an period. The 1,200/800 allocation and acceptance criteria were fixed before scoring the transformer intervention.
- Keep the approved notebook and reading copy as provenance. Reproductions and generated fixtures belong under ignored `outputs/`.

## 2026-10-21 — official implementation repository

- Owner reports that the group agreed to this direction and the professor approved it.
- Scope: trustworthy observed-prefix arrival probabilities, cross-city/long-trip reliability and efficient probabilistic queries.
- Initial canonical evidence: the notebook previously shared with the group, preserved byte-for-byte at import; SHA256 in `docs/provenance/approved-notebook.json`.
- Repo: private `Jared-Young-26/taxi-arrival-query-lab`; collaborators pending usernames.
- Prior unrelated starter archived in scratch rather than carried into active project content.
- Large core datasets/evidence live in pinned release assets plus ignored local working copies. Git tracks code, narratives, manifests, sources and references.
- No new hypothesis result or fresh holdout is created by moving the notebook into Git.
