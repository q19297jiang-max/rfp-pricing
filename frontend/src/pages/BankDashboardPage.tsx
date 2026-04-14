import { useAuth } from '../hooks/useAuth';
import { useNavigate } from 'react-router-dom';
import { useState, useEffect } from 'react';
import { projectsService } from '../services/projects.service';
import type { Project, User } from '../types';

// ── Roles that can see bank KPI analytics (bank power users only) ──
const BANK_ANALYTICS_ROLES: Array<User['role']> = ['bank_admin', 'finance', 'architect'];

// ── Canonical stage definitions ───────────────────────────────────────────────
const STAGE_LABELS: Record<number, string> = {
  1: 'Initiate',
  2: 'Define Scope',
  3: 'Cost Estimation',
  4: 'RFP Review',
  5: 'Publish & Send',
  6: 'Evaluate & Select',
};

// ── Map a project to its pipeline stage number (1-6) ─────────────────────────
// Priority order (highest wins):
//   6 = Evaluate & Select — rfp published, or project submitted/won/lost
//   5 = Publish & Send    — baseline approved but rfp not yet published
//   4 = RFP Review        — baseline exists in technical/executive/changes_requested stage
//   3 = Cost Estimation   — any baseline exists (including rejected)
//   2 = Define Scope      — project created, scope work started
//   1 = Initiate          — brand-new project, nothing done yet
export function getProjectStageNumber(project: Project): number {
  const rfpStatus = project.rfp_status;
  const baselineStage = project.baseline_stage;

  // Stage 6 — RFP published or project in terminal state
  if (
    project.status === 'won' ||
    project.status === 'lost' ||
    project.status === 'submitted' ||
    rfpStatus === 'published'
  ) return 6;

  // Stage 5 — Baseline approved, ready to publish (or publish in progress)
  if (baselineStage === 'approved') return 5;

  // Stage 4 — Baseline exists and is in approval workflow
  if (
    baselineStage === 'technical' ||
    baselineStage === 'executive' ||
    baselineStage === 'changes_requested' ||
    baselineStage === 'rejected' ||
    project.status === 'under_review'
  ) return 4;

  // Stage 3 — Cost estimation started (workflow_state signal or rfp_status draft)
  if (
    project.workflow_state === 'estimation' ||
    rfpStatus === 'draft'
  ) return 3;

  // Stage 2 — Scope definition in progress
  if (project.workflow_state === 'scope') return 2;

  return 1;
}

// ── Action item type ──────────────────────────────────────────────────────────
type ActionItem = {
  label: string;
  project: Project;
  action: string;
  route: string;
  urgency: 'high' | 'medium';
};

function buildActionItems(projects: Project[]): ActionItem[] {
  const items: ActionItem[] = [];
  projects.forEach(p => {
    const baselineStage = p.baseline_stage;
    const rfp = p.rfp_status;

    if (
      p.status === 'under_review' ||
      baselineStage === 'technical' ||
      baselineStage === 'executive' ||
      baselineStage === 'changes_requested'
    ) {
      items.push({
        label: 'Baseline awaiting approval',
        project: p,
        action: 'Review',
        route: `/bank/projects/${p.id}`,
        urgency: 'high',
      });
    } else if (baselineStage === 'approved' && rfp !== 'published') {
      items.push({
        label: 'Ready to publish RFP',
        project: p,
        action: 'Publish',
        route: `/bank/projects/${p.id}/publish`,
        urgency: 'medium',
      });
    } else if (p.status === 'submitted' || rfp === 'published') {
      items.push({
        label: 'Vendor bids received',
        project: p,
        action: 'Evaluate',
        route: `/bank/projects/${p.id}/comparison`,
        urgency: 'medium',
      });
    } else if (p.status === 'draft' && !baselineStage) {
      // Project has no cost estimate started yet
      items.push({
        label: 'Cost estimation not started',
        project: p,
        action: 'Estimate',
        route: `/bank/projects/${p.id}/estimate`,
        urgency: 'medium',
      });
    }
  });
  return items;
}

// ── Component ─────────────────────────────────────────────────────────────────
export default function BankDashboardPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [allProjects, setAllProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<string | null>(null);

  const isInternalRole = user?.role ? BANK_ANALYTICS_ROLES.includes(user.role) : false;

  useEffect(() => {
    (async () => {
      try {
        setProjectsLoading(true);
        const data = await projectsService.getProjects(undefined, undefined, false);
        setAllProjects(data.filter(p => !p.side || p.side === 'bank'));
        setProjectsError(null);
      } catch {
        setProjectsError('Failed to fetch projects');
      } finally {
        setProjectsLoading(false);
      }
    })();
  }, []);

  const formatWinRate = (r: number) => `${r.toFixed(1)}%`;

  // KPI computations (only used when isInternalRole)
  const total = allProjects.length;
  const active = allProjects.filter(p => ['draft', 'under_review', 'submitted'].includes(p.status)).length;
  const awaitingApproval = allProjects.filter(p => p.status === 'under_review').length;
  const bidsReceived = allProjects.filter(p => p.status === 'submitted').length;
  const won = allProjects.filter(p => p.status === 'won').length;
  const lost = allProjects.filter(p => p.status === 'lost').length;
  const completed = won + lost;
  const winRate = completed > 0 ? (won / completed) * 100 : null;

  // Action items for all roles
  const needsAttention = buildActionItems(allProjects);

  return (
    <div className="p-8 max-w-5xl mx-auto">

      {/* ── Header ───────────────────────────────────────────────────────────── */}
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
        <p className="mt-1 text-gray-500">
          Welcome back, <span className="font-semibold text-gray-700">{user?.username}</span>
          <span className="mx-2 text-gray-300">·</span>
          <span className="capitalize text-gray-500">{user?.role?.replace(/_/g, ' ')}</span>
        </p>
      </div>

      {projectsError && (
        <div className="mb-6 bg-red-50 border border-red-200 rounded-xl p-4 text-red-700 text-sm">
          {projectsError}
        </div>
      )}

      {/* ── KPI cards — ONLY for internal roles (admin, bank_admin, finance, architect) ── */}
      {isInternalRole && (
        <>
          {projectsLoading ? (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-5 mb-8">
              {[1, 2, 3, 4].map(i => (
                <div key={i} className="bg-white rounded-xl shadow-sm p-6 border border-gray-200 animate-pulse">
                  <div className="h-4 bg-gray-200 rounded w-28 mb-2" />
                  <div className="h-9 bg-gray-200 rounded w-16 mt-3" />
                  <div className="h-3 bg-gray-200 rounded w-20 mt-2" />
                </div>
              ))}
            </div>
          ) : total === 0 ? null : (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-5 mb-8">
              {/* Total Projects */}
              <div
                onClick={() => navigate('/bank/projects')}
                className="bg-white rounded-xl shadow-sm p-6 border border-gray-200 cursor-pointer hover:border-primary-300 hover:shadow-md transition-all"
              >
                <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Total Projects</p>
                <p className="text-4xl font-bold text-gray-900 mt-2">{total}</p>
                <p className="text-sm mt-1 text-primary-600">{active} active</p>
              </div>

              {/* Awaiting Approval */}
              <div
                onClick={() => navigate('/bank/projects?stage=4')}
                className={`bg-white rounded-xl shadow-sm p-6 border cursor-pointer transition-all ${
                  awaitingApproval > 0
                    ? 'border-amber-200 hover:border-amber-300 hover:shadow-md'
                    : 'border-gray-200 hover:border-gray-300 hover:shadow-md'
                }`}
              >
                <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Awaiting Approval</p>
                <p className={`text-4xl font-bold mt-2 ${awaitingApproval > 0 ? 'text-amber-600' : 'text-gray-400'}`}>
                  {awaitingApproval}
                </p>
                <p className={`text-sm mt-1 ${awaitingApproval > 0 ? 'text-amber-600' : 'text-gray-400'}`}>
                  Baselines pending sign-off
                </p>
              </div>

              {/* Bids Received */}
              <div
                onClick={() => navigate('/bank/projects?stage=6')}
                className={`bg-white rounded-xl shadow-sm p-6 border cursor-pointer transition-all ${
                  bidsReceived > 0
                    ? 'border-blue-200 hover:border-blue-300 hover:shadow-md'
                    : 'border-gray-200 hover:border-gray-300 hover:shadow-md'
                }`}
              >
                <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Bids Received</p>
                <p className={`text-4xl font-bold mt-2 ${bidsReceived > 0 ? 'text-blue-600' : 'text-gray-400'}`}>
                  {bidsReceived}
                </p>
                <p className={`text-sm mt-1 ${bidsReceived > 0 ? 'text-blue-600' : 'text-gray-400'}`}>
                  Vendor responses to evaluate
                </p>
              </div>

              {/* Win Rate — only show when there are completed projects */}
              <div className="bg-white rounded-xl shadow-sm p-6 border border-gray-200">
                <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Win Rate</p>
                {winRate !== null ? (
                  <>
                    <p className={`text-4xl font-bold mt-2 ${winRate >= 50 ? 'text-green-600' : 'text-red-500'}`}>
                      {formatWinRate(winRate)}
                    </p>
                    <p className={`text-sm mt-1 ${winRate >= 50 ? 'text-green-600' : 'text-red-500'}`}>
                      {won} won · {lost} lost
                    </p>
                  </>
                ) : (
                  <>
                    <p className="text-4xl font-bold mt-2 text-gray-300">—</p>
                    <p className="text-sm mt-1 text-gray-400">No completed projects</p>
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}

      {/* ── Needs Attention — hero section for all roles ──────────────────────── */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 mb-6">
        <div className="px-6 py-5 border-b border-gray-100 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-gray-900">Needs Attention</h2>
            <p className="text-xs text-gray-500 mt-0.5">Action items that require your input</p>
          </div>
          {!projectsLoading && needsAttention.length > 0 && (
            <span className="flex items-center justify-center w-6 h-6 bg-red-500 text-white text-xs font-bold rounded-full">
              {Math.min(needsAttention.length, 9)}{needsAttention.length > 9 ? '+' : ''}
            </span>
          )}
        </div>

        <div className="p-6">
          {projectsLoading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 animate-pulse">
              {[1, 2, 3].map(i => (
                <div key={i} className="h-20 bg-gray-100 rounded-xl" />
              ))}
            </div>
          ) : needsAttention.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-10 text-center">
              <div className="w-12 h-12 rounded-full bg-green-100 flex items-center justify-center mb-3">
                <svg className="w-6 h-6 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                </svg>
              </div>
              <p className="font-semibold text-gray-700">No pending actions</p>
              <p className="text-sm text-gray-400 mt-1">You're all caught up ✓</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {needsAttention.map((item, idx) => {
                const stageNum = getProjectStageNumber(item.project);
                const stageLabel = STAGE_LABELS[stageNum] ?? `Stage ${stageNum}`;
                return (
                  <button
                    key={idx}
                    onClick={() => navigate(item.route)}
                    className={`w-full text-left p-4 rounded-xl border-2 transition-all hover:shadow-md group ${
                      item.urgency === 'high'
                        ? 'bg-red-50 border-red-200 hover:border-red-400 hover:bg-red-100'
                        : 'bg-amber-50 border-amber-200 hover:border-amber-400 hover:bg-amber-100'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2 mb-2">
                      <span className={`inline-block text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full ${
                        item.urgency === 'high'
                          ? 'bg-red-200 text-red-700'
                          : 'bg-amber-200 text-amber-700'
                      }`}>
                        {item.label}
                      </span>
                      <span className={`text-xs font-semibold flex-shrink-0 group-hover:underline ${
                        item.urgency === 'high' ? 'text-red-600' : 'text-amber-600'
                      }`}>
                        {item.action} →
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-gray-900 truncate">{item.project.name}</p>
                    <div className="flex items-center gap-1.5 mt-1">
                      {item.project.customer_name && (
                        <span className="text-xs text-gray-500 truncate">{item.project.customer_name}</span>
                      )}
                      {item.project.customer_name && (
                        <span className="text-gray-300 text-xs">·</span>
                      )}
                      <span className="text-xs text-gray-500">{stageLabel}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* ── Quick Actions ─────────────────────────────────────────────────────── */}
      <div className="flex items-center gap-4">
        <button
          onClick={() => navigate('/bank/projects?action=new-project')}
          className="flex items-center gap-2 px-5 py-2.5 bg-primary-600 text-white text-sm font-medium rounded-lg hover:bg-primary-700 transition-colors shadow-sm"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          New Project
        </button>
        <button
          onClick={() => navigate('/bank/projects')}
          className="text-sm text-primary-600 hover:text-primary-700 font-medium transition-colors"
        >
          View all projects →
        </button>
      </div>

    </div>
  );
}
