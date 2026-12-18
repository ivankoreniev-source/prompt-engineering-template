import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.models.ai import (
    AILanguage,
    ExplainResultRequest,
    ExplainResultResponse,
    GenerateTestRequest,
    GenerateTestResponse,
    PromptVersion,
)
from app.models.result import ResultInDb
from app.models.test import DifficultyLevel, QuestionType
from app.models.user import UserInDb
from app.repositories.result_repository import ResultRepository
from app.repositories.test_repository import TestRepository
from app.services.ai_service import AIService
from app.services.gemini_client import GeminiClient

BENCHMARKS_DIR = Path(__file__).resolve().parent
GOLDEN_PATH = BENCHMARKS_DIR / "golden_dataset.json"
REPORTS_DIR = BENCHMARKS_DIR / "reports"


class GenerationJudgeScore(BaseModel):
    clarity_score: int = Field(ge=1, le=5)
    distractor_quality_score: int = Field(ge=1, le=5)
    reasoning_depth_score: int = Field(ge=1, le=5)
    overall_quality_score: int = Field(ge=1, le=5)
    judge_reasoning: str


class EvaluationJudgeScore(BaseModel):
    clarity_score: int = Field(ge=1, le=5)
    diagnostic_accuracy_score: int = Field(ge=1, le=5)
    reasoning_depth_score: int = Field(ge=1, le=5)
    overall_quality_score: int = Field(ge=1, le=5)
    judge_reasoning: str


class _InMemoryResultRepo(ResultRepository):
    def __init__(self, results: list[ResultInDb]) -> None:
        self._items = {r.id: r for r in results}

    def get_by_id(self, result_id: str) -> ResultInDb | None:
        return self._items.get(result_id)


class _InMemoryTestRepo(TestRepository):
    def __init__(self) -> None:
        pass

    def get_by_id(self, test_id: str) -> None:
        del test_id
        return None


def _avg(values: list[float]) -> float:
    return round(sum(values) / len(values), 2) if values else 0.0


def _matches_expected(expected: str | list[str], corpus: str) -> bool:
    if isinstance(expected, list):
        return any(str(variant).lower() in corpus for variant in expected)
    return str(expected).lower() in corpus


def _score_generation_deterministic(
    case: dict[str, Any],
    resp: GenerateTestResponse,
) -> dict[str, Any]:
    questions = resp.draft.questions
    expected_count = int(case["question_count"])
    allowed_types = set(case["question_types"])
    keywords: list[str | list[str]] = case.get("expected_keywords", [])

    count_ok = len(questions) == expected_count
    type_ok = all(q.question_type.value in allowed_types for q in questions)

    integrity_ok = bool(questions)
    for q in questions:
        opt_ids = {opt.id for opt in q.options}
        opt_texts = [opt.text.strip().lower() for opt in q.options]
        if not q.correct_answers or not all(cid in opt_ids for cid in q.correct_answers):
            integrity_ok = False
        if len(set(opt_texts)) != len(opt_texts):
            integrity_ok = False

    reasoning_ok = bool(
        resp.reasoning.design_rationale.strip()
        and resp.reasoning.difficulty_justification.strip()
        and len(resp.reasoning.per_question_reasoning) == len(questions)
        and all(item.reasoning.strip() for item in resp.reasoning.per_question_reasoning)
    )

    corpus = " ".join(
        [
            resp.draft.title,
            resp.draft.description,
            *[q.question_text for q in questions],
            *[q.explanation for q in questions],
            *[opt.text for q in questions for opt in q.options],
        ]
    ).lower()
    matched_kw = sum(1 for kw in keywords if _matches_expected(kw, corpus))
    kw_coverage = matched_kw / len(keywords) if keywords else 1.0

    return {
        "schema_valid": True,
        "count_accuracy": 1.0 if count_ok else 0.0,
        "type_adherence": 1.0 if type_ok else 0.0,
        "answer_integrity": 1.0 if integrity_ok else 0.0,
        "reasoning_presence": 1.0 if reasoning_ok else 0.0,
        "keyword_coverage": round(kw_coverage, 2),
        "latency_ms": resp.metadata.latency_ms,
    }


def _score_evaluation_deterministic(
    case: dict[str, Any],
    resp: ExplainResultResponse,
) -> dict[str, Any]:
    expected_qids = {q["question_id"] for q in case["result"]["breakdown"]}
    returned_qids = {item.question_id for item in resp.question_explanations}
    coverage_ok = expected_qids.issubset(returned_qids)

    reasoning_ok = bool(
        resp.reasoning.strip()
        and all(item.reasoning.strip() for item in resp.question_explanations)
    )

    focus_points: list[str | list[str]] = case.get("expected_focus_points", [])
    corpus = " ".join(
        [
            resp.overall_summary,
            resp.reasoning,
            *resp.study_recommendations,
            *[item.explanation for item in resp.question_explanations],
            *[item.reasoning for item in resp.question_explanations],
        ]
    ).lower()
    matched_fp = sum(1 for fp in focus_points if _matches_expected(fp, corpus))
    fp_coverage = matched_fp / len(focus_points) if focus_points else 1.0

    return {
        "schema_valid": True,
        "question_coverage": 1.0 if coverage_ok else 0.0,
        "reasoning_presence": 1.0 if reasoning_ok else 0.0,
        "focus_point_coverage": round(fp_coverage, 2),
        "latency_ms": resp.metadata.latency_ms,
    }


def _judge_generation(
    client: GeminiClient,
    judge_model: str,
    case: dict[str, Any],
    resp: GenerateTestResponse,
) -> GenerationJudgeScore:
    system_inst = (
        "You are a strict, impartial psychometric & prompt-engineering evaluator. "
        "Grade the generated quiz on a calibrated 1-5 scale (avoid grade inflation; "
        "reserve 5 for truly exemplary work with zero flaws):\n"
        "- 5: Exemplary, specific, covers all rubric goals, plausible misconception-based "
        "distractors, deep per-question post-generation reasoning citing exact distractors "
        "and misconceptions.\n"
        "- 4: Solid and accurate, minor gaps in distractor balance or reasoning specificity.\n"
        "- 3: Acceptable but surface-level, generic reasoning or weak distractors.\n"
        "- 2: Notable ambiguities, rubric misses, or shallow/repetitive reasoning.\n"
        "- 1: Incorrect, off-topic, or broken.\n"
        "Return clarity_score, distractor_quality_score, reasoning_depth_score, "
        "overall_quality_score, and concise judge_reasoning explaining your scores."
    )
    prompt = (
        f"Task Specification:\n"
        f"- Topic: {case['topic']}\n"
        f"- Difficulty: {case['difficulty']}\n"
        f"- Rubric: {case.get('rubric', 'N/A')}\n"
        f"- Expected keywords: {case.get('expected_keywords', [])}\n\n"
        f"Generated Output:\n{resp.model_dump_json(indent=2)}"
    )
    score, _ = client.generate_structured(
        prompt=prompt,
        system_instruction=system_inst,
        response_schema=GenerationJudgeScore,
        temperature=0.1,
        model=judge_model,
    )
    return score


def _judge_evaluation(
    client: GeminiClient,
    judge_model: str,
    case: dict[str, Any],
    resp: ExplainResultResponse,
) -> EvaluationJudgeScore:
    system_inst = (
        "You are a strict, impartial educational evaluator. "
        "Grade the AI post-evaluation diagnostic feedback on a calibrated 1-5 scale "
        "(avoid grade inflation; reserve 5 for truly exemplary diagnostics):\n"
        "- 5: Pinpoints exact underlying misconceptions behind each chosen wrong option, "
        "shows explicit step-by-step post-evaluation reasoning, covers every question and "
        "focus point, and gives concrete actionable study recommendations.\n"
        "- 4: Accurate and helpful, but reasoning or study advice is slightly generic in places.\n"
        "- 3: Restates correct answers without deep diagnostic reasoning about why wrong "
        "choices happen.\n"
        "- 2: Misses key focus points, vague recommendations, or weak reasoning.\n"
        "- 1: Inaccurate diagnosis or missing questions.\n"
        "Return clarity_score, diagnostic_accuracy_score, reasoning_depth_score, "
        "overall_quality_score, and concise judge_reasoning explaining your scores."
    )
    breakdown_json = json.dumps(case["result"]["breakdown"], ensure_ascii=False)
    prompt = (
        f"Student Result Breakdown:\n{breakdown_json}\n"
        f"Expected Diagnostic Focus Points: {case.get('expected_focus_points', [])}\n\n"
        f"AI Diagnostic Output:\n{resp.model_dump_json(indent=2)}"
    )
    score, _ = client.generate_structured(
        prompt=prompt,
        system_instruction=system_inst,
        response_schema=EvaluationJudgeScore,
        temperature=0.1,
        model=judge_model,
    )
    return score


def run_benchmark(
    versions: list[PromptVersion],
    judge_model: str,
    limit: int | None,
    use_judge: bool,
    workers: int = 1,
) -> dict[str, Any]:
    dataset = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    gen_cases: list[dict[str, Any]] = dataset["generation_cases"][:limit]
    eval_cases: list[dict[str, Any]] = dataset["evaluation_cases"][:limit]

    results_objs = [ResultInDb.model_validate(c["result"]) for c in eval_cases]
    result_repo = _InMemoryResultRepo(results_objs)
    test_repo = _InMemoryTestRepo()
    client = GeminiClient()
    service = AIService(gemini_client=client, result_repo=result_repo, test_repo=test_repo)

    report: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": client.default_model,
        "judge_model": judge_model if use_judge else "disabled",
        "generation": {},
        "evaluation": {},
    }

    max_workers = max(1, workers)

    for version in versions:
        print(
            f"\n=== Running Generation Benchmark [{version}] "
            f"({len(gen_cases)} cases, workers={max_workers}) ===",
            flush=True,
        )

        def _run_gen_case(case: dict[str, Any], ver: PromptVersion = version) -> dict[str, Any]:
            lang: AILanguage = "uk" if case["language"] == "uk" else "en"
            req = GenerateTestRequest(
                topic=case["topic"],
                source_text=case.get("source_text"),
                question_count=int(case["question_count"]),
                difficulty=DifficultyLevel(case["difficulty"]),
                question_types=[QuestionType(qt) for qt in case["question_types"]],
                language=lang,
                prompt_version=ver,
            )
            try:
                resp = service.generate_test(req)
                metrics = _score_generation_deterministic(case, resp)
            except Exception as exc:
                print(f"  [ERR] {case['id']}: {exc}", flush=True)
                return {
                    "case_id": case["id"],
                    "status": "error",
                    "error": str(exc),
                    "metrics": {"schema_valid": False},
                }

            if use_judge:
                try:
                    j = _judge_generation(client, judge_model, case, resp)
                    metrics["judge"] = j.model_dump()
                except Exception as j_exc:
                    metrics["judge_error"] = str(j_exc)
                    print(f"  [WARN] {case['id']} judge failed: {j_exc}", flush=True)

            print(f"  [OK] {case['id']} ({metrics['latency_ms']} ms)", flush=True)
            return {"case_id": case["id"], "status": "ok", "metrics": metrics}

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            gen_rows = list(pool.map(_run_gen_case, gen_cases))

        ok_gen = [r["metrics"] for r in gen_rows if r["status"] == "ok"]
        gen_summary: dict[str, Any] = {
            "total_cases": len(gen_cases),
            "schema_valid_rate": round(len(ok_gen) / len(gen_cases), 2) if gen_cases else 0.0,
            "count_accuracy": _avg([m["count_accuracy"] for m in ok_gen]),
            "type_adherence": _avg([m["type_adherence"] for m in ok_gen]),
            "answer_integrity": _avg([m["answer_integrity"] for m in ok_gen]),
            "reasoning_presence": _avg([m["reasoning_presence"] for m in ok_gen]),
            "keyword_coverage": _avg([m["keyword_coverage"] for m in ok_gen]),
            "avg_latency_ms": int(_avg([m["latency_ms"] for m in ok_gen])),
        }
        if use_judge:
            judged = [m["judge"] for m in ok_gen if "judge" in m]
            gen_summary["judge_clarity"] = _avg([j["clarity_score"] for j in judged])
            gen_summary["judge_distractors"] = _avg([j["distractor_quality_score"] for j in judged])
            gen_summary["judge_reasoning_depth"] = _avg(
                [j["reasoning_depth_score"] for j in judged]
            )
            gen_summary["judge_overall"] = _avg([j["overall_quality_score"] for j in judged])

        report["generation"][version] = {"summary": gen_summary, "cases": gen_rows}

        print(
            f"\n=== Running Evaluation Benchmark [{version}] "
            f"({len(eval_cases)} cases, workers={max_workers}) ===",
            flush=True,
        )

        def _run_eval_case(case: dict[str, Any], ver: PromptVersion = version) -> dict[str, Any]:
            res_id = case["result"]["id"]
            user_id = case["result"]["user_id"]
            fake_user = UserInDb(
                id=user_id,
                username=case["result"]["user_username"],
                email=f"{user_id}@benchmark.local",
                password_hash="benchmark",
                salt="benchmark",
            )
            eval_req = ExplainResultRequest(
                result_id=res_id,
                language=case["language"],
                prompt_version=ver,
            )
            try:
                eval_resp = service.explain_result(eval_req, fake_user)
                metrics = _score_evaluation_deterministic(case, eval_resp)
            except Exception as exc:
                print(f"  [ERR] {case['id']}: {exc}", flush=True)
                return {
                    "case_id": case["id"],
                    "status": "error",
                    "error": str(exc),
                    "metrics": {"schema_valid": False},
                }

            if use_judge:
                try:
                    je = _judge_evaluation(client, judge_model, case, eval_resp)
                    metrics["judge"] = je.model_dump()
                except Exception as j_exc:
                    metrics["judge_error"] = str(j_exc)
                    print(f"  [WARN] {case['id']} judge failed: {j_exc}", flush=True)

            print(f"  [OK] {case['id']} ({metrics['latency_ms']} ms)", flush=True)
            return {"case_id": case["id"], "status": "ok", "metrics": metrics}

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            eval_rows = list(pool.map(_run_eval_case, eval_cases))

        ok_eval = [r["metrics"] for r in eval_rows if r["status"] == "ok"]
        eval_summary: dict[str, Any] = {
            "total_cases": len(eval_cases),
            "schema_valid_rate": round(len(ok_eval) / len(eval_cases), 2) if eval_cases else 0.0,
            "question_coverage": _avg([m["question_coverage"] for m in ok_eval]),
            "reasoning_presence": _avg([m["reasoning_presence"] for m in ok_eval]),
            "focus_point_coverage": _avg([m["focus_point_coverage"] for m in ok_eval]),
            "avg_latency_ms": int(_avg([m["latency_ms"] for m in ok_eval])),
        }
        if use_judge:
            judged_e = [m["judge"] for m in ok_eval if "judge" in m]
            eval_summary["judge_clarity"] = _avg([j["clarity_score"] for j in judged_e])
            eval_summary["judge_diagnostic_accuracy"] = _avg(
                [j["diagnostic_accuracy_score"] for j in judged_e]
            )
            eval_summary["judge_reasoning_depth"] = _avg(
                [j["reasoning_depth_score"] for j in judged_e]
            )
            eval_summary["judge_overall"] = _avg([j["overall_quality_score"] for j in judged_e])

        report["evaluation"][version] = {"summary": eval_summary, "cases": eval_rows}

    return report


def _render_markdown(report: dict[str, Any], versions: list[PromptVersion]) -> str:
    lines = [
        "# QuizCraft AI Flows - Golden Dataset Benchmark Report",
        "",
        f"- **Generated At (UTC):** `{report.get('generated_at_utc', 'N/A')}`",
        f"- **Generator Model:** `{report['model']}`",
        f"- **Judge Model:** `{report['judge_model']}`",
        "",
        "## Flow 1: Test Generation with Reasoning",
        "",
        "| Metric | " + " | ".join(versions) + " |",
        "| --- | " + " | ".join(["---"] * len(versions)) + " |",
    ]
    gen_keys = list(report["generation"][versions[0]]["summary"].keys())
    for k in gen_keys:
        vals = [str(report["generation"][v]["summary"].get(k, "-")) for v in versions]
        lines.append(f"| `{k}` | " + " | ".join(vals) + " |")

    lines.extend(
        [
            "",
            "## Flow 2: Result Evaluation & Explanation with Reasoning",
            "",
            "| Metric | " + " | ".join(versions) + " |",
            "| --- | " + " | ".join(["---"] * len(versions)) + " |",
        ]
    )
    eval_keys = list(report["evaluation"][versions[0]]["summary"].keys())
    for k in eval_keys:
        vals = [str(report["evaluation"][v]["summary"].get(k, "-")) for v in versions]
        lines.append(f"| `{k}` | " + " | ".join(vals) + " |")

    lines.extend(["", "## Per-Case Results (Overall Judge Score / Status)", ""])
    for section_title, section_key in [
        ("Flow 1 Cases", "generation"),
        ("Flow 2 Cases", "evaluation"),
    ]:
        lines.extend(
            [
                f"### {section_title}",
                "",
                "| Case ID | " + " | ".join(versions) + " |",
                "| --- | " + " | ".join(["---"] * len(versions)) + " |",
            ]
        )
        case_ids = [c["case_id"] for c in report[section_key][versions[0]]["cases"]]
        by_ver = {v: {c["case_id"]: c for c in report[section_key][v]["cases"]} for v in versions}
        for cid in case_ids:
            cells: list[str] = []
            for v in versions:
                row = by_ver[v].get(cid, {})
                if row.get("status") != "ok":
                    cells.append("ERR")
                else:
                    m = row["metrics"]
                    j = m.get("judge")
                    if j:
                        cells.append(
                            f"{j['overall_quality_score']}/5 "
                            f"(reason {j['reasoning_depth_score']}/5, {m['latency_ms']} ms)"
                        )
                    else:
                        cells.append(f"OK ({m['latency_ms']} ms)")
            lines.append(f"| `{cid}` | " + " | ".join(cells) + " |")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run QuizCraft AI Golden Dataset Benchmark")
    parser.add_argument(
        "--versions",
        nargs="+",
        default=["v1_baseline", "v2_cot_fewshot"],
        choices=["v1_baseline", "v2_cot_fewshot"],
    )
    parser.add_argument(
        "--judge-model",
        default=os.getenv("GEMINI_JUDGE_MODEL", "gemini-3.1-flash-lite"),
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--no-judge", action="store_true")
    args = parser.parse_args()

    report = run_benchmark(
        versions=args.versions,
        judge_model=args.judge_model,
        limit=args.limit,
        use_judge=not args.no_judge,
        workers=args.workers,
    )

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = REPORTS_DIR / "latest_benchmark.json"
    md_path = REPORTS_DIR / "latest_benchmark.md"

    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_content = _render_markdown(report, args.versions)
    md_path.write_text(md_content, encoding="utf-8")

    print("\n" + md_content)
    print(f"Saved reports to:\n- {md_path}\n- {json_path}")


if __name__ == "__main__":
    main()
