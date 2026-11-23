# Query Lab extension plan

The classroom walkthrough uses one Xi’an journey at 80% confidence and an arrival deadline 13 minutes after the recorded start. At minutes 3, 5, and 8 its calibrated probabilities are 86.30%, 64.90%, and 92.19%. Start here, open the finite CDF and atom table, then reveal the actual arrival. Keep this baseline available for rehearsal and grading. The [classroom runbook](CLASSROOM_RELEASE.md) covers the existing four-city and SQLite comparisons.

| Priority | Enhancement | Question it demonstrates | Definition of done |
| --- | --- | --- | --- |
| 1 | **Threshold and deadline explorer** | How do the answer set and its reliability change as we tighten the cutoff or move the deadline? | Use one Xi’an snapshot for the interactive sweep. Chart selected count, observed on-time rate, mean selected probability, and their gap. Show the sample count and mark empty selections. Use raw CDF values for arbitrary deadlines and explicitly label the fixed-event and opt-in research calibrations. At the original deadline and threshold, all selected IDs must match the existing query engine. |
| 2 | **Membership and freshness replay** | Which journeys enter or leave as observations arrive, and which decisions change when refresh is delayed? | Show enter/stay/leave for minutes 3, 5 and 8 on the existing paired cohort. Show a separate fixed-clock comparison from the saved incremental and delayed-refresh benchmark, with its journey-tick denominator. Match fresh counts and changed IDs against the reference and make each visual explainable in under a minute. |
| 3 | **At-least-k count under dependence ambiguity** | How much of an answer follows from marginal probabilities alone? | For up to five selected journeys, enumerate binary outcome worlds and minimize/maximize the mass on worlds where at least k arrive, subject to normalization and the supplied marginals. Display the independent estimate inside the resulting interval. Validate against the existing any/all bounds at k=1 and k=n and brute-force a two-journey example. Use held-out labels only for auditing, not for inferring a joint distribution. |

Implement priority 1 first. Cap it at one visual and one existing cohort, with a one-minute classroom explanation. Add priority 2 only if the same rehearsal still fits the presentation slot. Keep priority 3 as a research extension until the handoff is complete. Freeze the class build after the final rehearsal. New model training, live fleet feeds, new cities, and causal weather analysis can wait for a separate experiment with untouched data.

## Scientific boundaries

- Threshold sweeps describe the evaluation cohorts already examined. An empirical curve summarizes those rows and does not give individual guarantees.
- The [ETA reliability follow-up](../experiments/results/eta-reliability-v2/README.md) found limited weather benefit and better long-trip interval coverage under a width cap. The research curve remains opt-in. Keep Brier, coverage, width, and exact database parity separate.
- The same marginal forecasts can yield very different count risks. For two journeys with probabilities 0.8 and 0.7, independence gives P(both)=0.56. The marginal constraints permit any value between 0.50 and 0.70. The proposed count view extends this idea to intermediate k.
