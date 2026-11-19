# Taxi Arrival Query Lab — implementation roadmap

Working plan for Jared Young, Jaya Prakash, and Brandon Sainiak · November 17, 2026

## The finish line

Use historical taxi journeys to show how new GPS observations change a remaining-time distribution and which journeys satisfy a probability-threshold query. Then show where those probabilities are reliable and what it costs to keep answers fresh.

The classroom path uses recorded observations available at the current checkpoint, a supplied recorded endpoint, and own-hour historical weather. Show the same arrival event throughout: arrival by **recorded start + 13 minutes**. At checkpoints 3, 5 and 8, the target is 10, 8 and 5 minutes away. The query defaults to a user-adjustable minimum probability of 80%. Later GPS and arrival are available through a separate retrospective reveal. A calibrated fixed-event probability, a raw finite CDF, and a nominal 80% prediction interval are three different outputs.

The numerical research target and the integration target are both important. A negative local-calibration result is a valid result. The app can run with the verified source-only model and show the intervention in the evidence view.

## Current state

| Area | What exists | Next handoff |
| --- | --- | --- |
| Reproducibility | All 29 pinned inputs, 20 notebook cells and 11 figure outputs were checked locally. The [verification log](provenance/FIRST_REPLAY_VERIFICATION.md) records the run and environment. | Run the documented clean setup on teammate machines as they join. |
| Forecast contract | The fixed-event record, snapshot reader and prefix features support one-journey replay and batched Xi’an inference over qualified inputs. | Generalize city loaders and extract portable context generation. |
| Modeling | The [Xi’an calibration comparison](../experiments/results/transformer-local-calibration-v1/README.md) ran on 19,730 paired evaluation journeys. Adjusted forecasts improved interval coverage but missed the minute-8 Brier and interval-width guardrails. | Keep the frozen source model for the demo and show the intervention tradeoffs in the evidence explorer. |
| Query engine | The cohort CLI and replay fixture share the SQLite store. The [replay benchmark](../experiments/results/replay-benchmark-v1/README.md) compares clock-driven refresh, expiry and direct/cache agreement. | Expose the recorded replay and benchmark results in Query Lab. |
| App and report | The [four-city classroom lab](CLASSROOM_RELEASE.md) uses the source transformer and supports offline and local SQLite queries. The report, deck and handoff package are built. | Rehearse the extracted build in the presentation browser and confirm course upload requirements. |

Implementation can proceed with one contributor. Teammates can pick up any compatible issue as they join. Update this roadmap when a milestone changes, the [contract](DATA_CONTRACT.md) when a shared interface changes, and [decisions](DECISIONS.md) when experimental scope changes. Link the validating run or result in the same change.

## Four-city classroom implementation

The [classroom release runbook](CLASSROOM_RELEASE.md) now tracks the multi-city offline app, final report, presentation and evidence. The app uses 33,014 paired historical journeys, 99,042 issued forecast states and 20 map examples. It compares raw and calibrated queries, shows the atom sums and isotonic mapping, and illustrates independent count queries and marginal-only bounds. The raw-source audits match each pinned qualified population, and the weather experiment is recorded under its separate exploratory protocol.

Remaining handoff checks are a clean teammate install, a visual rehearsal on the presentation browser with the extracted package, and course upload requirements for redistribution and size.

Keep the approved notebook and historical protocols as baseline evidence. Use separately versioned outputs for new work. Historical attention, spatial CNN/CBAM/U-Net and RL are supporting findings. Weather ablation [#14](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/14) is optional after integration. Live traffic, future route prediction and dispatch are outside this build.

## Freeze the experiment before scoring

**Cross-city reliability.** Keep the simple tree control and the compact observed-prefix transformer. Use matched journey/checkpoint IDs within each comparison. Carry forward the measured Xi’an result and relevant matched four-city folds with their own cohort and budget descriptions. Existing releases have all been examined. Label results exploratory unless a compatible fresh city or period is set aside and its outcomes stay unseen until the protocol is locked. If access to a fresh release is unresolved by the first milestone, proceed with the exploratory plan.

**Limited local experience.** The [frozen exploratory protocol](../experiments/transformer-local-calibration-v1.md) specifies the Xi’an comparison in [#7](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/7) and [#8](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/8). Use the pinned source transformer seed 63810, checkpoints 3/5/8, and 2,000 unique earlier completed local journeys drawn from time-separated residual fitting and calibration pools. Compare (1) source-only, (2) local interval/event calibration, and (3) local residual shift plus independent interval/event calibration. Use the same local calibration pool for the two local arms and compare all arms on identical later evaluation journeys. Preserve issued outcome-free predictions before joining outcomes.

**Reliability outputs.** Report MAE, finite-distribution CRPS, Brier for the fixed deadline, empirical coverage and width for nominal 80% intervals, and number selected plus mean promised and observed success. Report city and checkpoint counts and a fixed long-trip group at total recorded duration ≥23 minutes across the paired checkpoints. Total duration is an audit label. Keep the natural evaluation mix and show uncertainty using a paired whole-journey or day-level analysis where supported. Mark absent cohorts and empty-selection rates undefined. The old adaptive tail definition differs, so keep its results labeled with their original cohort.

**Database efficiency.** At each replay tick, compare direct atom summation with the indexed cache on the same current records and deadline. For a calibrated query, apply the same event calibrator on both paths and compare probabilities within a declared tolerance and selected IDs under the same threshold rule. Then compare fresh bulk replacement, fresh incremental updates, and 2/5-minute refresh against the same fresh reference. Log clock, deadline eligibility, version/age, writes, storage, selected-ID disagreement, and probability differences. Time feature prep, model inference, SQLite update/commit, and query+fetch separately. Declare warmups, repetitions, hardware, and p50/p95. Prior tree replay serves as context: 16,784 vs 3,564 writes for fresh bulk vs incremental, identical fresh selections, and 2.69% eligible-decision disagreement at five-minute refresh.

## Build order and team handoffs

Internal dates below are proposed. Use the [GitHub tracker #15](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/15) for coordination and link work to the existing issues.

| Target | Issues | Acceptance and parallel work |
| --- | --- | --- |
| Nov 17–20 · establish contract | [#1](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/1), [#2](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/2), [#7](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/7) | Everyone confirms private repo/release access. Freeze one checked forecast fixture and contract, then decide exploratory/fresh scope, primary cohort and compute budget. |
| Nov 20–24 · prove a vertical slice | [#3](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/3) → [#4](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/4) → [#5](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/5); [#6](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/6), [#11](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/11) in parallel | Start on qualified caches and one Xi’an journey. Pass prefix/feature and frozen atom parity on matched IDs. Evaluation starts from saved forecasts. UI starts from the fixture adapter. Database can build the replay API against the same fixture. Port remaining loaders against the frozen schema as capacity allows. |
| Nov 30–Dec 2 · run the core work | [#8](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/8), [#9](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/9) → [#10](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/10), [#12](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/12) | Produce matched reliability results, verify query parity at all replay ticks, and wire the UI to shared modules. Freeze the model choice for the classroom mode, export figures and capture run manifests. |
| Dec 3–6 · rehearse and package | [#12](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/12), [#13](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues/13) | Freeze the demo and figures by Dec 4. Reconcile the report and slides with measured outputs. A second teammate rehearses from the exact ZIP on the presentation machine or equivalent, offline, including opening the fallback. Agree on the submitting member and check dataset terms and Canvas size requirements. |
| Dec 7 and 9 · class delivery | Course schedule | Dec 7 presentations and demos. Dec 9 one member uploads one Canvas ZIP with report, source code, datasets, slides and demos. Confirm the group slot, deadline time and any in-class schedule updates. |

### Suggested ownership as teammates join

- **Data and reproducibility lead** takes #1/#3/#4 and hands the model lead a qualified journey fixture, matched timestamped weather, expected feature outputs and a split manifest. Own the package’s data/provenance instructions.
- **Models and evidence lead** takes #5/#6/#7/#8 and hands the database and UI leads an outcome-free forecast artifact, versions, tolerances, and evidence tables with matched IDs. Own the experiment methods and results in #13.
- **Database and demo lead** takes #9/#10/#11/#12. Build the query API against the first fixture and keep the UI thin. Own the UI/reproduction walkthrough, benchmark evidence and demo runbook. Share #13 across all three.
- Claim leads and pair reviewers as teammates become available. Draft the report and slides alongside implementation.

### Shared contract to unblock parallel work

- Journey record: stable city/journey key, timestamped GPS observations, coordinate assumptions, start time, supplied endpoint and weather availability. Retrospective outcomes live in a separate analysis record.
- Forecast record: journey key, checkpoint and issue time, feature/forecast/model versions, time atoms and masses, interval, fixed event ID/deadline, calibrated probability and calibrator version. Keep the raw CDF derivable.
- Query response: replay clock and event cutoff, threshold and probability mode, selected IDs/probabilities/version/age, plus explicit unsupported-deadline, stale, missing, and expired states. Show the UI whether it is using saved evidence or connected replay.
- Match one known fixture across notebook, reusable pipeline, CLI and UI. Check exact event boundaries, stale updates, replaced versions and missing calibration. Keep outcome access in analysis/reveal code.

## Query Lab classroom concept

Open on **Journey replay**. Use the left map for the observed GPS prefix and supplied destination, the right for remaining-time range, raw CDF and the calibrated fixed-deadline probability. Keep the event and threshold visible while stepping through 3/5/8. A probability crossing the threshold should visibly change membership.

**Probability queries** shows a ranked table of qualifying journeys with forecast version and age. The initial classroom build uses the supported fixed calibrated event. If an arbitrary deadline is exposed later, label it raw CDF unless a matching calibrator exists.

**Evidence explorer** shows Overall/Long trips and City filters, nominal versus observed coverage with width, promised versus observed success with selected counts, and fresh versus delayed processing. Start with a single clear comparison on each screen. Add the observed outcome reveal after the audience has interpreted the forecast.

![Query Lab mockup with observed GPS, a deadline probability and the checkpoint timeline](assets/query-lab-ui-concept.png)

The mockup uses the repo’s explicitly illustrative Xi’an tree-based replay (trip 95741). The source-model calibrated probability is 88% → 63% → 97% at the three checkpoints, so the trip enters, leaves, and re-enters the 80% query. These probabilities are rounded as displayed in the saved replay. The screenshot is a design concept. The shared fixture independently reproduces the prefix transformer for the same previously selected journey. It yields 86.30% → 64.90% → 92.19% and the same membership changes. The UI should name the model powering the current replay. Use the existing offline replay HTML as the backup and name its model family during the demo.

**Demo sequence.** Ask which taxi journeys are likely to arrive by minute 13. Move the clock from minute 3 to 5 to 8 and follow the selected trip in the query table. Reveal the recorded arrival, then move to population-level long-trip reliability. Close by showing how a fresh incremental update preserves direct selections and what an intentional refresh delay changes.

The [offline classroom build](../app/README.md) implements this walkthrough using the transformer values. It shows the observed GPS prefix, raw distribution, calibrated fixed-deadline probability, adjustable query threshold and cohort evidence. The recorded arrival is a separate reveal at minute 8.

**Practical fallback.** If extraction slips, keep a labeled saved-forecast mode calling the shared query engine for the classroom and say which inference steps were precomputed. Carry the approved baseline evidence and any completed new results with clear provenance. Prefer a smaller verified CPU demo and show incomplete research work as a limitation. Review dataset rights and package a course-usable, permitted subset with hashes and full-source restoration instructions as needed. Confirm acceptable dataset coverage with the course instructions and instructor before relying on a subset.

## Source material

- [Repo and provenance](https://github.com/Jared-Young-26/taxi-arrival-query-lab) · [GitHub issues](https://github.com/Jared-Young-26/taxi-arrival-query-lab/issues) · [Existing project plan](https://github.com/Jared-Young-26/taxi-arrival-query-lab/blob/main/docs/FINAL_PROJECT_PLAN.md)
- [Attention findings](https://github.com/Jared-Young-26/taxi-arrival-query-lab/blob/main/reports/ATTENTION_FINDINGS.md) · [Adaptive/processing findings](https://github.com/Jared-Young-26/taxi-arrival-query-lab/blob/main/reports/ADAPTIVE_PROJECT_PROPOSAL.md) · [Spatial and RL findings](https://github.com/Jared-Young-26/taxi-arrival-query-lab/blob/main/reports/SPATIAL_RL_FINDINGS.md)
- [Kent State course schedule and project packaging](https://www.cs.kent.edu/~xlian/2026Fall_CS63018_CS73018.html)
