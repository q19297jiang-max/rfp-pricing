# Phase 2 Design – Document Processing

**Date:** 2026-02-27
**Project:** RFP Pricing Platform

### Background
Phase 1 delivered core pricing functionality. Phase 2 introduces the
ability to upload RFP documents (PDF/Word/Excel) and have the system
extract requirements, cost items and other structured information for use
by the pricing notebook.  The heavy lifting of text extraction and
interpretation will be carried out by an AI skill/service rather than
hand‑coding format parsers.

### Goals
1. Accept document uploads and store the raw file securely (S3 or local).
2. Trigger asynchronous parsing jobs that send the file to an external AI
   skill or document‑processing service.
3. Persist the skill’s output (plain text, sections, tables) in the
   `documents.extracted_data` JSON column and optionally in object storage.
4. Provide endpoints for clients to check parsing status and retrieve
   results.
5. Keep the implementation flexible so the underlying parser can be
   replaced (e.g. swap from a simple LangChain loader to AWS Textract or a
   partner API) without touching business logic.


### Approach
#### Architecture
- **API layer**: new router `app/api/documents.py` extends the existing
  upload endpoint.  Uploading a file enqueues a parsing job and returns a
  document record (`pending` status).
- **Persistence**: raw bytes stored to S3 (or `uploads/` in development).  The
  `documents` table already contains `extracted_data`; we’ll also add
  `parse_status` (`pending`, `processing`, `completed`, `failed`) if not
  already present.
- **Parsing service**:  `app/services/document_parser.py` defines a generic
  interface:
    The behaviour can be toggled using two settings:
    ``PARSER_MODE`` ("local" or "fallback") and
    ``PARSER_LOCAL_SKILL`` (dotted import path for the local module).
    In ``local`` mode the parser will attempt to import the configured
    skill; if that fails it gracefully degrades to the fallback loader.
    ```python
    class BaseParser:
        async def parse(self, file_path: str) -> dict: ...
    ```
  A concrete implementation `AiSkillParser` will call the locally installed
  skill library/command directly, avoiding network dependency.  For
  development it can still default to LangChain loaders if the local skill
  is unavailable or for faster iteration.
- **Worker model**: initially we used FastAPI `BackgroundTasks` to
  process uploads; Phase 2 now upgrades this to a proper queue.  A new
  Celery app (configured via `CELERY_BROKER_URL`/`REDIS_URL`) dispatches
  a `process_document` task to a separate worker process rather than
  running inside the web server.  The task reuses the same parser
  interface and database logic, so switching to another queue (RQ,
  Sidekiq, etc.) would require minimal changes.  For unit tests the
  worker runs in eager mode so that tasks execute synchronously.
- **Client endpoints**:
  * `GET /api/v1/projects/{id}/documents` – existing, returns list with
    status and maybe excerpt of parsed content.
  * `GET /api/v1/documents/{doc_id}` – returns metadata including
    `parse_status` and `extracted_data` (if completed).
  * `GET /api/v1/documents/{doc_id}/status` – simple status check.

#### Leveraging AI Skills
- The design purposely avoids hard‑coding specific format parsers.  The
  parser interface simply sends the file to whatever skill/service is
  configured via environment variables.
- During implementation we can stub the skill call with a mini parser that
  uses `langchain` loaders: `PDFMinerLoader`, `Docx2txtLoader`,
  `UnstructuredExcelLoader`.  Later the loader can be replaced by an actual
  AI API call (e.g. a POST to `https://skills.company.internal/parse`).
- This allows us to treat the external skill as a "black box" that returns
  a dictionary of fields.  The API and database code remain unchanged if
  we swap providers.

#### Data Model Changes
- `documents` table already has `parse_status` and `extracted_data`.
  Ensure `parse_status` default is `pending` and update when background
  job runs.  Add an index on `parse_status` to support queries for
  unprocessed documents.

#### Error handling
- The background job captures exceptions and marks the document `failed`;
  the error message may be stored in an additional `parse_error` column.
- API endpoints return 400/404 as appropriate; clients can retry failed
  jobs by re‑uploading or invoking a restart endpoint.

#### Testing
- Unit tests for `document_parser` using sample files (include minimal
  PDF, DOCX, XLSX in `backend/tests/samples/`).  Mock the AI skill call to
  return predetermined JSON.
- Integration tests for the upload endpoint verifying status transitions and
  final `extracted_data` population.
- Background task logic covered by running the parser synchronously in tests.

### Progression
1. Add parser interface and dummy implementation using `langchain` or a
   simple text extractor (30 min).
2. Extend upload endpoint to save file and enqueue background task (15 min).
   - POST `/api/v1/projects/{id}/documents` accepts multipart/form-data.
   - Responds with `{"document_id": <id>, "status": "pending"}`.
3. Add status/result endpoints (15 min).
   - GET `/api/v1/documents/{doc_id}` returns metadata, `parse_status`,
     `extracted_data` when available.
   - GET `/api/v1/documents/{doc_id}/status` returns `{"status": ...}`.
4. Write unit tests and small sample files (45 min).
   - Include simple `.txt` or `.pdf` samples; verify background parser
     updates record.
5. Update docs/OpenAPI (15 min).
   - Add response examples and error codes for each new route.
6. (Later) Replace dummy parser with real AI skill call and add worker
   queue if load requires.  The interface changes will be isolated.

### Summary
This design leverages “mature AI skills” by treating document parsing as an
external service.  We keep the server‑side code minimal and abstract so the
parsing implementation can evolve without affecting the API or data model.
The early version will use local loaders to bootstrap Phase 2 quickly; the
same architecture will scale when you integrate a commercial parser or
Textract later.

---

With this plan in place, I’ll begin implementing the basic parser
interface and hooking it into the existing upload flow.  The heavy-lifting
code you worried about stays in the AI skill (or loader) – the app just
orchestrates.
