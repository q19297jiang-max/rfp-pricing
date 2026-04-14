import { useState, useEffect } from 'react';
import { CheckCircle2, Save, AlertTriangle, Info, FileText, Send } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { baselinesService } from '../../services/baselines.service';

interface SaveBaselineProps {
  projectId: number;
  data: {
    projectType: string;
    primaryObjective: string;
    targetTimeline: string;
    volumeMetrics: {
      cards?: string;
      countries?: string;
      transactions?: string;
    };
    features: string[];
    customizations: Array<{
      id: string;
      type: string;
      complexity: 'low' | 'medium' | 'high';
    }>;
  };
  prediction: any;
  onComplete: (baselineId: number) => void;
  onBack: () => void;
}

interface BaselineFormData {
  baselineName: string;
  description: string;
  notes: string;
  submitForApproval: boolean;
}

const PROJECT_TYPE_LABELS: Record<string, string> = {
  credit_card: 'Credit Card Issuance',
  digital_wallet: 'Digital Wallet',
  payment_gateway: 'Payment Gateway',
  mobile_banking: 'Mobile Banking',
  core_banking: 'Core Banking',
  card_processing: 'Card Processing',
};

export default function EstimationStep6_SaveBaseline({
  projectId,
  data,
  prediction,
  onComplete,
  onBack,
}: SaveBaselineProps) {
  const navigate = useNavigate();
  const [formData, setFormData] = useState<BaselineFormData>({
    baselineName: '',
    description: '',
    notes: '',
    submitForApproval: true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedBaseline, setSavedBaseline] = useState<any>(null);

  const projectTypeLabel = PROJECT_TYPE_LABELS[data.projectType] || data.projectType;

  // Auto-generate baseline name
  useEffect(() => {
    const today = new Date();
    const dateStr = today.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
    setFormData(prev => ({
      ...prev,
      baselineName: prev.baselineName || `${projectTypeLabel} Baseline - ${dateStr}`,
    }));
  }, [data.projectType]);

  const handleInputChange = (field: keyof BaselineFormData, value: string | boolean) => {
    setFormData(prev => ({ ...prev, [field]: value }));
    if (error) setError(null);
  };

  const handleSave = async (submit: boolean) => {
    setSaving(true);
    setError(null);

    try {
      // Prepare baseline data
      const baselineData = {
        project_id: projectId,
        baseline_name: formData.baselineName,
        description: formData.description,
        estimation_data: {
          projectType: data.projectType,
          primaryObjective: data.primaryObjective,
          targetTimeline: data.targetTimeline,
          volumeMetrics: data.volumeMetrics,
          features: data.features,
          customizations: data.customizations,
        },
        ai_prediction: prediction,
        notes: formData.notes,
        submit_for_approval: submit,
      };

      // Call API to save baseline
      const result = await baselinesService.createBaseline(baselineData);
      setSavedBaseline(result);

      // Call completion callback
      onComplete(result.id);

    } catch (err: any) {
      setError(err.message || 'An error occurred while saving the baseline');
      setSaving(false);
    }
  };

  const formatCurrency = (amount: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(amount);
  };

  if (savedBaseline) {
    return (
      <div className="bg-white rounded-lg shadow-sm p-8 border border-gray-200 text-center">
        <div className="flex justify-center mb-6">
          <div className="w-16 h-16 bg-green-100 rounded-full flex items-center justify-center">
            <CheckCircle2 className="h-10 w-10 text-green-600" />
          </div>
        </div>
        <h2 className="text-2xl font-bold text-gray-900 mb-2">Baseline Saved Successfully!</h2>
        <p className="text-gray-600 mb-6">
          Your baseline "<span className="font-medium">{formData.baselineName}</span>" has been saved.
        </p>

        {formData.submitForApproval ? (
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 mb-6 max-w-md mx-auto">
            <Send className="h-5 w-5 text-blue-600 mx-auto mb-2" />
            <p className="text-sm text-blue-700">
              Your baseline has been submitted for technical approval. You'll be notified when it's reviewed.
            </p>
          </div>
        ) : (
          <div className="bg-gray-50 border border-gray-200 rounded-lg p-4 mb-6 max-w-md mx-auto">
            <FileText className="h-5 w-5 text-gray-600 mx-auto mb-2" />
            <p className="text-sm text-gray-700">
              Your baseline has been saved as a draft. You can submit it for approval later from the project page.
            </p>
          </div>
        )}

        <div className="flex justify-center gap-3">
          <button
            type="button"
            onClick={() => navigate(`${window.location.pathname.startsWith('/vendor') ? '/vendor' : '/bank'}/projects/${projectId}`)}
            className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700"
          >
            Back to Project
          </button>
          <button
            type="button"
            onClick={() => navigate(`${window.location.pathname.startsWith('/vendor') ? '/vendor' : '/bank'}/projects/${projectId}`)}
            className="px-6 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
          >
            View Baseline
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Save Baseline</h2>
      <p className="text-sm text-gray-600 mb-6">
        Review and save your estimation as a project baseline
      </p>

      {/* Summary Card */}
      <div className="mb-6 bg-gray-50 rounded-lg p-4">
        <h3 className="font-medium text-gray-900 mb-3">Estimation Summary</h3>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
          <div>
            <span className="text-gray-500">Project Type:</span>
            <div className="font-medium text-gray-900">{projectTypeLabel}</div>
          </div>
          <div>
            <span className="text-gray-500">Features:</span>
            <div className="font-medium text-gray-900">{data.features.length} selected</div>
          </div>
          <div>
            <span className="text-gray-500">Customizations:</span>
            <div className="font-medium text-gray-900">{data.customizations.length} selected</div>
          </div>
          <div>
            <span className="text-gray-500">Estimated Cost:</span>
            <div className="font-medium text-primary-700">
              {prediction?.total_cost ? formatCurrency(prediction.total_cost.expected) : 'N/A'}
            </div>
          </div>
        </div>
      </div>

      {/* Baseline Form */}
      <div className="space-y-4 mb-6">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Baseline Name
            <span className="text-red-500 ml-1">*</span>
          </label>
          <input
            type="text"
            value={formData.baselineName}
            onChange={(e) => handleInputChange('baselineName', e.target.value)}
            placeholder="Enter a name for this baseline"
            className="w-full max-w-md rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Description
          </label>
          <textarea
            value={formData.description}
            onChange={(e) => handleInputChange('description', e.target.value)}
            placeholder="Briefly describe this baseline estimate"
            rows={3}
            className="w-full max-w-2xl rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Notes
          </label>
          <textarea
            value={formData.notes}
            onChange={(e) => handleInputChange('notes', e.target.value)}
            placeholder="Additional notes, assumptions, or context for reviewers"
            rows={4}
            className="w-full max-w-2xl rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
          />
        </div>
      </div>

      {/* Approval Info */}
      <div className="mb-6 bg-blue-50 border border-blue-200 rounded-lg p-4">
        <div className="flex items-start gap-3">
          <Info className="h-5 w- text-blue-600 mt-0.5 flex-shrink-0" />
          <div className="text-sm text-blue-700">
            <p className="font-medium mb-1">Approval Workflow</p>
            <p className="text-blue-600">
              When you submit for approval, your baseline will first be reviewed by a technical architect,
              then by an executive. You'll receive notifications at each stage.
            </p>
          </div>
        </div>
      </div>

      {/* Error Display */}
      {error && (
        <div className="mb-6 bg-red-50 border border-red-200 rounded-lg p-4 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-red-600 mt-0.5 flex-shrink-0" />
          <div className="text-sm text-red-700">{error}</div>
        </div>
      )}

  {/* Navigation */}
  <div className="flex justify-between items-center">
    <div className="flex gap-3">
      <button
        onClick={onBack}
        disabled={saving}
        className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
      >
        ← Back
      </button>
    </div>

    <div className="flex gap-3">
      <button
        type="button"
        onClick={() => handleSave(false)}
        disabled={saving || !formData.baselineName.trim()}
        className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {saving ? (
          <span className="flex items-center gap-2">
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-gray-600" />
            Saving...
          </span>
        ) : (
          <span className="flex items-center gap-2">
            <Save className="h-4 w-4" />
            Save as Draft
          </span>
        )}
      </button>

      <button
        type="button"
        onClick={() => handleSave(true)}
        disabled={saving || !formData.baselineName.trim()}
        className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {saving ? (
          <span className="flex items-center gap-2">
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white" />
            Saving...
          </span>
        ) : (
          <span className="flex items-center gap-2">
            <Send className="h-4 w-4" />
            Save & Submit for Approval
          </span>
        )}
      </button>
    </div>
  </div>
    </div>
  );
}
