from collections.abc import Generator
from pathlib import Path
from typing import Any, TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.dependencies import (
    get_gemini_client,
    get_result_repository,
    get_session_repository,
    get_test_repository,
    get_user_repository,
)
from app.main import app
from app.models.ai import (
    LLMExplainResult,
    LLMGeneratedOption,
    LLMGeneratedQuestion,
    LLMGeneratedTest,
    LLMQuestionExplanation,
)
from app.models.test import QuestionType
from app.repositories.result_repository import ResultRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.test_repository import TestRepository
from app.repositories.user_repository import UserRepository
from app.services.gemini_client import GeminiConfigurationError

T = TypeVar("T", bound=BaseModel)


class FakeGeminiClient:
    """Deterministic in-memory replacement for GeminiClient during unit tests."""

    def __init__(
        self,
        *,
        missing_key: bool = False,
        invalid_keys: bool = False,
    ) -> None:
        self.missing_key = missing_key
        self.invalid_keys = invalid_keys
        self.last_prompt: str = ""

    def generate_structured(
        self,
        prompt: str,
        system_instruction: str,
        response_schema: type[T],
        temperature: float = 0.3,
        model: str | None = None,
        max_retries: int = 2,
    ) -> tuple[T, dict[str, Any]]:
        del system_instruction, temperature, max_retries
        self.last_prompt = prompt

        if self.missing_key:
            raise GeminiConfigurationError("GEMINI_API_KEY is not configured")

        if response_schema is LLMGeneratedTest:
            correct_keys = ["Z"] if self.invalid_keys else ["B"]
            payload = LLMGeneratedTest(
                title="Python Lists Quiz",
                description="Covers list methods and mutability.",
                category="Programming",
                design_rationale="Covers core list operations and common mutability traps.",
                difficulty_justification="Medium difficulty: tests behavior rather than syntax.",
                questions=[
                    LLMGeneratedQuestion(
                        question_text="What does list.sort() return?",
                        question_type=QuestionType.SINGLE_CHOICE,
                        options=[
                            LLMGeneratedOption(key="A", text="A new sorted list"),
                            LLMGeneratedOption(key="B", text="None"),
                            LLMGeneratedOption(key="C", text="A tuple"),
                            LLMGeneratedOption(key="D", text="The length of the list"),
                        ],
                        correct_keys=correct_keys,
                        explanation="list.sort() sorts in-place and returns None.",
                        reasoning="Distractor A targets learners who confuse sort() with sorted().",
                    )
                ],
            )
            return payload, {"model_used": model or "gemini-2.5-flash", "latency_ms": 120}  # type: ignore[return-value]

        if response_schema is LLMExplainResult:
            # Extract question_id from serialized prompt if present
            import json
            import re

            qids = re.findall(r'"question_id":\s*"([^"]+)"', prompt)
            explanations = [
                LLMQuestionExplanation(
                    question_id=qid,
                    explanation="list.sort() mutates the list in-place and returns None.",
                    reasoning="Selecting 'A new sorted list' indicates confusion with sorted().",
                )
                for qid in qids
            ]
            if not explanations:
                explanations = []
            _ = json.dumps({})
            eval_payload = LLMExplainResult(
                overall_summary=(
                    "You understand basic concepts but need to review in-place mutation."
                ),
                reasoning=(
                    "The missed question points to a common confusion between sort() and sorted()."
                ),
                question_explanations=explanations,
                study_recommendations=["Review Python in-place list methods vs built-in sorted()."],
            )
            return eval_payload, {"model_used": model or "gemini-2.5-flash", "latency_ms": 95}  # type: ignore[return-value]

        raise AssertionError(f"Unexpected schema: {response_schema}")


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path: Path) -> Generator[None, None, None]:
    user_repo = UserRepository(tmp_path / "users.json")
    session_repo = SessionRepository(tmp_path / "sessions.json")
    test_repo = TestRepository(tmp_path / "tests.json")
    result_repo = ResultRepository(tmp_path / "results.json")

    app.dependency_overrides[get_user_repository] = lambda: user_repo
    app.dependency_overrides[get_session_repository] = lambda: session_repo
    app.dependency_overrides[get_test_repository] = lambda: test_repo
    app.dependency_overrides[get_result_repository] = lambda: result_repo
    app.dependency_overrides[get_gemini_client] = lambda: FakeGeminiClient()

    yield

    app.dependency_overrides.clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _register_and_login(client: TestClient, username: str, email: str) -> str:
    resp = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": "password123",
            "password_confirm": "password123",
        },
    )
    assert resp.status_code == 201
    return str(resp.json()["access_token"])


def test_generate_test_requires_auth(client: TestClient) -> None:
    resp = client.post("/api/ai/generate-test", json={"topic": "Python lists"})
    assert resp.status_code == 401


def test_generate_test_success_with_reasoning(client: TestClient) -> None:
    token = _register_and_login(client, "author1", "author1@example.com")
    resp = client.post(
        "/api/ai/generate-test",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "topic": "Python lists",
            "question_count": 1,
            "difficulty": "medium",
            "question_types": ["single_choice"],
            "language": "en",
            "prompt_version": "v2_cot_fewshot",
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["draft"]["title"] == "Python Lists Quiz"
    assert len(data["draft"]["questions"]) == 1
    q = data["draft"]["questions"][0]
    option_ids = {opt["id"] for opt in q["options"]}
    assert len(q["correct_answers"]) == 1
    assert q["correct_answers"][0] in option_ids

    assert "mutability" in data["reasoning"]["design_rationale"].lower()
    assert len(data["reasoning"]["per_question_reasoning"]) == 1
    assert data["metadata"]["prompt_version"] == "v2_cot_fewshot"
    assert data["metadata"]["latency_ms"] == 120


def test_generate_test_missing_api_key_returns_503(client: TestClient) -> None:
    app.dependency_overrides[get_gemini_client] = lambda: FakeGeminiClient(missing_key=True)
    token = _register_and_login(client, "author2", "author2@example.com")

    resp = client.post(
        "/api/ai/generate-test",
        headers={"Authorization": f"Bearer {token}"},
        json={"topic": "Python lists"},
    )
    assert resp.status_code == 503


def test_generate_test_invalid_correct_keys_returns_502(client: TestClient) -> None:
    app.dependency_overrides[get_gemini_client] = lambda: FakeGeminiClient(invalid_keys=True)
    token = _register_and_login(client, "author3", "author3@example.com")

    resp = client.post(
        "/api/ai/generate-test",
        headers={"Authorization": f"Bearer {token}"},
        json={"topic": "Python lists"},
    )
    assert resp.status_code == 502


def test_explain_result_workflow_and_permissions(client: TestClient) -> None:
    author_token = _register_and_login(client, "creator", "creator@example.com")
    learner_token = _register_and_login(client, "learner", "learner@example.com")
    stranger_token = _register_and_login(client, "stranger", "stranger@example.com")

    # Create & publish a test
    create_resp = client.post(
        "/api/tests",
        headers={"Authorization": f"Bearer {author_token}"},
        json={
            "title": "Python Basics",
            "description": "Short quiz",
            "category": "Programming",
            "difficulty": "easy",
            "questions": [
                {
                    "question_text": "What does list.sort() return?",
                    "question_type": "single_choice",
                    "options": [
                        {"id": "opt-a", "text": "A new sorted list"},
                        {"id": "opt-b", "text": "None"},
                    ],
                    "correct_answers": ["opt-b"],
                    "explanation": "Sorts in-place.",
                }
            ],
        },
    )
    assert create_resp.status_code == 201
    test_id = create_resp.json()["id"]
    q_id = create_resp.json()["questions"][0]["id"]

    pub_resp = client.post(
        f"/api/tests/{test_id}/publish",
        headers={"Authorization": f"Bearer {author_token}"},
    )
    assert pub_resp.status_code == 200

    # Learner submits wrong answer
    submit_resp = client.post(
        f"/api/tests/{test_id}/submit",
        headers={"Authorization": f"Bearer {learner_token}"},
        json={"answers": [{"question_id": q_id, "selected_option_ids": ["opt-a"]}]},
    )
    assert submit_resp.status_code == 200
    result_id = submit_resp.json()["id"]

    # Stranger cannot explain someone else's result
    forbidden_resp = client.post(
        "/api/ai/explain-result",
        headers={"Authorization": f"Bearer {stranger_token}"},
        json={"result_id": result_id, "language": "en"},
    )
    assert forbidden_resp.status_code == 403

    # Learner can get AI explanation + reasoning
    explain_resp = client.post(
        "/api/ai/explain-result",
        headers={"Authorization": f"Bearer {learner_token}"},
        json={"result_id": result_id, "language": "en", "prompt_version": "v2_cot_fewshot"},
    )
    assert explain_resp.status_code == 200
    body = explain_resp.json()
    assert body["result_id"] == result_id
    assert "mutation" in body["overall_summary"].lower()
    assert "sort()" in body["reasoning"]
    assert len(body["question_explanations"]) == 1
    assert body["question_explanations"][0]["question_id"] == q_id
    assert body["question_explanations"][0]["is_correct"] is False
    assert len(body["study_recommendations"]) >= 1
