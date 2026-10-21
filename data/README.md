# Data and evidence

Five core sources: four trajectory releases (Porto Jan 2014; San Francisco May–June 2008; Chengdu Aug 2014 pilot; Xi’an Sep–Oct 2018 retained segments), plus ERA5/Open-Meteo historical weather matched separately to each city's own UTC hours.

## Restore

From repo root after GitHub authentication: `python scripts/fetch_data.py --bundle evidence` for the default notebook, `--bundle raw` for four original trajectory inputs, or `--bundle all` for both. An offline asset folder can be supplied with `--from-dir PATH`. Use `--verify-only` to check existing local files without downloading/restoring.

`manifest.json` pins release/asset hashes and exact member hashes/sizes. `source_manifest.json`, `porto_acquisition_manifest.json` and `raw_inventory.json` retain acquisition URLs, checksums and source caveats. Porto's included `train.csv.zip` was extracted from the linked UCI parent archive; the parent and unrelated road-context archives are not duplicated in the core snapshot.

## Contents

- `raw/`: original core inputs plus four own-date weather JSONs; ignored by Git.
- `final/`: qualified journey and portable-feature caches; ignored by Git.
- `adaptive/`: checkpoint data required by the notebook; ignored by Git.
- `../outputs/`: issued predictions, atom arrays, fitted normalizers/calibrators and evidence tables; ignored by Git.

Historical acquisition flags such as `reserved_outcomes` are a record of the old download stage, not a current holdout guarantee. All current city outcomes have been examined. Xi’an uses a third-party full mirror with an author-matching small sample, incomplete upstream timezone declaration and unresolved external-map coordinate alignment. Supplied recorded endpoints are an experimental assumption and source episode definitions differ.

Raw data and papers retain their source terms. The private course handoff does not grant a new dataset license. Road/context data from the retired spatial experiments is outside the main model and remains in scratch; current spatial findings are preserved in reports.
