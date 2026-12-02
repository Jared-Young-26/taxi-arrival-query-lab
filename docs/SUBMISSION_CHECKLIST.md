# Submission checklist

What still needs a person before the final upload. Nothing here is closed until the evidence in the right-hand column exists. Confirm every date and requirement against the course announcements and Canvas. The public course schedule lists presentations on December 7 and the ZIP on December 9.

## Needs the team

| Item | Tracker | What is needed | Evidence that closes it |
| --- | --- | --- | --- |
| Teammate setup receipts | #1 | Each teammate, on their own machine: OS, Python 3.12, `fetch_data.py --bundle evidence --verify-only` (29 files), the approved notebook's 20 code cells and 11 figure groups, 19,730 Xi'an states, and 3,198 selected at minute 8 with an 80% bar | A short receipt from each teammate, posted where the group keeps records |
| Roster | #13 | Group number, and each member's name, student ID and email as the course requires | Entered privately in the submission, not in the public repo |
| Contribution statements | #13 | Each member writes what they actually did | Their own words, collected before packaging |
| AI-use disclosure | #13 | Check the class's AI policy wording. List the tools actually used and what for | A disclosure paragraph that matches the policy |
| Dataset acceptance | #13 | Confirm the course accepts the derived outcome-free dataset plus pinned restoration, rather than raw provider archives | Instructor or announcement confirmation |

## Needs the presenter

| Item | Tracker | What is needed | Evidence that closes it |
| --- | --- | --- | --- |
| Presentation slot and format | #15 | Date, time, length and whether a live demo is allowed | Canvas or announcement |
| Classroom device check | #15 | Open the offline page on the actual projector or laptop | A note of device, browser and result |
| Final build | #13 | Build from a clean `main` and run the checks in [REHEARSAL.md](REHEARSAL.md). Then compile `reports/final/report/main.tex` and `reports/final/slides/slides.tex` (see [reports/final/README.md](../reports/final/README.md)), either with tectonic or pdflatex or by uploading `python scripts/overleaf_bundle.py` output to Overleaf. Both sources compile cleanly with pdfLaTeX (TeX Live 2023) | PDFs built from the recorded commit |
| Q&A and outsider test | #15 | Rehearse from [QA.md](QA.md). Run [OUTSIDER_TEST.md](OUTSIDER_TEST.md) with one non-CS listener | Their five answers, written down |
| Fallback video | #15 | `node scripts/record_fallback.cjs outputs/query-lab-classroom.html outputs/fallback` on the final build, then copy it to a USB stick and OneDrive | `fallback.webm` plays on the classroom device |
| Package | #13 | `python scripts/package_classroom.py --report … --slides … --notebook-html …` | ZIP with its SHA-256 recorded |
| One uploader | #15 | One member uploads the ZIP | Upload receipt kept |

## Freeze (Dec 3–4, after the final build passes)

Run this only once the PDFs and ZIP are built from that commit, and with the group's OK:

```bash
git checkout main && git pull
git tag -a v1.0-class -m "Version presented and submitted for CS 63018/73018"
git push origin v1.0-class
```

Record the tag, the commit, the two page hashes (`sha256sum outputs/query-lab-classroom.html outputs/query-lab.html`) and the ZIP's SHA-256 under "Already done".

## Already done

- Classroom page verified with `--verify-inference`, issued-only forecasts, opt-in between-forecasts view, and corrected atom labels (main `5aa4bf7`).
- Report and slide sources updated with the survival-cohort bound, the adjustment-versus-raw result and the arrival-count shortfall. The PDFs still need a rebuild.
