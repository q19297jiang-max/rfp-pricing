"""Baseline Service for managing project baseline estimations."""

from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from datetime import datetime

from ..models import Project, ProjectBaseline, User
from ..models.bank_side import ApprovalStageEnum, ApprovalStatusEnum
from ..services.state_machine_service import StateMachineService, ProjectState


class BaselineService:
    """Service for managing project baseline estimations."""

    @staticmethod
    def create_baseline(
        db: Session,
        project_id: int,
        baseline_data: Dict[str, Any],
        created_by: int
    ) -> ProjectBaseline:
        """Create a new project baseline.

        Args:
            db: Database session
            project_id: Project ID
            baseline_data: Baseline data including:
                - baseline_name: Name of the baseline
                - description: Description
                - estimation_data: Raw estimation inputs
                - ai_prediction: AI prediction results
                - notes: Additional notes
                - submit_for_approval: Whether to submit for approval
            created_by: User ID creating the baseline

        Returns:
            Created ProjectBaseline
        """
        # Verify project exists
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        # Extract data — coerce None to {} so downstream .get() calls are safe
        estimation_data = baseline_data.get("estimation_data") or {}
        ai_prediction = baseline_data.get("ai_prediction") or {}

        # Calculate totals from AI prediction or estimation data
        estimated_total_cost = BaselineService._calculate_estimated_total_cost(estimation_data, ai_prediction)

        # Create baseline
        baseline = ProjectBaseline(
            project_id=project_id,
            baseline_name=baseline_data.get("baseline_name"),
            description=baseline_data.get("description"),
            estimation_data=estimation_data,
            ai_prediction=ai_prediction,
            notes=baseline_data.get("notes"),
            estimated_total_cost=estimated_total_cost.get("total", 0),
            estimated_effort_hours=int(estimated_total_cost.get("hours", 0)),
            estimated_duration_weeks=int(estimated_total_cost.get("weeks", 0)),
            confidence_level=BaselineService._confidence_to_level(ai_prediction.get("confidence")),
            estimation_method="ai_predicted",
            created_by=created_by,
        )

        db.add(baseline)
        db.commit()
        db.refresh(baseline)

        # Submit for approval if requested
        if baseline_data.get("submit_for_approval"):
            StateMachineService.submit_baseline_for_approval(db, baseline.id, created_by)

        return baseline

    @staticmethod
    def _calculate_estimated_total_cost(
        estimation_data: Dict[str, Any],
        ai_prediction: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Calculate estimated cost from estimation data and AI prediction.

        Args:
            estimation_data: Raw estimation inputs
            ai_prediction: AI prediction results

        Returns:
            Dict with total, hours, weeks
        """
        # Use AI prediction if available
        if ai_prediction and "total_cost" in ai_prediction:
            total_cost = ai_prediction["total_cost"].get("expected", 0)

            # Extract timeline
            timeline = ai_prediction.get("timeline", {})
            weeks = timeline.get("expected_weeks", 52)

            # Estimate hours (rough approximation: 40 hours/week)
            team_size = ai_prediction.get("team_size", {}).get("expected", 15)
            hours = weeks * 40 * team_size

            return {
                "total": total_cost,
                "hours": hours,
                "weeks": weeks,
            }

        # Fallback: estimate from raw data
        project_type = estimation_data.get("projectType", "credit_card")
        features = estimation_data.get("features", [])
        customizations = estimation_data.get("customizations", [])

        # Base costs by project type
        base_costs = {
            "credit_card": {"base": 500000, "weeks": 40},
            "digital_wallet": {"base": 350000, "weeks": 30},
            "payment_gateway": {"base": 700000, "weeks": 45},
            "mobile_banking": {"base": 400000, "weeks": 35},
            "core_banking": {"base": 1500000, "weeks": 60},
            "card_processing": {"base": 1000000, "weeks": 50},
        }

        base = base_costs.get(project_type, {"base": 500000, "weeks": 40})

        # Add feature costs
        feature_cost = len(features) * 25000

        # Add customization costs
        customization_cost = 0
        complexity_multipliers = {"low": 1, "medium": 1.5, "high": 2}
        for custom in customizations:
            complexity = custom.get("complexity", "medium")
            customization_cost += 50000 * complexity_multipliers.get(complexity, 1.5)

        total = base["base"] + feature_cost + customization_cost
        weeks = base["weeks"] + (len(customizations) * 2)

        return {
            "total": total,
            "hours": weeks * 40 * 15,  # 15 person team
            "weeks": weeks,
        }

    @staticmethod
    def _confidence_to_level(confidence: Any) -> str:
        """Convert a numeric or string confidence value to a ConfidenceLevelEnum string.

        The frontend AI prediction returns a numeric percentage (e.g. 78).
        The model column expects 'high', 'medium', or 'low'.
        String values that already match are passed through unchanged.
        """
        if confidence is None:
            return "medium"
        if isinstance(confidence, str):
            c = confidence.lower()
            if c in ("high", "medium", "low"):
                return c
            return "medium"
        # Numeric: ≥75 → high, ≥50 → medium, <50 → low
        try:
            val = float(confidence)
            if val >= 75:
                return "high"
            elif val >= 50:
                return "medium"
            else:
                return "low"
        except (TypeError, ValueError):
            return "medium"

    @staticmethod
    def get_baseline(db: Session, baseline_id: int) -> Optional[ProjectBaseline]:
        """Get a baseline by ID.

        Args:
            db: Database session
            baseline_id: Baseline ID

        Returns:
            ProjectBaseline or None
        """
        return db.query(ProjectBaseline).filter(ProjectBaseline.id == baseline_id).first()

    @staticmethod
    def get_project_baselines(
        db: Session,
        project_id: int,
        include_approved: bool = True,
        include_pending: bool = True,
        include_rejected: bool = False
    ) -> List[ProjectBaseline]:
        """Get all baselines for a project.

        Args:
            db: Database session
            project_id: Project ID
            include_approved: Include approved baselines
            include_pending: Include pending baselines
            include_rejected: Include rejected baselines

        Returns:
            List of ProjectBaseline
        """
        query = db.query(ProjectBaseline).filter(ProjectBaseline.project_id == project_id)

        # Filter by status
        stages_to_include = []
        if include_approved:
            stages_to_include.append("approved")
        if include_pending:
            stages_to_include.extend(["technical", "executive", "changes_requested"])
        if include_rejected:
            stages_to_include.append("rejected")

        if stages_to_include:
            query = query.filter(ProjectBaseline.approval_stage.in_(stages_to_include))

        return query.order_by(ProjectBaseline.created_at.desc()).all()

    @staticmethod
    def update_baseline(
        db: Session,
        baseline_id: int,
        update_data: Dict[str, Any],
        updated_by: int
    ) -> ProjectBaseline:
        """Update a baseline.

        Args:
            db: Database session
            baseline_id: Baseline ID
            update_data: Data to update
            updated_by: User ID making the update

        Returns:
            Updated ProjectBaseline
        """
        baseline = db.query(ProjectBaseline).filter(ProjectBaseline.id == baseline_id).first()
        if not baseline:
            raise ValueError(f"Baseline {baseline_id} not found")

        # Only allow updates if in changes_requested or rejected state
        if baseline.approval_stage not in ["changes_requested", "rejected", "draft"]:
            raise ValueError("Can only update baselines in changes_requested, rejected, or draft status")

        # Update allowed fields
        if "baseline_name" in update_data:
            baseline.baseline_name = update_data["baseline_name"]
        if "description" in update_data:
            baseline.description = update_data["description"]
        if "estimation_data" in update_data:
            baseline.estimation_data = update_data["estimation_data"]
        if "ai_prediction" in update_data:
            baseline.ai_prediction = update_data["ai_prediction"]
            # Recalculate costs
            estimated_total_cost = BaselineService._calculate_estimated_total_cost(
                baseline.estimation_data,
                baseline.ai_prediction
            )
            baseline.estimated_total_cost = estimated_total_cost.get("total", 0)
            baseline.estimated_effort_hours = int(estimated_total_cost.get("hours", 0))
            baseline.estimated_duration_weeks = int(estimated_total_cost.get("weeks", 0))
        if "notes" in update_data:
            baseline.notes = update_data["notes"]

        db.add(baseline)
        db.commit()
        db.refresh(baseline)

        return baseline

    @staticmethod
    def delete_baseline(db: Session, baseline_id: int) -> bool:
        """Delete a baseline.

        Args:
            db: Database session
            baseline_id: Baseline ID

        Returns:
            True if deleted
        """
        baseline = db.query(ProjectBaseline).filter(ProjectBaseline.id == baseline_id).first()
        if not baseline:
            return False

        # Don't allow deletion of approved baselines
        if baseline.approval_stage == "approved":
            raise ValueError("Cannot delete approved baselines")

        db.delete(baseline)
        db.commit()
        return True

    @staticmethod
    def get_pending_approvals(
        db: Session,
        stage: str,
        user_id: Optional[int] = None
    ) -> List[ProjectBaseline]:
        """Get baselines pending approval at a specific stage.

        Args:
            db: Database session
            stage: Approval stage (technical or executive)
            user_id: Optional user ID to filter out their own baselines

        Returns:
            List of baselines pending approval
        """
        query = db.query(ProjectBaseline).filter(
            and_(
                ProjectBaseline.approval_stage == stage,
                ProjectBaseline.approval_status == "pending"
            )
        )

        # Exclude baselines created by the user (conflict of interest)
        if user_id:
            query = query.filter(ProjectBaseline.created_by != user_id)

        return query.order_by(ProjectBaseline.created_at.asc()).all()

    @staticmethod
    def get_approval_history(
        db: Session,
        baseline_id: int
    ) -> Dict[str, Any]:
        """Get approval history for a baseline.

        Args:
            db: Database session
            baseline_id: Baseline ID

        Returns:
            Approval history dict
        """
        baseline = db.query(ProjectBaseline).filter(ProjectBaseline.id == baseline_id).first()
        if not baseline:
            raise ValueError(f"Baseline {baseline_id} not found")

        history = {
            "current_stage": baseline.approval_stage,
            "current_status": baseline.approval_status,
            "created_by": baseline.created_by,
            "created_at": baseline.created_at.isoformat() if baseline.created_at else None,
            "technical_review": None,
            "executive_review": None,
        }

        if baseline.technical_approver_id:
            history["technical_review"] = {
                "approver_id": baseline.technical_approver_id,
                "approved_at": baseline.technical_approval_date.isoformat() if baseline.technical_approval_date else None,
                "comments": baseline.technical_comments,
            }

        if baseline.executive_approver_id:
            history["executive_review"] = {
                "approver_id": baseline.executive_approver_id,
                "approved_at": baseline.executive_approval_date.isoformat() if baseline.executive_approval_date else None,
                "comments": baseline.executive_comments,
            }

        return history

    @staticmethod
    def set_current_baseline(
        db: Session,
        project_id: int,
        baseline_id: int,
        user_id: int
    ) -> Project:
        """Set a baseline as the current baseline for a project.

        Args:
            db: Database session
            project_id: Project ID
            baseline_id: Baseline ID
            user_id: User ID making the change

        Returns:
            Updated Project
        """
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        baseline = db.query(ProjectBaseline).filter(
            and_(
                ProjectBaseline.id == baseline_id,
                ProjectBaseline.project_id == project_id,
                ProjectBaseline.approval_stage == "approved"
            )
        ).first()

        if not baseline:
            raise ValueError(f"Approved baseline {baseline_id} not found for project {project_id}")

        project.current_baseline_id = baseline_id
        db.add(project)
        db.commit()
        db.refresh(project)

        return project

    @staticmethod
    def compare_baselines(
        db: Session,
        baseline_ids: List[int]
    ) -> List[Dict[str, Any]]:
        """Compare multiple baselines.

        Args:
            db: Database session
            baseline_ids: List of baseline IDs to compare

        Returns:
            List of baseline comparison data
        """
        baselines = db.query(ProjectBaseline).filter(
            ProjectBaseline.id.in_(baseline_ids)
        ).all()

        return [
            {
                "id": b.id,
                "name": b.baseline_name,
                "estimated_total_cost": float(b.estimated_total_cost) if b.estimated_total_cost else 0,
                "estimated_effort_hours": b.estimated_effort_hours,
                "estimated_duration_weeks": b.estimated_duration_weeks,
                "confidence_level": b.confidence_level,
                "approval_stage": b.approval_stage,
                "created_at": b.created_at.isoformat() if b.created_at else None,
            }
            for b in baselines
        ]


baseline_service = BaselineService()
