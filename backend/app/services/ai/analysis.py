"""Quote analysis service using local LLM."""
import logging
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.services.ai.llm_client import llm_client
from app.services.ai.prompts import get_analysis_prompt
from app.config.ai_config import ai_settings

logger = logging.getLogger(__name__)


class QuoteAnalyzer:
    """Analyze vendor quotes using local LLM with rule-based fallback."""

    def __init__(self, db: Optional[Session] = None):
        self.db = db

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
        if not ai_settings.enable_quote_analysis:
            return self._rule_based_analysis(quote_data, baseline_data, supplier_name)

        # Format data for prompt
        baseline_items = self._format_baseline_items(baseline_data)
        quote_items = self._format_quote_items(quote_data)
        market_rates = self._get_market_rates(baseline_data)

        quote_total = quote_data.get("total_price", 0)
        baseline_total = baseline_data.get("estimated_total_cost", 0)

        prompt = get_analysis_prompt(
            baseline_total=baseline_total,
            baseline_breakdown=baseline_data.get("breakdown", {}),
            baseline_items=baseline_items,
            supplier_name=supplier_name,
            quote_total=quote_total,
            quote_items=quote_items,
            market_rates=market_rates,
        )

        # Try LLM analysis first
        try:
            analysis = await llm_client.generate_json(
                prompt=prompt,
                temperature=0.2,
            )

            # Validate response
            if self._validate_analysis(analysis):
                logger.info(f"LLM analysis successful for supplier: {supplier_name}")
                return analysis
            else:
                logger.warning("LLM analysis validation failed, falling back to rule-based")
        except Exception as e:
            logger.warning(f"LLM analysis failed: {e}, falling back to rule-based")

        # Fallback to rule-based
        return self._rule_based_analysis(quote_data, baseline_data, supplier_name)

    def _validate_analysis(self, analysis: Dict[str, Any]) -> bool:
        """Validate LLM analysis has required fields."""
        required_fields = ["total_price_vs_baseline", "variance_percentage", "recommendation"]
        return all(field in analysis for field in required_fields)

    def _format_baseline_items(self, baseline: Dict[str, Any]) -> str:
        """Format baseline items for prompt."""
        items = []
        breakdown = baseline.get("breakdown", {})

        for category, cost in breakdown.items():
            if isinstance(cost, (int, float)) and cost > 0:
                items.append(f"- {category.replace('_', ' ').title()}: ${cost:,.2f}")

        return "\n".join(items) if items else "- No baseline items available"

    def _format_quote_items(self, quote: Dict[str, Any]) -> str:
        """Format quote items for prompt."""
        items = []

        # Check for line_items first
        line_items = quote.get("line_items", [])
        if line_items:
            for item in line_items:
                name = item.get("name", "Unknown")
                price = item.get("unit_price", 0)
                quantity = item.get("quantity", 1)
                items.append(f"- {name}: ${price:.2f} x {quantity}")

        # Fallback to breakdown if no line_items
        elif "breakdown" in quote:
            for category, cost in quote["breakdown"].items():
                if isinstance(cost, (int, float)) and cost > 0:
                    items.append(f"- {category}: ${cost:,.2f}")

        return "\n".join(items) if items else "- No quote items available"

    def _get_market_rates(self, baseline: Dict[str, Any]) -> str:
        """Get market rate references."""
        return """Market rates based on industry averages:
- Card Personalization: $2.00 - $3.50 per card
- EMV Certification: $50,000 - $150,000
- PCI Compliance: $25,000 - $75,000
- Mobile App Development: $100,000 - $300,000
- Core Banking Integration: $200,000 - $500,000"""

    def _rule_based_analysis(
        self,
        quote_data: Dict[str, Any],
        baseline_data: Dict[str, Any],
        supplier_name: str,
    ) -> Dict[str, Any]:
        """Fallback rule-based analysis."""
        quote_total = quote_data.get("total_price", 0)
        baseline_total = baseline_data.get("estimated_total_cost", 0)

        if baseline_total == 0:
            return {
                "total_price_vs_baseline": "within_range",
                "variance_percentage": 0,
                "variance_amount": 0,
                "anomalies": [],
                "missing_items": [],
                "risk_factors": [{
                    "type": "no_baseline",
                    "severity": "medium",
                    "description": "No baseline available for comparison"
                }],
                "strengths": [],
                "recommendation": "conditional",
                "justification": "Unable to compare without valid baseline",
            }

        variance = quote_total - baseline_total
        variance_pct = (variance / baseline_total * 100) if baseline_total > 0 else 0

        # Determine vs_baseline
        if variance_pct > 10:
            vs_baseline = "above"
            recommendation = "conditional"
        elif variance_pct < -10:
            vs_baseline = "below"
            recommendation = "recommended"
        else:
            vs_baseline = "within_range"
            recommendation = "recommended"

        return {
            "total_price_vs_baseline": vs_baseline,
            "variance_percentage": round(abs(variance_pct), 2),
            "variance_amount": round(abs(variance), 2),
            "anomalies": self._detect_anomalies(quote_data, baseline_data),
            "missing_items": [],
            "risk_factors": [
                {
                    "type": "rule_based_analysis",
                    "severity": "low",
                    "description": "Using rule-based fallback - limited analysis depth"
                }
            ],
            "strengths": self._identify_strengths(quote_data),
            "recommendation": recommendation,
            "justification": f"Quote is {vs_baseline} baseline by {abs(variance_pct):.1f}%",
        }

    def _detect_anomalies(
        self,
        quote_data: Dict[str, Any],
        baseline_data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Detect price anomalies using rules."""
        anomalies = []

        line_items = quote_data.get("line_items", [])
        baseline_breakdown = baseline_data.get("breakdown", {})

        for item in line_items:
            name = item.get("name", "")
            price = item.get("unit_price", 0)

            # Basic anomaly detection
            if price > 10000 and "card" in name.lower():
                anomalies.append({
                    "item": name,
                    "issue": "potentially_overpriced",
                    "baseline_price": None,
                    "quoted_price": price,
                    "variance_pct": None,
                    "severity": "medium",
                    "explanation": "Item price seems high compared to typical market rates"
                })

        return anomalies

    def _identify_strengths(self, quote_data: Dict[str, Any]) -> List[str]:
        """Identify positive aspects of the quote."""
        strengths = []

        # Check if quote has detailed breakdown
        if quote_data.get("line_items"):
            strengths.append("Detailed line item breakdown provided")

        # Check if quote is competitive (below baseline)
        # This would need baseline comparison

        return strengths


# Singleton instance
quote_analyzer = QuoteAnalyzer()
