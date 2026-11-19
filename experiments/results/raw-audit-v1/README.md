# Raw source reconstruction

The raw adapters reproduce the four qualified caches from SHA-256-pinned provider inputs. We verified exact ID sets, UTC starts, split roles and duration (absolute tolerance 1e-9 minutes). The report preserves the extracted first-rejection reasons. Porto's grouping of short malformed polylines differs from the original audit bucket, with identical retained IDs and roles.

| City | Rebuilt journeys | ID or split differences | Receipt |
| --- | ---: | ---: | --- |
| Porto | 30,711 | 0 | [Porto](Porto.json) |
| San Francisco | 64,317 | 0 | [San Francisco](San_Francisco.json) |
| Chengdu | 3,417 | 0 | [Chengdu](Chengdu.json) |
| Xi'an | 77,531 | 0 | [Xi'an](Xi_an.json) |

```sh
python scripts/fetch_data.py --bundle all
python -m taxi_arrival.raw_sources
```

The [weather audit](../weather-ablation-v1/cohorts.json) independently checks all qualified minute-three weather joins. The replay build checks own-hour rolling context when reissuing all 60 mapped forecasts. The registered source files retain their provider terms and the [documented provenance caveats](../../../data/README.md).
