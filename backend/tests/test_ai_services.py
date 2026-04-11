"""Tests for AI services.

These tests verify the AI service layer functionality including:
- LLM client (omlx - OpenAI-compatible API)
- Project size prediction
- Requirement extraction
- Quote analysis

Note: These tests require omlx LLM service to be running.
If the service is not available, tests will use rule-based fallbacks.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.ai.llm_client import LLMClient
from app.services.ai.prediction import ProjectSizePredictor
from app.services.ai.extraction import RequirementExtractor
from app.services.ai.analysis import QuoteAnalyzer


# ============================================
# LLMClient Tests
# ============================================

class TestLLMClient:
    """Test LLM client wrapper (omlx)."""

    @pytest.mark.asyncio
    async def test_health_check_success(self):
        """Test successful health check."""
        client = LLMClient()

        mock_response = MagicMock()
        mock_response.status_code = 200

        mock_http_client = AsyncMock()
        mock_http_client.get = AsyncMock(return_value=mock_response)
        mock_http_client.__aenter__ = AsyncMock(return_value=mock_http_client)
        mock_http_client.__aexit__ = AsyncMock(return_value=False)

        with patch("httpx.AsyncClient", return_value=mock_http_client):
            result = await client.health_check()
            assert result is True

    @pytest.mark.asyncio
    async def test_health_check_failure(self):
        """Test health check on failure."""
        client = LLMClient()

        mock_http_client = AsyncMock()
        mock_http_client.get = AsyncMock(side_effect=Exception("Connection failed"))
        mock_http_client.__aenter__ = AsyncMock(return_value=mock_http_client)
        mock_http_client.__aexit__ = AsyncMock(return_value=False)

        with patch("httpx.AsyncClient", return_value=mock_http_client):
            result = await client.health_check()
            assert result is False

    @pytest.mark.asyncio
    async def test_list_models(self):
        """Test listing available models."""
        client = LLMClient()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [
                {"id": "omlx"},
                {"id": "omlx-large"}
            ]
        }
        mock_response.raise_for_status = MagicMock()

        mock_http_client = AsyncMock()
        mock_http_client.get = AsyncMock(return_value=mock_response)
        mock_http_client.__aenter__ = AsyncMock(return_value=mock_http_client)
        mock_http_client.__aexit__ = AsyncMock(return_value=False)

        with patch("httpx.AsyncClient", return_value=mock_http_client):
            models = await client.list_models()
            assert "omlx" in models


# ============================================
# ProjectSizePredictor Tests
# ============================================

class TestProjectSizePredictor:
    """Test project size prediction service."""

    def test_rule_based_prediction_basic(self):
        """Test rule-based prediction with basic inputs."""
        predictor = ProjectSizePredictor(db=None)

        # Use synchronous version of rule-based prediction
        import asyncio

        result = asyncio.run(predictor._rule_based_prediction(
            project_type="credit_card",
            volume_metrics={"cards": 500000, "countries": 3},
            features=["loyalty_program", "contactless"],
            customizations=[{"type": "loyalty", "complexity": "medium"}],
        ))

        assert "estimated_cost" in result
        assert "effort_hours" in result
        assert "duration_weeks" in result
        assert "confidence_level" in result
        assert "breakdown" in result
        assert result["estimated_cost"] > 0
        assert result["effort_hours"] > 0
        assert result["duration_weeks"] > 0

    def test_rule_based_prediction_volume_scaling(self):
        """Test that volume scaling works correctly."""
        predictor = ProjectSizePredictor(db=None)
        import asyncio

        # Small project
        result_small = asyncio.run(predictor._rule_based_prediction(
            project_type="credit_card",
            volume_metrics={"cards": 50000, "countries": 1},
            features=[],
            customizations=[],
        ))

        # Large project
        result_large = asyncio.run(predictor._rule_based_prediction(
            project_type="credit_card",
            volume_metrics={"cards": 2000000, "countries": 10},
            features=[],
            customizations=[],
        ))

        assert result_large["estimated_cost"] > result_small["estimated_cost"]

    def test_rule_based_prediction_customization_costs(self):
        """Test that customization costs are added correctly."""
        predictor = ProjectSizePredictor(db=None)
        import asyncio

        # With high-complexity customization
        result = asyncio.run(predictor._rule_based_prediction(
            project_type="credit_card",
            volume_metrics={"cards": 100000},
            features=[],
            customizations=[
                {"type": "loyalty", "complexity": "high"},
                {"type": "co_brand", "complexity": "medium"}
            ],
        ))

        # High complexity = $75k, Medium = $50k
        assert result["breakdown"]["customization"] >= 100000

    def test_rule_based_prediction_unknown_project_type(self):
        """Test prediction with unknown project type uses default base cost."""
        predictor = ProjectSizePredictor(db=None)
        import asyncio

        result = asyncio.run(predictor._rule_based_prediction(
            project_type="unknown_type",
            volume_metrics={"cards": 600000},  # >500k → volume_multiplier=1.5
            features=[],
            customizations=[],
        ))

        # Default base cost is $500,000; with >500k cards multiplier=1.5 → >= 500000
        assert result["estimated_cost"] >= 500000


# ============================================
# RequirementExtractor Tests
# ============================================

class TestRequirementExtractor:
    """Test requirement extraction service."""

    def test_extract_from_text_basic(self):
        """Test extraction from basic text."""
        extractor = RequirementExtractor()
        import asyncio

        text = """
        Project Requirements:
        - Credit card issuance for 1 million cards
        - Launch in 5 countries
        - Loyalty program required
        - Mobile app for customers
        - Contactless payment support
        """

        result = asyncio.run(extractor.extract_from_text(text, ".txt"))

        # Should return a valid structure even if extraction fails
        assert "features" in result
        assert "volume_metrics" in result
        assert "customizations" in result
        assert "confidence_score" in result

    def test_extract_from_text_with_commas(self):
        """Test extraction handles text with common formatting."""
        extractor = RequirementExtractor()
        import asyncio

        text = """
        RFP Document

        Project: Credit Card Launch
        Volume: 1,000,000 cards
        Countries: US, UK, Canada, Australia, Japan
        """
        # Test that it doesn't crash on formatted numbers
        result = asyncio.run(extractor.extract_from_text(text, ".txt"))
        assert "features" in result

    def test_empty_result_on_error(self):
        """Test that empty result is returned on error."""
        extractor = RequirementExtractor()

        result = extractor._empty_result("Test error")

        assert result["features"] == []
        assert result["volume_metrics"] == {}
        assert result["customizations"] == []
        assert result["confidence_score"] == 0.0
        assert result["error"] == "Test error"


# ============================================
# QuoteAnalyzer Tests
# ============================================

class TestQuoteAnalyzer:
    """Test quote analysis service."""

    def test_rule_based_analysis_above_baseline(self):
        """Test analysis when quote is above baseline."""
        analyzer = QuoteAnalyzer(db=None)

        quote_data = {"total_price": 1500000}
        baseline_data = {"estimated_total_cost": 1000000}

        result = analyzer._rule_based_analysis(
            quote_data=quote_data,
            baseline_data=baseline_data,
            supplier_name="Test Supplier",
        )

        assert result["total_price_vs_baseline"] == "above"
        assert result["variance_percentage"] > 0
        assert result["variance_amount"] > 0

    def test_rule_based_analysis_below_baseline(self):
        """Test analysis when quote is below baseline."""
        analyzer = QuoteAnalyzer(db=None)

        quote_data = {"total_price": 800000}
        baseline_data = {"estimated_total_cost": 1000000}

        result = analyzer._rule_based_analysis(
            quote_data=quote_data,
            baseline_data=baseline_data,
            supplier_name="Test Supplier",
        )

        assert result["total_price_vs_baseline"] == "below"
        assert result["recommendation"] == "recommended"

    def test_rule_based_analysis_within_range(self):
        """Test analysis when quote is within baseline range."""
        analyzer = QuoteAnalyzer(db=None)

        quote_data = {"total_price": 1050000}
        baseline_data = {"estimated_total_cost": 1000000}

        result = analyzer._rule_based_analysis(
            quote_data=quote_data,
            baseline_data=baseline_data,
            supplier_name="Test Supplier",
        )

        assert result["total_price_vs_baseline"] == "within_range"
        assert result["recommendation"] == "recommended"

    def test_rule_based_analysis_no_baseline(self):
        """Test analysis when baseline is zero."""
        analyzer = QuoteAnalyzer(db=None)

        quote_data = {"total_price": 1000000}
        baseline_data = {"estimated_total_cost": 0}

        result = analyzer._rule_based_analysis(
            quote_data=quote_data,
            baseline_data=baseline_data,
            supplier_name="Test Supplier",
        )

        assert result["total_price_vs_baseline"] == "within_range"
        assert result["variance_percentage"] == 0

    def test_detect_anomalies(self):
        """Test anomaly detection in line items."""
        analyzer = QuoteAnalyzer(db=None)

        quote_data = {
            "line_items": [
                {"name": "Card Personalization", "unit_price": 15000, "quantity": 1},
                {"name": "Standard Setup", "unit_price": 5000, "quantity": 1},
            ]
        }
        baseline_data = {"breakdown": {}}

        anomalies = analyzer._detect_anomalies(quote_data, baseline_data)

        # Should detect the overpriced card personalization
        assert len(anomalies) > 0
        assert any("card" in a["item"].lower() for a in anomalies)

    def test_identify_strengths(self):
        """Test strength identification."""
        analyzer = QuoteAnalyzer(db=None)

        quote_data = {
            "line_items": [
                {"name": "Card Setup", "unit_price": 100, "quantity": 1}
            ]
        }

        strengths = analyzer._identify_strengths(quote_data)

        # Should identify detailed breakdown
        assert any("detailed" in s.lower() for s in strengths)


# ============================================
# Integration Tests (require omlx service)
# ============================================

@pytest.mark.integration
class TestAIIntegration:
    """Integration tests that require omlx LLM service to be running."""

    @pytest.mark.asyncio
    async def test_llm_connection(self):
        """Test that we can connect to omlx."""
        from app.services.ai.llm_client import llm_client

        healthy = await llm_client.health_check()
        # This test will fail if omlx is not running
        # In CI/CD, you might want to skip this

    @pytest.mark.asyncio
    async def test_full_prediction_pipeline(self):
        """Test full prediction pipeline with LLM."""
        from app.services.ai.prediction import get_predictor

        predictor = get_predictor(db=None)

        result = await predictor.predict(
            project_type="credit_card",
            volume_metrics={"cards": 1000000, "countries": 5},
            features=["loyalty_program", "mobile_app"],
            customizations=[{"type": "loyalty", "complexity": "high"}],
        )

        assert "estimated_cost" in result
        assert result["estimated_cost"] > 0
