"""AI service API endpoints powered by local omlx LLM inference."""
import logging
import tempfile
import os
from pathlib import Path
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user_id
from app.services.ai.llm_client import llm_client
from app.services.ai.prediction import get_predictor
from app.services.ai.extraction import requirement_extractor
from app.services.ai.analysis import quote_analyzer

logger = logging.getLogger(__name__)

router = APIRouter()


# ============================================
# Request/Response Models
# ============================================

class HealthCheckResponse(BaseModel):
    """AI service health check response."""
    status: str
    llm_service_reachable: bool
    available_models: List[str]
    current_model: str


class PredictionRequest(BaseModel):
    """Project size prediction request."""
    project_type: str = Field(..., description="Type of project (e.g., credit_card, digital_wallet)")
    volume_metrics: Dict[str, Any] = Field(default_factory=dict, description="Volume metrics (cards, countries, etc.)")
    features: List[str] = Field(default_factory=list, description="List of required features")
    customizations: List[Dict[str, Any]] = Field(default_factory=list, description="Customization requirements")
    primary_objective: str = Field(default="not specified", description="Primary objective (e.g. new_market, replace_legacy)")
    target_timeline: str = Field(default="not specified", description="Target launch date or timeline")


class ExtractionResponse(BaseModel):
    """Requirement extraction response."""
    features: List[str]
    volume_metrics: Dict[str, Any]
    customizations: List[Dict[str, Any]]
    technical_requirements: List[str]
    compliance_requirements: List[str]
    timeline: Dict[str, Any]
    confidence_score: float


class AnalysisRequest(BaseModel):
    """Quote analysis request."""
    quotation_id: int = Field(..., description="Quotation ID to analyze")
    baseline_id: Optional[int] = Field(None, description="Baseline ID for comparison")


class AnalysisResponse(BaseModel):
    """Quote analysis response."""
    total_price_vs_baseline: str
    variance_percentage: float
    variance_amount: float
    anomalies: List[Dict[str, Any]]
    missing_items: List[str]
    risk_factors: List[Dict[str, Any]]
    strengths: List[str]
    recommendation: str
    justification: str


# ============================================
# Health Check
# ============================================

@router.get("/health", response_model=HealthCheckResponse)
async def ai_health_check():
    """Check if AI services are healthy."""
    healthy = await llm_client.health_check()
    models = await llm_client.list_models()

    return HealthCheckResponse(
        status="healthy" if healthy else "unhealthy",
        llm_service_reachable=healthy,
        available_models=models,
        current_model=llm_client.model,
    )


# ============================================
# Project Size Prediction
# ============================================

@router.post("/predict-size")
async def predict_project_size(
    request: PredictionRequest,
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """Generate project size prediction using AI.

    Analyzes project requirements and provides cost, effort, and duration estimates.
    Uses local omlx LLM inference with rule-based fallback.
    """
    try:
        predictor = get_predictor(db)

        prediction = await predictor.predict(
            project_type=request.project_type,
            volume_metrics=request.volume_metrics,
            features=request.features,
            customizations=request.customizations,
            primary_objective=request.primary_objective,
            target_timeline=request.target_timeline,
        )

        logger.info(f"Prediction generated for user {user_id}, project type: {request.project_type}")
        return prediction

    except Exception as e:
        logger.error(f"Prediction failed: {e}")
        raise HTTPException(status_code=500, detail=f"Prediction failed: {str(e)}")


# ============================================
# Requirement Extraction
# ============================================

@router.post("/extract-requirements", response_model=ExtractionResponse)
async def extract_requirements(
    file: UploadFile = File(...),
    user_id: int = Depends(get_current_user_id),
):
    """Extract requirements from uploaded document.

    Supports PDF, DOCX, XLSX, and TXT files.
    Uses local omlx LLM inference for intelligent extraction.
    """
    temp_file_path = None

    try:
        # Save uploaded file temporarily
        suffix = Path(file.filename).suffix if file.filename else ".txt"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            content = await file.read()
            tmp.write(content)
            temp_file_path = tmp.name

        # Extract requirements
        requirements = await requirement_extractor.extract_from_file(temp_file_path)

        logger.info(f"Requirements extracted for user {user_id}, file: {file.filename}")
        return requirements

    except Exception as e:
        logger.error(f"Requirement extraction failed: {e}")
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")

    finally:
        # Clean up temp file
        if temp_file_path and os.path.exists(temp_file_path):
            try:
                os.unlink(temp_file_path)
            except Exception:
                pass


@router.post("/extract-requirements/text", response_model=ExtractionResponse)
async def extract_requirements_from_text(
    text: str,
    doc_type: str = ".txt",
    user_id: int = Depends(get_current_user_id),
):
    """Extract requirements from text content.

    Alternative to file upload for cases where text is already available.
    """
    try:
        requirements = await requirement_extractor.extract_from_text(text, doc_type)

        logger.info(f"Requirements extracted from text for user {user_id}")
        return requirements

    except Exception as e:
        logger.error(f"Text extraction failed: {e}")
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")


# ============================================
# Quote Analysis
# ============================================

@router.post("/analyze-quote", response_model=AnalysisResponse)
async def analyze_quote(
    request: AnalysisRequest,
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """Analyze vendor quote against baseline.

    Compares supplier quotations against bank's internal baseline to identify:
    - Price anomalies
    - Missing required items
    - Risk factors
    - Overall recommendation

    Uses local omlx LLM inference for intelligent analysis.
    """
    try:
        # For now, use mock data. In production, fetch from database
        # This will be implemented when we create the full database models

        # Mock quote data (replace with DB fetch)
        quote_data = {
            "total_price": 1250000,
            "line_items": [
                {"name": "Card Personalization", "unit_price": 3.50, "quantity": 1000000},
                {"name": "EMV Certification", "unit_price": 100000, "quantity": 1},
            ]
        }

        # Mock baseline data (replace with DB fetch)
        baseline_data = {
            "estimated_total_cost": 1200000,
            "breakdown": {
                "hardware": 300000,
                "software": 500000,
                "customization": 250000,
                "implementation": 150000,
            }
        }

        supplier_name = "Sample Supplier Inc."

        analysis = await quote_analyzer.analyze(
            quote_data=quote_data,
            baseline_data=baseline_data,
            supplier_name=supplier_name,
        )

        logger.info(f"Quote analysis completed for user {user_id}, quotation: {request.quotation_id}")
        return analysis

    except Exception as e:
        logger.error(f"Quote analysis failed: {e}")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


# ============================================
# Direct LLM Chat (for testing/admin)
# ============================================

class ChatRequest(BaseModel):
    """Chat request for direct LLM access."""
    prompt: str = Field(..., description="Prompt for the LLM")
    temperature: Optional[float] = Field(0.2, description="Sampling temperature (0-1)")
    max_tokens: Optional[int] = Field(1000, description="Maximum tokens to generate")


class ChatResponse(BaseModel):
    """Chat response."""
    response: str
    model: str


@router.post("/chat", response_model=ChatResponse)
async def chat_with_llm(
    request: ChatRequest,
    user_id: int = Depends(get_current_user_id),
):
    """Direct chat with LLM for testing and admin purposes.

    This endpoint provides direct access to the LLM for testing prompts
    and administrative tasks.
    """
    try:
        response = await llm_client.generate(
            prompt=request.prompt,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
        )

        logger.info(f"Chat request completed for user {user_id}")
        return ChatResponse(response=response, model="omlx")

    except Exception as e:
        logger.error(f"Chat request failed: {e}")
        raise HTTPException(status_code=500, detail=f"Chat failed: {str(e)}")
