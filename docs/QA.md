# Q&A defense sheet

There are twelve questions we expect to get. Each answer is short enough to say out loud, then points to one view to open. Every number here is from the pinned evidence or the lab database, the same numbers as the report. All of it is retrospective: these are historical periods we have already looked at.

## The query

**1. Why 80%?**
It is a conventional "probably" bar, and the project holds it fixed everywhere so every view answers the same question. The lab card shows what happens if you move it. At 95% in Xi'an, minute 3, the query keeps 1,587 taxis instead of 5,641, and the promise is still 25 points too high. A stricter bar keeps fewer taxis but does not make the promise honest.
*Open:* Lab › Is the probability honest? › **Does a higher bar help?** (Xi'an, minute 3).

**2. Why does moving the bar from 80% to 85% change nothing?**
The adjusted probability is a step function. It is fitted by isotonic regression and moves in steps. No forecast lands between 80% and 85%, so both bars keep exactly the same taxis. The raw probability is also coarse: it can take only 14 values, because it adds up 13 fixed masses.
*Open:* the same sweep card (the 80% and 85% points coincide), or classroom pipeline panel D.

**3. Why 13 minutes?**
It is a fixed event, defined before any results: "arrives within 13 minutes of pickup". At minute *s* that leaves 13 − *s* minutes. Keeping the event fixed is what lets us check promises against outcomes. The four-city Query Lab accepts other deadlines in raw mode, for example Chengdu start+20 selects 105 of 109.
*Open:* the classroom header; for other deadlines, the Query Lab in raw mode.

**4. Is the query itself approximate?**
No. For the stored forecast, the probability is an exact sum of atom masses at or below the cutoff, and the threshold is applied last. Direct atom sums and cached values agree for identical versions. The uncertainty is in the forecast, not in the query.
*Open:* the classroom SQL strip and slider.

## Honesty of the probability

**5. Your cohort only scores trips still driving at minute 8. Isn't that cheating?**
It is a real filter, and we state it on the page. 1,793 Xi'an test trips ended before minute 8 and have no stored outcome. Take the worst case: all of them were kept at minute 3 and all arrived on time. Even then, minute-3 observed rises to at most about 69%, against promises of at least 89%. The gap stays above 20 points.
*Open:* classroom step 5, then read the caption.

**6. Why is the gap so much smaller at minute 8?**
Two reasons. More GPS has been seen, and less time is left for something to go wrong. Part of it is also the survival filter from question 5. The minute-8 gap in Xi'an is about 3 points: 92.5% promised, 89.7% arrived.
*Open:* classroom step 5.

**7. You call it "calibrated", but it scores worse than raw?**
In Xi'an, yes. The adjustment was fitted on the other cities' calibration trips. In a new city it does not transfer: Brier is .2464 vs .2129 raw at minute 3, and .0845 vs .0825 at minute 8. At the 80% bar, raw and adjusted keep the same taxis in all 12 city and minute cells. That is why the page calls it an "adjustment", not a guarantee.
*Open:* classroom pipeline D (its note says this).

**8. Couldn't 2,870 arrivals instead of about 2,958 just be bad luck?**
Not under the model's own assumptions. If the trips were independent with the stated chances, the spread would be at most about 15. The shortfall is about 5.9 standard deviations. So either the probabilities are too high, or trips fail together (shared traffic), or both. Separating those two is future work.
*Open:* Lab › **How many will really arrive?** › Show what happened (Xi'an, minute 8).

**9. Chengdu shows promises *below* what happened. Is the model underconfident there?**
We can't say. Chengdu has only 109 eligible forecasts, and 38 to 75 kept per bar at minute 8, all of which arrived. With so few trips that is noise, not evidence. The page labels it "too few to judge".
*Open:* classroom step 6 › Chengdu.

## Generalization and scope

**10. Is this only a Xi'an problem?**
No. Retrain on three cities and test on the fourth. The minute-3 gap is 4 points for San Francisco, 15 for Porto and 31 for Xi'an, and Chengdu is too small to judge. Which city you test on matters more than which model you pick. These are retrained models, not the frozen classroom model.
*Open:* classroom step 6 (opens on San Francisco, then click Xi'an).

**11. Did weather help?**
Barely. Refitting with weather improved deadline Brier in 2 of 24 matched comparisons. In the what-if views, rain and wind move Xi'an probabilities by about half a point, and route features move them by 10 to 18 points.
*Open:* Lab › **Does weather move it?** and **What moves the probability?** (both marked exploratory).

**12. Did the test set influence your choices?**
We treat it as if it could have. Every number, including anything that informed the 80% bar and the 13-minute event, is on historical periods we have already inspected. So all of it is exploratory, not confirmatory. A confirmatory test needs new dates and a protocol written in advance; that is listed as next work.
*Open:* the limits slide.

## Storage (if asked)

**Do stored answers go stale?**
Yes. In a replay of 184,245 eligible journey-ticks, updating only what changed cut writes by 68.1%. A 2-minute refresh disagreed with a fresh answer 3.06% of the time, and a 5-minute refresh 9.96%, about 1 decision in 10.
*Open:* the refresh-policies slide.
