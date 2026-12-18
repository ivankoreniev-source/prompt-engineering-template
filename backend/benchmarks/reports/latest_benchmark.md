# QuizCraft AI Flows - Golden Dataset Benchmark Report

- **Generated At (UTC):** `2026-12-16T19:17:16+00:00`
- **Generator Model:** `gemini-3.5-flash-lite`
- **Judge Model:** `gemini-3.1-flash-lite`

## Flow 1: Test Generation with Reasoning

| Metric | v1_baseline | v2_cot_fewshot |
| --- | --- | --- |
| `total_cases` | 8 | 8 |
| `schema_valid_rate` | 1.0 | 0.88 |
| `count_accuracy` | 1.0 | 1.0 |
| `type_adherence` | 1.0 | 1.0 |
| `answer_integrity` | 1.0 | 1.0 |
| `reasoning_presence` | 1.0 | 1.0 |
| `keyword_coverage` | 1.0 | 1.0 |
| `avg_latency_ms` | 3519 | 4344 |
| `judge_clarity` | 5.0 | 5.0 |
| `judge_distractors` | 4.12 | 4.86 |
| `judge_reasoning_depth` | 3.5 | 4.86 |
| `judge_overall` | 4.12 | 4.86 |

## Flow 2: Result Evaluation & Explanation with Reasoning

| Metric | v1_baseline | v2_cot_fewshot |
| --- | --- | --- |
| `total_cases` | 6 | 6 |
| `schema_valid_rate` | 1.0 | 0.83 |
| `question_coverage` | 1.0 | 1.0 |
| `reasoning_presence` | 1.0 | 1.0 |
| `focus_point_coverage` | 1.0 | 1.0 |
| `avg_latency_ms` | 3777 | 4856 |
| `judge_clarity` | 5.0 | 5.0 |
| `judge_diagnostic_accuracy` | 5.0 | 5.0 |
| `judge_reasoning_depth` | 4.17 | 5.0 |
| `judge_overall` | 4.83 | 5.0 |

## Per-Case Results (Overall Judge Score / Status)

### Flow 1 Cases

| Case ID | v1_baseline | v2_cot_fewshot |
| --- | --- | --- |
| `gen_01_python_mutability` | 5/5 (reason 5/5, 3407 ms) | 5/5 (reason 5/5, 4073 ms) |
| `gen_02_rest_http_uk` | 4/5 (reason 3/5, 3017 ms) | 5/5 (reason 5/5, 4829 ms) |
| `gen_03_sql_joins` | 4/5 (reason 3/5, 2478 ms) | 4/5 (reason 4/5, 2908 ms) |
| `gen_04_prompt_eng_uk` | 4/5 (reason 3/5, 5996 ms) | 5/5 (reason 5/5, 5711 ms) |
| `gen_05_git_rebase_merge` | 4/5 (reason 3/5, 2908 ms) | ERR |
| `gen_06_async_python_uk` | 4/5 (reason 4/5, 4320 ms) | 5/5 (reason 5/5, 5387 ms) |
| `gen_07_security_auth` | 4/5 (reason 4/5, 3212 ms) | 5/5 (reason 5/5, 3412 ms) |
| `gen_08_algorithms_bigo_uk` | 4/5 (reason 3/5, 2814 ms) | 5/5 (reason 5/5, 4092 ms) |

### Flow 2 Cases

| Case ID | v1_baseline | v2_cot_fewshot |
| --- | --- | --- |
| `eval_01_python_misconceptions_en` | 5/5 (reason 4/5, 1405 ms) | 5/5 (reason 5/5, 2393 ms) |
| `eval_02_http_status_uk` | 5/5 (reason 5/5, 2001 ms) | ERR |
| `eval_03_perfect_score_en` | 5/5 (reason 4/5, 6655 ms) | 5/5 (reason 5/5, 11857 ms) |
| `eval_04_multiple_choice_partial_uk` | 4/5 (reason 4/5, 1558 ms) | 5/5 (reason 5/5, 2541 ms) |
| `eval_05_prompt_engineering_en` | 5/5 (reason 4/5, 1978 ms) | 5/5 (reason 5/5, 1882 ms) |
| `eval_06_algorithms_uk` | 5/5 (reason 4/5, 9066 ms) | 5/5 (reason 5/5, 5607 ms) |
