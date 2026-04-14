import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowLeft, CheckCircle2 } from 'lucide-react';
import { projectsService } from '../../services/projects.service';
import { useAI } from '../../hooks/useAI';

// Step components
import EstimationStep1_ProjectScope from './EstimationStep1_ProjectScope';
import EstimationStep2_VolumeMetrics from './EstimationStep2_VolumeMetrics';
import EstimationStep3_RequiredFeatures from './EstimationStep3_RequiredFeatures';
import EstimationStep4_Customizations from './EstimationStep4_Customizations';
import EstimationStep5_ReviewEstimate from './EstimationStep5_ReviewEstimate';
import EstimationStep6_SaveBaseline from './EstimationStep6_SaveBaseline';

interface EstimationWizardProps {
  onComplete?: (baselineId: number) => void;
  onCancel?: () => void;
}

interface EstimationData {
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
}

const INITIAL_DATA: EstimationData = {
  projectType: 'credit_card',
  primaryObjective: '',
  targetTimeline: '',
  volumeMetrics: {},
  features: [],
  customizations: [],
};

export type { EstimationData };

export default function EstimationWizard({ onComplete, onCancel }: EstimationWizardProps) {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [currentStep, setCurrentStep] = useState(1);
  const [data, setData] = useState<EstimationData>(INITIAL_DATA);
  const [project, setProject] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState<Record<number, string>>({});
  const [touched, setTouched] = useState<Record<number, boolean>>({});

  // AI hooks
  const { prediction, loading: predicting, predict, reset: resetPrediction } = useAI();

  useEffect(() => {
    const fetchProject = async () => {
      if (!id) return;
      try {
        const projectData = await projectsService.getProject(parseInt(id));
        setProject(projectData);
        // Pre-populate volume metrics from project-level forecast data so the
        // user is not asked to re-enter numbers they already provided at creation.
        const cv5y = projectData.card_volume_forecast_5y ?? 0;
        const tv5y = projectData.transaction_volume_forecast_5y ?? 0;
        setData(prev => ({
          ...prev,
          volumeMetrics: {
            ...prev.volumeMetrics,
            cards: cv5y > 0 ? String(cv5y) : prev.volumeMetrics.cards,
            transactions: tv5y > 0 ? String(tv5y) : prev.volumeMetrics.transactions,
          },
        }));
      } catch (err) {
        console.error('Failed to fetch project:', err);
      } finally {
        setLoading(false);
      }
    };
    fetchProject();
  }, [id]);

  const updateData = useCallback((stepData: Partial<EstimationData>) => {
    setData(prev => ({ ...prev, ...stepData }));
    // Clear error for this step when user updates data
    const stepNum = currentStep;
    if (errors[stepNum]) {
      setErrors(prev => {
        const newErrors = { ...prev };
        delete newErrors[stepNum];
        return newErrors;
      });
    }
  }, [currentStep, errors]);

  const handleNext = useCallback(() => {
    // Validate current step
    const stepErrors = validateStep(currentStep, data);
    if (Object.keys(stepErrors).length > 0) {
      setErrors({ [currentStep]: Object.values(stepErrors)[0] });
      return;
    }

    // Mark step as touched
    setTouched(prev => ({ ...prev, [currentStep]: true }));

    if (currentStep < 6) {
      setCurrentStep(prev => prev + 1);
    }
  }, [currentStep, data]);

  const handleBack = useCallback(() => {
    if (currentStep > 1) {
      setCurrentStep(prev => prev - 1);
    }
  }, [currentStep]);

  const handleStepChange = useCallback((step: number) => {
    // Only allow going forward if current step is valid
    if (step > currentStep) {
      const stepErrors = validateStep(currentStep, data);
      if (Object.keys(stepErrors).length > 0) {
        setErrors({ [currentStep]: Object.values(stepErrors)[0] });
        return;
      }
    }
    setCurrentStep(step);
  }, [currentStep, data]);

  const handleComplete = useCallback(async (baselineId: number) => {
    if (onComplete) {
      onComplete(baselineId);
      return;
    }
    // Fallback: derive portal prefix from current URL
    const prefix = window.location.pathname.startsWith('/vendor') ? '/vendor' : '/bank';
    navigate(`${prefix}/projects/${id}`);
  }, [id, onComplete, navigate]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600" />
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      {/* Header */}
      <div className="mb-8">
        <button
          onClick={() => onCancel ? onCancel() : navigate(`${window.location.pathname.startsWith('/vendor') ? '/vendor' : '/bank'}/projects/${id}`)}
          className="flex items-center text-gray-600 hover:text-gray-900 mb-4"
        >
          <ArrowLeft className="h-4 w-4 mr-2" />
          Back to Project
        </button>
        <h1 className="text-3xl font-bold text-gray-900">Project Cost Estimation</h1>
        <p className="mt-2 text-gray-600">
          AI-powered cost estimation for: <span className="font-medium">{project?.name}</span>
        </p>
      </div>

      {/* Progress Indicator */}
      <div className="mb-8">
        <div className="flex items-center justify-between mb-2">
          <span className="text-sm font-medium text-gray-700">
            Step {currentStep} of 6
          </span>
          <span className="text-sm text-gray-500">
            {Math.round(((currentStep - 1) / 5) * 100)}% complete
          </span>
        </div>
        <div className="flex items-center gap-2">
          {[1, 2, 3, 4, 5, 6].map((step) => (
            <button
              key={step}
              onClick={() => handleStepChange(step)}
              className={`h-2 flex-1 rounded-full transition-colors ${
                step <= currentStep
                  ? 'bg-primary-600'
                  : 'bg-gray-200'
              }`}
              aria-label={`Go to step ${step}`}
            />
          ))}
        </div>
        <div className="flex justify-between mt-2 text-xs text-gray-600">
          <span>Project Scope</span>
          <span>Volume Metrics</span>
          <span>Features</span>
          <span>Customizations</span>
          <span>AI Estimate</span>
          <span>Save Baseline</span>
        </div>
      </div>

      {/* Error Display */}
      {errors[currentStep] && (
        <div className="mb-6 bg-red-50 border border-red-200 rounded-lg p-4 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 text-red-600 mt-0.5 flex-shrink-0" />
          <div>
            <p className="font-medium text-red-800">Please correct the following:</p>
            <p className="text-sm text-red-600 mt-1">{errors[currentStep]}</p>
          </div>
        </div>
      )}

      {/* Step Content */}
      <div className="mb-8">
        {currentStep === 1 && (
          <EstimationStep1_ProjectScope
            data={data}
            onUpdate={updateData}
            onNext={handleNext}
          />
        )}
        {currentStep === 2 && (
          <EstimationStep2_VolumeMetrics
            data={data}
            project={project}
            onUpdate={updateData}
            onNext={handleNext}
            onBack={handleBack}
          />
        )}
        {currentStep === 3 && (
          <EstimationStep3_RequiredFeatures
            data={data}
            onUpdate={updateData}
            onNext={handleNext}
            onBack={handleBack}
          />
        )}
        {currentStep === 4 && (
          <EstimationStep4_Customizations
            data={data}
            onUpdate={updateData}
            onNext={handleNext}
            onBack={handleBack}
          />
        )}
        {currentStep === 5 && (
          <EstimationStep5_ReviewEstimate
            data={data}
            prediction={prediction}
            predicting={predicting}
            onPredict={() => predict(data)}
            onNext={handleNext}
            onBack={handleBack}
          />
        )}
        {currentStep === 6 && (
          <EstimationStep6_SaveBaseline
            projectId={parseInt(id || '0')}
            data={data}
            prediction={prediction}
            onComplete={handleComplete}
            onBack={handleBack}
          />
        )}
      </div>
    </div>
  );
}

// Step validation functions
function validateStep(step: number, data: EstimationData): Record<string, string> {
  const errors: Record<string, string> = {};

  switch (step) {
    case 1: // Project Scope
      if (!data.projectType) {
        errors.projectType = 'Project type is required';
      }
      if (!data.primaryObjective) {
        errors.primaryObjective = 'Primary objective is required';
      }
      if (!data.targetTimeline) {
        errors.targetTimeline = 'Target timeline is required';
      }
      break;

    case 2: // Volume Metrics
      const hasAnyMetric = data.volumeMetrics.cards || data.volumeMetrics.countries || data.volumeMetrics.transactions;
      if (!hasAnyMetric) {
        errors.volumeMetrics = 'Please provide at least one volume metric';
      }
      break;

    case 3: // Required Features
      // Features are optional
      break;

    case 4: // Customizations
      // Customizations are optional
      break;

    case 5: // Review Estimate
      // No validation needed
      break;

    case 6: // Save Baseline
      if (!data.projectType) {
        errors.projectType = 'Project type is required';
      }
      break;
  }

  return errors;
}
