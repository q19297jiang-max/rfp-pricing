# Dashboard Completion Design

**Date:** 2026-02-24
**Author:** Claude (designer role)
**Status:** Approved

## Overview

Complete the dashboard page by replacing hardcoded data with real API-driven statistics and project data. Implement quick action navigation to existing pages.

## Requirements

### Statistics to Display
- Active Projects count
- Pending Quotations count
- Win Rate (won / total completed projects)
- Total Value of active quotations

### Recent Projects List
- Last 5 projects ordered by `updated_at` date
- Display project name, customer, status badge
- Clickable rows navigate to ProjectDetailPage

### Quick Actions
- New Project → navigate to `/projects`
- New Quote → navigate to `/projects` (quote is within project)
- Upload Catalog → navigate to `/catalog`
- View Reports → stay on dashboard with "coming soon" toast

## Architecture

### Backend
- New endpoint: `GET /api/v1/dashboard/stats`
- Aggregates statistics in a single query
- Returns: `active_projects`, `pending_quotations`, `win_rate`, `total_quotation_value`

### Frontend
- New hook: `useDashboardStats()` in `frontend/src/hooks/useDashboard.ts`
- New service: `dashboardService` in `frontend/src/services/dashboard.service.ts`
- Update `DashboardPage.tsx` to fetch real data

### Data Flow
```
DashboardPage → useDashboardStats hook → dashboardService → API → Backend
              → useProjects hook → projectsService → API → Backend
```

## Components

### Stats Cards
- Fetches stats from `useDashboardStats` hook
- Displays 4 cards with loading skeleton
- Error state handling
- Currency formatting for Total Value

### Recent Projects List
- Uses `projectsService.getProjects(limit=5)`
- Clickable rows with navigation
- Loading/error states

### Quick Actions
- Uses `useNavigate()` from react-router-dom
- Navigation to existing pages
- Toast message for "coming soon" features

## File Structure
```
frontend/src/
├── hooks/
│   └── useDashboard.ts          # New: useDashboardStats hook
├── services/
│   └── dashboard.service.ts     # New: stats API service
└── pages/
    └── DashboardPage.tsx        # Modified: fetch real data
```

## Error Handling & Loading States

### Loading
- Skeleton cards while stats load
- Skeleton rows for recent projects

### Errors
- Error banner for API failures
- Retry button on error
- Graceful degradation with "—" for failed stats

### Edge Cases
- No projects: Show "No projects yet" message
- No quotations: Show "$0" for total value
- No completed projects: Show "0%" for win rate

## Testing

### Frontend
- Unit tests for `useDashboardStats` hook
- Integration tests for `DashboardPage`
- Tests for loading, error, empty states

### Backend
- Unit tests for stats aggregation
- Tests with empty database
- Tests with sample data

## API Specification

### GET /api/v1/dashboard/stats

**Response:**
```json
{
  "active_projects": 12,
  "pending_quotations": 5,
  "win_rate": 68.5,
  "total_quotation_value": 1250000.00
}
```

**Definitions:**
- `active_projects`: Count of projects with status `draft`, `under_review`, `submitted`
- `pending_quotations`: Count of quotations with status `draft` or `approved`
- `win_rate`: (won_projects / total_completed_projects) * 100, where completed = won + lost
- `total_quotation_value`: Sum of all `total_price` from quotations with status `approved` or `sent`
