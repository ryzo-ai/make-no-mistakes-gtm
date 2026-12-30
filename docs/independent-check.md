# Does the independent check work?

Tried on 29 December 2026 with one real teardown (not included here) and a copy with four planted errors. One run each, so this shows that it can find errors, not how often.

| Planted error | Found by | Sent back to |
|---|---|---|
| "Named in all six" answers, where the evidence says four | sources | step 4 |
| "I couldn't check it, so customers are staying" | bottleneck, sources | step 5, step 4 |
| Two of the ten target companies removed, report still says ten | fix | step 6 |
| An invented customer, a result and a guarantee | promises, sources | step 6, step 4 |

The untouched teardown failed too, on something its maker had missed: a table headed "Named" listed only the competitors that were tracked, and left out the tools Claude had put first.

**What it can't do:** open pages. Several of its notes say that a claim has a source it couldn't read.
