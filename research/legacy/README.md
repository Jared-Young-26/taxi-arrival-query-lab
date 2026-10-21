# Historical implementation references

These two source files preserve the raw adapter/feature/model/calibration implementation used to build the foundation. They contain the full expensive experiment workflow and historical scratch-path assumptions. They are source references for extraction, not supported direct-run entry points in this starter.

Use the canonical notebook and `scripts/run_notebook.py` for baseline reproduction. Extract one behavior at a time into `src/taxi_arrival/`, preserving the corresponding notebook contract. Main raw core datasets are restored through release manifests; optional road/context archives and the entire old experimental cache are not part of default reruns.
