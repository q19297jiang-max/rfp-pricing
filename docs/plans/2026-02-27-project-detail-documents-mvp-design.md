# Project Detail Documents MVP Design

**Date:** 2026-02-27
**Project:** RFP Pricing Platform
**Scope:** Frontend integration for document upload + status polling in Project Detail
**Approach:** A (inline integration in existing Project Detail experience)

## 1) Objective
Deliver a minimal, production-safe document processing UX for Phase 2 by enabling:
- file upload within project context,
- parse status visibility (`pending`, `processing`, `completed`, `failed`),
- automatic status refresh until terminal states.

Out of scope for this MVP:
- extracted content preview,
- retry/reprocess actions,
- manual correction workflows,
- new routes or page-level IA changes.

## 2) UI Architecture
Use the existing Project Detail page and Documents tab; no new route or page.

### Placement
- Keep experience in `ProjectDetailPage` (`/projects/:id`).
- Documents tab remains the single entry point.

### UI Elements
- Upload controls:
  - file picker,
  - upload action button,
  - selected file indicator.
- Documents table/list row fields:
  - `filename`,
  - `uploaded_at`,
  - `parse_status` badge.

### UX Behavior
- On successful upload, newly uploaded file appears in list immediately after refresh.
- Status values update in-place during polling.
- No preview/details drawer for MVP.

## 3) Data Flow & API Contract
Prefer existing API endpoints and avoid endpoint expansion for MVP.

### Service Usage
Leverage current methods in frontend services:
- `projectsService.getProjectDocuments(projectId)`
- `projectsService.uploadDocument(projectId, file)`

Do not require per-document polling endpoint for this version.

### State Model
Introduce a focused hook: `useProjectDocuments(projectId, enabled)`
- state:
  - `documents`
  - `loading`
  - `uploading`
  - `error`
- actions:
  - `refresh()`
  - `upload(file)`

### Polling Policy
- Start polling only when:
  - Documents tab is active, and
  - at least one document is in non-terminal state (`pending` or `processing`).
- Poll interval: 5s.
- Stop polling automatically when all documents are terminal (`completed` or `failed`) or tab deactivates.

## 4) Error Handling & States
Keep error handling simple and user-visible.

### Error Handling
- Upload failures: inline banner with concise error text.
- Fetch failures: inline banner + retry (`refresh`) action.
- Errors do not break page-level rendering.

### Loading States
- Initial tab load: loading indicator for documents list.
- Upload button disabled while `uploading` is true.

### Status Rendering
- Terminal states: `completed`, `failed`.
- Non-terminal states: `pending`, `processing`.
- Badge styles should reuse existing design tokens and utility classes.

## 5) Testing Strategy
Focus on behavior coverage for MVP scope.

### Unit/Component Tests
Update/add tests around Project Detail + document hook:
1. loads documents when Documents tab opens,
2. uploads selected file and refreshes list,
3. starts polling when at least one document is non-terminal,
4. stops polling when all documents become terminal,
5. renders fetch/upload error state without crashing.

### Contract Assumptions
- `Document.parse_status` is always present.
- List endpoint returns latest status snapshots for all project documents.

## 6) Rollout Plan
Single incremental rollout; no backend contract changes required.

1. Extract documents logic from page into `useProjectDocuments` hook.
2. Wire hook into existing Documents tab UI.
3. Add polling start/stop guardrails.
4. Update/extend tests in `ProjectDetailPage.test.tsx`.
5. Verify behavior manually in Project Detail for one pending -> completed case.

## 7) Acceptance Criteria
- User can upload a file in Project Detail Documents tab.
- User sees parse status refresh automatically without manual page reload.
- Polling does not continue when all docs are terminal.
- UI surfaces fetch/upload errors clearly.
- No navigation or route changes introduced.

## 8) Approved Decisions
- Keep MVP minimal: upload + status polling only.
- Keep placement in existing Project Detail experience.
- Use existing project document list endpoint for polling snapshots.
- Defer preview/retry/correction to a later iteration.
