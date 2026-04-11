"""Prompt templates for AI services."""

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
  "estimated_cost": <total cost in USD as number>,
  "effort_hours": <total effort hours as number>,
  "duration_weeks": <estimated duration in weeks as number>,
  "confidence_level": <"high"|"medium"|"low">,
  "breakdown": {{
    "hardware": <cost as number>,
    "software": <cost as number>,
    "customization": <cost as number>,
    "implementation": <cost as number>,
    "other": <cost as number>
  }},
  "key_risk_factors": [<list of risk factor strings>],
  "assumptions": [<list of assumption strings>]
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
  "features": [<list of feature name strings>],
  "volume_metrics": {{
    "cards": <number or null>,
    "accounts": <number or null>,
    "countries": <number or null>,
    "languages": <number or null>,
    "transactions_per_day": <number or null>
  }},
  "customizations": [
    {{
      "type": <customization type string>,
      "complexity": <"low"|"medium"|"high">,
      "description": <brief description string>
    }}
  ],
  "technical_requirements": [<list of technical spec strings>],
  "compliance_requirements": [<list of compliance item strings>],
  "timeline": {{
    "target_launch_date": <date string or null>,
    "phases": [<list of phase strings if mentioned>]
  }},
  "confidence_score": <0.0 to 1.0 number>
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
  "variance_amount": <USD amount as number>,
  "anomalies": [
    {{
      "item": <item name string>,
      "issue": <"significantly_above_market"|"significantly_below_market"|"missing_comparable">,
      "baseline_price": <price or null>,
      "quoted_price": <price or null>,
      "variance_pct": <percentage as number>,
      "severity": <"low"|"medium"|"high">,
      "explanation": <brief explanation string>
    }}
  ],
  "missing_items": [<items required but not quoted strings>],
  "risk_factors": [
    {{
      "type": <risk type string>,
      "severity": <"low"|"medium"|"high">,
      "description": <description string>
    }}
  ],
  "strengths": [<positive aspects of quote strings>],
  "recommendation": <"recommended"|"conditional"|"not_recommended">,
  "justification": <brief justification string>
}}"""


def get_project_prediction_prompt(
    project_type: str,
    volume_cards: str,
    volume_countries: str,
    volume_transactions: str,
    features: str,
    customizations: str,
    comparable_projects: str,
) -> str:
    """Build project prediction prompt."""
    return PROJECT_PREDICTION_PROMPT.format(
        project_type=project_type,
        volume_cards=volume_cards,
        volume_countries=volume_countries,
        volume_transactions=volume_transactions,
        features=features,
        customizations=customizations,
        comparable_projects=comparable_projects,
    )


def get_extraction_prompt(doc_type: str, content: str) -> str:
    """Build requirement extraction prompt."""
    return EXTRACTION_PROMPT.format(
        doc_type=doc_type,
        content=content,
    )


def get_analysis_prompt(
    baseline_total: float,
    baseline_breakdown: dict,
    baseline_items: str,
    supplier_name: str,
    quote_total: float,
    quote_items: str,
    market_rates: str,
) -> str:
    """Build quote analysis prompt."""
    return ANALYSIS_PROMPT.format(
        baseline_total=baseline_total,
        baseline_breakdown=baseline_breakdown,
        baseline_items=baseline_items,
        supplier_name=supplier_name,
        quote_total=quote_total,
        quote_items=quote_items,
        market_rates=market_rates,
    )
