"""Project size prediction service using local LLM."""
import logging
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.services.ai.llm_client import llm_client
from app.services.ai.prompts import get_project_prediction_prompt
from app.config.ai_config import ai_settings

logger = logging.getLogger(__name__)


# Project baseline costs (industry averages in USD)
BASE_COSTS = {
    "credit_card": 500000,
    "credit_card_issuance": 500000,
    "digital_wallet": 750000,
    "payment_gateway": 400000,
    "mobile_banking": 600000,
    "core_banking": 2000000,
    "card_processing": 350000,
}


class ProjectSizePredictor:
    """Predict project cost and effort using local LLM with rule-based fallback."""

    def __init__(self, db: Optional[Session] = None):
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
        if not ai_settings.enable_project_prediction:
            return await self._rule_based_prediction(
                project_type, volume_metrics, features, customizations
            )

        # Build prompt
        features_text = "\n".join(f"- {f}" for f in features) if features else "None specified"
        customizations_text = "\n".join(
            f"- {c.get('type', 'unknown')} (complexity: {c.get('complexity', 'medium')})"
            for c in customizations
        ) if customizations else "None specified"

        comparable_text = self._get_comparable_projects_text(project_type, volume_metrics)

        prompt = get_project_prediction_prompt(
            project_type=project_type,
            volume_cards=volume_metrics.get("cards", "not specified"),
            volume_countries=volume_metrics.get("countries", "not specified"),
            volume_transactions=volume_metrics.get("transactions", "not specified"),
            features=features_text,
            customizations=customizations_text,
            comparable_projects=comparable_text,
        )

        # Try LLM prediction first
        try:
            prediction = await llm_client.generate_json(
                prompt=prompt,
                temperature=0.2,
            )

            # Validate response structure
            if self._validate_prediction(prediction):
                logger.info(f"LLM prediction successful for project type: {project_type}")
                return prediction
            else:
                logger.warning("LLM prediction validation failed, falling back to rule-based")
        except Exception as e:
            logger.warning(f"LLM prediction failed: {e}, falling back to rule-based")

        # Fallback to rule-based
        return await self._rule_based_prediction(
            project_type, volume_metrics, features, customizations
        )

    def _validate_prediction(self, prediction: Dict[str, Any]) -> bool:
        """Validate LLM prediction has required fields."""
        required_fields = ["estimated_cost", "effort_hours", "duration_weeks", "confidence_level", "breakdown"]
        return all(field in prediction for field in required_fields)

    def _get_comparable_projects_text(
        self,
        project_type: str,
        volume_metrics: Dict[str, Any],
        limit: int = 3,
    ) -> str:
        """Get comparable projects as text for prompt."""
        # For now, return placeholder. Can be enhanced with actual database queries
        return f"""No specific historical projects found in database.
Industry averages for {project_type}:
- Typical duration: 3-6 months for standard implementation
- Team size: 5-15 people depending on complexity
- Key cost drivers: hardware, software licenses, customization, implementation"""

    async def _rule_based_prediction(
        self,
        project_type: str,
        volume_metrics: Dict[str, Any],
        features: List[str],
        customizations: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Fallback rule-based prediction."""
        # Get base cost
        base = BASE_COSTS.get(project_type.lower(), 500000)

        # Volume multipliers
        cards = volume_metrics.get("cards", 0) or 0
        if cards > 1000000:
            volume_multiplier = 2.0
        elif cards > 500000:
            volume_multiplier = 1.5
        elif cards > 100000:
            volume_multiplier = 1.0
        else:
            volume_multiplier = 0.7

        # Feature multiplier
        feature_multiplier = 1.0 + (len(features) * 0.05)

        # Customization cost
        customization_cost = 0
        for c in customizations:
            complexity = c.get("complexity", "medium")
            if complexity == "high":
                customization_cost += 75000
            elif complexity == "medium":
                customization_cost += 50000
            else:  # low
                customization_cost += 25000

        # Calculate total
        estimated_cost = (base * volume_multiplier * feature_multiplier) + customization_cost

        # Effort hours (assuming $150/hour average rate)
        effort_hours = int(estimated_cost / 150)

        # Duration weeks
        duration_weeks = max(12, int(effort_hours / 160))  # 160 hours/month

        # Breakdown
        hardware_cost = estimated_cost * 0.25
        software_cost = estimated_cost * 0.35
        customization_cost_total = customization_cost
        implementation_cost = estimated_cost * 0.25
        other_cost = estimated_cost * 0.15 - (customization_cost if customization_cost > 0 else 0)

        return {
            "estimated_cost": round(estimated_cost, 2),
            "effort_hours": effort_hours,
            "duration_weeks": duration_weeks,
            "confidence_level": "low",
            "breakdown": {
                "hardware": round(hardware_cost, 2),
                "software": round(software_cost, 2),
                "customization": round(customization_cost_total, 2),
                "implementation": round(implementation_cost, 2),
                "other": round(max(0, other_cost), 2),
            },
            "key_risk_factors": [
                "Using rule-based fallback - lower accuracy",
                "Consider using LLM prediction for better estimates",
            ],
            "assumptions": [
                "Industry average costs",
                "$150/hour blended rate",
                "Standard implementation timeline",
            ],
        }


def get_predictor(db: Optional[Session] = None) -> ProjectSizePredictor:
    """Factory function to get predictor instance."""
    return ProjectSizePredictor(db)
