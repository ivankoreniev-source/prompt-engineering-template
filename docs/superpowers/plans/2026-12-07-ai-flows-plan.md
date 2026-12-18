# QuizCraft AI Flows & Golden Dataset Benchmark Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Gemini-powered Test Generation and Result Evaluation with explicit post-generation/evaluation reasoning, integrate them into the QuizCraft React UI, and build a Golden Dataset Benchmark suite comparing `v1_baseline` vs `v2_cot_fewshot` prompts.

**Architecture:** Backend follows QuizCraft's strict `Routers -> Services -> Repositories` isolation. `GeminiClient` wraps `google-genai` with structured Pydantic outputs and DI so `pytest` tests run deterministically without network calls. Frontend adds `aiApi.ts` RTK Query endpoints and integrates UI panels in `TestEditorPage.tsx` and `ResultDetailPage.tsx`. Benchmarks live in `backend/benchmarks/` and compare prompt versions with deterministic + LLM-as-a-Judge metrics.

**Tech Stack:** Python 3.11+, FastAPI, Pydantic v2, `google-genai`, `python-dotenv`, React, TypeScript, Redux Toolkit (RTK Query), Tailwind CSS, `pytest`, `ruff`, `mypy`, `oxlint`, `prettier`, `tsc`, `vite`.

**Spec:** `docs/superpowers/specs/2026-12-07-ai-flows-design.md`

## Global Constraints
- Never commit or hardcode `GEMINI_API_KEY`; load from `.env` / environment variables only.
- Preserve strict layer isolation (`routers/ai.py` -> `services/ai_service.py` -> `repositories/`).
- `GET /api/tests/{id}/take` must strictly omit answer keys.
- Backend must pass `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app tests`, `uv run pytest tests`.
- Frontend must pass `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm run build`.

## Review Focus
- Missing or invalid `GEMINI_API_KEY` returns a clean `503 Service Unavailable` with an actionable error message rather than an unhandled 500 traceback.
- `AIService` maps LLM-generated option keys (`"A"`, `"B"`, ...) to fresh UUIDs and validates that `correct_answers` never contains unknown keys or empty lists.
- `POST /api/ai/explain-result` enforces authorization: only the result owner or the test creator can request an explanation (`403` otherwise).
- `GeminiClient` handles transient `429` rate-limit errors with bounded retry/backoff during benchmark runs.
- Frontend AI panels handle loading, error, and empty states cleanly without breaking manual test editing or result viewing.

---

### Task 1: Environment, Dependencies & Gemini Client
- **Files:** `backend/pyproject.toml`, `backend/.env`, `backend/.env.example`, `backend/app/services/gemini_client.py`
- **Deliverable:** `google-genai` and `python-dotenv` installed; `GeminiClient` with structured output + retry/backoff + latency tracking.

### Task 2: AI Models, Prompts, Service & Router
- **Files:** `backend/app/models/ai.py`, `backend/app/services/prompts.py`, `backend/app/services/ai_service.py`, `backend/app/routers/ai.py`, `backend/app/dependencies.py`, `backend/app/main.py`
- **Deliverable:** `POST /api/ai/generate-test` and `POST /api/ai/explain-result` endpoints with `v1_baseline` and `v2_cot_fewshot` prompt strategies and structured `reasoning`.

### Task 3: Backend Unit & Integration Tests
- **Files:** `backend/tests/test_ai.py`
- **Deliverable:** Comprehensive mocked tests covering Flow 1, Flow 2, authz (`401`/`403`), missing API key (`503`), invalid option-key mapping, and existing platform tests passing.

### Task 4: Frontend AI Integration
- **Files:** `frontend/src/store/api/aiApi.ts`, `frontend/src/features/tests/TestEditorPage.tsx`, `frontend/src/features/results/ResultDetailPage.tsx`
- **Deliverable:** "Generate with AI" panel + collapsible AI Reasoning in `TestEditorPage`, and "AI Analysis & Reasoning" panel in `ResultDetailPage`.

### Task 5: Golden Dataset & Benchmark Runner
- **Files:** `backend/benchmarks/__init__.py`, `backend/benchmarks/golden_dataset.json`, `backend/benchmarks/run_benchmark.py`
- **Deliverable:** 8 generation + 6 evaluation golden cases, deterministic + LLM-as-a-Judge evaluator comparing `v1_baseline` vs `v2_cot_fewshot`, generating `backend/benchmarks/reports/latest_benchmark.md` and `.json`.

### Task 6: Verification & Live Benchmark Run
- **Deliverable:** All backend & frontend quality checks green, plus an actual benchmark run against Gemini API producing `latest_benchmark.md`.
