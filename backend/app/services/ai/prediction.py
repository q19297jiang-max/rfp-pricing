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
    "credit_card": 800000,
    "credit_card_issuance": 800000,
    "digital_wallet": 1200000,
    "payment_gateway": 600000,
    "mobile_banking": 1000000,
    "core_banking": 4000000,
    "card_processing": 700000,
}

# Realistic duration bands in weeks (min, expected, max) by project type
BASE_DURATION_WEEKS = {
    "credit_card": 52,
    "credit_card_issuance": 52,
    "digital_wallet": 65,
    "payment_gateway": 39,
    "mobile_banking": 52,
    "core_banking": 104,
    "card_processing": 39,
}

# Realistic team sizes (full-time equivalents) by project type
BASE_TEAM_SIZE = {
    "credit_card": 15,
    "credit_card_issuance": 15,
    "digital_wallet": 18,
    "payment_gateway": 10,
    "mobile_banking": 14,
    "core_banking": 35,
    "card_processing": 10,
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
        primary_objective: str = "not specified",
        target_timeline: str = "not specified",
    ) -> Dict[str, Any]:
        """Generate project size prediction.

        Args:
            project_type: Type of project (credit_card, digital_wallet, etc.)
            volume_metrics: Dict with cards, countries, transactions
            features: List of required features
            customizations: List of customization requirements
            primary_objective: e.g. new_market, replace_legacy, add_features, compliance
            target_timeline: Target launch date string

        Returns:
            Prediction dict with cost, effort, duration, breakdown
        """
        if not ai_settings.enable_project_prediction:
            return await self._rule_based_prediction(
                project_type, volume_metrics, features, customizations, primary_objective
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
            primary_objective=primary_objective,
            target_timeline=target_timeline,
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
            project_type, volume_metrics, features, customizations, primary_objective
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
        primary_objective: str = "not specified",
    ) -> Dict[str, Any]:
        """Fallback rule-based prediction using realistic banking industry baselines."""
        ptype = project_type.lower()
        base_cost = BASE_COSTS.get(ptype, 1000000)
        base_weeks = BASE_DURATION_WEEKS.get(ptype, 52)
        base_team = BASE_TEAM_SIZE.get(ptype, 15)

        # --- Volume multiplier ---
        cards = volume_metrics.get("cards", 0) or 0
        countries = volume_metrics.get("countries", 1) or 1
        if cards > 5000000:
            volume_multiplier = 2.5
        elif cards > 1000000:
            volume_multiplier = 1.8
        elif cards > 500000:
            volume_multiplier = 1.4
        elif cards > 100000:
            volume_multiplier = 1.0
        else:
            volume_multiplier = 0.75

        # Multi-country deployment adds significant effort
        country_multiplier = 1.0 + max(0, (int(countries) - 1)) * 0.25

        # --- Feature multiplier ---
        # Each additional feature adds ~4% to cost and ~2 weeks
        feature_count = len(features)
        feature_cost_multiplier = 1.0 + (feature_count * 0.04)
        feature_week_adder = feature_count * 2

        # --- Objective multiplier ---
        # Legacy replacement requires data migration, parallel run, cutover — premium 40%
        objective_cost_mult = 1.0
        objective_week_adder = 0
        if primary_objective in ("replace_legacy", "Replace Legacy System"):
            objective_cost_mult = 1.40
            objective_week_adder = 12  # migration + parallel run
        elif primary_objective in ("compliance", "Compliance Requirement"):
            objective_cost_mult = 1.20
            objective_week_adder = 8   # compliance certification cycles

        # --- Customisation cost ---
        customization_cost = 0
        customization_week_adder = 0
        for c in customizations:
            complexity = c.get("complexity", "medium")
            if complexity == "high":
                customization_cost += 150000
                customization_week_adder += 6
            elif complexity == "medium":
                customization_cost += 80000
                customization_week_adder += 3
            else:
                customization_cost += 35000
                customization_week_adder += 1

        # --- Final calculations ---
        estimated_cost = (
            base_cost
            * volume_multiplier
            * country_multiplier
            * feature_cost_multiplier
            * objective_cost_mult
        ) + customization_cost

        duration_weeks = int(
            base_weeks
            + feature_week_adder
            + objective_week_adder
            + customization_week_adder
        )
        # Scale up for large volumes
        if volume_multiplier >= 1.8:
            duration_weeks = int(duration_weeks * 1.2)

        # Team size: scale with cost and duration
        cost_scale = estimated_cost / base_cost
        team_size = int(base_team * min(cost_scale ** 0.5, 2.5))

        # Effort hours: team_size × duration_weeks × 40hrs (actual FTE hours)
        effort_hours = int(team_size * duration_weeks * 40)

        # Confidence: rule-based is always "low" — but give medium if inputs are detailed
        confidence = "medium" if (features or customizations) else "low"

        # --- Breakdown ---
        hardware_cost = estimated_cost * 0.20
        software_cost = estimated_cost * 0.30
        implementation_cost = estimated_cost * 0.30
        compliance_cost = estimated_cost * 0.10
        other_cost = estimated_cost * 0.10

        risk_factors = ["Estimate based on industry averages — validate with detailed scoping"]
        if primary_objective in ("replace_legacy", "Replace Legacy System"):
            risk_factors.append("Legacy migration risk: data quality and cutover complexity")
        if int(countries) > 1:
            risk_factors.append(f"Multi-country deployment ({countries} markets) increases integration and compliance effort")
        if volume_multiplier >= 1.8:
            risk_factors.append("High transaction volume requires scalability architecture design")
        if feature_count > 5:
            risk_factors.append(f"{feature_count} features selected — integration complexity increases non-linearly")

        return {
            "estimated_cost": round(estimated_cost, 2),
            "effort_hours": effort_hours,
            "duration_weeks": duration_weeks,
            "confidence_level": confidence,
            "breakdown": {
                "hardware": round(hardware_cost, 2),
                "software": round(software_cost, 2),
                "customization": round(customization_cost, 2),
                "implementation": round(implementation_cost, 2),
                "other": round(compliance_cost + other_cost, 2),
            },
            "key_risk_factors": risk_factors,
            "assumptions": [
                f"Base estimate for {project_type} using industry benchmarks",
                f"Team of ~{team_size} FTEs over {duration_weeks} weeks",
                "Includes requirements, development, testing, UAT, and go-live support",
                "Regulatory/compliance certification cycles included in duration",
            ],
        }


def get_predictor(db: Optional[Session] = None) -> ProjectSizePredictor:
    """Factory function to get predictor instance."""
    return ProjectSizePredictor(db)
