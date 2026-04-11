# Dashboard Completion Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Complete the dashboard page by replacing hardcoded data with real API-driven statistics and project data.

**Architecture:** Create a new backend `/api/v1/dashboard/stats` endpoint that aggregates all statistics in a single query. Frontend uses a new `useDashboardStats` hook and `dashboardService` to fetch this data, plus uses existing `projectsService` for recent projects.

**Tech Stack:** FastAPI (backend), React + TypeScript + React Router (frontend), SQLAlchemy (database), Recharts (for future charts)

---

## Task 1: Create Dashboard Stats Schema

**Files:**
- Create: `backend/app/schemas/dashboard.py`

**Step 1: Create the dashboard schema file**

```python
"""Dashboard schemas."""
from pydantic import BaseModel


class DashboardStats(BaseModel):
    """Dashboard statistics response."""

    active_projects: int
    pending_quotations: int
    win_rate: float
    total_quotation_value: float
```

**Step 2: Export from schemas package**

Add to `backend/app/schemas/__init__.py`:
```python
from .dashboard import DashboardStats

__all__ = [
    # ... existing exports ...
    "DashboardStats",
]
```

**Step 3: Commit**

```bash
git add backend/app/schemas/dashboard.py backend/app/schemas/__init__.py
git commit -m "feat: add dashboard stats schema"
```

---

## Task 2: Create Dashboard API Endpoint

**Files:**
- Create: `backend/app/api/dashboard.py`

**Step 1: Create the dashboard API endpoint**

```python
"""Dashboard API endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func, case
from ..core.database import get_db
from ..core.security import get_current_user_id, Permission, has_permission
from ..models import User, Project, Quotation
from ..schemas import DashboardStats

router = APIRouter()


@router.get("/stats", response_model=DashboardStats)
async def get_dashboard_stats(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get dashboard statistics."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not has_permission(current_user.role, Permission.READ):
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    # Active projects: draft, under_review, submitted
    active_projects = db.query(func.count(Project.id)).filter(
        Project.status.in_(['draft', 'under_review', 'submitted'])
    ).scalar()

    # Apply user filter if not admin
    if current_user.role != "admin":
        active_projects = db.query(func.count(Project.id)).filter(
            Project.status.in_(['draft', 'under_review', 'submitted']),
            (Project.owner_id == current_user_id) | (Project.assigned_to == current_user_id)
        ).scalar()

    # Pending quotations: draft or approved status
    pending_quotations = db.query(func.count(Quotation.id)).filter(
        Quotation.status.in_(['draft', 'approved'])
    ).scalar()

    # Win rate: (won / (won + lost)) * 100
    completed_projects = db.query(func.count(Project.id)).filter(
        Project.status.in_(['won', 'lost'])
    ).scalar()

    won_projects = db.query(func.count(Project.id)).filter(
        Project.status == 'won'
    ).scalar()

    win_rate = (won_projects / completed_projects * 100) if completed_projects > 0 else 0.0

    # Total quotation value: sum of approved/sent quotations
    total_value = db.query(func.coalesce(func.sum(Quotation.total_price), 0)).filter(
        Quotation.status.in_(['approved', 'sent'])
    ).scalar()

    return DashboardStats(
        active_projects=active_projects,
        pending_quotations=pending_quotations,
        win_rate=round(win_rate, 1),
        total_quotation_value=float(total_value) if total_value else 0.0,
    )
```

**Step 2: Register the router in main.py**

Add to `backend/app/main.py`:
```python
# Import routers (add dashboard to imports)
from .api import auth, users, pricing_catalog, margin_rules, projects, quotations, dashboard

# Include routers (add this line after quotations router)
app.include_router(dashboard.router, prefix="/api/v1/dashboard", tags=["Dashboard"])
```

**Step 3: Test the endpoint manually**

Run: `curl http://localhost:8000/api/v1/dashboard/stats -H "Authorization: Bearer <token>"`
Expected: JSON response with stats

**Step 4: Commit**

```bash
git add backend/app/api/dashboard.py backend/app/main.py
git commit -m "feat: add dashboard stats API endpoint"
```

---

## Task 3: Create Frontend Dashboard Service

**Files:**
- Create: `frontend/src/services/dashboard.service.ts`

**Step 1: Create the dashboard service**

```typescript
import api from './api';

export interface DashboardStats {
  active_projects: number;
  pending_quotations: number;
  win_rate: number;
  total_quotation_value: number;
}

export const dashboardService = {
  async getStats(): Promise<DashboardStats> {
    const response = await api.get<DashboardStats>('/dashboard/stats');
    return response.data;
  },
};
```

**Step 2: Commit**

```bash
git add frontend/src/services/dashboard.service.ts
git commit -m "feat: add dashboard service"
```

---

## Task 4: Create Dashboard Hook

**Files:**
- Create: `frontend/src/hooks/useDashboard.ts`

**Step 1: Create the dashboard hook**

```typescript
import { useState, useEffect } from 'react';
import { dashboardService, type DashboardStats } from '../services/dashboard.service';

export function useDashboardStats() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchStats = async () => {
    try {
      setLoading(true);
      const data = await dashboardService.getStats();
      setStats(data);
      setError(null);
    } catch (err) {
      setError('Failed to fetch dashboard statistics');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchStats();
  }, []);

  return { stats, loading, error, refetch: fetchStats };
}
```

**Step 2: Commit**

```bash
git add frontend/src/hooks/useDashboard.ts
git commit -m "feat: add useDashboardStats hook"
```

---

## Task 5: Update Dashboard Types

**Files:**
- Modify: `frontend/src/types/index.ts`

**Step 1: Add dashboard types**

Add to the end of `frontend/src/types/index.ts`:
```typescript
// Dashboard Types
export interface DashboardStats {
  active_projects: number;
  pending_quotations: number;
  win_rate: number;
  total_quotation_value: number;
}
```

**Step 2: Commit**

```bash
git add frontend/src/types/index.ts
git commit -m "feat: add dashboard types"
```

---

## Task 6: Update Dashboard Page - Stats Section

**Files:**
- Modify: `frontend/src/pages/DashboardPage.tsx`

**Step 1: Replace the stats section with real data**

Replace the entire file content with:

```typescript
import { useAuth } from '../hooks/useAuth';
import { useDashboardStats } from '../hooks/useDashboard';
import { useNavigate } from 'react-router-dom';
import { projectsService } from '../services/projects.service';
import { useEffect, useState } from 'react';
import type { Project } from '../types';

export default function DashboardPage() {
  const { user } = useAuth();
  const { stats, loading: statsLoading, error: statsError } = useDashboardStats();
  const navigate = useNavigate();
  const [recentProjects, setRecentProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);

  useEffect(() => {
    const fetchRecentProjects = async () => {
      try {
        const data = await projectsService.getProjects(undefined, undefined);
        // Sort by updated_at and take first 5
        const sorted = data
          .sort((a, b) => new Date(b.updated_at || b.created_at).getTime() - new Date(a.updated_at || a.created_at).getTime())
          .slice(0, 5);
        setRecentProjects(sorted);
      } catch (err) {
        console.error('Failed to fetch recent projects:', err);
      } finally {
        setProjectsLoading(false);
      }
    };
    fetchRecentProjects();
  }, []);

  const handleQuickAction = (action: string) => {
    switch (action) {
      case 'new-project':
        navigate('/projects');
        break;
      case 'new-quote':
        navigate('/projects');
        break;
      case 'upload-catalog':
        navigate('/catalog');
        break;
      case 'view-reports':
        // TODO: Navigate to reports page when implemented
        alert('Reports coming soon!');
        break;
    }
  };

  const formatCurrency = (value: number) => {
    if (value >= 1000000) {
      return `$${(value / 1000000).toFixed(1)}M`;
    }
    if (value >= 1000) {
      return `$${(value / 1000).toFixed(1)}K`;
    }
    return `$${value.toFixed(0)}`;
  };

  const formatWinRate = (rate: number) => {
    return `${rate.toFixed(0)}%`;
  };

  return (
    <div className="p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
        <p className="mt-1 text-gray-600">
          Welcome back, {user?.username}
        </p>
      </div>

      {/* Error Banner */}
      {statsError && (
        <div className="mb-6 bg-red-50 border border-red-200 rounded-lg p-4 flex items-center justify-between">
          <p className="text-red-700">{statsError}</p>
          <button
            onClick={() => window.location.reload()}
            className="px-3 py-1 bg-red-600 text-white rounded hover:bg-red-700"
          >
            Retry
          </button>
        </div>
      )}

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        {statsLoading ? (
          // Loading skeletons
          [1, 2, 3, 4].map((i) => (
            <div
              key={i}
              className="bg-white rounded-lg shadow-sm p-6 border border-gray-200 animate-pulse"
            >
              <div className="h-4 bg-gray-200 rounded w-24 mb-4"></div>
              <div className="h-8 bg-gray-200 rounded w-16"></div>
            </div>
          ))
        ) : (
          <>
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Active Projects</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">
                {stats?.active_projects ?? '—'}
              </p>
            </div>
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Pending Quotations</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">
                {stats?.pending_quotations ?? '—'}
              </p>
            </div>
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Win Rate</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">
                {stats !== null ? formatWinRate(stats.win_rate) : '—'}
              </p>
            </div>
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Total Quotation Value</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">
                {stats !== null ? formatCurrency(stats.total_quotation_value) : '—'}
              </p>
            </div>
          </>
        )}
      </div>

      {/* Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Recent Projects */}
        <div className="bg-white rounded-lg shadow-sm border border-gray-200">
          <div className="p-4 border-b border-gray-200">
            <h2 className="text-lg font-semibold text-gray-900">Recent Projects</h2>
          </div>
          <div className="divide-y divide-gray-200">
            {projectsLoading ? (
              [1, 2, 3].map((i) => (
                <div key={i} className="p-4 animate-pulse">
                  <div className="h-4 bg-gray-200 rounded w-3/4 mb-2"></div>
                  <div className="h-3 bg-gray-200 rounded w-1/2"></div>
                </div>
              ))
            ) : recentProjects.length === 0 ? (
              <div className="p-4 text-center text-gray-500">
                No projects yet. Create your first project to get started.
              </div>
            ) : (
              recentProjects.map((project) => (
                <div
                  key={project.id}
                  onClick={() => navigate(`/projects/${project.id}`)}
                  className="p-4 hover:bg-gray-50 transition-colors cursor-pointer"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-medium text-gray-900">{project.name}</p>
                      <p className="text-sm text-gray-500">{project.customer_name}</p>
                    </div>
                    <span className={`px-2 py-1 text-xs font-medium rounded-full ${
                      project.status === 'under_review' ? 'bg-yellow-100 text-yellow-700' :
                      project.status === 'draft' ? 'bg-gray-100 text-gray-700' :
                      project.status === 'submitted' ? 'bg-blue-100 text-blue-700' :
                      project.status === 'won' ? 'bg-green-100 text-green-700' :
                      'bg-red-100 text-red-700'
                    }`}>
                      {project.status.replace('_', ' ')}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Quick Actions */}
        <div className="bg-white rounded-lg shadow-sm border border-gray-200">
          <div className="p-4 border-b border-gray-200">
            <h2 className="text-lg font-semibold text-gray-900">Quick Actions</h2>
          </div>
          <div className="p-4 grid grid-cols-2 gap-4">
            <button
              onClick={() => handleQuickAction('new-project')}
              className="p-4 border-2 border-dashed border-gray-300 rounded-lg hover:border-primary-500 hover:bg-primary-50 transition-colors text-left"
            >
              <svg className="w-8 h-8 text-primary-600 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
              </svg>
              <p className="font-medium text-gray-900">New Project</p>
              <p className="text-sm text-gray-500">Create RFP</p>
            </button>
            <button
              onClick={() => handleQuickAction('new-quote')}
              className="p-4 border-2 border-dashed border-gray-300 rounded-lg hover:border-primary-500 hover:bg-primary-50 transition-colors text-left"
            >
              <svg className="w-8 h-8 text-primary-600 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
              <p className="font-medium text-gray-900">New Quote</p>
              <p className="text-sm text-gray-500">Generate pricing</p>
            </button>
            <button
              onClick={() => handleQuickAction('upload-catalog')}
              className="p-4 border-2 border-dashed border-gray-300 rounded-lg hover:border-primary-500 hover:bg-primary-50 transition-colors text-left"
            >
              <svg className="w-8 h-8 text-primary-600 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
              </svg>
              <p className="font-medium text-gray-900">Upload Catalog</p>
              <p className="text-sm text-gray-500">Import pricing</p>
            </button>
            <button
              onClick={() => handleQuickAction('view-reports')}
              className="p-4 border-2 border-dashed border-gray-300 rounded-lg hover:border-primary-500 hover:bg-primary-50 transition-colors text-left"
            >
              <svg className="w-8 h-8 text-primary-600 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
              </svg>
              <p className="font-medium text-gray-900">View Reports</p>
              <p className="text-sm text-gray-500">Analytics</p>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
```

**Step 2: Commit**

```bash
git add frontend/src/pages/DashboardPage.tsx
git commit -m "feat: update dashboard with real data and navigation"
```

---

## Task 7: Backend Unit Tests

**Files:**
- Create: `backend/tests/test_dashboard_api.py`

**Step 1: Write dashboard API tests**

```python
"""Tests for dashboard API endpoints."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.core.security import create_access_token
from app.models import User, Project, Quotation


client = TestClient(app)


@pytest.fixture
def test_user_with_projects(db: Session):
    """Create a test user with sample projects."""
    user = User(
        username="dashboard_user",
        email="dashboard@test.com",
        role="sales",
        hashed_password="hash"
    )
    db.add(user)
    db.commit()

    # Create sample projects
    projects = [
        Project(name="Active Project 1", customer_name="Customer A", status="draft", owner_id=user.id),
        Project(name="Active Project 2", customer_name="Customer B", status="under_review", owner_id=user.id),
        Project(name="Won Project", customer_name="Customer C", status="won", owner_id=user.id),
        Project(name="Lost Project", customer_name="Customer D", status="lost", owner_id=user.id),
    ]
    for project in projects:
        db.add(project)
    db.commit()

    return user


@pytest.fixture
def auth_headers(test_user_with_projects: User):
    """Create auth headers for test user."""
    token = create_access_token(test_user_with_projects.id)
    return {"Authorization": f"Bearer {token}"}


def test_get_dashboard_stats(db: Session, test_user_with_projects: User, auth_headers: dict):
    """Test getting dashboard statistics."""
    response = client.get("/api/v1/dashboard/stats", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()

    assert "active_projects" in data
    assert "pending_quotations" in data
    assert "win_rate" in data
    assert "total_quotation_value" in data

    # Verify active projects count (draft + under_review)
    assert data["active_projects"] == 2

    # Verify win rate (1 won out of 2 completed = 50%)
    assert data["win_rate"] == 50.0


def test_get_dashboard_stats_empty_db(db: Session):
    """Test dashboard stats with no projects."""
    # Create user with no projects
    user = User(
        username="empty_user",
        email="empty@test.com",
        role="sales",
        hashed_password="hash"
    )
    db.add(user)
    db.commit()

    token = create_access_token(user.id)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get("/api/v1/dashboard/stats", headers=headers)

    assert response.status_code == 200
    data = response.json()

    assert data["active_projects"] == 0
    assert data["pending_quotations"] == 0
    assert data["win_rate"] == 0.0
    assert data["total_quotation_value"] == 0.0


def test_get_dashboard_stats_unauthorized():
    """Test dashboard stats without authentication."""
    response = client.get("/api/v1/dashboard/stats")

    assert response.status_code == 401
```

**Step 2: Run tests**

Run: `pytest backend/tests/test_dashboard_api.py -v`
Expected: All tests pass

**Step 3: Commit**

```bash
git add backend/tests/test_dashboard_api.py
git commit -m "test: add dashboard API unit tests"
```

---

## Task 8: Frontend Tests

**Files:**
- Create: `frontend/src/hooks/__tests__/useDashboard.test.ts`

**Step 1: Write hook tests**

```typescript
import { renderHook, waitFor } from '@testing-library/react';
import { useDashboardStats } from '../useDashboard';
import { dashboardService } from '../../services/dashboard.service';

// Mock the dashboard service
jest.mock('../../services/dashboard.service');

describe('useDashboardStats', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('should fetch stats successfully', async () => {
    const mockStats = {
      active_projects: 12,
      pending_quotations: 5,
      win_rate: 68.5,
      total_quotation_value: 1250000,
    };

    (dashboardService.getStats as jest.Mock).mockResolvedValue(mockStats);

    const { result } = renderHook(() => useDashboardStats());

    expect(result.current.loading).toBe(true);

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.stats).toEqual(mockStats);
    expect(result.current.error).toBeNull();
  });

  it('should handle error', async () => {
    (dashboardService.getStats as jest.Mock).mockRejectedValue(
      new Error('API Error')
    );

    const { result } = renderHook(() => useDashboardStats());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.stats).toBeNull();
    expect(result.current.error).toBe('Failed to fetch dashboard statistics');
  });

  it('should refetch stats when calling refetch', async () => {
    const mockStats = {
      active_projects: 10,
      pending_quotations: 3,
      win_rate: 60.0,
      total_quotation_value: 500000,
    };

    (dashboardService.getStats as jest.Mock).mockResolvedValue(mockStats);

    const { result } = renderHook(() => useDashboardStats());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    // Clear the mock to track new calls
    (dashboardService.getStats as jest.Mock).mockClear();

    // Call refetch
    result.current.refetch();

    await waitFor(() => {
      expect(dashboardService.getStats).toHaveBeenCalledTimes(1);
    });
  });
});
```

**Step 2: Run tests**

Run: `cd frontend && npm test -- useDashboard.test.ts`
Expected: All tests pass

**Step 3: Commit**

```bash
git add frontend/src/hooks/__tests__/useDashboard.test.ts
git commit -m "test: add useDashboard hook tests"
```

---

## Task 9: Manual Testing

**Step 1: Start backend server**

Run: `cd backend && uvicorn app.main:app --reload --port 8000`

**Step 2: Start frontend server**

Run: `cd frontend && npm run dev`

**Step 3: Test dashboard in browser**

1. Navigate to `http://localhost:5173`
2. Login with valid credentials
3. Verify dashboard loads without errors
4. Check stats display correctly
5. Verify recent projects list shows actual data
6. Click each quick action button and verify navigation
7. Test error state by stopping backend server

**Step 4: Test empty state**

1. Create a new user with no projects
2. Login as new user
3. Verify stats show 0 values
4. Verify "No projects yet" message appears

**Step 5: Final commit**

```bash
git add .
git commit -m "test: complete manual testing verification"
```

---

## Summary

This implementation plan:
1. Creates backend schema and API endpoint for dashboard statistics
2. Creates frontend service and hook for data fetching
3. Updates the DashboardPage to display real data
4. Implements quick action navigation
5. Adds comprehensive backend and frontend tests
6. Includes manual testing verification

Total estimated tasks: 9
Total estimated commits: 9
