# v0.1.0 — approved project foundation

Initial private team repository rooted in the executed notebook shared with the group.

## Included

- Preserved notebook and readable HTML, final plan, 62-entry bibliography and 14 methods PDFs.
- Initial reusable finite arrival distribution, versioned SQLite store and real-evidence query CLI.
- Data restore script, pinned source/member hashes, setup and contribution workflow.
- Roadmap for pipeline extraction, long-trip reliability and Query Lab implementation.

## Data assets

Run `python scripts/fetch_data.py --bundle evidence` for the default notebook or `--bundle all` for the evidence and four core raw trajectory releases. Assets include private course research data and are separate from normal Git history. Existing source terms apply.

| Asset | Bytes | SHA256 |
|---|---:|---|
| notebook-evidence-v0.1.0.zip | 215032838 | `51297b88b4446f3fa5fcf49fab559b3b5c260e295c91447f3fcba7af73117131` |
| raw-porto-v0.1.0.zip | 533605749 | `e5771c17ba73e3e164c654e69660ab5c78bd9398b7d07e342c3835715943decf` |
| raw-san-francisco-v0.1.0.zip | 95123941 | `1e33ab41885eb5da06d4ddb12e2910a100ede49d884167b32111764cb4356af5` |
| raw-chengdu-v0.1.0.zip | 12167734 | `6dc55e92d310cbe6cb2d15d2536f244b48bbbcadce473352a3f9d5b31eb52ba9` |
| raw-xian-v0.1.0.zip | 191307120 | `95ca8966ab8a760f698b75da0de03ee67eded1211407db1a84b882abef33cc56` |

The data are historical and already examined. Moving them into a repo does not create a fresh holdout or prove calibration across cities. The baseline rerun uses saved evidence and one frozen inference; full historical retraining is a separate extraction/reproduction task.
