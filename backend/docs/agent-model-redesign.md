# Chat Agent Model Redesign

This backend now uses an explicit agent-model orchestration in `app/services/chat_service.py`.

## Routing Model

The agent chooses one route per request:

- `common`: normal chat Q&A (local LLM answer generation)
- `skill`: discover and execute local skill
- `sku`: SKU/cost/pricing query orchestration

Decision is made by:

1. LLM route planner (`_llm_agent_decision`) when LLM is enabled
2. Heuristic fallback (`_heuristic_agent_decision`) if planner is unavailable

## Skill Discovery and Execution

- Skills are dynamically discovered from `app.local_skills` (no hardcoded default map)
- `_parse_local_skill_registry` builds alias -> module mapping from available modules
- Explicit `/skill <alias>` still works and has highest precedence
- For skill route, assistant executes skill directly
- If synthesis is unavailable, agent degrades to direct skill output (no hard failure)

## SKU Query Handling

- SKU/cost/pricing requests route to `sku`
- `sku` route runs `_run_pricing_agent` and combines:
  - catalog lookup
  - document fallback lookup
  - evidence/sources/confidence output

## Common Chat Handling

- Non-skill, non-SKU requests route to `common`
- `common` route uses local LLM via `_invoke_llm_prompt`
- If LLM is unavailable, fallback response is returned

## Tracing

`agent_trace` now includes route and reason:

- `agent_route:common|skill|sku`
- `agent_route_reason:<reason>`

and route-specific steps (skill selection, SKU orchestration, synthesis status, etc.)
