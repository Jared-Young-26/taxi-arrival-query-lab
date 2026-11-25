# Seven-minute classroom rehearsal

One story, one main tab. The question never changes: **when the database says a taxi is at least 80% likely to arrive within 13 minutes of pickup, can you believe it?** Keep the 80% bar and the start-plus-13-minute event fixed throughout.

## Before you start

- [ ] Build from a clean checkout of `main`, not from an old folder. If you use a shared virtual environment, set `PYTHONPATH=src` so it imports this checkout's code.
- [ ] `python scripts/fetch_data.py --bundle evidence --verify-only` reports all 29 files match.
- [ ] `python -m taxi_arrival.classroom_demo --verify-inference` and `python -m taxi_arrival.query_lab --verify-inference` both exit 0.
- [ ] `python -m unittest discover -s tests -v` and `node --test tests/classroom_demo.test.cjs tests/query_lab.test.cjs` pass.
- [ ] Optional second tab: `python -m taxi_arrival.lab_server` on a `lab.db` built from the same commit, for the arrival-count beat.
- [ ] On the classroom device: projector at 1280×720 or wider, browser zoom 100%, network off, `outputs/query-lab-classroom.html` opens and Drive plays.

## Main path

| Time | Screen | Say |
| --- | --- | --- |
| 0:00 | Classroom page, question header | Can a database tell you which taxis are at least 80% likely to arrive within 13 minutes, and can you trust it? |
| 0:40 | Drive Xi'an 95741 to minute 3 | The model only sees one dot per minute. 86% is above the bar, so the taxi is kept. |
| 1:10 | Next: minute 5 | It is stuck. The chance drops to 65% and the database drops it. The answer changed because the data changed. |
| 1:40 | Next: minute 8, pipeline A–E | 13 weighted guesses. 92.5% of the weight is before the deadline. The adjustment from other cities gives 92.2%. In. |
| 2:30 | SQL strip and slider | This is the database question. The arithmetic is exact for the stored forecast. |
| 2:50 | Reveal, then SF #738448 | 95741 arrived at 8:07. This San Francisco taxi was 97% likely and missed by 2 seconds. One trip proves nothing. |
| 3:30 | Step 5: All Xi'an trips | Promised about 92%. At minute 3 only 59% made it, at minute 8, 90%. Only trips still driving at minute 8 are scored. |
| 4:15 | Lab tab: How many will really arrive? (optional) | About 2,960 expected, about 2,870 arrived: around 5.9 standard deviations short. |
| 5:00 | Step 6: Other cities (opens on San Francisco, then click Xi'an) | Train on three cities, test on the fourth. San Francisco is 4 points off, Xi'an 31. Chengdu is too small to judge. |
| 5:40 | Slide: refresh policies | Updating only what changed saved 68% of writes. A 5-minute refresh changed about 1 decision in 10. |
| 6:20 | Step 7: Takeaway, then the limits slide | The query is exact. The probability is not automatically honest. A new city is the hard part. Everything is on historical data we have already inspected. |

## Backup views (one click away, not on the main path)

Nothing is deleted. Open these only when asked.

| Question you might get | Open |
| --- | --- |
| "Is it only the selected trips?" | Lab: Said vs happened (reliability diagram) |
| "Why 80%?" or "Does a higher bar help?" | Lab: Does a higher bar help? (Xi'an, minute 3), or the backup slide of the same name |
| "Does weather matter?" | Lab: Does weather move it? and What moves the probability? (exploratory) |
| "What does the transformer look at?" | Lab trip page: Where the transformer looks (attention is not an explanation) |
| "Can you use other deadlines?" | Four-city Query Lab: raw mode, Chengdu start+20 selects 105 of 109 |
| "What happens between forecasts?" | Classroom: tick "Show between forecasts (exploratory)" under the timeline. It is a raw chance and never changes membership |
| "Did you try to fix it?" | Backup slides: local adjustment and follow-up experiments |

Every likely question, with a two-sentence answer, is in [QA.md](QA.md).

## Two rehearsal passes

- [ ] Pass 1: run the main path with a timer. Note every place you paused or reworded.
- [ ] Pass 2: run it again with the fixes, recorded. Aim for 6:30–7:00.
- [ ] Practise two backup answers out loud: "why is the gap smaller at minute 8?" (less time to go wrong, and the survival filter) and "is calibrated better?" (not in Xi'an, where it is slightly worse than raw).
