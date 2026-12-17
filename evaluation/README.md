# Evaluation

Where each number in the [README](../README.md) comes from: the test data, the script that scored it, and the results file it wrote. Every script calls Param 2 only through `call_model` (listed in the README's model-call table). The scripts were run on the author's Mac, not on the live site. Run each with `PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python <script>`.

Each limit was chosen on one half of the data (dev) and scored once on the other half (test), with a fixed seed. On 17 Dec 2026 routing and urgency were re-scored with the rules the app now runs (the keyword step, and the emergency limit raised to 0.69), from vectors saved in the local cache, with `PARAM_DAILY_CAP=0` so no Param 2 call could be made.

| Number in the README | Test data (queries) | Script | Results file (what came back, how often right) |
|---|---|---|---|
| Routing, with the rule the app runs (closest department, then the keyword step): 91% closest to the right department vs 74% word matching; 92% sent, 95% of those right; 95% of no-department complaints held back | 612 real Bengaluru complaints of five department types and 551 that no department handles, sampled with fixed seeds from `data/corpus.jsonl` (built from `data/raw` by `scripts/build_corpus.py`; not in this repo, see [docs/data.md](../docs/data.md)) | `scripts/evaluate.py` | `results.json` (`routing_current`, `word_matching_accuracy`, `held_back_current`, accuracy per department) |
| Grouping: 95% of matching pairs found, 94% of joined pairs belong together; word matching 4% / 8% | `eval/grouping.txt`: 40 real complaints, each in 8 versions (7 AI translations), plus 40 unrelated real complaints per area from `data/corpus.jsonl` | `scripts/evaluate_grouping.py` | `results_grouping.json` (`test`, `word_matching_test`, `dev_sweep_translated_then_loose`, `test_all_in_one_area`, `closest_is_same_complaint`) |
| Very different wordings: 30% found, 100% belong together | `eval/loose.txt`: 6 problems, 6 AI-written wordings each | `scripts/evaluate_grouping.py` | `results_grouping.json` (`loose_test`, `word_matching_loose_test`, `loose_suggested`) |
| Urgency, with the limits the app runs (0.79, 0.69): 22 of 35 emergencies caught, 64% overall, 6 of 40 urgent | 280 labelled generated reports (`testset.csv` in the author's earlier prototype, not in this repo) | `scripts/tune_urgency.py` | `results_urgency.json` (`dev`, `test`, `tuned_limits`) |
| Generated set: 93% / 100% grouping, 96% closest department | `data/generated/realistic_complaints.csv` (50 generated messages) | `scripts/evaluate_generated.py` | `results_generated.json` |
| 22 scheduled languages: same-sentence top-1 match | `data/real/languages/parallel_sample.csv` (FLORES-200, translated by people) | `scripts/score_22_languages.py score` | `results_languages.json`; the table in [docs/results.md](../docs/results.md#languages-tested) |
| Not in the README yet: routing per language on real data | Real complaints in `data/real/sources.json` | `scripts/score_by_language.py` | Not run yet; it would write `results_by_language.json` |

## What is not saved

- The results files keep the scores, not each query's output. To see what the app returned for each test complaint, run the script again; repeated texts come from the vector cache and cost no Param 2 call.
- The routing test complaints live in `data/corpus.jsonl`, which is built from source files not in this repo (`data/raw`). `scripts/build_corpus.py` rebuilds it once the sources listed in [docs/data.md](../docs/data.md) are downloaded.
- Ask in any language has not been scored on its own yet.
