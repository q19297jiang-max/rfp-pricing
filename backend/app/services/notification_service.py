"""Notification Service for RFP Pricing Platform.

Handles all email/in-app notifications for:
- Baseline approval workflow (submit, approve, reject, request changes)
- RFP publication (supplier invitations, deadline reminders)
- Vendor selection outcomes

In development/staging (no SMTP configured), notifications are logged to the
console and stored in an in-memory queue that can be inspected via tests.

In production, configure the following env vars:
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM_EMAIL
    APP_BASE_URL (for deep links in emails)
"""

import asyncio
import logging
import smtplib
import ssl
from collections import deque
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from enum import Enum
from typing import Any, Deque, Dict, List, Optional

from ..core.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Notification event types
# ---------------------------------------------------------------------------

class NotificationEvent(str, Enum):
    """All notification events emitted by the platform."""
    # Baseline workflow
    BASELINE_SUBMITTED          = "baseline_submitted"
    BASELINE_APPROVED_TECHNICAL = "baseline_approved_technical"
    BASELINE_APPROVED_FINAL     = "baseline_approved_final"
    BASELINE_REJECTED           = "baseline_rejected"
    BASELINE_CHANGES_REQUESTED  = "baseline_changes_requested"
    BASELINE_RESUBMITTED        = "baseline_resubmitted"

    # RFP workflow
    RFP_PUBLISHED               = "rfp_published"
    RFP_INVITATION_SENT         = "rfp_invitation_sent"
    RFP_DEADLINE_REMINDER       = "rfp_deadline_reminder"
    RFP_CLOSED                  = "rfp_closed"

    # Vendor selection
    VENDOR_SELECTED             = "vendor_selected"
    VENDOR_NOT_SELECTED         = "vendor_not_selected"


# ---------------------------------------------------------------------------
# Notification record (persisted to queue for testing / auditing)
# ---------------------------------------------------------------------------

class NotificationRecord:
    """In-memory record of a dispatched notification."""

    def __init__(
        self,
        event: NotificationEvent,
        recipient_email: str,
        recipient_name: str,
        subject: str,
        body_html: str,
        context: Dict[str, Any],
    ) -> None:
        self.event           = event
        self.recipient_email = recipient_email
        self.recipient_name  = recipient_name
        self.subject         = subject
        self.body_html       = body_html
        self.context         = context
        self.sent_at         = datetime.utcnow()
        self.delivered       = False
        self.error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event":           self.event.value,
            "recipient_email": self.recipient_email,
            "recipient_name":  self.recipient_name,
            "subject":         self.subject,
            "sent_at":         self.sent_at.isoformat(),
            "delivered":       self.delivered,
            "error":           self.error,
        }


# ---------------------------------------------------------------------------
# Email templates
# ---------------------------------------------------------------------------

_BASE_URL = getattr(settings, "APP_BASE_URL", "http://localhost:5173")


def _wrap_html(body: str, title: str) -> str:
    """Wrap content in a minimal HTML email template."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  body {{ font-family: Arial, sans-serif; background: #f4f6f9; margin: 0; padding: 0; }}
  .container {{ max-width: 600px; margin: 32px auto; background: #ffffff;
               border-radius: 8px; overflow: hidden;
               box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
  .header {{ background: #1d4ed8; color: #ffffff; padding: 24px 32px; }}
  .header h1 {{ margin: 0; font-size: 20px; }}
  .body {{ padding: 24px 32px; color: #374151; line-height: 1.6; }}
  .body h2 {{ font-size: 16px; color: #1d4ed8; margin-top: 0; }}
  .detail-box {{ background: #f0f4ff; border-left: 4px solid #1d4ed8;
                 padding: 12px 16px; border-radius: 4px; margin: 16px 0; }}
  .btn {{ display: inline-block; background: #1d4ed8; color: #ffffff;
          text-decoration: none; padding: 10px 20px; border-radius: 6px;
          font-weight: bold; margin-top: 16px; }}
  .footer {{ background: #f9fafb; padding: 16px 32px; font-size: 12px;
             color: #6b7280; border-top: 1px solid #e5e7eb; }}
</style>
</head>
<body>
<div class="container">
  <div class="header"><h1>RFP Pricing Platform</h1></div>
  <div class="body">{body}</div>
  <div class="footer">
    This is an automated message from the RFP Pricing Platform.
    Please do not reply directly to this email.
  </div>
</div>
</body>
</html>"""


def _build_baseline_submitted(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: baseline submitted for technical review."""
    subject = f"[Action Required] Baseline '{ctx['baseline_name']}' submitted for technical review"
    body = f"""
<h2>Baseline Submitted for Technical Review</h2>
<p>Hello {ctx['approver_name']},</p>
<p>A cost baseline has been submitted for your technical review and approval.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Baseline:</strong> {ctx['baseline_name']}<br>
  <strong>Estimated Cost:</strong> ${ctx.get('estimated_cost', 0):,.0f}<br>
  <strong>Submitted by:</strong> {ctx['submitter_name']}<br>
  <strong>Submitted at:</strong> {ctx.get('submitted_at', '')}
</div>
<p>Please review the baseline and approve or request changes within <strong>48 hours</strong>.</p>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">Review Baseline</a>
"""
    return subject, _wrap_html(body, subject)


def _build_baseline_approved_technical(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: baseline passed technical review, moving to executive."""
    subject = f"[Action Required] Baseline '{ctx['baseline_name']}' requires executive approval"
    body = f"""
<h2>Executive Approval Required</h2>
<p>Hello {ctx['executive_name']},</p>
<p>A cost baseline has passed technical review and now requires your executive approval.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Baseline:</strong> {ctx['baseline_name']}<br>
  <strong>Estimated Cost:</strong> ${ctx.get('estimated_cost', 0):,.0f}<br>
  <strong>Technical Reviewer:</strong> {ctx.get('technical_approver_name', 'N/A')}<br>
  <strong>Technical Comments:</strong> {ctx.get('technical_comments', 'None')}
</div>
<p>Please approve or reject this baseline within <strong>48 hours</strong>.</p>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">Review &amp; Approve</a>
"""
    return subject, _wrap_html(body, subject)


def _build_baseline_approved_final(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: baseline fully approved."""
    subject = f"Baseline '{ctx['baseline_name']}' approved — RFP can now be published"
    body = f"""
<h2>Baseline Approved</h2>
<p>Hello {ctx['owner_name']},</p>
<p>Great news! Your cost baseline has been fully approved and you can now publish the RFP.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Baseline:</strong> {ctx['baseline_name']}<br>
  <strong>Estimated Cost:</strong> ${ctx.get('estimated_cost', 0):,.0f}<br>
  <strong>Approved by:</strong> {ctx.get('executive_approver_name', 'N/A')}<br>
  <strong>Approved at:</strong> {ctx.get('approved_at', '')}
</div>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">Publish RFP</a>
"""
    return subject, _wrap_html(body, subject)


def _build_baseline_rejected(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: baseline rejected."""
    subject = f"Baseline '{ctx['baseline_name']}' has been rejected"
    body = f"""
<h2>Baseline Rejected</h2>
<p>Hello {ctx['owner_name']},</p>
<p>Unfortunately, the cost baseline has been rejected at the <strong>{ctx.get('stage', 'review')}</strong> stage.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Baseline:</strong> {ctx['baseline_name']}<br>
  <strong>Rejected by:</strong> {ctx.get('rejector_name', 'N/A')}<br>
  <strong>Reason:</strong> {ctx.get('reason', 'No reason provided')}
</div>
<p>You will need to create a new baseline estimate for this project.</p>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">Go to Project</a>
"""
    return subject, _wrap_html(body, subject)


def _build_baseline_changes_requested(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: changes requested on baseline."""
    subject = f"Changes requested on baseline '{ctx['baseline_name']}'"
    body = f"""
<h2>Changes Requested on Baseline</h2>
<p>Hello {ctx['owner_name']},</p>
<p>The reviewer has requested changes to your cost baseline before it can be approved.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Baseline:</strong> {ctx['baseline_name']}<br>
  <strong>Reviewed by:</strong> {ctx.get('reviewer_name', 'N/A')}<br>
  <strong>Stage:</strong> {ctx.get('stage', 'review').replace('_', ' ').title()}<br>
  <strong>Requested Changes:</strong><br>
  <em>{ctx.get('change_details', 'Please review and update your estimate.')}</em>
</div>
<p>Please update the baseline and resubmit for review.</p>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">Update Baseline</a>
"""
    return subject, _wrap_html(body, subject)


def _build_baseline_resubmitted(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: baseline resubmitted after changes."""
    subject = f"[Action Required] Baseline '{ctx['baseline_name']}' resubmitted for review"
    body = f"""
<h2>Baseline Resubmitted for Review</h2>
<p>Hello {ctx['approver_name']},</p>
<p>The cost baseline has been updated and resubmitted for your review.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Baseline:</strong> {ctx['baseline_name']}<br>
  <strong>Estimated Cost:</strong> ${ctx.get('estimated_cost', 0):,.0f}<br>
  <strong>Submitted by:</strong> {ctx['submitter_name']}
</div>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">Review Baseline</a>
"""
    return subject, _wrap_html(body, subject)


def _build_rfp_invitation(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: RFP invitation to supplier."""
    subject = f"Invitation to submit proposal: {ctx['project_name']}"
    body = f"""
<h2>You Have Been Invited to Submit a Proposal</h2>
<p>Hello {ctx['supplier_name']},</p>
<p>You have been invited to submit a proposal for the following project.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Customer:</strong> {ctx.get('customer_name', 'N/A')}<br>
  <strong>Project Type:</strong> {ctx.get('project_type', 'N/A')}<br>
  <strong>Submission Deadline:</strong> {ctx.get('rfp_deadline', 'See project details')}<br>
  <strong>Questions Deadline:</strong> {ctx.get('questions_deadline', 'N/A')}
</div>
<p>Please log in to the platform to review the full requirements and submit your proposal.</p>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">View RFP &amp; Submit Proposal</a>
"""
    return subject, _wrap_html(body, subject)


def _build_rfp_deadline_reminder(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: RFP deadline approaching reminder."""
    days_left = ctx.get("days_left", "?")
    subject = f"Reminder: RFP deadline in {days_left} day(s) — {ctx['project_name']}"
    body = f"""
<h2>RFP Deadline Reminder</h2>
<p>Hello {ctx['supplier_name']},</p>
<p>This is a reminder that the proposal submission deadline for the following RFP is approaching.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Deadline:</strong> {ctx.get('rfp_deadline', 'N/A')}<br>
  <strong>Days Remaining:</strong> {days_left} day(s)
</div>
<p>If you intend to submit a proposal, please ensure it is submitted before the deadline.</p>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">Submit Proposal</a>
"""
    return subject, _wrap_html(body, subject)


def _build_rfp_closed(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: RFP has been closed."""
    subject = f"RFP closed: {ctx['project_name']}"
    body = f"""
<h2>RFP Has Been Closed</h2>
<p>Hello {ctx['recipient_name']},</p>
<p>The following RFP has been closed. No further proposals will be accepted.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Closed at:</strong> {ctx.get('closed_at', 'N/A')}<br>
  <strong>Responses received:</strong> {ctx.get('response_count', 0)}
</div>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">View Project</a>
"""
    return subject, _wrap_html(body, subject)


def _build_vendor_selected(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: vendor has been selected."""
    subject = f"Congratulations! You have been selected for project: {ctx['project_name']}"
    body = f"""
<h2>You Have Been Selected!</h2>
<p>Hello {ctx['vendor_name']},</p>
<p>Congratulations! Your proposal has been selected for the following project.</p>
<div class="detail-box">
  <strong>Project:</strong> {ctx['project_name']}<br>
  <strong>Selection Date:</strong> {ctx.get('selection_date', 'N/A')}<br>
  <strong>Justification:</strong> {ctx.get('justification', 'Best overall value')}
</div>
<p>The project team will be in contact with you shortly to proceed with contract preparation.</p>
<a class="btn" href="{_BASE_URL}/projects/{ctx['project_id']}">View Project</a>
"""
    return subject, _wrap_html(body, subject)


def _build_vendor_not_selected(ctx: Dict[str, Any]) -> tuple[str, str]:
    """Template: vendor was not selected."""
    subject = f"Proposal outcome: {ctx['project_name']}"
    body = f"""
<h2>Proposal Outcome</h2>
<p>Hello {ctx['vendor_name']},</p>
<p>Thank you for submitting your proposal for <strong>{ctx['project_name']}</strong>.
After careful evaluation, we regret to inform you that your proposal was not selected
for this project.</p>
<p>We appreciate the time and effort you invested in your proposal and encourage you
to participate in future opportunities on our platform.</p>
<a class="btn" href="{_BASE_URL}/projects">Browse Open RFPs</a>
"""
    return subject, _wrap_html(body, subject)


# Map event → template builder
_TEMPLATE_MAP = {
    NotificationEvent.BASELINE_SUBMITTED:           _build_baseline_submitted,
    NotificationEvent.BASELINE_APPROVED_TECHNICAL:  _build_baseline_approved_technical,
    NotificationEvent.BASELINE_APPROVED_FINAL:      _build_baseline_approved_final,
    NotificationEvent.BASELINE_REJECTED:            _build_baseline_rejected,
    NotificationEvent.BASELINE_CHANGES_REQUESTED:   _build_baseline_changes_requested,
    NotificationEvent.BASELINE_RESUBMITTED:         _build_baseline_resubmitted,
    NotificationEvent.RFP_PUBLISHED:                _build_rfp_invitation,
    NotificationEvent.RFP_INVITATION_SENT:          _build_rfp_invitation,
    NotificationEvent.RFP_DEADLINE_REMINDER:        _build_rfp_deadline_reminder,
    NotificationEvent.RFP_CLOSED:                   _build_rfp_closed,
    NotificationEvent.VENDOR_SELECTED:              _build_vendor_selected,
    NotificationEvent.VENDOR_NOT_SELECTED:          _build_vendor_not_selected,
}


# ---------------------------------------------------------------------------
# SMTP transport helpers
# ---------------------------------------------------------------------------

def _get_smtp_settings() -> Optional[Dict[str, Any]]:
    """Return SMTP settings from config, or None if not configured."""
    host = getattr(settings, "SMTP_HOST", None)
    if not host:
        return None
    return {
        "host":     host,
        "port":     int(getattr(settings, "SMTP_PORT", 587)),
        "user":     getattr(settings, "SMTP_USER", ""),
        "password": getattr(settings, "SMTP_PASSWORD", ""),
        "from":     getattr(settings, "SMTP_FROM_EMAIL", "noreply@rfpplatform.com"),
        "use_tls":  bool(getattr(settings, "SMTP_USE_TLS", True)),
    }


def _send_via_smtp(
    smtp_cfg: Dict[str, Any],
    to_email: str,
    to_name: str,
    subject: str,
    html_body: str,
) -> None:
    """Send a single email via SMTP (synchronous)."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = f"RFP Platform <{smtp_cfg['from']}>"
    msg["To"]      = f"{to_name} <{to_email}>"

    # Attach both plain-text (stripped) and HTML
    plain = html_body.replace("<br>", "\n").replace("</p>", "\n\n")
    # Very basic HTML → text stripping
    import re
    plain = re.sub(r"<[^>]+>", "", plain).strip()

    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    context = ssl.create_default_context()

    if smtp_cfg["use_tls"] and smtp_cfg["port"] == 465:
        with smtplib.SMTP_SSL(smtp_cfg["host"], smtp_cfg["port"], context=context) as server:
            server.login(smtp_cfg["user"], smtp_cfg["password"])
            server.sendmail(smtp_cfg["from"], to_email, msg.as_string())
    else:
        with smtplib.SMTP(smtp_cfg["host"], smtp_cfg["port"]) as server:
            server.ehlo()
            if smtp_cfg["use_tls"]:
                server.starttls(context=context)
                server.ehlo()
            if smtp_cfg["user"]:
                server.login(smtp_cfg["user"], smtp_cfg["password"])
            server.sendmail(smtp_cfg["from"], to_email, msg.as_string())


# ---------------------------------------------------------------------------
# Notification Service
# ---------------------------------------------------------------------------

class NotificationService:
    """Central service for dispatching platform notifications.

    Usage::

        svc = NotificationService()
        await svc.notify(
            event=NotificationEvent.BASELINE_SUBMITTED,
            recipient_email="tech@bank.com",
            recipient_name="Alice",
            context={...},
        )
    """

    # Shared in-process queue — primarily useful in tests and dev
    _sent: Deque[NotificationRecord] = deque(maxlen=500)

    def __init__(self) -> None:
        self._smtp_cfg = _get_smtp_settings()

    # ------------------------------------------------------------------
    # Primary public interface
    # ------------------------------------------------------------------

    async def notify(
        self,
        event: NotificationEvent,
        recipient_email: str,
        recipient_name: str,
        context: Dict[str, Any],
    ) -> NotificationRecord:
        """Dispatch a single notification.

        Builds the email from a template, attempts SMTP delivery (if
        configured), and falls back to console logging.  Either way a
        ``NotificationRecord`` is appended to the in-process queue.

        Args:
            event:            The notification event type.
            recipient_email:  Destination email address.
            recipient_name:   Recipient's display name (used in salutation).
            context:          Template variables (project_name, etc.).

        Returns:
            The ``NotificationRecord`` that was created.
        """
        builder = _TEMPLATE_MAP.get(event)
        if builder is None:
            logger.warning("No template found for notification event: %s", event)
            return self._make_record(event, recipient_email, recipient_name,
                                     f"[{event.value}]", "", context)

        # Merge recipient_name into context so templates that use ctx['recipient_name']
        # work correctly when called via notify_many with a shared context dict.
        merged_context = {**context, "recipient_name": recipient_name}
        subject, html_body = builder(merged_context)

        record = self._make_record(
            event, recipient_email, recipient_name, subject, html_body, context
        )

        await self._dispatch(record)
        return record

    async def notify_many(
        self,
        event: NotificationEvent,
        recipients: List[Dict[str, str]],  # [{"email": ..., "name": ...}]
        context: Dict[str, Any],
    ) -> List[NotificationRecord]:
        """Dispatch the same notification to multiple recipients.

        Args:
            event:       Notification event type.
            recipients:  List of dicts with ``email`` and ``name`` keys.
            context:     Shared template context (project_name, etc.).

        Returns:
            List of ``NotificationRecord`` objects, one per recipient.
        """
        tasks = [
            self.notify(event, r["email"], r["name"], context)
            for r in recipients
        ]
        return await asyncio.gather(*tasks, return_exceptions=False)

    # ------------------------------------------------------------------
    # Convenience methods for specific workflow events
    # ------------------------------------------------------------------

    async def baseline_submitted(
        self,
        *,
        approver_email: str,
        approver_name: str,
        project_id: int,
        project_name: str,
        baseline_name: str,
        estimated_cost: float,
        submitter_name: str,
        submitted_at: Optional[str] = None,
    ) -> NotificationRecord:
        """Notify the technical approver that a baseline is ready for review."""
        return await self.notify(
            event=NotificationEvent.BASELINE_SUBMITTED,
            recipient_email=approver_email,
            recipient_name=approver_name,
            context={
                "approver_name":  approver_name,
                "project_id":     project_id,
                "project_name":   project_name,
                "baseline_name":  baseline_name,
                "estimated_cost": estimated_cost,
                "submitter_name": submitter_name,
                "submitted_at":   submitted_at or datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
            },
        )

    async def baseline_approved_technical(
        self,
        *,
        executive_email: str,
        executive_name: str,
        project_id: int,
        project_name: str,
        baseline_name: str,
        estimated_cost: float,
        technical_approver_name: str,
        technical_comments: str = "",
    ) -> NotificationRecord:
        """Notify the executive that technical review passed and they must approve."""
        return await self.notify(
            event=NotificationEvent.BASELINE_APPROVED_TECHNICAL,
            recipient_email=executive_email,
            recipient_name=executive_name,
            context={
                "executive_name":         executive_name,
                "project_id":             project_id,
                "project_name":           project_name,
                "baseline_name":          baseline_name,
                "estimated_cost":         estimated_cost,
                "technical_approver_name": technical_approver_name,
                "technical_comments":     technical_comments,
            },
        )

    async def baseline_approved_final(
        self,
        *,
        owner_email: str,
        owner_name: str,
        project_id: int,
        project_name: str,
        baseline_name: str,
        estimated_cost: float,
        executive_approver_name: str,
    ) -> NotificationRecord:
        """Notify the project owner that the baseline is fully approved."""
        return await self.notify(
            event=NotificationEvent.BASELINE_APPROVED_FINAL,
            recipient_email=owner_email,
            recipient_name=owner_name,
            context={
                "owner_name":             owner_name,
                "project_id":             project_id,
                "project_name":           project_name,
                "baseline_name":          baseline_name,
                "estimated_cost":         estimated_cost,
                "executive_approver_name": executive_approver_name,
                "approved_at":            datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
            },
        )

    async def baseline_rejected(
        self,
        *,
        owner_email: str,
        owner_name: str,
        project_id: int,
        project_name: str,
        baseline_name: str,
        stage: str,
        rejector_name: str,
        reason: str,
    ) -> NotificationRecord:
        """Notify the project owner that the baseline was rejected."""
        return await self.notify(
            event=NotificationEvent.BASELINE_REJECTED,
            recipient_email=owner_email,
            recipient_name=owner_name,
            context={
                "owner_name":    owner_name,
                "project_id":    project_id,
                "project_name":  project_name,
                "baseline_name": baseline_name,
                "stage":         stage,
                "rejector_name": rejector_name,
                "reason":        reason,
            },
        )

    async def baseline_changes_requested(
        self,
        *,
        owner_email: str,
        owner_name: str,
        project_id: int,
        project_name: str,
        baseline_name: str,
        stage: str,
        reviewer_name: str,
        change_details: str,
    ) -> NotificationRecord:
        """Notify the project owner that changes are required."""
        return await self.notify(
            event=NotificationEvent.BASELINE_CHANGES_REQUESTED,
            recipient_email=owner_email,
            recipient_name=owner_name,
            context={
                "owner_name":     owner_name,
                "project_id":     project_id,
                "project_name":   project_name,
                "baseline_name":  baseline_name,
                "stage":          stage,
                "reviewer_name":  reviewer_name,
                "change_details": change_details,
            },
        )

    async def baseline_resubmitted(
        self,
        *,
        approver_email: str,
        approver_name: str,
        project_id: int,
        project_name: str,
        baseline_name: str,
        estimated_cost: float,
        submitter_name: str,
    ) -> NotificationRecord:
        """Notify approver that baseline has been resubmitted after changes."""
        return await self.notify(
            event=NotificationEvent.BASELINE_RESUBMITTED,
            recipient_email=approver_email,
            recipient_name=approver_name,
            context={
                "approver_name":  approver_name,
                "project_id":     project_id,
                "project_name":   project_name,
                "baseline_name":  baseline_name,
                "estimated_cost": estimated_cost,
                "submitter_name": submitter_name,
            },
        )

    async def rfp_invitation_sent(
        self,
        *,
        supplier_email: str,
        supplier_name: str,
        project_id: int,
        project_name: str,
        customer_name: str,
        project_type: str,
        rfp_deadline: Optional[str],
        questions_deadline: Optional[str] = None,
    ) -> NotificationRecord:
        """Notify a supplier they have been invited to submit a proposal."""
        return await self.notify(
            event=NotificationEvent.RFP_INVITATION_SENT,
            recipient_email=supplier_email,
            recipient_name=supplier_name,
            context={
                "supplier_name":    supplier_name,
                "project_id":       project_id,
                "project_name":     project_name,
                "customer_name":    customer_name,
                "project_type":     project_type,
                "rfp_deadline":     rfp_deadline or "See project details",
                "questions_deadline": questions_deadline or "N/A",
            },
        )

    async def rfp_deadline_reminder(
        self,
        *,
        supplier_email: str,
        supplier_name: str,
        project_id: int,
        project_name: str,
        rfp_deadline: str,
        days_left: int,
    ) -> NotificationRecord:
        """Remind a supplier that the RFP deadline is approaching."""
        return await self.notify(
            event=NotificationEvent.RFP_DEADLINE_REMINDER,
            recipient_email=supplier_email,
            recipient_name=supplier_name,
            context={
                "supplier_name": supplier_name,
                "project_id":    project_id,
                "project_name":  project_name,
                "rfp_deadline":  rfp_deadline,
                "days_left":     days_left,
            },
        )

    async def rfp_closed(
        self,
        *,
        recipients: List[Dict[str, str]],
        project_id: int,
        project_name: str,
        response_count: int,
    ) -> List[NotificationRecord]:
        """Notify all stakeholders that the RFP has been closed."""
        return await self.notify_many(
            event=NotificationEvent.RFP_CLOSED,
            recipients=recipients,
            context={
                "project_id":     project_id,
                "project_name":   project_name,
                "response_count": response_count,
                "closed_at":      datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
            },
        )

    async def vendor_selected(
        self,
        *,
        vendor_email: str,
        vendor_name: str,
        project_id: int,
        project_name: str,
        selection_date: Optional[str] = None,
        justification: str = "",
    ) -> NotificationRecord:
        """Notify the selected vendor of their success."""
        return await self.notify(
            event=NotificationEvent.VENDOR_SELECTED,
            recipient_email=vendor_email,
            recipient_name=vendor_name,
            context={
                "vendor_name":    vendor_name,
                "project_id":     project_id,
                "project_name":   project_name,
                "selection_date": selection_date or datetime.utcnow().strftime("%Y-%m-%d"),
                "justification":  justification,
            },
        )

    async def vendor_not_selected(
        self,
        *,
        vendor_email: str,
        vendor_name: str,
        project_id: int,
        project_name: str,
    ) -> NotificationRecord:
        """Notify an unsuccessful vendor."""
        return await self.notify(
            event=NotificationEvent.VENDOR_NOT_SELECTED,
            recipient_email=vendor_email,
            recipient_name=vendor_name,
            context={
                "vendor_name":  vendor_name,
                "project_id":   project_id,
                "project_name": project_name,
            },
        )

    # ------------------------------------------------------------------
    # Queue inspection (used in tests)
    # ------------------------------------------------------------------

    @classmethod
    def get_sent(cls) -> List[NotificationRecord]:
        """Return a snapshot of all sent notifications (newest-first)."""
        return list(reversed(cls._sent))

    @classmethod
    def get_sent_for_email(cls, email: str) -> List[NotificationRecord]:
        """Return all notifications sent to a specific email address."""
        return [r for r in cls._sent if r.recipient_email == email]

    @classmethod
    def get_sent_for_event(cls, event: NotificationEvent) -> List[NotificationRecord]:
        """Return all notifications of a specific event type."""
        return [r for r in cls._sent if r.event == event]

    @classmethod
    def clear_sent(cls) -> None:
        """Clear the sent queue (useful between test runs)."""
        cls._sent.clear()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @classmethod
    def _make_record(
        cls,
        event: NotificationEvent,
        email: str,
        name: str,
        subject: str,
        body: str,
        context: Dict[str, Any],
    ) -> NotificationRecord:
        record = NotificationRecord(event, email, name, subject, body, context)
        cls._sent.append(record)
        return record

    async def _dispatch(self, record: NotificationRecord) -> None:
        """Attempt to deliver a notification; fall back to console log."""
        if self._smtp_cfg:
            try:
                # Run blocking SMTP call in a thread pool to avoid blocking
                # the async event loop.
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(
                    None,
                    _send_via_smtp,
                    self._smtp_cfg,
                    record.recipient_email,
                    record.recipient_name,
                    record.subject,
                    record.body_html,
                )
                record.delivered = True
                logger.info(
                    "Email delivered: event=%s to=%s subject=%r",
                    record.event.value,
                    record.recipient_email,
                    record.subject,
                )
            except Exception as exc:
                record.error = str(exc)
                logger.error(
                    "Email delivery failed: event=%s to=%s error=%s",
                    record.event.value,
                    record.recipient_email,
                    exc,
                )
        else:
            # Dev/test mode: log to console, mark as "delivered" for test assertions
            logger.info(
                "[NOTIFICATION] %s → %s <%s> | %s",
                record.event.value,
                record.recipient_name,
                record.recipient_email,
                record.subject,
            )
            record.delivered = True


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

notification_service = NotificationService()
