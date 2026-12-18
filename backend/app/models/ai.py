from typing import Literal

from pydantic import BaseModel, Field

from app.models.test import DifficultyLevel, QuestionType, TestCreate

PromptVersion = Literal["v1_baseline", "v2_cot_fewshot"]
AILanguage = Literal["uk", "en"]


class AIMetadata(BaseModel):
    model_used: str
    prompt_version: PromptVersion
    latency_ms: int


# ---------------------------------------------------------------------------
# Flow 1: Test Generation with Reasoning
# ---------------------------------------------------------------------------


class GenerateTestRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    source_text: str | None = Field(default=None, max_length=8000)
    question_count: int = Field(default=5, ge=1, le=15)
    difficulty: DifficultyLevel = DifficultyLevel.MEDIUM
    question_types: list[QuestionType] = Field(
        default_factory=lambda: [QuestionType.SINGLE_CHOICE],
        min_length=1,
    )
    language: AILanguage = "uk"
    prompt_version: PromptVersion = "v2_cot_fewshot"


class LLMGeneratedOption(BaseModel):
    key: str
    text: str


class LLMGeneratedQuestion(BaseModel):
    question_text: str
    question_type: QuestionType
    options: list[LLMGeneratedOption]
    correct_keys: list[str]
    explanation: str
    reasoning: str


class LLMGeneratedTest(BaseModel):
    title: str
    description: str
    category: str
    design_rationale: str
    difficulty_justification: str
    questions: list[LLMGeneratedQuestion]


class QuestionReasoningItem(BaseModel):
    question_index: int
    question_text: str
    reasoning: str


class GenerationReasoning(BaseModel):
    design_rationale: str
    difficulty_justification: str
    per_question_reasoning: list[QuestionReasoningItem]


class GenerateTestResponse(BaseModel):
    draft: TestCreate
    reasoning: GenerationReasoning
    metadata: AIMetadata


# ---------------------------------------------------------------------------
# Flow 2: Result Evaluation & Explanation with Reasoning
# ---------------------------------------------------------------------------


class ExplainResultRequest(BaseModel):
    result_id: str
    language: AILanguage = "uk"
    prompt_version: PromptVersion = "v2_cot_fewshot"


class LLMQuestionExplanation(BaseModel):
    question_id: str
    explanation: str
    reasoning: str


class LLMExplainResult(BaseModel):
    overall_summary: str
    reasoning: str
    question_explanations: list[LLMQuestionExplanation]
    study_recommendations: list[str]


class QuestionExplanationItem(BaseModel):
    question_id: str
    is_correct: bool
    explanation: str
    reasoning: str


class ExplainResultResponse(BaseModel):
    result_id: str
    overall_summary: str
    reasoning: str
    question_explanations: list[QuestionExplanationItem]
    study_recommendations: list[str]
    metadata: AIMetadata
