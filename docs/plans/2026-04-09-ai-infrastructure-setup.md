# AI Infrastructure Setup - Local Qwen3.5-9B via Ollama

**Date:** 2026-04-09
**Project:** RFP Pricing Platform - Bank Side Features
**Model:** Qwen3.5-9B (Local via Ollama)

---

## Overview

This document provides the implementation guide for setting up local AI infrastructure using **Ollama** and **Qwen3.5-9B** model to power the bank-side AI features:

1. **Project Size Prediction** - Estimate cost/effort from requirements
2. **Requirement Extraction** - Parse documents for structured data
3. **Quote Analysis** - Detect anomalies and assess vendor proposals

---

## 1. Prerequisites

### 1.1 Install Ollama

```bash
# macOS
curl -fsSL https://ollama.com/install.sh | sh

# Linux
curl -fsSL https://ollama.com/install.sh | sh

# Verify installation
ollama --version
```

### 1.2 Pull Qwen3.5-9B Model

```bash
# Pull the model (will download ~5GB)
ollama pull qwen3.5:9b

# Verify model works
ollama run qwen3.5:9b "Hello, can you help me estimate project costs?"

# Expected response: Qwen3.5 should respond intelligibly
```

### 1.3 Start Ollama Server

```bash
# Start server (runs on port 11434)
ollama serve

# In another terminal, verify it's running
curl http://127.0.0.1:11434/api/tags
```

---

## 2. Backend Implementation

### 2.1 Directory Structure

```
backend/
├── app/
│   ├── services/
│   │   └── ai/
│   │       ├── __init__.py
│   │       ├── base.py              # Base AI service
│   │       ├── ollama_client.py     # Ollama wrapper
│   │       ├── prediction.py        # Project size prediction
│   │       ├── extraction.py        # Requirement extraction
│   │       ├── analysis.py          # Quote analysis
│   │       └── prompts.py           # Prompt templates
│   ├── config/
│   │   └── ai_config.py             # AI configuration
│   └── api/
│       └── ai.py                    # AI endpoints
```

### 2.2 Install Python Dependencies

```bash
cd backend

# Add to requirements.txt
cat >> requirements.txt << 'EOF'
# AI/ML Dependencies
ollama>=0.1.0
langchain>=0.1.0
langchain-community>=0.0.20
pypdf>=3.0.0
python-docx>=0.8.11
openpyxl>=3.0.0
numpy>=1.24.0
pandas>=2.0.0
scikit-learn>=1.3.0
EOF

# Install
pip install -r requirements.txt
```

### 2.3 AI Configuration

```python
# backend/app/config/ai_config.py
from pydantic_settings import BaseSettings

class AISettings(BaseSettings):
    """AI service configuration."""

    # Ollama configuration
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:9b"
    ollama_timeout: int = 60  # seconds

    # AI feature flags
    enable_project_prediction: bool = True
    enable_requirement_extraction: bool = True
    enable_quote_analysis: bool = True

    # Model parameters
    temperature: float = 0.2  # Lower for more deterministic output
    max_tokens: int = 2000
    num_ctx: int = 4096  # Context window

    # Fallback to rule-based if LLM fails
    fallback_to_rules: bool = True

    class Config:
        env_file = ".env"
        case_sensitive = False

# Singleton instance
ai_settings = AISettings()
```

### 2.4 Ollama Client Wrapper

```python
# backend/app/services/ai/ollama_client.py
import asyncio
import json
from typing import Dict, Any, Optional
import httpx
from app.config.ai_config import ai_settings

class OllamaClient:
    """Wrapper for Ollama API client."""

    def __init__(self):
        self.base_url = ai_settings.ollama_base_url
        self.model = ai_settings.ollama_model
        self.timeout = ai_settings.ollama_timeout

    async def generate(
        self,
        prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        format: Optional[str] = None,  # "json" for JSON output
    ) -> str:
        """Generate text from Ollama model.

        Args:
            prompt: The input prompt
            temperature: Sampling temperature (0-1)
            max_tokens: Maximum tokens to generate
            format: Response format ("json" for JSON mode)

        Returns:
            Generated text response
        """
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature or ai_settings.temperature,
                "num_predict": max_tokens or ai_settings.max_tokens,
                "num_ctx": ai_settings.num_ctx,
            }
        }

        if format == "json":
            payload["format"] = "json"

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                return data.get("response", "")
        except httpx.TimeoutException:
            raise Exception(f"Ollama request timed out after {self.timeout}s")
        except httpx.HTTPError as e:
            raise Exception(f"Ollama request failed: {e}")

    async def generate_json(
        self,
        prompt: str,
        schema: Dict[str, Any],
        temperature: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Generate JSON output from Ollama model.

        Args:
            prompt: The input prompt
            schema: JSON schema for validation (embedded in prompt)
            temperature: Sampling temperature

        Returns:
            Parsed JSON dictionary
        """
        # Add JSON formatting instructions to prompt
        formatted_prompt = f"""{prompt}

IMPORTANT: Respond ONLY with valid JSON. Do not include any explanatory text before or after the JSON.
"""
        response_text = await self.generate(formatted_prompt, temperature=temperature, format="json")

        try:
            return json.loads(response_text)
        except json.JSONDecodeError:
            # Fallback: try to extract JSON from response
            import re
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(0))
            raise ValueError(f"Failed to parse JSON from response: {response_text}")

    async def chat(
        self,
        messages: list[Dict[str, str]],
        temperature: Optional[float] = None,
    ) -> str:
        """Chat completion with message history.

        Args:
            messages: List of {"role": "user|assistant", "content": "..."}
            temperature: Sampling temperature

        Returns:
            Assistant's response
        """
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature or ai_settings.temperature,
            }
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                return data.get("message", {}).get("content", "")
        except Exception as e:
            raise Exception(f"Ollama chat failed: {e}")

    async def health_check(self) -> bool:
        """Check if Ollama service is healthy."""
        try:
            url = f"{self.base_url}/api/tags"
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(url)
                return response.status_code == 200
        except Exception:
            return False

    async def list_models(self) -> list[str]:
        """List available models."""
        try:
            url = f"{self.base_url}/api/tags"
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(url)
                response.raise_for_status()
                data = response.json()
                return [m["name"] for m in data.get("models", [])]
        except Exception:
            return []

# Singleton instance
ollama_client = OllamaClient()
```

### 2.5 Prompt Templates

```python
# backend/app/services/ai/prompts.py

# ============================================
# PROJECT SIZE PREDICTION PROMPTS
# ============================================

PROJECT_PREDICTION_SYSTEM = """You are an expert estimator for banking technology projects.
You analyze project requirements and provide cost, effort, and duration estimates based on:
- Industry standards for similar projects
- Historical project data
- Complexity factors
- Volume metrics

Respond ONLY with valid JSON."""

PROJECT_PREDICTION_PROMPT = """Estimate the cost and effort for the following banking project:

PROJECT TYPE: {project_type}

VOLUME METRICS:
- Cards/Accounts: {volume_cards}
- Countries: {volume_countries}
- Transactions per day: {volume_transactions}

FEATURE REQUIREMENTS:
{features}

CUSTOMIZATIONS:
{customizations}

HISTORICAL REFERENCE (similar projects):
{comparable_projects}

Provide your estimate in this JSON format:
{{
  "estimated_cost": <total cost in USD>,
  "effort_hours": <total effort hours>,
  "duration_weeks": <estimated duration in weeks>,
  "confidence_level": <"high"|"medium"|"low">,
  "breakdown": {{
    "hardware": <cost>,
    "software": <cost>,
    "customization": <cost>,
    "implementation": <cost>,
    "other": <cost>
  }},
  "key_risk_factors": [<list of risk factors>],
  "assumptions": [<list of assumptions>]
}}"""

# ============================================
# REQUIREMENT EXTRACTION PROMPTS
# ============================================

EXTRACTION_SYSTEM = """You are an expert at extracting structured requirements from banking RFP documents.
You identify:
- Product features (loyalty programs, mobile apps, etc.)
- Volume metrics (cards, accounts, countries)
- Customization requirements
- Technical specifications
- Compliance requirements

Respond ONLY with valid JSON."""

EXTRACTION_PROMPT = """Extract structured requirements from the following document content:

DOCUMENT TYPE: {doc_type}
CONTENT:
{content}

Extract the following information in JSON format:
{{
  "features": [<list of feature names>],
  "volume_metrics": {{
    "cards": <number or null>,
    "accounts": <number or null>,
    "countries": <number or null>,
    "languages": <number or null>,
    "transactions_per_day": <number or null>
  }},
  "customizations": [
    {{
      "type": <customization type>,
      "complexity": <"low"|"medium"|"high">,
      "description": <brief description>
    }}
  ],
  "technical_requirements": [<list of technical specs>],
  "compliance_requirements": [<list of compliance items>],
  "timeline": {{
    "target_launch_date": <date or null>,
    "phases": [<list of phases if mentioned>]
  }},
  "confidence_score": <0.0 to 1.0>
}}"""

# ============================================
# QUOTE ANALYSIS PROMPTS
# ============================================

ANALYSIS_SYSTEM = """You are an expert at analyzing vendor quotations for banking projects.
You compare supplier proposals against bank baselines to identify:
- Price anomalies (unusual pricing)
- Missing required items
- Risk factors
- Value assessment

Respond ONLY with valid JSON."""

ANALYSIS_PROMPT = """Analyze the following vendor quotation against the bank's baseline:

BANK BASELINE:
Total Cost: ${baseline_total}
Breakdown: {baseline_breakdown}
Required Items: {baseline_items}

VENDOR QUOTATION:
Supplier: {supplier_name}
Total Cost: ${quote_total}
Line Items:
{quote_items}

COMPARABLE MARKET RATES:
{market_rates}

Provide your analysis in JSON format:
{{
  "total_price_vs_baseline": <"below"|"within_range"|"above">,
  "variance_percentage": <percentage as number>,
  "variance_amount": <USD amount>,
  "anomalies": [
    {{
      "item": <item name>,
      "issue": <"significantly_above_market"|"significantly_below_market"|"missing_comparable">,
      "baseline_price": <price or null>,
      "quoted_price": <price or null>,
      "variance_pct": <percentage>,
      "severity": <"low"|"medium"|"high">,
      "explanation": <brief explanation>
    }}
  ],
  "missing_items": [<items required but not quoted>],
  "risk_factors": [
    {{
      "type": <risk type>,
      "severity": <"low"|"medium"|"high">,
      "description": <description>
    }}
  ],
  "strengths": [<positive aspects of quote>],
  "recommendation": <"recommended"|"conditional"|"not_recommended">,
  "justification": <brief justification>
}}"""
```

### 2.6 AI Service Implementations

```python
# backend/app/services/ai/prediction.py
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from app.services.ai.ollama_client import ollama_client
from app.services.ai.prompts import PROJECT_PREDICTION_PROMPT
from app.models import Project, ProjectBenchmark

class ProjectSizePredictor:
    """Predict project cost and effort using local LLM."""

    def __init__(self, db: Session):
        self.db = db

    async def predict(
        self,
        project_type: str,
        volume_metrics: Dict[str, Any],
        features: List[str],
        customizations: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Generate project size prediction.

        Args:
            project_type: Type of project (credit_card, digital_wallet, etc.)
            volume_metrics: Dict with cards, countries, transactions
            features: List of required features
            customizations: List of customization requirements

        Returns:
            Prediction dict with cost, effort, duration, breakdown
        """
        # Find comparable historical projects
        comparable = await self._find_comparable_projects(
            project_type, volume_metrics
        )

        # Build prompt
        comparable_text = self._format_comparable(comparable)
        features_text = "\n".join(f"- {f}" for f in features)
        customizations_text = "\n".join(
            f"- {c['type']} (complexity: {c.get('complexity', 'medium')})"
            for c in customizations
        )

        prompt = PROJECT_PREDICTION_PROMPT.format(
            project_type=project_type,
            volume_cards=volume_metrics.get("cards", "not specified"),
            volume_countries=volume_metrics.get("countries", "not specified"),
            volume_transactions=volume_metrics.get("transactions", "not specified"),
            features=features_text or "None specified",
            customizations=customizations_text or "None specified",
            comparable_projects=comparable_text,
        )

        # Call Ollama
        try:
            prediction = await ollama_client.generate_json(
                prompt=prompt,
                temperature=0.2,  # Low temp for consistent estimates
            )
            return prediction
        except Exception as e:
            # Fallback to rule-based
            return await self._rule_based_prediction(
                project_type, volume_metrics, features, customizations
            )

    async def _find_comparable_projects(
        self,
        project_type: str,
        volume_metrics: Dict[str, Any],
        limit: int = 3,
    ) -> List[ProjectBenchmark]:
        """Find similar historical projects."""
        # Simple matching by project type
        # Can be enhanced with vector similarity
        benchmarks = self.db.query(ProjectBenchmark).filter(
            ProjectBenchmark.project_type == project_type
        ).order_by(
            ProjectBenchmark.created_at.desc()
        ).limit(limit).all()

        return benchmarks

    def _format_comparable(self, benchmarks: List[ProjectBenchmark]) -> str:
        """Format comparable projects for prompt."""
        if not benchmarks:
            return "No comparable projects found."

        lines = []
        for i, b in enumerate(benchmarks, 1):
            lines.append(f"""
{i]. Project Type: {b.project_type}
   Scale: {b.volume_scale}
   Cost Range: {b.cost_range}
   Duration: {b.duration_weeks} weeks
   Outcome: {b.outcome}
""")
        return "\n".join(lines)

    async def _rule_based_prediction(
        self,
        project_type: str,
        volume_metrics: Dict[str, Any],
        features: List[str],
        customizations: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Fallback rule-based prediction."""
        # Base costs per project type (from industry averages)
        base_costs = {
            "credit_card": 500000,
            "digital_wallet": 750000,
            "payment_gateway": 400000,
            "mobile_banking": 600000,
        }

        base = base_costs.get(project_type, 500000)

        # Volume multipliers
        cards = volume_metrics.get("cards", 0)
        if cards > 1000000:
            volume_multiplier = 2.0
        elif cards > 500000:
            volume_multiplier = 1.5
        elif cards > 100000:
            volume_multiplier = 1.0
        else:
            volume_multiplier = 0.7

        # Feature multiplier
        feature_multiplier = 1.0 + (len(features) * 0.1)

        # Customization cost
        customization_cost = sum(
            50000 if c.get("complexity") == "high" else 25000
            for c in customizations
        )

        estimated_cost = (base * volume_multiplier * feature_multiplier) + customization_cost

        return {
            "estimated_cost": estimated_cost,
            "effort_hours": int(estimated_cost / 150),  # $150/hr assumption
            "duration_weeks": max(12, int(estimated_cost / 50000)),  # Rough estimate
            "confidence_level": "low",
            "breakdown": {
                "hardware": estimated_cost * 0.3,
                "software": estimated_cost * 0.4,
                "customization": customization_cost,
                "implementation": estimated_cost * 0.2,
                "other": estimated_cost * 0.1,
            },
            "key_risk_factors": ["Using rule-based fallback - low accuracy"],
            "assumptions": ["Industry average costs", "$150/hour rate"],
        }

# Singleton factory
def get_predictor(db: Session) -> ProjectSizePredictor:
    return ProjectSizePredictor(db)
```

```python
# backend/app/services/ai/extraction.py
from typing import Dict, Any, List
from pathlib import Path
from app.services.ai.ollama_client import ollama_client
from app.services.ai.prompts import EXTRACTION_PROMPT

class RequirementExtractor:
    """Extract requirements from documents using local LLM."""

    async def extract_from_file(self, file_path: str) -> Dict[str, Any]:
        """Extract requirements from a document file.

        Args:
            file_path: Path to the document (PDF, DOCX, TXT)

        Returns:
            Structured requirements dict
        """
        # Read file content
        content = await self._read_file(file_path)
        doc_type = Path(file_path).suffix.lower()

        # Build prompt
        prompt = EXTRACTION_PROMPT.format(
            doc_type=doc_type,
            content=content[:8000],  # Limit content length
        )

        # Call Ollama
        try:
            result = await ollama_client.generate_json(
                prompt=prompt,
                temperature=0.1,  # Very low temp for extraction
            )
            return result
        except Exception as e:
            # Return empty structure
            return {
                "features": [],
                "volume_metrics": {},
                "customizations": [],
                "technical_requirements": [],
                "compliance_requirements": [],
                "timeline": {},
                "confidence_score": 0.0,
                "error": str(e),
            }

    async def _read_file(self, file_path: str) -> str:
        """Read file content based on type."""
        suffix = Path(file_path).suffix.lower()

        if suffix == ".pdf":
            from langchain_community.document_loaders import PyPDFLoader
            loader = PyPDFLoader(file_path)
            docs = loader.load()
            return "\n".join(d.page_content for d in docs)

        elif suffix == ".docx":
            from langchain_community.document_loaders import Docx2txtLoader
            loader = Docx2txtLoader(file_path)
            docs = loader.load()
            return "\n".join(d.page_content for d in docs)

        elif suffix == ".xlsx":
            from langchain_community.document_loaders import UnstructuredExcelLoader
            loader = UnstructuredExcelLoader(file_path)
            docs = loader.load()
            return "\n".join(d.page_content for d in docs)

        elif suffix == ".txt":
            with open(file_path, "r") as f:
                return f.read()

        else:
            raise ValueError(f"Unsupported file type: {suffix}")

# Singleton instance
requirement_extractor = RequirementExtractor()
```

```python
# backend/app/services/ai/analysis.py
from typing import Dict, Any, List
from app.services.ai.ollama_client import ollama_client
from app.services.ai.prompts import ANALYSIS_PROMPT

class QuoteAnalyzer:
    """Analyze vendor quotes using local LLM."""

    async def analyze(
        self,
        quote_data: Dict[str, Any],
        baseline_data: Dict[str, Any],
        supplier_name: str,
    ) -> Dict[str, Any]:
        """Analyze vendor quote against baseline.

        Args:
            quote_data: Supplier quotation data
            baseline_data: Bank's internal baseline
            supplier_name: Name of supplier

        Returns:
            Analysis dict with anomalies, risks, recommendation
        """
        # Format data for prompt
        baseline_items = "\n".join(
            f"- {item.get('name', 'unknown')}: ${item.get('unit_price', 0)}"
            for item in baseline_data.get("breakdown", {}).get("items", [])
        )

        quote_items = "\n".join(
            f"- {item.get('name', 'unknown')}: ${item.get('unit_price', 0)} x {item.get('quantity', 1)}"
            for item in quote_data.get("line_items", [])
        )

        market_rates = self._get_market_rates(baseline_data)

        prompt = ANALYSIS_PROMPT.format(
            baseline_total=baseline_data.get("estimated_total_cost", 0),
            baseline_breakdown=baseline_data.get("breakdown", {}),
            baseline_items=baseline_items,
            supplier_name=supplier_name,
            quote_total=quote_data.get("total_price", 0),
            quote_items=quote_items,
            market_rates=market_rates,
        )

        # Call Ollama
        try:
            analysis = await ollama_client.generate_json(
                prompt=prompt,
                temperature=0.2,
            )
            return analysis
        except Exception as e:
            # Fallback to rule-based
            return self._rule_based_analysis(quote_data, baseline_data)

    def _get_market_rates(self, baseline: Dict[str, Any]) -> str:
        """Get market rate references."""
        # Can be enhanced with actual benchmark data
        return "Market rates based on industry averages"

    def _rule_based_analysis(
        self,
        quote_data: Dict[str, Any],
        baseline_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Fallback rule-based analysis."""
        quote_total = quote_data.get("total_price", 0)
        baseline_total = baseline_data.get("estimated_total_cost", 0)

        variance = baseline_total - quote_total
        variance_pct = (variance / baseline_total * 100) if baseline_total > 0 else 0

        if variance_pct < -10:
            vs_baseline = "above"
            recommendation = "conditional"
        elif variance_pct > 10:
            vs_baseline = "below"
            recommendation = "recommended"
        else:
            vs_baseline = "within_range"
            recommendation = "recommended"

        return {
            "total_price_vs_baseline": vs_baseline,
            "variance_percentage": abs(variance_pct),
            "variance_amount": abs(variance),
            "anomalies": [],
            "missing_items": [],
            "risk_factors": [
                {
                    "type": "rule_based_analysis",
                    "severity": "low",
                    "description": "Using rule-based fallback - limited analysis",
                }
            ],
            "strengths": [],
            "recommendation": recommendation,
            "justification": "Based on cost variance from baseline",
        }

# Singleton instance
quote_analyzer = QuoteAnalyzer()
```

### 2.7 AI API Endpoints

```python
# backend/app/api/ai.py
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import get_current_user_id
from app.services.ai.prediction import get_predictor
from app.services.ai.extraction import requirement_extractor
from app.services.ai.analysis import quote_analyzer
from app.services.ai.ollama_client import ollama_client
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

router = APIRouter()

# ============================================
# Request/Response Models
# ============================================

class PredictionRequest(BaseModel):
    project_type: str
    volume_metrics: Dict[str, Any]
    features: List[str]
    customizations: List[Dict[str, Any]]

class ExtractionRequest(BaseModel):
    document_id: int

class AnalysisRequest(BaseModel):
    quotation_id: int
    baseline_id: int

# ============================================
# Health Check
# ============================================

@router.get("/health")
async def ai_health_check():
    """Check if AI services are healthy."""
    healthy = await ollama_client.health_check()
    models = await ollama_client.list_models()

    return {
        "status": "healthy" if healthy else "unhealthy",
        "ollama_reachable": healthy,
        "available_models": models,
        "current_model": "qwen3.5:9b",
    }

# ============================================
# Project Size Prediction
# ============================================

@router.post("/predict-size")
async def predict_project_size(
    request: PredictionRequest,
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """Generate project size prediction using AI."""
    predictor = get_predictor(db)

    try:
        prediction = await predictor.predict(
            project_type=request.project_type,
            volume_metrics=request.volume_metrics,
            features=request.features,
            customizations=request.customizations,
        )
        return prediction
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ============================================
# Requirement Extraction
# ============================================

@router.post("/extract-requirements")
async def extract_requirements(
    file: UploadFile = File(...),
    user_id: int = Depends(get_current_user_id),
):
    """Extract requirements from uploaded document."""
    # Save file temporarily
    import tempfile
    with tempfile.NamedTemporaryFile(delete=False, suffix=file.filename) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        requirements = await requirement_extractor.extract_from_file(tmp_path)
        return requirements
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        import os
        os.unlink(tmp_path)

# ============================================
# Quote Analysis
# ============================================

@router.post("/analyze-quote")
async def analyze_quote(
    request: AnalysisRequest,
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """Analyze vendor quote against baseline."""
    # Fetch quote and baseline from DB
    # ... implementation ...

    try:
        analysis = await quote_analyzer.analyze(
            quote_data=quote_data,
            baseline_data=baseline_data,
            supplier_name=supplier_name,
        )
        return analysis
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

### 2.8 Register AI Router

```python
# backend/app/main.py
# Add to imports
from .api import ai

# Register router
app.include_router(ai.router, prefix="/api/v1/ai", tags=["AI Services"])
```

---

## 3. Testing

### 3.1 Test Ollama Connection

```bash
# backend/tests/test_ai_infrastructure.py
import pytest
from app.services.ai.ollama_client import ollama_client

@pytest.mark.asyncio
async def test_ollama_health_check():
    """Test Ollama service is reachable."""
    healthy = await ollama_client.health_check()
    assert healthy is True

@pytest.mark.asyncio
async def test_ollama_list_models():
    """Test listing available models."""
    models = await ollama_client.list_models()
    assert "qwen3.5:9b" in models

@pytest.mark.asyncio
async def test_ollama_generate():
    """Test basic text generation."""
    response = await ollama_client.generate(
        prompt="What is 2+2? Reply with just the number.",
        temperature=0.0,
    )
    assert "4" in response

@pytest.mark.asyncio
async def test_ollama_generate_json():
    """Test JSON generation."""
    response = await ollama_client.generate_json(
        prompt='Return JSON with key "test" and value "success"',
        schema={},
    )
    assert response.get("test") == "success"
```

### 3.2 Test AI Services

```bash
# backend/tests/test_ai_services.py
import pytest
from app.services.ai.prediction import ProjectSizePredictor

@pytest.mark.asyncio
async def test_project_prediction(db_session):
    """Test project size prediction."""
    predictor = ProjectSizePredictor(db_session)

    prediction = await predictor.predict(
        project_type="credit_card",
        volume_metrics={"cards": 1000000, "countries": 5},
        features=["loyalty_program", "contactless"],
        customizations=[{"type": "loyalty", "complexity": "high"}],
    )

    assert "estimated_cost" in prediction
    assert "effort_hours" in prediction
    assert prediction["estimated_cost"] > 0
```

---

## 4. Running the Services

### 4.1 Start Ollama

```bash
# Terminal 1: Start Ollama server
ollama serve

# Terminal 2: Verify
curl http://127.0.0.1:11434/api/tags
```

### 4.2 Start Backend

```bash
cd backend

# Set environment
export OLLAMA_BASE_URL="http://127.0.0.1:11434"
export OLLAMA_MODEL="qwen3.5:9b"

# Start server
uvicorn app.main:app --reload --port 8000
```

### 4.3 Test Endpoints

```bash
# Health check
curl http://localhost:8000/api/v1/ai/health

# Project prediction
curl -X POST http://localhost:8000/api/v1/ai/predict-size \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{
    "project_type": "credit_card",
    "volume_metrics": {"cards": 1000000, "countries": 5},
    "features": ["loyalty_program", "mobile_app"],
    "customizations": [{"type": "loyalty", "complexity": "high"}]
  }'
```

---

## 5. Performance Considerations

### 5.1 Model Caching

Qwen3.5-9B runs locally but has latency (~2-5 seconds per request). Consider:

1. **Cache predictions** - Store results in database
2. **Async processing** - Use background tasks for long predictions
3. **Streaming** - Stream responses for better UX

### 5.2 Resource Limits

```python
# Add to ai_config.py
max_concurrent_requests: int = 3  # Limit concurrent LLM calls
request_queue_size: int = 10       # Queue size
```

### 5.3 Fallback Strategy

```python
# If Ollama is down or slow, fall back to rule-based
try:
    prediction = await llm_predict(...)
except TimeoutError:
    prediction = rule_based_predict(...)
```

---

## 6. Monitoring

### 6.1 Log AI Requests

```python
# Track: request type, latency, success rate, token usage
# Use for optimizing prompts and detecting issues
```

### 6.2 Model Performance

```python
# Compare AI predictions vs actual outcomes
# Track accuracy over time
# Retrain/fine-tune based on feedback
```

---

## 7. Next Steps

1. ✅ Install Ollama and pull Qwen3.5-9B model
2. ✅ Implement AI service layer
3. ✅ Create API endpoints
4. ⏳ Implement bank-side features using AI services
5. ⏳ Test with real RFP documents
6. ⏳ Fine-tune prompts based on results
7. ⏳ Add monitoring and logging
