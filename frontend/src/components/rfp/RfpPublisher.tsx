import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Save, Send, ArrowLeft, Plus, Trash2, AlertCircle,
  FileText, Users, Calendar, DollarSign, CheckCircle2, XCircle, Upload
} from 'lucide-react';
import { rfpService } from '../../services/rfp.service';
import { projectsService } from '../../services/projects.service';
import { userService } from '../../services/user.service';

interface RfpPublisherProps {
  onCancel?: () => void;
  onPublished?: (projectId: number) => void;
}

interface RfpDraftData {
  title: string;
  cover_letter: string;
  requirements_summary: string;
  scope_of_work: string;
  technical_requirements: string;
  compliance_requirements: string;
  pricing_requirements: string;
  evaluation_criteria: string;
  timeline: string;
  terms_and_conditions: string;
}

interface PublishSettings {
  deadline: string;
  questions_deadline: string;
  decision_date: string;
  budget_visibility: 'exact' | 'range' | 'hidden';
  selected_suppliers: number[];
}

interface UploadedDoc {
  name: string;
  size: number;
  type: string;
}

/** Red asterisk indicator for required fields */
function Req() {
  return <span className="text-red-500 ml-1">*</span>;
}

const EVALUATION_CRITERIA_TEMPLATES = {
  technical: "Technical Solution (30%)\n- Architecture and design\n- Technology stack\n- Security measures\n- Scalability approach",
  commercial: "Commercial Proposal (25%)\n- Total cost of ownership\n- Payment terms\n- Warranty and support\n- SLA commitments",
  experience: "Relevant Experience (20%)\n- Similar project references\n- Case studies\n- Client testimonials",
  team: "Team Qualifications (15%)\n- Key personnel experience\n- Team size and structure\n- Availability and commitment",
  timeline: "Project Timeline (10%)\n- Implementation schedule\n- Milestone dates\n- Go-live plan",
};

export default function RfpPublisher({ onCancel, onPublished }: RfpPublisherProps) {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [currentStep, setCurrentStep] = useState(1);
  const [project, setProject] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  // Draft data
  const [draftData, setDraftData] = useState<RfpDraftData>({
    title: '',
    cover_letter: '',
    requirements_summary: '',
    scope_of_work: '',
    technical_requirements: '',
    compliance_requirements: '',
    pricing_requirements: '',
    evaluation_criteria: '',
    timeline: '',
    terms_and_conditions: '',
  });

  // Publish settings
  const [publishSettings, setPublishSettings] = useState<PublishSettings>({
    deadline: '',
    questions_deadline: '',
    decision_date: '',
    budget_visibility: 'hidden',
    selected_suppliers: [],
  });

  // Documents and suppliers
  const [documents, setDocuments] = useState<UploadedDoc[]>([]);
  const [suppliers, setSuppliers] = useState<Array<{ id: number; name: string; email?: string }>>([]);
  const [suppliersLoading, setSuppliersLoading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const fetchData = async () => {
      if (!id) return;
      try {
        const [projectData, draftData] = await Promise.all([
          projectsService.getProject(parseInt(id)),
          rfpService.getDraft(parseInt(id)).catch(() => null),
        ]);

        setProject(projectData);

        if (draftData) {
          setDraftData({
            title: draftData.title || '',
            cover_letter: draftData.cover_letter || '',
            requirements_summary: draftData.requirements_summary || '',
            scope_of_work: draftData.scope_of_work || '',
            technical_requirements: draftData.technical_requirements || '',
            compliance_requirements: draftData.compliance_requirements || '',
            pricing_requirements: draftData.pricing_requirements || '',
            evaluation_criteria: draftData.evaluation_criteria || '',
            timeline: draftData.timeline || '',
            terms_and_conditions: draftData.terms_and_conditions || '',
          });
        } else {
          // Initialize with project name
          setDraftData(prev => ({
            ...prev,
            title: `${projectData.name} - Request for Proposal`,
          }));
        }
      } catch (err: any) {
        setError(err.message || 'Failed to load data');
      } finally {
        setLoading(false);
      }
    };

    const fetchSuppliers = async () => {
      setSuppliersLoading(true);
      try {
        const users = await userService.getSuppliers();
        setSuppliers(users.map((u: any) => ({
          id: u.id,
          name: u.full_name || u.email,
          email: u.email,
        })));
      } catch {
        // Silently fail — supplier list will be empty but publish can still proceed
      } finally {
        setSuppliersLoading(false);
      }
    };

    fetchData();
    fetchSuppliers();
  }, [id]);

  const handleSaveDraft = async () => {
    if (!id) return;
    setSaving(true);
    setError(null);

    try {
      await rfpService.createDraft({
        project_id: parseInt(id),
        ...draftData,
      });
      setSaving(false);
      return true;
    } catch (err: any) {
      setError(err.message || 'Failed to save draft');
      setSaving(false);
      return false;
    }
  };

  const handlePublish = async () => {
    if (!id) return;

    // Validate all required fields with specific messages
    if (!draftData.title.trim()) {
      setError('RFP Title is required. Please complete Step 1.');
      setCurrentStep(1);
      return;
    }
    if (!draftData.requirements_summary.trim()) {
      setError('Requirements Summary is required. Please complete Step 1.');
      setCurrentStep(1);
      return;
    }
    if (publishSettings.selected_suppliers.length === 0) {
      setError('At least one supplier must be selected. Please complete Step 2.');
      setCurrentStep(2);
      return;
    }
    if (!publishSettings.deadline) {
      setError('Proposal Deadline is required. Please set it in Step 4.');
      return;
    }

    setPublishing(true);
    setError(null);

    try {
      // First save the draft
      await handleSaveDraft();

      // Then publish
      await rfpService.publishRfp({
        project_id: parseInt(id),
        deadline: publishSettings.deadline,
        questions_deadline: publishSettings.questions_deadline,
        decision_date: publishSettings.decision_date,
        budget_visibility: publishSettings.budget_visibility,
        supplier_ids: publishSettings.selected_suppliers,
        cover_letter: draftData.cover_letter,
        requirements_summary: draftData.requirements_summary,
      });

      setSuccess(true);
      setTimeout(() => {
        if (onPublished) {
          onPublished(parseInt(id));
        } else {
          const prefix = window.location.pathname.startsWith('/vendor') ? '/vendor' : '/bank';
          navigate(`${prefix}/projects/${id}`);
        }
      }, 2000);

    } catch (err: any) {
      setError(err.message || 'Failed to publish RFP');
      setPublishing(false);
    }
  };

  const updateDraftField = (field: keyof RfpDraftData, value: string) => {
    setDraftData(prev => ({ ...prev, [field]: value }));
  };

  const updatePublishSettings = (field: keyof PublishSettings, value: any) => {
    setPublishSettings(prev => ({ ...prev, [field]: value }));
  };

  const toggleSupplier = (supplierId: number) => {
    setPublishSettings(prev => ({
      ...prev,
      selected_suppliers: prev.selected_suppliers.includes(supplierId)
        ? prev.selected_suppliers.filter(id => id !== supplierId)
        : [...prev.selected_suppliers, supplierId],
    }));
  };

  const insertEvaluationTemplate = () => {
    const template = Object.values(EVALUATION_CRITERIA_TEMPLATES).join('\n\n');
    updateDraftField('evaluation_criteria', template);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    const newDocs: UploadedDoc[] = files.map(f => ({ name: f.name, size: f.size, type: f.type }));
    setDocuments(prev => [...prev, ...newDocs]);
    // Reset input so the same file can be re-added if removed
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleFileDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    const files = Array.from(e.dataTransfer.files);
    const newDocs: UploadedDoc[] = files.map(f => ({ name: f.name, size: f.size, type: f.type }));
    setDocuments(prev => [...prev, ...newDocs]);
  };

  const removeDocument = (index: number) => {
    setDocuments(prev => prev.filter((_, i) => i !== index));
  };

  const formatBytes = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600" />
      </div>
    );
  }

  if (success) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="bg-white rounded-lg shadow-lg p-8 text-center max-w-md">
          <div className="w-16 h-16 bg-green-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <CheckCircle2 className="h-10 w-10 text-green-600" />
          </div>
          <h2 className="text-2xl font-bold text-gray-900 mb-2">RFP Published Successfully!</h2>
          <p className="text-gray-600">
            Your RFP has been sent to {publishSettings.selected_suppliers.length} supplier(s).
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <div className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <button
                onClick={() => onCancel ? onCancel() : navigate(`${window.location.pathname.startsWith('/vendor') ? '/vendor' : '/bank'}/projects/${id}`)}
                className="p-2 hover:bg-gray-100 rounded-lg"
              >
                <ArrowLeft className="h-5 w-5 text-gray-600" />
              </button>
              <div>
                <h1 className="text-2xl font-bold text-gray-900">Publish RFP</h1>
                <p className="text-sm text-gray-500">{project?.name}</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={handleSaveDraft}
                disabled={saving}
                className="flex items-center gap-2 px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50 disabled:opacity-50"
              >
                <Save className="h-4 w-4" />
                {saving ? 'Saving...' : 'Save Draft'}
              </button>
              <button
                onClick={handlePublish}
                disabled={publishing}
                className="flex items-center gap-2 px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
              >
                <Send className="h-4 w-4" />
                {publishing ? 'Publishing...' : 'Publish RFP'}
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Error Display */}
        {error && (
          <div className="mb-6 bg-red-50 border border-red-200 rounded-lg p-4 flex items-start gap-3">
            <AlertCircle className="h-5 w-5 text-red-600 mt-0.5 flex-shrink-0" />
            <p className="text-sm text-red-700">{error}</p>
          </div>
        )}

        {/* Progress Steps */}
        <div className="mb-8 bg-white rounded-lg shadow-sm p-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            {[
              { step: 1, label: 'Review Requirements' },
              { step: 2, label: 'Select Suppliers' },
              { step: 3, label: 'Configure RFP' },
              { step: 4, label: 'Preview & Publish' },
            ].map(({ step, label }) => (
              <button
                key={step}
                onClick={() => setCurrentStep(step)}
                className={`flex items-center gap-3 px-4 py-3 rounded-lg transition-colors text-left ${
                  currentStep === step
                    ? 'bg-primary-50 text-primary-700'
                    : currentStep > step
                    ? 'bg-green-50 text-green-700'
                    : 'bg-gray-50 text-gray-600 hover:bg-gray-100'
                }`}
              >
                <div className={`w-8 h-8 rounded-full flex items-center justify-center ${
                  currentStep >= step ? 'bg-current text-white' : 'bg-gray-300'
                }`}>
                  {currentStep > step ? <CheckCircle2 className="h-5 w-5" /> : step}
                </div>
                <span className="font-medium">{label}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Step Content */}
        <div className="bg-white rounded-lg shadow-sm p-6">
          {currentStep === 1 && (
            <div className="space-y-6">
              <h2 className="text-xl font-semibold text-gray-900">Review Requirements & Budget</h2>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-lg border border-gray-200 bg-gray-50 p-4">
                  <p className="text-xs font-medium uppercase tracking-wide text-gray-500 mb-2">Project Summary</p>
                  <div className="space-y-2 text-sm text-gray-700">
                    <p><span className="font-medium text-gray-900">Project:</span> {project?.name}</p>
                    <p><span className="font-medium text-gray-900">Customer:</span> {project?.customer_name || 'Not provided'}</p>
                    <p><span className="font-medium text-gray-900">Region:</span> {project?.region || 'Not provided'}</p>
                    <p><span className="font-medium text-gray-900">Deadline:</span> {project?.deadline || 'Not set'}</p>
                  </div>
                </div>

                <div className="rounded-lg border border-gray-200 bg-gray-50 p-4">
                  <p className="text-xs font-medium uppercase tracking-wide text-gray-500 mb-2">Budget Visibility</p>
                  <div className="space-y-3">
                    <select
                      value={publishSettings.budget_visibility}
                      onChange={(e) => updatePublishSettings('budget_visibility', e.target.value)}
                      className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                    >
                      <option value="hidden">Hide budget</option>
                      <option value="range">Show budget range</option>
                      <option value="exact">Show exact budget</option>
                    </select>
                    <p className="text-xs text-gray-500">Hidden is recommended unless you want suppliers to anchor tightly to a target amount.</p>
                  </div>
                </div>
              </div>

              <div>
                <label htmlFor="rfp-title" className="block text-sm font-medium text-gray-700 mb-1">
                  RFP Title <Req />
                </label>
                <input
                  id="rfp-title"
                  type="text"
                  value={draftData.title}
                  onChange={(e) => updateDraftField('title', e.target.value)}
                  className={`w-full max-w-2xl rounded-md shadow-sm focus:border-primary-500 focus:ring-primary-500 ${!draftData.title.trim() ? 'border-red-300' : 'border-gray-300'}`}
                  placeholder="Enter a descriptive title for your RFP"
                />
                {!draftData.title.trim() && <p className="mt-1 text-xs text-red-500">Required</p>}
              </div>

              <div>
                <label htmlFor="requirements-summary" className="block text-sm font-medium text-gray-700 mb-1">
                  Requirements Summary <Req />
                </label>
                <textarea
                  id="requirements-summary"
                  value={draftData.requirements_summary}
                  onChange={(e) => updateDraftField('requirements_summary', e.target.value)}
                  rows={4}
                  className={`w-full rounded-md shadow-sm focus:border-primary-500 focus:ring-primary-500 ${!draftData.requirements_summary.trim() ? 'border-red-300' : 'border-gray-300'}`}
                  placeholder="Provide a high-level overview of the project requirements..."
                />
                {!draftData.requirements_summary.trim() && <p className="mt-1 text-xs text-red-500">Required</p>}
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Scope of Work
                </label>
                <textarea
                  value={draftData.scope_of_work}
                  onChange={(e) => updateDraftField('scope_of_work', e.target.value)}
                  rows={4}
                  className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                  placeholder="Detailed description of the work to be performed..."
                />
              </div>

              <div className="flex justify-between">
                <button
                  onClick={() => onCancel ? onCancel() : navigate(`${window.location.pathname.startsWith('/vendor') ? '/vendor' : '/bank'}/projects/${id}`)}
                  className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
                >
                  Cancel
                </button>
                <button
                  onClick={() => {
                    if (!draftData.title.trim() || !draftData.requirements_summary.trim()) {
                      setError('Please fill in the RFP Title and Requirements Summary before proceeding.');
                      return;
                    }
                    setError(null);
                    setCurrentStep(2);
                  }}
                  className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700"
                >
                  Next: Select Suppliers →
                </button>
              </div>
            </div>
          )}

          {currentStep === 2 && (
            <div className="space-y-6">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h2 className="text-xl font-semibold text-gray-900">Select Suppliers</h2>
                  <p className="mt-1 text-sm text-gray-500">Choose the suppliers you want to invite to this RFP round.</p>
                </div>
                <div className="rounded-lg bg-primary-50 px-4 py-3 text-sm text-primary-700">
                  {publishSettings.selected_suppliers.length} supplier(s) selected
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-3">
                  Invite suppliers <Req />
                </label>
                {suppliersLoading ? (
                  <div className="flex items-center gap-2 text-sm text-gray-500 py-4">
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-primary-600" />
                    Loading suppliers...
                  </div>
                ) : suppliers.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
                    <Users className="h-8 w-8 text-gray-300 mx-auto mb-2" />
                    <p className="text-sm text-gray-500">No supplier accounts found.</p>
                    <p className="text-xs text-gray-400 mt-1">Ask your admin to create supplier accounts with role "sales".</p>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {suppliers.map((supplier) => (
                      <button
                        key={supplier.id}
                        type="button"
                        onClick={() => toggleSupplier(supplier.id)}
                        className={`p-4 rounded-lg border-2 text-left transition-all ${
                          publishSettings.selected_suppliers.includes(supplier.id)
                            ? 'border-primary-500 bg-primary-50'
                            : 'border-gray-200 hover:border-gray-300'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-3">
                          <div>
                            <div className="font-medium text-gray-900">{supplier.name}</div>
                            {supplier.email && (
                              <div className="mt-1 text-sm text-gray-500">{supplier.email}</div>
                            )}
                          </div>
                          {publishSettings.selected_suppliers.includes(supplier.id) && (
                            <CheckCircle2 className="h-5 w-5 text-primary-600 flex-shrink-0" />
                          )}
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-gray-200 bg-gray-50 p-4">
                <p className="text-sm font-medium text-gray-900">Invitation guidance</p>
                <ul className="mt-2 space-y-1 text-sm text-gray-600">
                  <li>• Invite at least two suppliers when you want competitive pricing tension.</li>
                  <li>• Keep the list targeted to vendors that can realistically meet the project scope.</li>
                  <li>• You can save the draft now and return later before publishing.</li>
                </ul>
              </div>

              <div className="flex justify-between">
                <button
                  onClick={() => setCurrentStep(1)}
                  className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
                >
                  ← Back
                </button>
                <button
                  onClick={() => setCurrentStep(3)}
                  disabled={publishSettings.selected_suppliers.length === 0}
                  className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
                >
                  Next: Configure RFP →
                </button>
              </div>
            </div>
          )}

          {currentStep === 3 && (
            <div className="space-y-6">
              <h2 className="text-xl font-semibold text-gray-900">Configure RFP</h2>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Cover Letter
                    </label>
                    <textarea
                      value={draftData.cover_letter}
                      onChange={(e) => updateDraftField('cover_letter', e.target.value)}
                      rows={5}
                      className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                      placeholder="Introduce your organization and the purpose of this RFP..."
                    />
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="block text-sm font-medium text-gray-700">
                        Evaluation Criteria
                      </label>
                      <button
                        type="button"
                        onClick={insertEvaluationTemplate}
                        className="text-sm text-primary-600 hover:text-primary-700"
                      >
                        Insert Template
                      </button>
                    </div>
                    <textarea
                      value={draftData.evaluation_criteria}
                      onChange={(e) => updateDraftField('evaluation_criteria', e.target.value)}
                      rows={7}
                      className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                      placeholder="Explain how proposals will be scored and evaluated..."
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Technical Requirements
                    </label>
                    <textarea
                      value={draftData.technical_requirements}
                      onChange={(e) => updateDraftField('technical_requirements', e.target.value)}
                      rows={5}
                      className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                      placeholder="Architecture, security, interfaces, performance expectations..."
                    />
                  </div>
                </div>

                <div className="space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Compliance Requirements
                    </label>
                    <textarea
                      value={draftData.compliance_requirements}
                      onChange={(e) => updateDraftField('compliance_requirements', e.target.value)}
                      rows={4}
                      className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                      placeholder="PCI DSS, local regulations, audit obligations..."
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Pricing Requirements
                    </label>
                    <textarea
                      value={draftData.pricing_requirements}
                      onChange={(e) => updateDraftField('pricing_requirements', e.target.value)}
                      rows={4}
                      className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                      placeholder="Pricing model, assumptions, payment terms, and breakdown expectations..."
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Timeline
                    </label>
                    <textarea
                      value={draftData.timeline}
                      onChange={(e) => updateDraftField('timeline', e.target.value)}
                      rows={4}
                      className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                      placeholder="Implementation milestones, delivery windows, and go-live expectations..."
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Terms & Conditions
                    </label>
                    <textarea
                      value={draftData.terms_and_conditions}
                      onChange={(e) => updateDraftField('terms_and_conditions', e.target.value)}
                      rows={4}
                      className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                      placeholder="Commercial terms, warranties, liabilities, and contractual expectations..."
                    />
                  </div>
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-3">
                  <label className="block text-sm font-medium text-gray-700">
                    RFP Documents
                    <span className="ml-2 text-xs text-gray-400 font-normal">(optional — PDF, DOCX, XLSX up to 10 MB each)</span>
                  </label>
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="text-sm text-primary-600 hover:text-primary-700 flex items-center gap-1"
                  >
                    <Plus className="h-4 w-4" />
                    Add Document
                  </button>
                </div>
                {/* Hidden file input */}
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept=".pdf,.doc,.docx,.xls,.xlsx"
                  className="hidden"
                  onChange={handleFileChange}
                />
                {/* Drop zone */}
                <div
                  className="border border-dashed border-gray-300 rounded-lg p-6 text-center cursor-pointer hover:border-primary-400 hover:bg-primary-50 transition-colors"
                  onClick={() => fileInputRef.current?.click()}
                  onDrop={handleFileDrop}
                  onDragOver={(e) => e.preventDefault()}
                >
                  <Upload className="h-8 w-8 text-gray-400 mx-auto mb-2" />
                  <p className="text-sm text-gray-500">Drag and drop files here, or <span className="text-primary-600 underline">click to browse</span></p>
                  <p className="text-xs text-gray-400 mt-1">PDF, DOCX, XLSX up to 10 MB</p>
                </div>
                {/* Attached files list */}
                {documents.length > 0 && (
                  <div className="mt-3 space-y-2">
                    {documents.map((doc, idx) => (
                      <div key={idx} className="flex items-center justify-between p-3 bg-gray-50 rounded-lg border border-gray-200">
                        <div className="flex items-center gap-3 min-w-0">
                          <FileText className="h-5 w-5 text-primary-500 flex-shrink-0" />
                          <div className="min-w-0">
                            <p className="text-sm font-medium text-gray-800 truncate">{doc.name}</p>
                            <p className="text-xs text-gray-400">{formatBytes(doc.size)}</p>
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => removeDocument(idx)}
                          className="p-1 hover:bg-red-100 rounded text-gray-400 hover:text-red-500 flex-shrink-0 ml-2"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex justify-between">
                <button
                  onClick={() => setCurrentStep(2)}
                  className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
                >
                  ← Back
                </button>
                <button
                  onClick={() => setCurrentStep(4)}
                  className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700"
                >
                  Next: Preview & Publish →
                </button>
              </div>
            </div>
          )}

          {currentStep === 4 && (
            <div className="space-y-6">
              <h2 className="text-xl font-semibold text-gray-900">Preview & Publish</h2>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="proposal-deadline" className="block text-sm font-medium text-gray-700 mb-1">
                    Proposal Deadline <Req />
                  </label>
                  <input
                    id="proposal-deadline"
                    type="date"
                    value={publishSettings.deadline}
                    onChange={(e) => updatePublishSettings('deadline', e.target.value)}
                    required
                    className={`w-full rounded-md shadow-sm focus:border-primary-500 focus:ring-primary-500 ${!publishSettings.deadline ? 'border-red-300' : 'border-gray-300'}`}
                  />
                  {!publishSettings.deadline && <p className="mt-1 text-xs text-red-500">Required</p>}
                </div>

                <div>
                  <label htmlFor="questions-deadline" className="block text-sm font-medium text-gray-700 mb-1">
                    Questions Deadline
                  </label>
                  <input
                    id="questions-deadline"
                    type="date"
                    value={publishSettings.questions_deadline}
                    onChange={(e) => updatePublishSettings('questions_deadline', e.target.value)}
                    className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                  />
                </div>

                <div>
                  <label htmlFor="decision-date" className="block text-sm font-medium text-gray-700 mb-1">
                    Expected Decision Date
                  </label>
                  <input
                    id="decision-date"
                    type="date"
                    value={publishSettings.decision_date}
                    onChange={(e) => updatePublishSettings('decision_date', e.target.value)}
                    className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                  />
                </div>

                <div className="rounded-lg border border-gray-200 bg-gray-50 p-4">
                  <p className="text-sm font-medium text-gray-900 mb-3">Readiness Check</p>
                  {[
                    { label: 'RFP Title', ok: !!draftData.title.trim() },
                    { label: 'Requirements Summary', ok: !!draftData.requirements_summary.trim() },
                    { label: 'Suppliers selected', ok: publishSettings.selected_suppliers.length > 0 },
                    { label: 'Proposal Deadline', ok: !!publishSettings.deadline },
                  ].map(({ label, ok }) => (
                    <div key={label} className="flex items-center gap-2 py-1">
                      {ok
                        ? <CheckCircle2 className="h-4 w-4 text-green-500 flex-shrink-0" />
                        : <XCircle className="h-4 w-4 text-red-500 flex-shrink-0" />}
                      <span className={`text-sm ${ok ? 'text-gray-700' : 'text-red-600 font-medium'}`}>{label}</span>
                      <span className={`text-xs ml-auto ${ok ? 'text-green-600' : 'text-red-500'}`}>{ok ? 'Ready' : 'Missing'}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-lg border border-gray-200 p-5">
                <h3 className="text-lg font-medium text-gray-900 mb-4">Review Summary</h3>

                <div className="space-y-4">
                  <div className="flex items-start gap-3">
                    <FileText className="h-5 w-5 text-gray-400 mt-0.5" />
                    <div>
                      <div className="font-medium text-gray-900">RFP Content</div>
                      <div className="text-sm text-gray-500">{draftData.title || 'Untitled RFP'}</div>
                    </div>
                  </div>

                  <div className="flex items-start gap-3">
                    <Users className="h-5 w-5 text-gray-400 mt-0.5" />
                    <div>
                      <div className="font-medium text-gray-900">Suppliers Invited</div>
                      <div className="text-sm text-gray-500">{publishSettings.selected_suppliers.length} supplier(s)</div>
                    </div>
                  </div>

                  <div className="flex items-start gap-3">
                    <Calendar className="h-5 w-5 text-gray-400 mt-0.5" />
                    <div>
                      <div className="font-medium text-gray-900">Deadlines</div>
                      <div className="text-sm text-gray-500">Proposal: {publishSettings.deadline || 'Not set'}</div>
                      <div className="text-sm text-gray-500">Questions: {publishSettings.questions_deadline || 'Not set'}</div>
                      <div className="text-sm text-gray-500">Decision: {publishSettings.decision_date || 'Not set'}</div>
                    </div>
                  </div>

                  <div className="flex items-start gap-3">
                    <DollarSign className="h-5 w-5 text-gray-400 mt-0.5" />
                    <div>
                      <div className="font-medium text-gray-900">Budget Visibility</div>
                      <div className="text-sm text-gray-500 capitalize">{publishSettings.budget_visibility}</div>
                    </div>
                  </div>
                </div>
              </div>

              <div className="bg-amber-50 border border-amber-200 rounded-lg p-4">
                <div className="flex items-start gap-3">
                  <AlertCircle className="h-5 w-5 text-amber-600 mt-0.5 flex-shrink-0" />
                  <div className="text-sm text-amber-700">
                    <p className="font-medium">Before publishing:</p>
                    <ul className="mt-2 space-y-1">
                      <li>• Ensure all RFP content is complete and accurate.</li>
                      <li>• Confirm the invited suppliers are the right audience for this scope.</li>
                      <li>• Allow enough time for questions and proposal preparation.</li>
                      <li>• Double-check the budget visibility decision.</li>
                    </ul>
                  </div>
                </div>
              </div>

              <div className="flex justify-between">
                <button
                  onClick={() => setCurrentStep(3)}
                  className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
                >
                  ← Back
                </button>
                <button
                  onClick={handlePublish}
                  disabled={publishing || !draftData.title.trim() || !draftData.requirements_summary.trim() || !publishSettings.deadline || publishSettings.selected_suppliers.length === 0}
                  className="px-8 py-3 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 flex items-center gap-2"
                >
                  <Send className="h-5 w-5" />
                  {publishing ? 'Publishing...' : 'Publish RFP'}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
