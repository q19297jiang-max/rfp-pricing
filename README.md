# RFP Pricing Platform

AI-powered pricing and quotation system for managing RFP/RFS proposals.

## Project Structure

```
rfp-pricing-platform/
├── backend/          # FastAPI backend
│   └── app/
│       ├── api/      # API endpoints
│       ├── core/     # Configuration, database, security
│       ├── models/   # SQLAlchemy models
│       └── schemas/  # Pydantic schemas
├── frontend/         # React TypeScript frontend
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── services/
│       ├── hooks/
│       ├── types/
│       └── utils/
├── infrastructure/    # AWS Terraform configurations
└── docs/            # Documentation
```

## Quick Start

### Prerequisites
- Docker and Docker Compose
- Node.js 20+ (for local development)
- Python 3.11+ (for local development)

### Running with Docker Compose

```bash
# Copy environment file
cp .env.example .env

# environment variables you may want to customise:
#   PARSER_MODE=fallback    # choose 'local' to invoke a server-side skill
#   PARSER_LOCAL_SKILL=your.skill.module.path
#   CELERY_BROKER_URL=redis://localhost:6379/0   # or leave blank to use REDIS_URL
#   CELERY_TASK_ALWAYS_EAGER=false              # set true for local debugging

# Start all services
docker-compose up -d

# To run document parsing workers separately:
#   cd backend
#   celery -A app.core.celery_app.celery_app worker --loglevel=info
#
# (By default the celery app picks up REDIS_URL or CELERY_BROKER_URL.)

# View logs
docker-compose logs -f backend
```

### Chat API

The backend exposes a simple project-scoped chat endpoint for the AI
assistant. By default the service runs in `fallback` mode which returns
deterministic responses useful for development. To enable a local skill
implementation, set the following environment variables in your `.env`:

```
CHAT_MODE=local
CHAT_LOCAL_SKILL=your.chat.skill.module
```

To wire multiple downloaded local skills, configure aliases and select one in
the user message:

```
CHAT_MODE=local
CHAT_LOCAL_SKILLS=rfp=app.local_skills.rfp_assistant_skill,catalog=app.local_skills.catalog_skill,skills=app.local_skills.skills_hub_skill,echo=app.local_skills.echo_skill
```

Then call chat with:

```
/skill echo summarize the latest requirements
```

POC local skill modules included in backend:

- `rfp` → `app.local_skills.rfp_assistant_skill` (summarize requirements / risk hints from latest parsed document)
- `catalog` → `app.local_skills.catalog_skill` (list matching active SKUs from pricing catalog)
- `skills` → `app.local_skills.skills_hub_skill` (discover downloaded `SKILL.md` modules under `myskills`)

Set optional root for downloaded skills discovery:

```
CHAT_SKILLS_ROOT=/absolute/path/to/myskills
```

If multiple skills are configured and no alias is provided, the API returns
guidance to choose one via `/skill <alias> <message>`.

`/skill <alias> ...` also forces local-skill routing even when the message contains pricing keywords.

Example request (after starting the backend):

```bash
curl -X POST http://localhost:8000/api/v1/projects/1/chat \
	-H "Authorization: Bearer <TOKEN>" \
	-H "Content-Type: application/json" \
	-d '{"message": "Summarize the RFP requirements"}'
```

The endpoint returns JSON with the `response` string.


### Local Development

#### Backend
```bash
cd backend
pip install -r requirements.txt
# create local env once
cp .env.example .env

# optional: override DB path if needed (must be writable)
# DATABASE_URL=sqlite:////tmp/rfp-pricing-platform/rfp_pricing.db

# one-command wrapper
./scripts/backend_local.sh start

# note: if fallback /tmp DB is used and backend/rfp_pricing.db exists,
# the script auto-copies legacy DB once so existing dashboard data is preserved.

# health check (service reachability)
./scripts/backend_local.sh health

# optional: authenticated chat-health probe
# HEALTH_TOKEN=<JWT> ./scripts/backend_local.sh health

# stop backend on port 8000
./scripts/backend_local.sh stop

# direct scripts are still available
# ./scripts/start_local_backend.sh
# ./scripts/health_local.sh
# ./scripts/stop_local_backend.sh
```

#### Local Troubleshooting

- `./scripts/backend_local.sh start` exits with `137`:
	- Run `./scripts/backend_local.sh stop`, then `./scripts/backend_local.sh start` again.
	- Verify service reachability with `./scripts/backend_local.sh health`.
	- Keep `DATABASE_URL` on a writable path (the script default is safe for local development).
- Dashboard works but data is missing:
	- Active DB may differ from your previous DB file.
	- Use `./scripts/backend_local.sh start` so legacy `backend/rfp_pricing.db` can be auto-copied into fallback DB when needed.
	- One-time manual recovery (if required): `cp backend/rfp_pricing.db /tmp/rfp-pricing-platform/rfp_pricing.db`

#### Local Smoke Checklist

After backend/frontend startup, verify:

1. Login succeeds
2. Dashboard renders stats (no `Failed to fetch dashboard statistics`)
3. Project list loads
4. Project chat request returns successfully
5. Optional: `HEALTH_TOKEN=<JWT> ./scripts/backend_local.sh health` returns runtime diagnostics

#### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Initial Setup

1. Create a database user via the registration API
2. Login to access the application
3. Upload pricing catalogs
4. Create projects and generate quotations

## Bank-Side Workflows

The platform includes comprehensive workflows for bank users to manage projects from estimation to vendor selection:

### AI Estimation Wizard
- **6-step guided workflow** for generating cost estimates
- Project type selection (6 options: Credit Card, Digital Wallet, Payment Gateway, Mobile Banking, Core Banking, Card Processing)
- Volume metrics input with range validation
- Feature selection (15-25 features per project type)
- Customization builder with complexity impact analysis
- AI-powered cost estimation with confidence levels
- Draft and submit for approval functionality

### Two-Stage Approval System
- **Technical Review** by architects
- **Executive Review** by bank executives
- Conflict of interest prevention (creators can't approve their own baselines)
- Change request workflow
- Approval history tracking

### RFP Publisher
- **3-step editor** for creating RFP documents
- Rich text editing for all RFP sections
- Supplier selection and invitation management
- Document upload and management
- Publish settings (deadlines, budget visibility)
- Draft auto-save functionality

### Vendor Comparison Dashboard
- Side-by-side quotation comparison table
- Assessment scoring forms (Technical, Commercial, Risk, Overall)
- Automatic vendor ranking
- Price variance indicators
- Visual score badges with color coding
- Winner selection workflow

### Benchmark Explorer
- Historical project data analysis
- Cost statistics by project type
- Search and filter functionality
- Project comparison with percentile analysis
- Visual bar charts and distributions
- Saved benchmarks for quick reference

See [Bank Workflows Guide](docs/bank-workflows-guide.md) for detailed usage instructions.

### State Machine
The platform uses a state machine to manage project lifecycles with 13 states:

```
DRAFT → ESTIMATION_IN_PROGRESS → ESTIMATION_COMPLETED
  ↓
BASELINE_PENDING_TECHNICAL → BASELINE_PENDING_EXECUTIVE → BASELINE_APPROVED
  ↓
RFP_DRAFT → RFP_PUBLISHED → QUOTES_RECEIVED → VENDOR_SELECTED → CONTRACT_PREPARATION
```

Transitions are validated and the system prevents invalid state changes.

### API Endpoints

**Bank-side APIs:**
- `/api/v1/bank/baselines/` - Baseline management (15 endpoints)
- `/api/v1/bank/rfp/` - RFP workflow (10 endpoints)
- `/api/v1/bank/vendors/` - Vendor comparison (8 endpoints)
- `/api/v1/bank/benchmarks/` - Benchmark explorer (8 endpoints)

## API Documentation

Once the backend is running, visit:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Phase 1 Features

### Core Platform
- [x] User authentication with JWT
- [x] Role-based access control (Admin, Sales, Finance, Architect)
- [x] Pricing catalog management (categories, items)
- [x] Margin rules configuration
- [x] Project and RFP creation
- [x] Document upload
- [x] Quotation management with line items
- [x] Basic cost calculation

### Bank-Side Workflows
- [x] AI Estimation Wizard (6-step workflow)
- [x] Two-stage baseline approval system (Technical → Executive)
- [x] State machine for project lifecycle (13 states)
- [x] RFP Publisher with multi-step editor
- [x] Vendor Comparison Dashboard with assessments
- [x] Benchmark Explorer with historical data analysis
- [x] Conflict of interest prevention in approvals
- [x] Change request workflow for baselines

## Development Progress

- **Phase 1** (Weeks 1-6): Foundation ✅ Complete
- **Phase 2** (Weeks 7-10): Bank-Side Workflows ✅ Complete
- **Phase 3** (Weeks 11-15): Document Processing – backend API, parser service, Celery worker, and frontend "Documents" tab with upload/status UI
- **Phase 4** (Weeks 16-19): AI Enhancement
- **Phase 5** (Weeks 20-22): Finance Features
- **Phase 6** (Weeks 23-26): Production Readiness

## Testing

### Backend Tests
```bash
cd backend
pytest tests/test_state_machine.py -v
pytest tests/test_bank_side_features.py -v
```

### Frontend Tests
```bash
cd frontend
npm test -- src/hooks/__tests__/useAI.test.ts
npm test -- src/services/__tests__/baselines.service.test.ts
```

### Database Migrations
```bash
cd backend
python migrations/run_migrations.py --status
python migrations/run_migrations.py
```
- **Phase 2** (Weeks 7-10): Document Processing – backend API, parser service, Celery worker, and frontend "Documents" tab with upload/status UI
- **Phase 3** (Weeks 11-15): AI Enhancement
- **Phase 4** (Weeks 16-19): Finance Features
- **Phase 5** (Weeks 20-22): Production Readiness

## License

Internal project - Not for external distribution.
