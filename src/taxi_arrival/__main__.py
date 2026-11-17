"""Query real frozen forecasts from the approved notebook's evidence bundle."""
import argparse
import json
from pathlib import Path
from .baseline import ATOMS_PATH, ISSUED_PATH, load_forecasts
from .contracts import CHECKPOINTS, DEFAULT_MINIMUM_PROBABILITY, EVENT_LABEL, remaining_deadline_minutes
from .store import ArrivalStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path.cwd())
    parser.add_argument('--city',default="Xi'an")
    parser.add_argument('--checkpoint',type=int,choices=CHECKPOINTS,default=8)
    parser.add_argument('--minimum-probability',type=float,default=DEFAULT_MINIMUM_PROBABILITY)
    parser.add_argument('--limit',type=int,default=10)
    args = parser.parse_args()
    root = args.root.resolve()
    if not all((root / path).is_file() for path in (ISSUED_PATH, ATOMS_PATH)):
        parser.error('Run python scripts/fetch_data.py --bundle evidence first, from the repo root.')
    if not 0 <= args.minimum_probability <= 1 or args.limit < 0:
        parser.error('Probability must be in [0,1] and limit must be nonnegative.')
    forecasts = load_forecasts(root, args.city, args.checkpoint)
    if not forecasts:
        parser.error('No issued forecasts for the selected city/checkpoint.')
    deadline = remaining_deadline_minutes(args.checkpoint)
    store = ArrivalStore()
    try:
        for forecast in forecasts:
            store.replace_forecast(forecast)
        results = store.select(deadline, args.minimum_probability)
    finally:
        store.close()
    print(json.dumps({'stored_journeys':len(forecasts),'selected_journeys':len(results),
        'event':EVENT_LABEL,'remaining_deadline_min':deadline,
        'minimum_probability':args.minimum_probability,
        'examples':[dict(zip(['trip_id','city','raw_probability','calibrated_probability','version'],r))
                    for r in results[:args.limit]],
        'scope':'Recorded frozen predictions; no live feed or future-route prediction.'},indent=2))


if __name__ == '__main__':
    main()
