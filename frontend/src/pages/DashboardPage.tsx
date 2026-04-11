import { useAuth } from '../hooks/useAuth';
import { useDashboardStats } from '../hooks/useDashboard';
import { useNavigate } from 'react-router-dom';
import { useState, useEffect } from 'react';
import { projectsService } from '../services/projects.service';
import type { Project } from '../types';

export default function DashboardPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const { stats, loading: statsLoading, error: statsError, refetch: refetchStats } = useDashboardStats();
  const [recentProjects, setRecentProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<string | null>(null);

  const getProjectSortTimestamp = (project: Project): number => {
    const rawTimestamp = project.updated_at ?? project.created_at;
    const parsed = Date.parse(rawTimestamp);
    return Number.isFinite(parsed) ? parsed : 0;
  };

  const formatProjectCreatedAt = (createdAt: string): string => {
    const parsed = Date.parse(createdAt);
    if (!Number.isFinite(parsed)) return 'Unknown';
    return new Date(parsed).toISOString().slice(0, 10);
  };

  const formatProjectUpdatedAt = (updatedAt?: string | null): string | null => {
    if (!updatedAt) return null;
    const parsed = Date.parse(updatedAt);
    if (!Number.isFinite(parsed)) return null;
    return new Date(parsed).toISOString().slice(0, 10);
  };

  const getProjectTimelineLabel = (project: Project): string => {
    const created = formatProjectCreatedAt(project.created_at);
    const updated = formatProjectUpdatedAt(project.updated_at);
    return updated ? `Created: ${created} · Updated: ${updated}` : `Created: ${created}`;
  };

  // Fetch recent projects
  useEffect(() => {
    const fetchRecentProjects = async () => {
      try {
        setProjectsLoading(true);
        const data = await projectsService.getProjects();
        // Sort by updated_at descending and take top 5
        const sorted = [...data]
          .sort((a, b) => {
            const dateA = getProjectSortTimestamp(a);
            const dateB = getProjectSortTimestamp(b);
            return dateB - dateA;
          })
          .slice(0, 5);
        setRecentProjects(sorted);
        setProjectsError(null);
      } catch (err) {
        setProjectsError('Failed to fetch recent projects');
      } finally {
        setProjectsLoading(false);
      }
    };

    fetchRecentProjects();
  }, []);

  // Format currency to $1.2M, $500K format
  const formatCurrency = (value: number): string => {
    return `$${(value / 1000000).toFixed(2)}M`;
  };

  // Format win rate
  const formatWinRate = (rate: number): string => {
    return `${rate.toFixed(1)}%`;
  };

  // Handle quick action navigation
  const handleQuickAction = (action: string) => {
    switch (action) {
      case 'new-project':
        navigate('/projects?action=new-project');
        break;
      case 'ai-chat': {
        if (recentProjects.length > 0) {
          navigate(`/projects/${recentProjects[0].id}?tab=chat`);
        } else {
          navigate('/projects');
        }
        break;
      }
      case 'new-quote':
        if (recentProjects.length > 0) {
          navigate(`/projects/${recentProjects[0].id}?tab=quotations`);
        } else {
          navigate('/projects?action=new-project');
        }
        break;
      case 'upload-catalog':
        navigate('/catalog');
        break;
      case 'view-reports':
        navigate('/finance-intelligence');
        break;
      default:
        break;
    }
  };

  // Get status badge styles
  const getStatusBadgeStyles = (status: Project['status']) => {
    const styles = {
      draft: 'bg-gray-100 text-gray-700',
      under_review: 'bg-yellow-100 text-yellow-700',
      submitted: 'bg-blue-100 text-blue-700',
      won: 'bg-green-100 text-green-700',
      lost: 'bg-red-100 text-red-700',
      archived: 'bg-gray-200 text-gray-500',
    };
    return styles[status] || 'bg-gray-100 text-gray-700';
  };

  const getStatusLabel = (status: Project['status']): string => {
    const labels: Record<Project['status'], string> = {
      draft: 'Draft',
      under_review: 'Under Review',
      submitted: 'Submitted',
      won: 'Won',
      lost: 'Lost',
      archived: 'Archived',
    };
    return labels[status] || status;
  };

  // Loading skeleton component
  const StatsSkeleton = () => (
    <>
      {[1, 2, 3, 4].map((i) => (
        <div
          key={i}
          className="bg-white rounded-lg shadow-sm p-6 border border-gray-200 animate-pulse"
        >
          <div className="h-4 bg-gray-200 rounded w-24 mb-2"></div>
          <div className="h-8 bg-gray-200 rounded w-16 mt-3"></div>
          <div className="h-3 bg-gray-200 rounded w-20 mt-2"></div>
        </div>
      ))}
    </>
  );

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
          <div className="flex items-center">
            <svg className="w-5 h-5 text-red-600 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <span className="text-red-700">{statsError}</span>
          </div>
          <button
            onClick={refetchStats}
            className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 transition-colors text-sm font-medium"
          >
            Retry
          </button>
        </div>
      )}

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        {statsLoading ? (
          <StatsSkeleton />
        ) : stats ? (
          <>
            {/* Active Projects */}
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Active Projects</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">{stats.active_projects}</p>
              <p className="text-sm text-primary-600 mt-1">Currently active</p>
            </div>

            {/* Pending Quotations */}
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Pending Quotations</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">{stats.pending_quotations}</p>
              <p className="text-sm text-primary-600 mt-1">Awaiting action</p>
            </div>

            {/* Win Rate */}
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Win Rate</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">{formatWinRate(stats.win_rate)}</p>
              <p className="text-sm text-primary-600 mt-1">Success rate</p>
            </div>

            {/* Total Quotation Value */}
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Total Quotation Value</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">{formatCurrency(stats.total_quotation_value)}</p>
              <p className="text-sm text-primary-600 mt-1">All quotations</p>
            </div>
          </>
        ) : null}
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
              <div className="p-4">
                <div className="animate-pulse space-y-3">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="flex items-center justify-between">
                      <div className="flex-1">
                        <div className="h-4 bg-gray-200 rounded w-3/4 mb-2"></div>
                        <div className="h-3 bg-gray-200 rounded w-1/2"></div>
                      </div>
                      <div className="h-6 bg-gray-200 rounded-full w-16"></div>
                    </div>
                  ))}
                </div>
              </div>
            ) : projectsError ? (
              <div className="p-4 text-center text-gray-500">
                <svg className="w-12 h-12 text-gray-300 mx-auto mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
                <p>{projectsError}</p>
              </div>
            ) : recentProjects.length === 0 ? (
              <div className="p-4 text-center text-gray-500">
                <svg className="w-12 h-12 text-gray-300 mx-auto mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                <p>No projects yet</p>
                <button
                  onClick={() => handleQuickAction('new-project')}
                  className="mt-2 text-primary-600 hover:text-primary-700 font-medium"
                >
                  Create your first project
                </button>
              </div>
            ) : (
              recentProjects.map((project) => (
                <div
                  key={project.id}
                  onClick={() => navigate(`/projects/${project.id}`)}
                  className="p-4 hover:bg-gray-50 transition-colors cursor-pointer"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex-1 min-w-0">
                      <p className="font-medium text-gray-900 truncate">{project.name}</p>
                      <p className="text-sm text-gray-500 truncate">{project.customer_name}</p>
                      <p className="text-xs text-gray-400 mt-1">{getProjectTimelineLabel(project)}</p>
                    </div>
                    <span className={`px-2 py-1 text-xs font-medium rounded-full ml-2 ${getStatusBadgeStyles(project.status)}`}>
                      {getStatusLabel(project.status)}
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
              onClick={() => handleQuickAction('ai-chat')}
              className="p-4 border-2 border-dashed border-gray-300 rounded-lg hover:border-primary-500 hover:bg-primary-50 transition-colors text-left"
            >
              <svg className="w-8 h-8 text-primary-600 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
              </svg>
              <p className="font-medium text-gray-900">AI Chat</p>
              <p className="text-sm text-gray-500">Rough pricing chat</p>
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
              <p className="font-medium text-gray-900">Finance Intelligence</p>
              <p className="text-sm text-gray-500">Financial KPIs</p>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
