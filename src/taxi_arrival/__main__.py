"""Query real frozen forecasts from the approved notebook's evidence bundle."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from .probability import ArrivalDistribution
from .store import ArrivalStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path.cwd())
    parser.add_argument('--city',default="Xi'an")
    parser.add_argument('--checkpoint',type=int,choices=[3,5,8],default=8)
    parser.add_argument('--minimum-probability',type=float,default=.8)
    parser.add_argument('--limit',type=int,default=10)
    args = parser.parse_args()
    root = args.root.resolve()
    issued_path = root/'outputs/attention/issued/Prefix_transformer_63810.parquet'
    if not issued_path.exists():
        parser.error('Run python scripts/fetch_data.py --bundle evidence first, from the repo root.')
    if not 0 <= args.minimum_probability <= 1 or args.limit < 0:
        parser.error('Probability must be in [0,1] and limit must be nonnegative.')
    issued = pd.read_parquet(issued_path)
    atoms = np.load(root/'outputs/attention/issued/Prefix_transformer_63810_atoms.npz')
    keys = pd.MultiIndex.from_arrays([atoms['trip_id'],atoms['checkpoint']])
    selected = issued.loc[(issued.city==args.city)&(issued.elapsed_min==args.checkpoint)]
    if selected.empty:
        parser.error('No issued forecasts for the selected city/checkpoint.')
    indices = keys.get_indexer(pd.MultiIndex.from_arrays([selected.trip_id,selected.elapsed_min]))
    if (indices < 0).any():
        raise ValueError('Evidence forecast/atom identities do not agree.')
    # Materialize each compressed array once, not once per journey.
    times = atoms['times']
    masses = atoms['probabilities']
    atoms.close()
    store = ArrivalStore()
    deadline = 13-args.checkpoint
    version = f'prefix-63810-checkpoint{args.checkpoint}'
    for row,index in zip(selected.itertuples(),indices):
        store.replace(trip_id=row.trip_id,city=row.city,version=version,
            checkpoint_min=args.checkpoint,
            distribution=ArrivalDistribution(tuple(map(float,times[index])),
                                             tuple(map(float,masses[index]))),
            deadline_min=deadline,calibrated_probability=float(row.prob),
            calibration_version=f'source-isotonic-{version}-start13')
    results=store.select(deadline,args.minimum_probability)
    print(json.dumps({'stored_journeys':len(selected),'selected_journeys':len(results),
        'event':'Arrival by recorded start + 13 minutes','remaining_deadline_min':deadline,
        'minimum_probability':args.minimum_probability,
        'examples':[dict(zip(['trip_id','city','raw_probability','calibrated_probability','version'],r))
                    for r in results[:args.limit]],
        'scope':'Recorded frozen predictions; no live feed or future-route prediction.'},indent=2))
    store.close()


if __name__ == '__main__':
    main()
