from uuid import uuid4

from fastapi import HTTPException, status

from app.models.ai import (
    AIMetadata,
    ExplainResultRequest,
    ExplainResultResponse,
    GenerateTestRequest,
    GenerateTestResponse,
    GenerationReasoning,
    LLMExplainResult,
    LLMGeneratedTest,
    QuestionExplanationItem,
    QuestionReasoningItem,
)
from app.models.test import AnswerOption, QuestionInput, QuestionType, TestCreate
from app.models.user import UserInDb
from app.repositories.result_repository import ResultRepository
from app.repositories.test_repository import TestRepository
from app.services.gemini_client import GeminiClient, GeminiGenerationError
from app.services.prompts import build_explain_result_prompts, build_generate_test_prompts


class AIService:
    """Business logic for Gemini-powered test generation and result explanation."""

    def __init__(
        self,
        gemini_client: GeminiClient,
        result_repo: ResultRepository,
        test_repo: TestRepository,
    ) -> None:
        self.gemini_client = gemini_client
        self.result_repo = result_repo
        self.test_repo = test_repo

    def generate_test(self, req: GenerateTestRequest) -> GenerateTestResponse:
        system_instruction, user_prompt = build_generate_test_prompts(req)
        llm_test, meta = self.gemini_client.generate_structured(
            prompt=user_prompt,
            system_instruction=system_instruction,
            response_schema=LLMGeneratedTest,
            temperature=0.35,
        )

        questions_input: list[QuestionInput] = []
        per_question_reasoning: list[QuestionReasoningItem] = []

        for idx, llm_q in enumerate(llm_test.questions):
            key_to_id: dict[str, str] = {}
            text_to_id: dict[str, str] = {}
            options: list[AnswerOption] = []

            for opt in llm_q.options:
                opt_id = str(uuid4())
                opt_text = opt.text.strip()[:500]
                normalized_key = opt.key.strip().lower().rstrip(").:")
                key_to_id[normalized_key] = opt_id
                text_to_id[opt_text.lower()] = opt_id
                options.append(AnswerOption(id=opt_id, text=opt_text))

            if len(options) < 2:
                raise GeminiGenerationError(
                    f"Generated question {idx + 1} has fewer than 2 options."
                )

            correct_ids: list[str] = []
            for ck in llm_q.correct_keys:
                raw_ck = ck.strip().lower()
                mapped_id = key_to_id.get(raw_ck.rstrip(").:")) or text_to_id.get(raw_ck)
                if mapped_id and mapped_id not in correct_ids:
                    correct_ids.append(mapped_id)

            if not correct_ids:
                raise GeminiGenerationError(
                    f"Generated question {idx + 1} has no valid correct_keys matching its options."
                )

            if llm_q.question_type in (QuestionType.SINGLE_CHOICE, QuestionType.TRUE_FALSE):
                correct_ids = correct_ids[:1]

            questions_input.append(
                QuestionInput(
                    question_text=llm_q.question_text.strip()[:2000],
                    question_type=llm_q.question_type,
                    options=options,
                    correct_answers=correct_ids,
                    explanation=llm_q.explanation.strip()[:2000],
                )
            )
            per_question_reasoning.append(
                QuestionReasoningItem(
                    question_index=idx,
                    question_text=llm_q.question_text.strip()[:2000],
                    reasoning=llm_q.reasoning.strip(),
                )
            )

        if not questions_input:
            raise GeminiGenerationError("Gemini generated zero questions.")

        draft = TestCreate(
            title=llm_test.title.strip()[:200] or req.topic[:200],
            description=llm_test.description.strip()[:3000],
            category=llm_test.category.strip()[:100] or "General",
            difficulty=req.difficulty,
            questions=questions_input,
        )

        reasoning = GenerationReasoning(
            design_rationale=llm_test.design_rationale.strip(),
            difficulty_justification=llm_test.difficulty_justification.strip(),
            per_question_reasoning=per_question_reasoning,
        )

        return GenerateTestResponse(
            draft=draft,
            reasoning=reasoning,
            metadata=AIMetadata(
                model_used=str(meta["model_used"]),
                prompt_version=req.prompt_version,
                latency_ms=int(meta["latency_ms"]),
            ),
        )

    def explain_result(
        self,
        req: ExplainResultRequest,
        current_user: UserInDb,
    ) -> ExplainResultResponse:
        result = self.result_repo.get_by_id(req.result_id)
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Result not found",
            )

        test = self.test_repo.get_by_id(result.test_id)
        is_owner = result.user_id == current_user.id
        is_creator = test is not None and test.creator_id == current_user.id
        if not (is_owner or is_creator):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to analyze this result",
            )

        system_instruction, user_prompt = build_explain_result_prompts(
            result=result,
            language=req.language,
            prompt_version=req.prompt_version,
        )
        llm_eval, meta = self.gemini_client.generate_structured(
            prompt=user_prompt,
            system_instruction=system_instruction,
            response_schema=LLMExplainResult,
            temperature=0.25,
        )

        eval_by_qid = {item.question_id: item for item in llm_eval.question_explanations}
        question_explanations: list[QuestionExplanationItem] = []

        for q_res in result.breakdown:
            matched = eval_by_qid.get(q_res.question_id)
            question_explanations.append(
                QuestionExplanationItem(
                    question_id=q_res.question_id,
                    is_correct=q_res.is_correct,
                    explanation=(matched.explanation.strip() if matched else q_res.explanation),
                    reasoning=(matched.reasoning.strip() if matched else ""),
                )
            )

        return ExplainResultResponse(
            result_id=result.id,
            overall_summary=llm_eval.overall_summary.strip(),
            reasoning=llm_eval.reasoning.strip(),
            question_explanations=question_explanations,
            study_recommendations=[r.strip() for r in llm_eval.study_recommendations if r.strip()],
            metadata=AIMetadata(
                model_used=str(meta["model_used"]),
                prompt_version=req.prompt_version,
                latency_ms=int(meta["latency_ms"]),
            ),
        )
