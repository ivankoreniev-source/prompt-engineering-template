# QuizCraft AI Flows & Golden Dataset Benchmark Design

## 1. Intent & Why

This design adds two end-to-end AI flows powered by the **Google Gemini API** to QuizCraft, complete with explicit **post-generation / post-evaluation reasoning** and a **Golden Dataset Benchmark Suite**.

The primary goal is a prompt-engineering course defense: demonstrating not only working AI features inside a full-stack web app, but also measurable prompt iteration (`v1_baseline` vs `v2_cot_fewshot`), structured outputs, transparent model reasoning, and reproducible evaluation metrics against a curated golden dataset.

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- Connect QuizCraft backend to Gemini API (`google-genai`) using `GEMINI_API_KEY` loaded from `.env`.
- Implement **AI Flow 1 (Test Generation with Reasoning)**: generate a valid QuizCraft test draft (`single_choice`, `multiple_choice`, `true_false`) from a topic or source text, accompanied by structured `reasoning` explaining question design, distractor choices, and difficulty alignment.
- Implement **AI Flow 2 (Result Evaluation & Mistake Explanation with Reasoning)**: analyze a completed `ResultInDb` and produce a personalized breakdown with step-by-step `reasoning`, per-question explanations, and study recommendations.
- Integrate both flows into the existing React UI ([TestEditorPage.tsx](file:///c:/Users/koren/OneDrive/Документы/GitHub/prompt-engineering-template/frontend/src/features/tests/TestEditorPage.tsx) and [ResultDetailPage.tsx](file:///c:/Users/koren/OneDrive/Документы/GitHub/prompt-engineering-template/frontend/src/features/results/ResultDetailPage.tsx)) with expandable reasoning sections.
- Build a **Golden Dataset & Benchmark Runner** (`backend/benchmarks/`) comparing prompt versions (`v1_baseline` vs `v2_cot_fewshot`) using both deterministic checks and LLM-as-a-judge scoring, generating a Markdown/JSON report for defense.

### Non-Goals
- Adding new `QuestionType` variants (such as `open_text`) or changing existing test-taking scoring rules in [result_service.py](file:///c:/Users/koren/OneDrive/Документы/GitHub/prompt-engineering-template/backend/app/services/result_service.py).
- Persisting AI benchmark runs in the main app's `backend/data/*.json` database.
- Streaming token-by-token responses over WebSockets/SSE (standard request/response with loading state is sufficient and cleaner for structured JSON + reasoning).

### Anti-Goals
- Hardcoding or committing `GEMINI_API_KEY` anywhere in source control.
- Leaking answer keys in `GET /api/tests/{id}/take`.
- Breaking any existing backend or frontend tests/linters/typechecks.

## 3. Constraints & Architecture Rules

- **Backend Layer Isolation:** `routers/ai.py` (HTTP + auth + status codes) -> `services/ai_service.py` (prompt building, Gemini calls, validation) -> `repositories/` (read-only access to `ResultRepository` when explaining results).
- **Security:** `GEMINI_API_KEY` is read from environment / `.env` (already in `.gitignore`). Never logged or returned in API responses.
- **Testability:** `GeminiClient` is injected into `AIService` via FastAPI `Depends`, allowing `pytest` unit/integration tests to mock Gemini responses deterministically without network calls.
- **Quality Gates:** Backend must pass `ruff check`, `ruff format --check`, `mypy app tests`, and `pytest tests`. Frontend must pass `npm run lint`, `npm run format:check`, `npm run typecheck`, and `npm run build`.

## 4. Approaches Considered

1. **Approach 1 (Selected): Test Generator + Result Explainer + UI + Golden Benchmark**
   - Works natively with existing `QuestionType` (`single_choice`, `multiple_choice`, `true_false`).
   - Delivers both generation and evaluation with explicit `reasoning` in the UI and a full golden-dataset benchmark CLI.
   - *Tradeoff:* Moderate scope across backend, frontend, and benchmarks; zero risk of breaking existing test-taking/scoring.
2. **Approach 2: Add `open_text` Question Type + AI Grader**
   - *Tradeoff:* Strong evaluation story, but requires altering core `QuestionType` enum, scoring logic, and multiple frontend pages.
3. **Approach 3: Backend API + CLI Benchmark Only**
   - *Tradeoff:* Faster to build, but lacks live UI demonstration for the course defense.

## 5. Detailed Design

### 5.1 Gemini Client & Configuration
- Dependency: `google-genai` and `python-dotenv` added to `backend/pyproject.toml`.
- Environment variables (in `backend/.env` or root `.env`, loaded at startup):
  - `GEMINI_API_KEY` (required for live calls)
  - `GEMINI_MODEL` (default: `gemini-2.5-flash`)
  - `GEMINI_JUDGE_MODEL` (default: `gemini-2.5-pro`, overridable via `--judge-model` in `run_benchmark.py` for LLM-as-a-Judge)
- `backend/app/services/gemini_client.py`:
  - Thin wrapper around `google.genai.Client(api_key=...)` exposing `generate_structured(prompt: str, system_instruction: str, response_schema: type[T], temperature: float = 0.3, model: str | None = None) -> tuple[T, dict[str, Any]]`.
  - Uses Gemini structured outputs (`response_mime_type="application/json"`, `response_schema=response_schema`) so responses map directly to Pydantic v2 models.
  - Includes lightweight retry/backoff on transient rate-limit (`429`) errors and captures `latency_ms` and `model_used` metadata.

### 5.2 AI Flow 1: Test Generation with Reasoning
- **Endpoint:** `POST /api/ai/generate-test` (requires authenticated user via `get_current_user`).
- **Request (`GenerateTestRequest`):**
  - `topic: str` (min 3, max 500 chars)
  - `source_text: str | None = None` (optional context/notes, max 8000 chars)
  - `question_count: int = Field(default=5, ge=1, le=15)`
  - `difficulty: DifficultyLevel = DifficultyLevel.MEDIUM`
  - `question_types: list[QuestionType] = [QuestionType.SINGLE_CHOICE]`
  - `language: Literal["uk", "en"] = "uk"`
  - `prompt_version: Literal["v1_baseline", "v2_cot_fewshot"] = "v2_cot_fewshot"`
- **Internal Mapping:**
  - Gemini generates questions using simple option indices/keys (`"A"`, `"B"`, `"C"`, `"D"` or `"true"`, `"false"`), which `AIService` deterministically converts into valid `AnswerOption(id=uuid4(), text=...)` and `correct_answers=[matching_uuid]` so the draft is 100% compatible with `TestCreate`.
- **Response (`GenerateTestResponse`):**
  - `draft: TestCreate`
  - `reasoning: GenerationReasoning`
    - `design_rationale: str` (overall strategy for topic coverage and distractor construction)
    - `difficulty_justification: str` (why the questions match the requested difficulty)
    - `per_question_reasoning: list[QuestionReasoningItem]` (`question_index`, `reasoning`)
  - `metadata: AIMetadata` (`model_used`, `prompt_version`, `latency_ms`)

### 5.3 AI Flow 2: Result Evaluation & Explanation with Reasoning
- **Endpoint:** `POST /api/ai/explain-result` (requires authenticated user via `get_current_user`).
- **Authorization:** Only the user who took the test (`result.user_id == current_user.id`) or the test creator (`test.creator_id == current_user.id`) can request an AI explanation.
- **Request (`ExplainResultRequest`):**
  - `result_id: str`
  - `language: Literal["uk", "en"] = "uk"`
  - `prompt_version: Literal["v1_baseline", "v2_cot_fewshot"] = "v2_cot_fewshot"`
- **Response (`ExplainResultResponse`):**
  - `result_id: str`
  - `overall_summary: str`
  - `reasoning: str` (step-by-step diagnostic reasoning analyzing patterns in correct vs. incorrect answers)
  - `question_explanations: list[QuestionExplanationItem]`
    - `question_id: str`
    - `is_correct: bool`
    - `explanation: str` (clear explanation for the learner)
    - `reasoning: str` (why the user's chosen option is a common misconception or why the correct option holds)
  - `study_recommendations: list[str]`
  - `metadata: AIMetadata`

### 5.4 Prompt Engineering Versions (for Comparison & Defense)
Both flows support two explicit prompt strategies in `backend/app/services/prompts.py`:
- **`v1_baseline`**: Minimal zero-shot instruction asking for JSON output and brief reasoning.
- **`v2_cot_fewshot`**: Structured system prompt with role definition, explicit Chain-of-Thought reasoning instructions (analyze topic/mistakes before finalizing output), negative constraints (no ambiguous distractors, no hints in stem, strict question-type adherence), and few-shot formatting guidance.

### 5.5 Frontend Integration
- **API Slice:** `frontend/src/store/api/aiApi.ts` injecting `generateTest` and `explainResult` mutations into `baseApi`.
- **Test Editor (`TestEditorPage.tsx`):**
  - Collapsible/modal "Generate with AI" card: topic, optional source text, count, difficulty, question types, language, and prompt version selector (`v2_cot_fewshot` default).
  - On success: populates the test title, description, category, difficulty, and questions in the editor, and displays an **AI Reasoning** panel (design rationale, difficulty justification, and per-question reasoning) that the author can inspect before saving/publishing.
- **Result Detail (`ResultDetailPage.tsx`):**
  - "AI Analysis & Reasoning" button that triggers `explainResult` for the viewed `result_id`.
  - Renders overall summary, study recommendations, expandable **Diagnostic Reasoning**, and per-question AI explanations + reasoning.

### 5.6 Golden Dataset & Benchmark Suite (`backend/benchmarks/`)
- **`backend/benchmarks/golden_dataset.json`**:
  - **Generation cases (8 cases):** Diverse topics (Python, SQL, HTTP/REST, Algorithms, Prompt Engineering, History, etc.), varying `question_count` (3-8), `difficulty` (`easy`/`medium`/`hard`), `question_types`, `language` (`uk`/`en`), and `expected_keywords` / `rubric`.
  - **Evaluation cases (6 cases):** Curated `ResultInDb`-like snapshots (all correct, all wrong, partial misconceptions, `multiple_choice` partial match) with `expected_focus_points`.
- **`backend/benchmarks/run_benchmark.py`**:
  - Runs `v1_baseline` and `v2_cot_fewshot` against all golden cases using `AIService` + `GeminiClient` (with `--judge-model` CLI override, defaulting to `GEMINI_JUDGE_MODEL`).
  - **Deterministic metrics (Flow 1 - Generation):**
    - `schema_valid_rate` (100% Pydantic validation pass)
    - `count_accuracy` (exact `question_count` match)
    - `type_adherence` (all questions in requested `question_types`)
    - `answer_integrity` (non-empty `correct_answers`, all IDs exist in `options`, unique option texts)
    - `keyword_coverage` (fraction of `expected_keywords` present in generated questions/explanations)
    - `reasoning_presence`, `avg_latency_ms`
  - **Deterministic metrics (Flow 2 - Evaluation):**
    - `schema_valid_rate`, `question_coverage_rate` (all `question_id`s from the result covered), `focus_point_coverage` (deterministic match against `expected_focus_points`), `reasoning_presence`, `avg_latency_ms`
  - **LLM-as-a-Judge metrics (1-5 scale + judge reasoning):**
    - Flow 1 (`GenerationJudgeScore`): `clarity_score`, `distractor_quality_score`, `reasoning_depth_score`, `overall_quality_score` (graded against `rubric` and `expected_keywords`).
    - Flow 2 (`EvaluationJudgeScore`): `clarity_score`, `diagnostic_accuracy_score`, `reasoning_depth_score`, `overall_quality_score` (graded against `expected_focus_points`).
  - Outputs `backend/benchmarks/reports/latest_benchmark.md` and `backend/benchmarks/reports/latest_benchmark.json` with separate side-by-side comparison tables (`v1_baseline` vs `v2_cot_fewshot`) for Flow 1 and Flow 2, ready for course defense.

## 6. Left to the Builder
- Exact UI styling using existing `shadcn/ui` components and Tailwind classes matching QuizCraft's theme.
- Exact wording of the golden dataset cases and prompt templates within the `v1_baseline` / `v2_cot_fewshot` structure.
- Unit test fixtures in `backend/tests/test_ai.py`.
