from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_ai_service, get_current_user
from app.models.ai import (
    ExplainResultRequest,
    ExplainResultResponse,
    GenerateTestRequest,
    GenerateTestResponse,
)
from app.models.user import UserInDb
from app.services.ai_service import AIService
from app.services.gemini_client import GeminiConfigurationError

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/generate-test", response_model=GenerateTestResponse)
def generate_test(
    payload: GenerateTestRequest,
    _current_user: UserInDb = Depends(get_current_user),
    ai_service: AIService = Depends(get_ai_service),
) -> GenerateTestResponse:
    try:
        return ai_service.generate_test(payload)
    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI generation failed: {exc}",
        ) from exc


@router.post("/explain-result", response_model=ExplainResultResponse)
def explain_result(
    payload: ExplainResultRequest,
    current_user: UserInDb = Depends(get_current_user),
    ai_service: AIService = Depends(get_ai_service),
) -> ExplainResultResponse:
    try:
        return ai_service.explain_result(payload, current_user)
    except HTTPException:
        raise
    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI evaluation failed: {exc}",
        ) from exc
