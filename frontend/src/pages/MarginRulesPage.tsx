import { useEffect, useState } from 'react';
import { marginService } from '../services/margin.service';
import { projectsService, quotationsService } from '../services/projects.service';
import type {
  MarginRule,
  MarginRuleCreate,
  MarginRuleBindingTargetType,
  Project,
  Quotation,
} from '../types';

export default function MarginRulesPage() {
  const [rules, setRules] = useState<MarginRule[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showBindModal, setShowBindModal] = useState(false);
  const [editingRuleId, setEditingRuleId] = useState<number | null>(null);
  const [bindingRuleId, setBindingRuleId] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [bindingSaving, setBindingSaving] = useState(false);
  const [bindTargetType, setBindTargetType] = useState<MarginRuleBindingTargetType>('quotation');
  const [bindProjects, setBindProjects] = useState<Project[]>([]);
  const [bindQuotations, setBindQuotations] = useState<Quotation[]>([]);
  const [bindProjectId, setBindProjectId] = useState('');
  const [bindQuotationId, setBindQuotationId] = useState('');
  const [bindTargetLoading, setBindTargetLoading] = useState(false);
  const [bindPriorityOverride, setBindPriorityOverride] = useState('');

  const extractApiErrorDetail = (error: unknown, fallback: string) => {
    if (
      typeof error === 'object'
      && error !== null
      && 'response' in error
      && typeof (error as { response?: unknown }).response === 'object'
      && (error as { response?: unknown }).response !== null
    ) {
      const response = (error as { response?: { data?: { detail?: unknown } } }).response;
      const detail = response?.data?.detail;
      if (typeof detail === 'string' && detail.trim()) {
        return detail;
      }
    }
    return fallback;
  };
  const [newRule, setNewRule] = useState<MarginRuleCreate>({
    rule_name: '',
    priority: 10,
    conditions: { cost_type: 'hardware' },
    action: { markup_percentage: 20 },
    is_active: true,
  });

  const statusColors: Record<string, string> = {
    draft: 'bg-gray-100 text-gray-700',
    in_review: 'bg-yellow-100 text-yellow-700',
    released: 'bg-green-100 text-green-700',
    archived: 'bg-red-100 text-red-700',
  };

  const loadRules = async () => {
    try {
      setLoading(true);
      const data = await marginService.getMarginRules();
      setRules(data);
      setError(null);
    } catch {
      setError('Failed to load margin rules');
      setRules([
        {
          id: 1,
          rule_name: 'MVP Hardware Markup',
          description: 'Fallback local rule for demo mode',
          priority: 10,
          conditions: { cost_type: 'hardware' },
          action: { markup_percentage: 20 },
          status: 'draft',
          is_active: true,
          active_from: new Date().toISOString(),
          created_at: new Date().toISOString(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRules();
  }, []);

  const handleCreateOrUpdateRule = async () => {
    if (!newRule.rule_name?.trim()) {
      setError('Rule name is required');
      return;
    }

    try {
      setSaving(true);
      if (editingRuleId) {
        const updated = await marginService.updateMarginRule(editingRuleId, newRule);
        setRules((prev) => prev.map((rule) => (rule.id === editingRuleId ? updated : rule)));
      } else {
        const created = await marginService.createMarginRule(newRule);
        setRules((prev) => [created, ...prev]);
      }
      setShowCreateModal(false);
      setEditingRuleId(null);
      setError(null);
    } catch {
      setError(editingRuleId ? 'Failed to update margin rule' : 'Failed to create margin rule');
    } finally {
      setSaving(false);
    }
  };

  const draftCount = rules.filter((rule) => rule.status === 'draft').length;
  const reviewCount = rules.filter((rule) => rule.status === 'in_review').length;
  const releasedCount = rules.filter((rule) => rule.status === 'released').length;

  const handleOpenEdit = (rule: MarginRule) => {
    setEditingRuleId(rule.id);
    setNewRule({
      rule_name: rule.rule_name,
      description: rule.description,
      priority: rule.priority,
      conditions: rule.conditions,
      action: rule.action,
      is_active: rule.is_active,
    });
    setShowCreateModal(true);
  };

  const handleSubmitReview = async (ruleId: number) => {
    try {
      const updated = await marginService.submitForReview(ruleId);
      setRules((prev) => prev.map((rule) => (rule.id === ruleId ? updated : rule)));
      setError(null);
    } catch {
      setError('Failed to submit rule for review');
    }
  };

  const handleRelease = async (ruleId: number) => {
    try {
      const updated = await marginService.releaseMarginRule(ruleId);
      setRules((prev) => prev.map((rule) => (rule.id === ruleId ? updated : rule)));
      setError(null);
    } catch {
      setError('Failed to release rule');
    }
  };

  const handleArchive = async (ruleId: number) => {
    try {
      const updated = await marginService.archiveMarginRule(ruleId);
      setRules((prev) => prev.map((rule) => (rule.id === ruleId ? updated : rule)));
      setError(null);
    } catch {
      setError('Failed to archive rule');
    }
  };

  const handleOpenBind = (ruleId: number) => {
    setBindingRuleId(ruleId);
    setBindTargetType('quotation');
    setBindProjectId('');
    setBindQuotationId('');
    setBindPriorityOverride('');
    setBindProjects([]);
    setBindQuotations([]);
    setShowBindModal(true);
  };

  const loadBindProjects = async () => {
    setBindTargetLoading(true);
    try {
      const projects = await projectsService.getProjects();
      const activeProjects = projects.filter((project) => !['won', 'lost'].includes(project.status));
      setBindProjects(activeProjects);

      if (activeProjects.length > 0) {
        setBindProjectId(String(activeProjects[0].id));
      } else {
        setBindProjectId('');
      }
    } catch {
      setError('Failed to load active projects for binding');
      setBindProjects([]);
      setBindProjectId('');
    } finally {
      setBindTargetLoading(false);
    }
  };

  const loadBindQuotations = async (projectId: number) => {
    setBindTargetLoading(true);
    try {
      const quotations = await quotationsService.getQuotations(projectId);
      const activeQuotations = quotations.filter((quotation) => ['draft', 'approved'].includes(quotation.status));
      setBindQuotations(activeQuotations);
      if (activeQuotations.length > 0) {
        setBindQuotationId(String(activeQuotations[0].id));
      } else {
        setBindQuotationId('');
      }
    } catch {
      setError('Failed to load active quotations for binding');
      setBindQuotations([]);
      setBindQuotationId('');
    } finally {
      setBindTargetLoading(false);
    }
  };

  const handleRefreshBindTargets = async () => {
    if (bindTargetType === 'global') return;

    await loadBindProjects();

    if (bindTargetType === 'quotation') {
      const projectId = Number(bindProjectId);
      if (Number.isFinite(projectId) && projectId > 0) {
        await loadBindQuotations(projectId);
      }
    }
  };

  useEffect(() => {
    if (!showBindModal || bindTargetType === 'global') return;
    void loadBindProjects();
  }, [showBindModal, bindTargetType]);

  useEffect(() => {
    if (!showBindModal || bindTargetType !== 'quotation') return;
    const projectId = Number(bindProjectId);
    if (!Number.isFinite(projectId) || projectId <= 0) {
      setBindQuotations([]);
      setBindQuotationId('');
      return;
    }
    void loadBindQuotations(projectId);
  }, [showBindModal, bindTargetType, bindProjectId]);

  useEffect(() => {
    if (!showBindModal || bindTargetType === 'global') return;

    const timer = window.setInterval(() => {
      void handleRefreshBindTargets();
    }, 10000);

    return () => {
      window.clearInterval(timer);
    };
  }, [showBindModal, bindTargetType, bindProjectId]);

  const handleCreateBinding = async () => {
    if (!bindingRuleId) {
      setError('Rule selection is missing for binding');
      return;
    }

    const priorityOverride = bindPriorityOverride.trim() ? Number(bindPriorityOverride) : undefined;
    if (
      bindPriorityOverride.trim()
      && (priorityOverride === undefined || !Number.isFinite(priorityOverride) || priorityOverride < 0)
    ) {
      setError('Priority override must be a valid non-negative number');
      return;
    }

    try {
      setBindingSaving(true);
      if (bindTargetType === 'global') {
        await marginService.bindMarginRuleGlobal(bindingRuleId, {
          priority_override: priorityOverride,
          is_enabled: true,
        });
      } else {
        const selectedProjectId = Number(bindProjectId);
        if (!Number.isFinite(selectedProjectId) || selectedProjectId <= 0) {
          setError('Please choose a project to bind this rule');
          return;
        }

        if (bindTargetType === 'project') {
          await marginService.bindMarginRuleProject(bindingRuleId, selectedProjectId, {
            priority_override: priorityOverride,
            is_enabled: true,
          });
        } else {
          const selectedQuotationId = Number(bindQuotationId);
          if (!Number.isFinite(selectedQuotationId) || selectedQuotationId <= 0) {
            setError('Please choose an active quotation to bind this rule');
            return;
          }

          await marginService.bindMarginRuleQuotation(bindingRuleId, selectedQuotationId, {
            priority_override: priorityOverride,
            is_enabled: true,
          });
        }
      }

      setShowBindModal(false);
      setBindingRuleId(null);
      setError(null);
    } catch (error) {
      setError(extractApiErrorDetail(error, 'Failed to create rule binding.'));
    } finally {
      setBindingSaving(false);
    }
  };

  return (
    <div className="p-8">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Margin Rules</h1>
          <p className="mt-1 text-gray-600">Draft, review, release, and bind to project/quotation (binding now applies immediately for affected quotations)</p>
        </div>
        <button
          onClick={() => {
            setEditingRuleId(null);
            setNewRule({
              rule_name: '',
              priority: 10,
              conditions: { cost_type: 'hardware' },
              action: { markup_percentage: 20 },
              is_active: true,
            });
            setShowCreateModal(true);
          }}
          className="px-4 py-2 bg-primary-600 text-white rounded-md hover:bg-primary-700 transition-colors"
        >
          Create Rule
        </button>
      </div>

      <div className="mb-6">
        <p className="mb-3 text-sm font-medium text-gray-700">Rule Lifecycle Overview</p>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-white rounded-lg border border-gray-200 p-4">
          <p className="text-xs text-gray-500">Total Rules</p>
          <p className="text-lg font-semibold text-gray-900">{rules.length}</p>
        </div>
        <div className="bg-white rounded-lg border border-gray-200 p-4">
          <p className="text-xs text-gray-500">Draft</p>
          <p className="text-lg font-semibold text-gray-900">{draftCount}</p>
        </div>
        <div className="bg-white rounded-lg border border-gray-200 p-4">
          <p className="text-xs text-gray-500">In Review</p>
          <p className="text-lg font-semibold text-gray-900">{reviewCount}</p>
        </div>
        <div className="bg-white rounded-lg border border-gray-200 p-4">
          <p className="text-xs text-gray-500">Released</p>
          <p className="text-lg font-semibold text-green-700">{releasedCount}</p>
        </div>
        </div>
      </div>

      {error && (
        <div className="mb-4 px-4 py-2 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-md">
          {error}
        </div>
      )}

      <div className="bg-white rounded-lg shadow-sm border border-gray-200">
        <table className="w-full">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Rule Name</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Priority</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Conditions</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Action</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Status</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Lifecycle</th>
              <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {loading && (
              <tr>
                <td className="px-4 py-4 text-sm text-gray-500" colSpan={7}>Loading margin rules…</td>
              </tr>
            )}
            {!loading && rules.length === 0 && (
              <tr>
                <td className="px-4 py-4 text-sm text-gray-500" colSpan={7}>No margin rules yet.</td>
              </tr>
            )}
            {!loading && rules.map((rule) => (
              <tr key={rule.id} className="hover:bg-gray-50">
                <td className="px-4 py-3 text-sm text-gray-900 font-medium">
                  {rule.rule_name}
                  {rule.rule_code && (
                    <p className="text-xs text-gray-500 mt-1">ID: {rule.rule_code}</p>
                  )}
                  {rule.description && (
                    <p className="text-xs text-gray-500 mt-1">{rule.description}</p>
                  )}
                </td>
                <td className="px-4 py-3 text-sm text-gray-900">
                  <span className="inline-flex items-center justify-center w-6 h-6 bg-gray-100 rounded text-xs font-medium">
                    {rule.priority}
                  </span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  {rule.conditions ? (
                    <code className="bg-gray-100 px-2 py-1 rounded text-xs">
                      {JSON.stringify(rule.conditions)}
                    </code>
                  ) : (
                    <span className="text-gray-400">Any</span>
                  )}
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  {rule.action ? (
                    <code className="bg-gray-100 px-2 py-1 rounded text-xs">
                      {JSON.stringify(rule.action)}
                    </code>
                  ) : (
                    <span className="text-gray-400">None</span>
                  )}
                </td>
                <td className="px-4 py-3 text-sm">
                  <span className={`inline-flex items-center px-2 py-1 text-xs font-medium rounded-full ${statusColors[rule.status] || 'bg-gray-100 text-gray-700'}`}>
                    {rule.status.replace('_', ' ')}
                  </span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-600">
                  <p>Reviewed: {rule.reviewed_at ? new Date(rule.reviewed_at).toLocaleDateString() : '-'}</p>
                  <p>Released: {rule.released_at ? new Date(rule.released_at).toLocaleDateString() : '-'}</p>
                </td>
                <td className="px-4 py-3 text-right text-sm">
                  {rule.status === 'draft' && (
                    <>
                      <button onClick={() => handleOpenEdit(rule)} className="text-primary-600 hover:text-primary-700 mr-2">Edit</button>
                      <button onClick={() => handleSubmitReview(rule.id)} className="text-primary-600 hover:text-primary-700 mr-2">Submit Review</button>
                    </>
                  )}
                  {rule.status === 'in_review' && (
                    <button onClick={() => handleRelease(rule.id)} className="text-primary-600 hover:text-primary-700 mr-2">Release</button>
                  )}
                  {rule.status === 'released' && (
                    <>
                      <button onClick={() => handleOpenBind(rule.id)} className="text-primary-600 hover:text-primary-700 mr-2">Bind Rule</button>
                      <button onClick={() => handleArchive(rule.id)} className="text-red-600 hover:text-red-700 mr-2">Archive</button>
                    </>
                  )}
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
              <h2 className="text-lg font-semibold text-gray-900">{editingRuleId ? 'Edit Margin Rule' : 'Create Margin Rule'}</h2>
              <button
                onClick={() => setShowCreateModal(false)}
                className="text-gray-500 hover:text-gray-700"
              >
                ✕
              </button>
            </div>
            <div className="p-4 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Rule Name</label>
                <input
                  value={newRule.rule_name}
                  onChange={(e) => setNewRule((prev) => ({ ...prev, rule_name: e.target.value }))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Priority</label>
                  <input
                    type="number"
                    min={1}
                    value={newRule.priority || 10}
                    onChange={(e) => setNewRule((prev) => ({ ...prev, priority: Number(e.target.value) }))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Markup %</label>
                  <input
                    type="number"
                    min={0}
                    value={Number((newRule.action as any)?.markup_percentage || 0)}
                    onChange={(e) =>
                      setNewRule((prev) => ({
                        ...prev,
                        action: { ...(prev.action || {}), markup_percentage: Number(e.target.value) },
                      }))
                    }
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
                onClick={handleCreateOrUpdateRule}
                disabled={saving}
                className="px-4 py-2 bg-primary-600 text-white rounded-md hover:bg-primary-700 disabled:opacity-60"
              >
                {saving ? (editingRuleId ? 'Saving…' : 'Creating…') : (editingRuleId ? 'Save Rule' : 'Create Rule')}
              </button>
            </div>
          </div>
        </div>
      )}

      {showBindModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-lg bg-white rounded-lg shadow-lg border border-gray-200">
            <div className="px-4 py-3 border-b border-gray-200 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-gray-900">Bind Released Rule</h2>
              <button
                onClick={() => setShowBindModal(false)}
                className="text-gray-500 hover:text-gray-700"
              >
                ✕
              </button>
            </div>
            <div className="p-4 space-y-4">
              <div className="flex items-center justify-end">
                <button
                  onClick={() => void handleRefreshBindTargets()}
                  disabled={bindTargetType === 'global' || bindTargetLoading}
                  className="px-3 py-1.5 border border-gray-300 text-gray-700 rounded-md hover:bg-gray-50 disabled:opacity-60"
                >
                  {bindTargetLoading ? 'Refreshing…' : 'Refresh Lists'}
                </button>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Target Scope</label>
                <select
                  value={bindTargetType}
                  onChange={(e) => setBindTargetType(e.target.value as MarginRuleBindingTargetType)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                >
                  <option value="quotation">Quotation</option>
                  <option value="project">Project</option>
                  <option value="global">Global</option>
                </select>
              </div>

              {bindTargetType !== 'global' && (
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Project ID</label>
                  <select
                    value={bindProjectId}
                    onChange={(e) => setBindProjectId(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                    disabled={bindTargetLoading || bindProjects.length === 0}
                  >
                    {bindProjects.length === 0 && <option value="">No active projects available</option>}
                    {bindProjects.map((project) => (
                      <option key={project.id} value={project.id}>
                        {project.id} - {project.name} ({project.status})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {bindTargetType === 'quotation' && (
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Active Quotation ID</label>
                  <select
                    value={bindQuotationId}
                    onChange={(e) => setBindQuotationId(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                    disabled={bindTargetLoading || bindQuotations.length === 0}
                  >
                    {bindQuotations.length === 0 && <option value="">No active quotations in selected project</option>}
                    {bindQuotations.map((quotation) => (
                      <option key={quotation.id} value={quotation.id}>
                        {quotation.id} - v{quotation.version_number} ({quotation.status})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Priority Override (optional)</label>
                <input
                  type="number"
                  min={0}
                  value={bindPriorityOverride}
                  onChange={(e) => setBindPriorityOverride(e.target.value)}
                  placeholder="Leave empty to use rule priority"
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                />
              </div>
            </div>
            <div className="px-4 py-3 border-t border-gray-200 flex justify-end gap-2">
              <button
                onClick={() => setShowBindModal(false)}
                className="px-4 py-2 border border-gray-300 text-gray-700 rounded-md hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={handleCreateBinding}
                disabled={bindingSaving}
                className="px-4 py-2 bg-primary-600 text-white rounded-md hover:bg-primary-700 disabled:opacity-60"
              >
                {bindingSaving ? 'Binding…' : 'Bind Rule'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
