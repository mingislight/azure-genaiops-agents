# Cloud Evaluation Analysis: Trail Guide Agent

## Evaluation Summary

- **Evaluated:** 89 saved query-response pairs, scored twice
- **Time:** about 10 minutes per run
- **Judge:** `gpt-4.1-mini` (version 2025-04-14), 1-5 scale, pass threshold 3
- **Errors:** 0 in both runs

| Evaluator | Run 1 average | Run 2 average | Pass rate (both runs) |
|---|---|---|---|
| Intent Resolution | 5.00 | 5.00 | 100% |
| Relevance | 5.00 | 5.00 | 100% |
| Groundedness | 4.97 | 4.98 | 100% |

- Run 1 (local): `evalrun_544abe4210df4c5a96c9f890b6e6aa42`
- Run 2 (GitHub Actions): `evalrun_764dec6f4ae0446397bbb4f68c3552cf`

**Conclusion:** The pipeline works and its scores are repeatable. But the scores are too high to separate good answers from flawed ones. A manual review found errors in answers that scored 5 on every evaluator.

## Key Findings

### Strengths

- No answer scored below 4 on any evaluator.
- The two runs agreed on 266 of 267 scores. The only change was the dehydration answer, which moved from 4 to 5 on Groundedness.
- The same evaluation runs locally, by hand in GitHub Actions, and on pull requests.

### Lowest Scores

No answers failed. Only three scored below 5, all on Groundedness.

| ID | Question | Run 1 | Run 2 |
|---|---|---|---|
| 23 | What are the signs of hypothermia and how do I prevent it? | 4 | 4 |
| 39 | How do I know if I'm dehydrated while hiking? | 4 | 5 |
| 42 | What are signs of heat exhaustion and heat stroke? | 4 | 4 |

IDs are the `datasource_item_id` values, which start at 0.

**Pattern:** All three are health questions. The judge lowered the score because the answers added symptoms and treatment steps that the short reference answer did not include. It did not say that the added details were wrong.

### Problems the Judge Missed

These three answers scored 5 on all evaluators in both runs.

| ID | Question | Problem |
|---|---|---|
| 47 | How can I estimate how long a hike will take? | The fitness adjustment is backward. It says fit hikers add 30% and less fit hikers subtract 30%. A less fit hiker would plan too little time. |
| 30 | What's the best way to purify water on the trail? | It says iodine or chlorine dioxide tablets kill all pathogens. CDC says iodine is not effective against Cryptosporidium, and chlorine dioxide is only low to moderately effective. The reference answer has the same error. |
| 19 | What should I do if I get lost on a trail? | It suggests following a drainage or ridge downhill when uncertain. The US Forest Service calls following a drainage a very last resort and warns that it could be very dangerous. |

**Why it missed them:** The Groundedness evaluator uses the dataset's `ground_truth` field as its context. It checks whether an answer fits that text, not whether the answer is true. If the reference is wrong or leaves something out, the judge can miss the error.

## Limitations

- **Saved answers:** The dataset holds answers written in advance. The scores do not measure the live agent or react to prompt changes.
- **Little room to compare:** Almost every score is 5, so an improvement would not show.
- **No bad examples:** The dataset has no answers known to be wrong, so this evaluation does not show that the judge can catch them.
- **One judge:** All scores come from one small model.
- **Limited manual review:** The three problems above come from a read-through, not a full expert fact-check. There may be others.

## Recommended Improvements

1. Correct answers 47, 30, and 19, and correct the reference answer for 30.
2. Add 10 to 15 answers that are wrong, unsafe, or off topic, and confirm that they score low.
3. Generate new answers from the live agent before each evaluation, so prompt changes affect the scores.
4. Expand the reference answers for health and safety questions.
5. Require a person to review health and safety answers, even when they score 5.
6. Change the dataset version after every edit. The script reuses version 1 if it already exists.

## When to Use Each Approach

| Scenario | Approach | Reason |
|---|---|---|
| Checks on each pull request | Automated | Fast and repeatable |
| Comparing prompt versions | Automated, with new answers | Saved answers do not change with the prompt |
| Health and safety answers | Automated and manual | The judge missed real errors |
| Unusual or low-scoring answers | Manual | Needs a closer look at the reason |

## Next Steps

1. Fix the three answers and publish dataset version 2.
2. Test the judge with known bad answers.
3. Set a pass/fail limit for pull requests only after that test. A limit such as 4.0 would not have caught these errors.

## Sources

- CDC, backcountry water treatment: https://www.cdc.gov/healthywater/drinking/travel/backcountry_water_treatment.html
- US Forest Service, If You Get Lost: https://www.fs.usda.gov/visit/know-before-you-go/if-you-get-lost
