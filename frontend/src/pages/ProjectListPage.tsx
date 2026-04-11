import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { projectsService } from '../services/projects.service';
import type { Project, ProjectCreate } from '../types';

export default function ProjectListPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [filterStatus, setFilterStatus] = useState('');
  const [showArchived, setShowArchived] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [saving, setSaving] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [newProject, setNewProject] = useState<ProjectCreate>({
    name: '',
    customer_name: '',
    region: 'Singapore',
    opportunity_type: 'RFP',
    rfp_pricing_model: 'managed_service',
    card_volume_forecast_5y: 0,
    card_volume_forecast_10y: 0,
    transaction_volume_forecast_5y: 0,
    transaction_volume_forecast_10y: 0,
    status: 'draft',
  });

  const formatIntegerInput = (value: number | null | undefined) => {
    const numeric = Number(value ?? 0);
    const rounded = Number.isFinite(numeric) ? Math.round(numeric) : 0;
    return rounded.toLocaleString('en-US');
  };

  const parseIntegerInput = (value: string) => {
    const normalized = value.replace(/,/g, '').trim();
    if (!normalized) return 0;
    const numeric = Number(normalized);
    if (!Number.isFinite(numeric)) return 0;
    return Math.max(0, Math.round(numeric));
  };

  useEffect(() => {
    const loadProjects = async () => {
      try {
        setLoading(true);
        
        // Determine if we should fetch archived projects:
        // - "All Status" without checkbox = active projects only (draft, under_review, submitted, won, lost)
        // - "All Status" with checkbox = all projects including archived
        // - "Archived" dropdown = only archived projects
        // - Other status dropdown = only that status
        let showArchivedParam = false;
        let statusParam = undefined;
        
        if (filterStatus === 'archived') {
          // Fetch all projects so we can filter for archived
          showArchivedParam = true;
        } else if (filterStatus === '') {
          // "All Status" - include archived only if checkbox is ticked
          showArchivedParam = showArchived;
        } else {
          // Specific status - include archived if checkbox is ticked
          showArchivedParam = showArchived;
          statusParam = filterStatus;
        }
        
        const data = await projectsService.getProjects(statusParam, undefined, showArchivedParam);
        setProjects(data);
        setError(null);
      } catch {
        setError('Failed to load projects');
        setProjects([
          {
            id: 1,
            name: 'MVP Demo Project',
            customer_name: 'Demo Bank',
            region: 'Singapore',
            opportunity_type: 'RFP',
            rfp_pricing_model: 'managed_service',
            card_volume_forecast_5y: 0,
            card_volume_forecast_10y: 0,
            transaction_volume_forecast_5y: 0,
            transaction_volume_forecast_10y: 0,
            status: 'draft',
            owner_id: 1,
            created_at: new Date().toISOString(),
          },
        ]);
      } finally {
        setLoading(false);
      }
    };

    loadProjects();
  }, [filterStatus, showArchived]);

  useEffect(() => {
    if (searchParams.get('action') === 'new-project') {
      setShowCreateModal(true);
    }
  }, [searchParams]);

  const handleCreateProject = async () => {
    if (!newProject.name.trim() || !newProject.customer_name.trim()) {
      setCreateError('Project name and customer name are required');
      return;
    }

    try {
      setSaving(true);
      const created = await projectsService.createProject(newProject);
      setProjects((prev) => [created, ...prev]);
      setShowCreateModal(false);
      setCreateError(null);
      setNewProject({
        name: '',
        customer_name: '',
        region: 'Singapore',
        opportunity_type: 'RFP',
        rfp_pricing_model: 'managed_service',
        card_volume_forecast_5y: 0,
        card_volume_forecast_10y: 0,
        transaction_volume_forecast_5y: 0,
        transaction_volume_forecast_10y: 0,
        status: 'draft',
      });
    } catch (err: any) {
      setCreateError(err?.response?.data?.detail || err?.message || 'Failed to create project. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const handleArchive = async (projectId: number) => {
    try {
      await projectsService.archiveProject(projectId);
      setProjects((prev) => prev.map((p) => (p.id === projectId ? { ...p, status: 'archived' } : p)));
    } catch {
      // Error handling
    }
  };

  const handleUnarchive = async (projectId: number) => {
    try {
      await projectsService.unarchiveProject(projectId);
      setProjects((prev) => prev.map((p) => (p.id === projectId ? { ...p, status: 'draft' } : p)));
    } catch {
      // Error handling
    }
  };

  const statusColors: Record<string, string> = {
    draft: 'bg-gray-100 text-gray-700',
    under_review: 'bg-yellow-100 text-yellow-700',
    submitted: 'bg-blue-100 text-blue-700',
    won: 'bg-green-100 text-green-700',
    lost: 'bg-red-100 text-red-700',
    archived: 'bg-gray-200 text-gray-500',
  };
  const workflowProgressStatuses: Array<'draft' | 'under_review' | 'submitted'> = ['draft', 'under_review', 'submitted'];
  const workflowShortLabel: Record<'draft' | 'under_review' | 'submitted', string> = {
    draft: 'D',
    under_review: 'R',
    submitted: 'S',
  };
  const workflowLabel: Record<'draft' | 'under_review' | 'submitted', string> = {
    draft: 'Draft',
    under_review: 'Under Review',
    submitted: 'Submitted',
  };

  const getWorkflowProgressIndex = (status: string) => {
    const normalizedStatus = status === 'won' || status === 'lost' ? 'submitted' : status;
    const index = workflowProgressStatuses.indexOf(normalizedStatus as 'draft' | 'under_review' | 'submitted');
    return index >= 0 ? index : 0;
  };

  const filteredProjects = (() => {
    let result = projects;
    
    // Filter by status dropdown (for client-side filtering of archived)
    if (filterStatus === 'archived') {
      // Show only archived projects
      result = result.filter((p) => p.status === 'archived');
    } else if (filterStatus) {
      // Show specific status
      result = result.filter((p) => p.status === filterStatus);
    } else if (!showArchived) {
      // "All Status" without checkbox - exclude archived
      result = result.filter((p) => p.status !== 'archived');
    }
    // If filterStatus is '' and showArchived is true, show all projects
    
    return result;
  })();

  const searchedProjects = searchTerm.trim()
    ? filteredProjects.filter((p) =>
        p.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        p.customer_name.toLowerCase().includes(searchTerm.toLowerCase())
      )
    : filteredProjects;

  return (
    <div className="p-8">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Projects</h1>
          <p className="mt-1 text-gray-600">Manage your RFPs and service requests</p>
        </div>
        <button
          onClick={() => setShowCreateModal(true)}
          className="px-4 py-2 bg-primary-600 text-white rounded-md hover:bg-primary-700 transition-colors flex items-center gap-2"
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          New Project
        </button>
      </div>

      {error && (
        <div className="mb-4 px-4 py-2 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-md">
          {error}
        </div>
      )}

      {createError && (
        <div className="mb-4 px-4 py-2 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-md">
          {createError}
        </div>
      )}

      {/* Filters */}
      <div className="mb-6 flex gap-4">
        <select
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
        >
          <option value="">All Status</option>
          <option value="draft">Draft</option>
          <option value="under_review">Under Review</option>
          <option value="submitted">Submitted</option>
          <option value="won">Won</option>
          <option value="lost">Lost</option>
          <option value="archived">Archived</option>
        </select>
        <label className="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
          <input
            type="checkbox"
            checked={showArchived}
            onChange={(e) => setShowArchived(e.target.checked)}
            className="rounded border-gray-300 text-primary-600 focus:ring-primary-500"
          />
          Show Archived
        </label>
        <input
          type="text"
          placeholder="Search by customer..."
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          className="flex-1 px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
        />
      </div>

      {/* Projects Table */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200">
        <table className="w-full">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Project Code</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Project Name</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Customer</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Region</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Type</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Status</th>
              <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {loading && (
              <tr>
                <td className="px-4 py-4 text-sm text-gray-500" colSpan={7}>Loading projects…</td>
              </tr>
            )}
            {!loading && searchedProjects.length === 0 && (
              <tr>
                <td className="px-4 py-4 text-sm text-gray-500" colSpan={7}>No projects found.</td>
              </tr>
            )}
            {!loading && searchedProjects.map((project) => (
              <tr key={project.id} className="hover:bg-gray-50">
                <td className="px-4 py-3">
                  <span className="text-xs font-mono text-gray-600 bg-gray-100 px-2 py-1 rounded">
                    {project.project_code || '-'}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <button
                    onClick={() => navigate(`/projects/${project.id}`)}
                    className="text-sm text-primary-600 hover:text-primary-700 font-medium"
                  >
                    {project.name}
                  </button>
                </td>
                <td className="px-4 py-3 text-sm text-gray-900">{project.customer_name}</td>
                <td className="px-4 py-3 text-sm text-gray-600">{project.region || '-'}</td>
                <td className="px-4 py-3 text-sm text-gray-600">{project.opportunity_type || '-'}</td>
                <td className="px-4 py-3 text-sm">
                  <span className={`inline-flex px-2 py-1 text-xs font-medium rounded-full ${statusColors[project.status]}`}>
                    {project.status.replace('_', ' ')}
                  </span>
                  <div
                    aria-label={`Workflow progress for ${project.name}`}
                    className="group relative mt-1 flex items-center gap-1"
                  >
                    {workflowProgressStatuses.map((status, index) => {
                      const currentIndex = getWorkflowProgressIndex(project.status);
                      const isDone = currentIndex > index;
                      const isCurrent = currentIndex === index;

                      return (
                        <span
                          key={status}
                          title={workflowLabel[status]}
                          aria-current={isCurrent ? 'step' : undefined}
                          className={`inline-flex h-4 min-w-4 items-center justify-center rounded border px-1 text-[10px] font-semibold ${
                            isCurrent
                              ? 'border-primary-300 bg-primary-50 text-primary-700'
                              : isDone
                                ? 'border-green-200 bg-green-50 text-green-700'
                                : 'border-gray-200 bg-white text-gray-400'
                          }`}
                        >
                          {workflowShortLabel[status]}
                        </span>
                      );
                    })}
                    <span className="pointer-events-none absolute left-0 top-full z-10 mt-1 hidden whitespace-nowrap rounded-md bg-gray-900 px-2 py-1 text-[10px] font-medium text-white group-hover:inline-block">
                      D = Draft, R = Under Review, S = Submitted
                    </span>
                  </div>
                </td>
                <td className="px-4 py-3 text-right text-sm">
                  <button
                    onClick={() => navigate(`/projects/${project.id}?tab=chat`)}
                    className="text-primary-600 hover:text-primary-700 mr-3"
                  >
                    Chat
                  </button>
                  <button
                    onClick={() => navigate(`/projects/${project.id}`)}
                    className="text-primary-600 hover:text-primary-700 mr-3"
                  >
                    View
                  </button>
                  {project.status === 'archived' ? (
                    <button
                      onClick={() => handleUnarchive(project.id)}
                      className="text-green-600 hover:text-green-700 mr-3"
                      title="Unarchive project (restore to Won/Lost)"
                    >
                      Unarchive
                    </button>
                  ) : project.status === 'won' || project.status === 'lost' ? (
                    <button
                      onClick={() => handleArchive(project.id)}
                      className="text-gray-500 hover:text-gray-700 mr-3"
                      title="Archive project"
                    >
                      Archive
                    </button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-lg bg-white rounded-lg shadow-lg border border-gray-200">
            <div className="px-4 py-3 border-b border-gray-200 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-gray-900">Create Project</h2>
              <button
                onClick={() => setShowCreateModal(false)}
                className="text-gray-500 hover:text-gray-700"
              >
                ✕
              </button>
            </div>

            <div className="p-4 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Project Name</label>
                <input
                  value={newProject.name}
                  onChange={(e) => setNewProject((prev) => ({ ...prev, name: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  placeholder="e.g. Core Banking Platform"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Customer Name</label>
                <input
                  value={newProject.customer_name}
                  onChange={(e) => setNewProject((prev) => ({ ...prev, customer_name: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  placeholder="e.g. Bank of Singapore"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Region</label>
                  <input
                    value={newProject.region || ''}
                    onChange={(e) => setNewProject((prev) => ({ ...prev, region: e.target.value }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Type</label>
                  <select
                    value={newProject.opportunity_type || 'RFP'}
                    onChange={(e) => setNewProject((prev) => ({ ...prev, opportunity_type: e.target.value }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  >
                    <option value="RFP">RFP</option>
                    <option value="RFS">RFS</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">RFP Pricing Model</label>
                  <select
                    value={newProject.rfp_pricing_model || 'managed_service'}
                    onChange={(e) => setNewProject((prev) => ({ ...prev, rfp_pricing_model: e.target.value as 'license' | 'managed_service' }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  >
                    <option value="managed_service">Managed Service</option>
                    <option value="license">License</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Card Volume Forecast (5Y)</label>
                  <input
                    type="text"
                    inputMode="numeric"
                    value={formatIntegerInput(newProject.card_volume_forecast_5y)}
                    onChange={(e) => setNewProject((prev) => ({ ...prev, card_volume_forecast_5y: parseIntegerInput(e.target.value) }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Card Volume Forecast (10Y)</label>
                  <input
                    type="text"
                    inputMode="numeric"
                    value={formatIntegerInput(newProject.card_volume_forecast_10y)}
                    onChange={(e) => setNewProject((prev) => ({ ...prev, card_volume_forecast_10y: parseIntegerInput(e.target.value) }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Transaction Forecast (5Y)</label>
                  <input
                    type="text"
                    inputMode="numeric"
                    value={formatIntegerInput(newProject.transaction_volume_forecast_5y)}
                    onChange={(e) => setNewProject((prev) => ({ ...prev, transaction_volume_forecast_5y: parseIntegerInput(e.target.value) }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Transaction Forecast (10Y)</label>
                  <input
                    type="text"
                    inputMode="numeric"
                    value={formatIntegerInput(newProject.transaction_volume_forecast_10y)}
                    onChange={(e) => setNewProject((prev) => ({ ...prev, transaction_volume_forecast_10y: parseIntegerInput(e.target.value) }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  />
                </div>
              </div>
            </div>

            <div className="px-4 py-3 border-t border-gray-200 flex justify-end gap-2">
              <button
                onClick={() => setShowCreateModal(false)}
                className="px-4 py-2 border border-gray-300 text-gray-700 rounded-md hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={handleCreateProject}
                disabled={saving}
                className="px-4 py-2 bg-primary-600 text-white rounded-md hover:bg-primary-700 disabled:opacity-60"
              >
                {saving ? 'Creating…' : 'Create Project'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
