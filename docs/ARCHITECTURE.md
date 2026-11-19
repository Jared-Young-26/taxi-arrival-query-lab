# Architecture rooted in the notebook

Qualified journey cache and own-hour weather → past-only checkpoint features → frozen prefix model → finite time atoms and source calibration → versioned SQLite forecast → arrival-deadline query → historical replay.

## Reusable boundaries

- [The forecast contract](DATA_CONTRACT.md) defines UTC, journey identity, observation cutoffs, model and calibration versions, and the fixed arrival event.
- `src/taxi_arrival/features.py` extracts the prefix-token construction with the supplied goal as a separate input. The first replay reads portable tabular context from the pinned qualified cache.
- `src/taxi_arrival/frozen_model.py` uses the pinned model, normalizer and checkpoint-specific source calibration. `baseline.py` reads the issued outcome-free forecast snapshot into the same record type.
- `src/taxi_arrival/probability.py` evaluates a raw finite CDF. `store.py` transactionally updates the forecast, atoms and fixed-event cache. The snapshot CLI reads one city and checkpoint; the replay fixture illustrates one journey at all three checkpoints.
- [Query Lab](../app/README.md) can start with the replay JSON. Shared serving inputs exclude outcomes, which belong to evaluation and the retrospective reveal.

See the [roadmap](ROADMAP.md) for current milestones. Next boundaries include generic city adapters and portable-context generation, batch inference and the local intervention, and replay clock/expiry with direct-versus-cached benchmark parity. Exact query arithmetic and empirical forecast reliability require separate checks.
