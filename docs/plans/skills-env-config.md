## Backend runtime config (no repeated env re-export)

Use one env variable to point to a JSON runtime config file. Then edit the JSON file whenever you want to change model/provider/policies.

```bash
cd /Users/stevenjiang/workspace/ai/project/rfp-pricing-platform/backend

# keep only stable env vars here
export DATABASE_URL="sqlite:////tmp/rfp-pricing-platform/rfp_pricing.db"
export CHAT_RUNTIME_CONFIG_FILE="/Users/stevenjiang/workspace/ai/project/rfp-pricing-platform/backend/config/chat_runtime_config.json"
export CHAT_SKILLS_ROOT="/Users/stevenjiang/workspace/ai/project/rfp-pricing-platform/skills"

# start backend
./scripts/backend_local.sh start

# optional health check
./scripts/backend_local.sh health
```

Sample runtime config file:

- `/Users/stevenjiang/workspace/ai/project/rfp-pricing-platform/backend/config/chat_runtime_config.json`

```json
{
    "CHAT_MODE": "local",
    "CHAT_LOCAL_SKILL": "",
    "CHAT_LOCAL_SKILLS": "rfp:app.local_skills.rfp_assistant_skill,catalog:app.local_skills.catalog_skill,skills:app.local_skills.skills_hub_skill,echo:app.local_skills.echo_skill",
    "CHAT_LOCAL_SKILL_POLICY": "ai_required",
    "CHAT_FORCED_SKILL_POLICY": "ai_required",
    "CHAT_AGENT_ENGINE": "llm",
    "CHAT_AGENT_LLM_PROVIDER": "ollama",
    "CHAT_AGENT_LLM_TEMPERATURE": 0.2,
    "CHAT_AGENT_LLM_MAX_TOKENS": 1200,
    "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
    "OLLAMA_MODEL": "qwen3.5:9b"
}
```

Health verification (authenticated):

- `GET /api/v1/chat/health`
- Expect:
    - `runtime_config_file` is your JSON path
    - `runtime_config_loaded` is `true`
    - `chat_mode=local`
    - `agent_engine=llm`
    - `llm_provider=ollama`
    - `ollama_reachable=true`
    - `ollama_model_available=true`

