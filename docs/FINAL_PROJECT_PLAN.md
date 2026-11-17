# Final project plan: Trustworthy Taxi Arrival Queries Across Cities

The [implementation roadmap and UI concept](ROADMAP.md) track current work. The [forecast contract](DATA_CONTRACT.md) and the [versioned experiment protocol](../experiments/transformer-local-calibration-v1.md) record the shared implementation and evaluation decisions.

## 1. The project we are committing to

**Given the GPS observations of a taxi journey so far and a supplied destination, estimate its remaining travel time as a probability distribution. Use that distribution to answer arrival-deadline queries, and investigate whether the answers remain trustworthy across trip lengths and cities as observations change.**

Our application is a historical journey replay. It demonstrates the behavior of a live-style system using recorded data; it does not connect to operational taxis or live traffic.

The class pitch is: **“Instead of saying a taxi will arrive in ten minutes, our system estimates the chance it will arrive within ten minutes. We investigate when that promise can be trusted, especially for long journeys and unfamiliar cities, and how a database can efficiently keep those answers current.”**

The main contribution is an integrated probabilistic data-management investigation: prediction, explicit uncertain records, probability-based queries, reliability assessment, and efficient updates. It is not a claim of a new state-of-the-art ETA architecture.

## 2. One pipeline, one question

Recorded journey + matching historical weather -> observed-prefix features -> remaining-time distribution -> versioned probabilistic record -> arrival query -> historical replay and reliability/cost audit.

At each checkpoint, use only information already observable. New GPS changes the forecast within a journey. Completed journey outcomes may support a separately evaluated local calibration/update procedure; those are two different update mechanisms.

For remaining time T, information observed so far x, and a deadline d minutes from now, the query is P(T <= d | x). A finite forecast has nonnegative time atoms t_j and normalized weights w_j, giving raw probability sum_j w_j * 1[t_j <= d]. Store the forecast version and any independently fitted event-calibration version. Event calibration does not automatically calibrate the entire distribution. Exact summation proves correct query arithmetic, not accurate predictions.

Example query: “Which currently replayed journeys have at least an 80% estimated chance of reaching their supplied destination within ten minutes?”

## 3. Data and what it actually represents

Use the existing Porto, San Francisco, Chengdu, and Xi’an adapters. Each produces a common journey schema: identifier, city, ordered GPS observations and times, recorded segment endpoint, observed elapsed time, and retrospective remaining-time label. Preserve source cadence, quality exclusions, coordinate assumptions, and provenance.

These cities come from different historical periods. Their journeys are standardized and compared as separate examples; they are not joined into a simultaneous cross-city trip or weather timeline. Weather is matched to each journey's own city and timestamp. Historical city-point weather is contextual input, not measured street-level traffic.

For this prototype, the recorded endpoint is supplied as the destination. This is an explicit experimental assumption: the sources do not uniformly establish a booked customer destination or identical passenger-trip definitions. The target is time to the recorded segment endpoint, not recovery of an unobserved true street route.

Keep existing eligibility and checkpoint rules documented. Report how complete-trip and checkpoint-survival filters limit application to other journeys. Missing long-trip groups, including the current Chengdu evaluation, are unassessed rather than successful.

## 4. The smallest defensible modeling scope

- **Simple control:** matched tree models using portable journey features.
- **Advanced baseline:** the compact observed-prefix transformer already investigated.
- **Uncertainty:** ordered remaining-time quantiles represented as finite weighted atoms; distinct fitting and calibration journeys.
- **Local reliability intervention:** compare source-only forecasts with a fixed, limited amount of earlier completed local data for residual correction and independent calibration. Keep model-family and label-budget choices fixed before final evaluation.
- **Trip imbalance:** report natural-frequency performance and long-trip performance separately. Retain weighting as a controlled comparison only if its reliability and overall cost justify it; never replace the natural evaluation distribution with a balanced sample.

Do not assume the transformer wins in every city or that aggregate calibration repairs long-trip reliability. Let the comparison determine what the application presents.

## 5. Three linked research questions

| Question | Comparison | Evidence |
|---|---|---|
| Are arrival promises trustworthy across cities and journey lengths? | Simple trees vs prefix transformer; rotate the held-out city; inspect long trips separately | MAE, probabilistic score, interval coverage and width, Brier score, reliability plots, selected-query promised vs observed success |
| Can modest local experience improve those promises? | Source-only vs fixed local residual/calibration budget, with separate fitting/calibration/evaluation periods | Paired changes, label cost, subgroup reliability, useful number of selected journeys; daily learning retained as supporting evidence |
| Can we maintain current probability queries efficiently? | Fresh direct computation vs versioned cache/incremental updates; a small fixed refresh schedule comparison | Exact result agreement, stale-decision disagreement, writes, inference time, update time and query latency measured separately |

Define long-trip thresholds, query deadlines, probability thresholds, budgets and acceptance rules before confirmation. Evaluate identical journeys when making paired comparisons. Report uncertainty and sample counts; weather, source vintage and provider differences prevent attributing every city difference to geography.

All four current releases have already been examined. Leave-one-city-out training is still informative, but these results are exploratory. Reserve a new period or compatible untouched city before tuning for confirmatory evaluation. If that cannot be obtained, finish an honest exploratory class project and state that limitation; do not call an already opened city untouched.

## 6. What the existing experiments tell us

The prefix transformer is a useful advanced baseline, while tree controls remain important. In the matched spatial experiment, Xi’an minute-eight MAE was about 4.06 minutes for the prefix model and 3.86 for CBAM/U-Net. The larger model cost roughly 8.5 times the forward pass and reduced Porto long-trip coverage by 9.7 percentage points. It failed the joint retention rule.

The tested RL refresh controller reduced optional refreshes but worsened Xi’an error and probability quality; none of its declared penalties passed the every-city rule. Earlier local-adaptation and daily-learning experiments show that average improvements can coexist with worse long-trip reliability. Their budgets and cohorts differ from the spatial comparison, so their numerical results must not be mixed as one controlled experiment.

Therefore spatial/CNN/U-Net/CBAM, historical attention, and RL are **experimental appendices**, not required application components. These mixed findings justify the scope choice. They do not prove those methods can never work.

## 7. The application: Query Lab

Build the previously selected Query Lab with three connected views:

1. **Journey replay:** select city/journey and move a historical time slider. The map clearly distinguishes the observed GPS prefix and supplied destination. Show remaining-time median, interval, deadline probability and forecast age/version. Any actual later path is a separately labeled retrospective reveal, never model input or a predicted route.
2. **Probability queries:** choose a deadline and required probability; display qualifying journeys and their forecast versions. Explain which uncertain-time records produced the selection.
3. **Evidence explorer:** compare models, cities and journey lengths using coverage, probability reliability, error and cost figures with short reading instructions.

A short pipeline walkthrough can explain the mechanics within these views. Route optimization, carbon emissions, dispatch, chatbot integration and autonomous control remain future work.

## 8. One notebook narrative and a reusable codebase

Use `Taxi_Journey_Transfer` as the canonical scratch project. The executed `notebooks/00_final_project.ipynb` is the main team notebook, with the reading copy `docs/FINAL_PROJECT_NOTEBOOK.html`. Supporting measured findings are included in `reports/`. The full historical experiment archive is outside this handoff. The final notebook has eight parts:

1. Thesis, hypotheses, query example and scope.
2. Source provenance, dates and maps of the actual observations.
3. Common schema, cleaning, exclusions, normalization and leakage boundaries.
4. Past-only features, model controls and probability mathematics.
5. Cross-city and long-trip evaluation.
6. Limited local calibration and within-trip forecast updates.
7. Versioned database queries, exactness, freshness and efficiency.
8. Evidence-led conclusions, supported/unsupported hypotheses and remaining questions.

Each section should have commented runnable code, the relevant mathematical choice, a visual, an interpretation and a limitation. Conclusions must separate point accuracy, probabilistic reliability and query execution correctness.

Extract reusable adapters, features, prediction/calibration, storage and query logic into modules. The notebook explains and runs the investigation; the application calls the same modules. Preserve saved protocols, issued forecast versions, reference keys and existing experiment results rather than silently rewriting them. Notebook consolidation is complete. Shared application-module extraction, the chosen-model/local-calibration integration and the Query Lab GUI remain implementation work.

## 9. Delivery sequence and completion criteria

1. **Lock the proposal and protocol:** agree on the supplied-destination task, core methods, thresholds and exploratory/confirmatory status. Group members can explain the same question and data contract.
2. **Consolidate the implementation:** the single main notebook narrative is complete; next extract reusable processing/model/query modules. Every displayed conclusion traces to a saved result and defined cohort.
3. **Evaluate the reliability intervention:** use separated fitting/calibration/evaluation data; freeze settings before fresh outcomes if available. Report long-trip failures even when averages improve.
4. **Build Query Lab:** historical replay and query results use the shared pipeline, observable information and explicit versions.
5. **Finish the report and handoff:** reconcile notebook, report, GUI and survey-format references; document reproduction steps and source access constraints. Package for teammates after review, without assuming raw datasets can be redistributed.

Workstreams can be assigned for data/provenance, modeling/calibration, database/benchmarks, and GUI/report integration. No new architecture is required to finish.

**Success means we can show exactly how observations become an uncertain arrival record, how a probability query uses it, where the resulting promises succeed or fail, and what maintaining those answers costs. A well-supported negative reliability finding is a valid research result; complexity or a favorable average score alone is not success.**

## Evidence to consult

- `../reports/SPATIAL_RL_FINDINGS.md`: spatial and RL retention decisions.
- `../reports/ATTENTION_FINDINGS.md`: prefix and historical-attention comparisons.
- `../reports/ADAPTIVE_PROJECT_PROPOSAL.md`: fixed-budget adaptation and checkpoint/query experiments.
- `../reports/ONLINE_LEARNING_FINDINGS.md`: completed-label learning and tail tradeoffs.
- `../notebooks/00_final_project.ipynb` and `FINAL_PROJECT_NOTEBOOK.html`: final team notebook.
- `../references/ALL_REFERENCES.tex`: existing survey-compatible numbered references.
