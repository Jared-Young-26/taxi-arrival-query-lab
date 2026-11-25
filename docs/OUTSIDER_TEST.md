# Outsider test: can someone outside CS follow the talk?

This takes 20 minutes with one listener who has no CS or statistics background. The goal is to find the places where the talk loses a normal person, not to grade them.

## Before

- Use the final slides and the classroom page built from the commit you will present.
- Tell the listener: *"I'm testing my talk, not you. If something is confusing, that's my fault, and it's exactly what I need to know."*
- Don't explain anything beforehand. Give no background about taxis, probabilities or databases.

## During (7 minutes)

Run the main path in [REHEARSAL.md](REHEARSAL.md) exactly as you would in class, with a timer. Don't stop to answer questions; ask them to hold them. Write down the time wherever their face changes.

## After: ask these five, in this order, and write their exact words

1. **"In one sentence, what question were we trying to answer?"**
   Good answer: *whether you can trust it when the computer says a taxi will probably arrive on time.*
2. **"When the page said 92%, what did that mean?"**
   Good answer: *it was 92% sure the taxi would get there in time*, or similar.
3. **"Did those promises come true?"**
   Good answer: *not early on in the new city; it promised more than it delivered. Closer later.*
4. **"Was there one chart you didn't understand at all? Point to it."**
5. **"If you were the taxi company, what would you do with this?"**
   Good answer: *don't fully trust it in a new city, or check it against what actually happens.*

Then answer any questions they held. Each one is a candidate for the Q&A sheet.

## Scoring

| Question | Got it | Partly | Missed |
| --- | --- | --- | --- |
| 1. The question | | | |
| 2. What 92% means | | | |
| 3. Promises vs reality | | | |
| 4. Confusing chart | (name it) | | |
| 5. So what | | | |

- **A miss on 1 or 3:** the story isn't landing. Fix the opening line or the step 5 wording first.
- **A miss on 2:** add one plain sentence the first time a percentage appears: "92% means: of 100 taxis like this, about 92 should make it."
- **A chart named in question 4:** rewrite that chart's "Read it like this" caption in the listener's own words.

Send me the exact words they used. I'll turn them into caption or slide changes, re-verify, and update the PR.
