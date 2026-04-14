import { useState, useEffect } from 'react';
import { TrendingUp, Clock, AlertTriangle, CheckCircle2, Info, RefreshCw, DollarSign, Users, Zap } from 'lucide-react';

interface ReviewEstimateProps {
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
  predicting: boolean;
  onPredict: (data?: any) => void;
  onNext: () => void;
  onBack: () => void;
}

interface AIEstimate {
  total_cost: {
    low: number;
    expected: number;
    high: number;
    currency: string;
  };
  breakdown: {
    category: string;
    amount: number;
    percentage: number;
  }[];
  timeline: {
    min_weeks: number;
    expected_weeks: number;
    max_weeks: number;
  };
  team_size: {
    min: number;
    expected: number;
    max: number;
  };
  risk_factors: {
    level: 'low' | 'medium' | 'high';
    factors: string[];
  };
  confidence: number;
  methodology: string;
}

// Mock prediction response (will be replaced with actual AI prediction)
const MOCK_PREDICTION: AIEstimate = {
  total_cost: {
    low: 850000,
    expected: 1200000,
    high: 1800000,
    currency: 'USD',
  },
  breakdown: [
    { category: 'Software Development', amount: 600000, percentage: 50 },
    { category: 'Infrastructure & Hardware', amount: 300000, percentage: 25 },
    { category: 'Integration & Testing', amount: 180000, percentage: 15 },
    { category: 'Project Management', amount: 120000, percentage: 10 },
  ],
  timeline: {
    min_weeks: 40,
    expected_weeks: 52,
    max_weeks: 68,
  },
  team_size: {
    min: 12,
    expected: 18,
    max: 25,
  },
  risk_factors: {
    level: 'medium',
    factors: [
      'High volume requirements may require additional infrastructure scaling',
      'Multiple customizations increase integration complexity',
      'Selected features include high-complexity items',
    ],
  },
  confidence: 78,
  methodology: 'Based on 47 similar projects in our database',
};

const PROJECT_TYPE_LABELS: Record<string, string> = {
  credit_card: 'Credit Card Issuance',
  digital_wallet: 'Digital Wallet',
  payment_gateway: 'Payment Gateway',
  mobile_banking: 'Mobile Banking',
  core_banking: 'Core Banking',
  card_processing: 'Card Processing',
};

const OBJECTIVE_LABELS: Record<string, string> = {
  new_market: 'New Market Entry',
  replace_legacy: 'Replace Legacy System',
  add_features: 'Add New Features',
  compliance: 'Compliance Requirement',
};

export default function EstimationStep5_ReviewEstimate({
  data,
  prediction,
  predicting,
  onPredict,
  onNext,
  onBack,
}: ReviewEstimateProps) {
  const [activeTab, setActiveTab] = useState<'summary' | 'breakdown' | 'timeline'>('summary');
  const [predictionFailed, setPredictionFailed] = useState(false);

  // Trigger prediction on mount if not already done
  useEffect(() => {
    if (!prediction && !predicting) {
      onPredict(data);
    }
  }, []);

  // Track if we're falling back to mock after a failed prediction attempt
  useEffect(() => {
    if (!predicting && !prediction) {
      // Give a short grace period — if prediction is still null after predicting=false,
      // it means the API call failed.
      const timer = setTimeout(() => {
        if (!prediction) setPredictionFailed(true);
      }, 500);
      return () => clearTimeout(timer);
    } else if (prediction) {
      setPredictionFailed(false);
    }
  }, [predicting, prediction]);

  // Only use MOCK_PREDICTION as a render-safe placeholder while loading;
  // show an error banner when truly failed.
  const estimate = prediction || MOCK_PREDICTION;
  const isUsingMock = !prediction;

  const formatCurrency = (amount: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: estimate.total_cost.currency,
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(amount);
  };

  const formatNumber = (num: number) => {
    return new Intl.NumberFormat('en-US').format(num);
  };

  const getRiskLevelColor = (level: string) => {
    switch (level) {
      case 'low':
        return 'bg-green-100 text-green-800';
      case 'medium':
        return 'bg-yellow-100 text-yellow-800';
      case 'high':
        return 'bg-red-100 text-red-800';
      default:
        return 'bg-gray-100 text-gray-800';
    }
  };

  const getRiskIcon = (level: string) => {
    switch (level) {
      case 'low':
        return <CheckCircle2 className="h-5 w-5 text-green-600" />;
      case 'medium':
        return <AlertTriangle className="h-5 w-5 text-yellow-600" />;
      case 'high':
        return <AlertTriangle className="h-5 w-5 text-red-600" />;
      default:
        return <Info className="h-5 w-5 text-gray-600" />;
    }
  };

  const projectTypeLabel = PROJECT_TYPE_LABELS[data.projectType] || data.projectType;
  const objectiveLabel = OBJECTIVE_LABELS[data.primaryObjective] || data.primaryObjective;

  return (
    <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
      <h2 className="text-lg font-semibold text-gray-900 mb-4">AI Cost Estimate</h2>
      <p className="text-sm text-gray-600 mb-6">
        Review your AI-generated estimate based on the requirements you've provided
      </p>

      {/* Error banner when AI prediction failed */}
      {predictionFailed && isUsingMock && (
        <div className="mb-6 bg-amber-50 border border-amber-200 rounded-lg p-4 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-amber-600 mt-0.5 flex-shrink-0" />
          <div className="text-sm text-amber-800">
            <p className="font-medium">AI estimate unavailable</p>
            <p className="mt-1 text-amber-700">
              The AI prediction service could not be reached. The figures shown below are placeholder
              values only and should not be used for decision-making. Click <strong>Refresh Estimate</strong> to try again.
            </p>
          </div>
        </div>
      )}

      {/* Project Summary */}
      <div className="mb-6 bg-gray-50 rounded-lg p-4">
        <h3 className="font-medium text-gray-900 mb-3">Project Summary</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div>
            <span className="text-gray-500">Project Type:</span>
            <div className="font-medium text-gray-900">{projectTypeLabel}</div>
          </div>
          <div>
            <span className="text-gray-500">Objective:</span>
            <div className="font-medium text-gray-900">{objectiveLabel}</div>
          </div>
          <div>
            <span className="text-gray-500">Target Launch:</span>
            <div className="font-medium text-gray-900">
              {data.targetTimeline ? new Date(data.targetTimeline).toLocaleDateString() : 'Not set'}
            </div>
          </div>
        </div>
      </div>

      {/* Generate/Refresh Button */}
      <div className="mb-6 flex items-center justify-between bg-blue-50 border border-blue-200 rounded-lg p-4">
        <div className="flex items-center gap-3">
          <Zap className="h-5 w-5 text-blue-600" />
          <div>
            <div className="font-medium text-blue-900">AI-Powered Estimate</div>
            <div className="text-sm text-blue-700">
              {isUsingMock
                ? 'Placeholder values — AI service unavailable'
                : `${estimate.methodology} • ${estimate.confidence}% confidence`}
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => onPredict(data)}
          disabled={predicting}
          className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <RefreshCw className={`h-4 w-4 ${predicting ? 'animate-spin' : ''}`} />
          {predicting ? 'Analyzing...' : 'Refresh Estimate'}
        </button>
      </div>

      {/* Tabs */}
      <div className="border-b border-gray-200 mb-6">
        <nav className="flex gap-6">
          <button
            type="button"
            onClick={() => setActiveTab('summary')}
            className={`pb-3 border-b-2 font-medium text-sm transition-colors ${
              activeTab === 'summary'
                ? 'border-primary-500 text-primary-600'
                : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            Cost Summary
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('breakdown')}
            className={`pb-3 border-b-2 font-medium text-sm transition-colors ${
              activeTab === 'breakdown'
                ? 'border-primary-500 text-primary-600'
                : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            Breakdown
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('timeline')}
            className={`pb-3 border-b-2 font-medium text-sm transition-colors ${
              activeTab === 'timeline'
                ? 'border-primary-500 text-primary-600'
                : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            Timeline & Team
          </button>
        </nav>
      </div>

      {/* Tab Content */}
      {activeTab === 'summary' && (
        <div className="space-y-6">
          {/* Total Cost Range */}
          <div className="bg-gradient-to-br from-primary-50 to-blue-50 rounded-lg p-6 border border-primary-200">
            <div className="flex items-center gap-2 mb-4">
              <DollarSign className="h-6 w-6 text-primary-600" />
              <h3 className="text-lg font-semibold text-gray-900">Estimated Total Cost</h3>
            </div>
            <div className="space-y-4">
              <div>
                <div className="text-sm text-gray-600 mb-1">Expected Cost</div>
                <div className="text-4xl font-bold text-primary-600">
                  {formatCurrency(estimate.total_cost.expected)}
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="bg-white/70 rounded-lg p-3">
                  <div className="text-xs text-gray-600 mb-1">Best Case</div>
                  <div className="text-lg font-semibold text-green-700">
                    {formatCurrency(estimate.total_cost.low)}
                  </div>
                </div>
                <div className="bg-white/70 rounded-lg p-3">
                  <div className="text-xs text-gray-600 mb-1">Worst Case</div>
                  <div className="text-lg font-semibold text-red-700">
                    {formatCurrency(estimate.total_cost.high)}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Risk Assessment */}
          <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
            <div className="flex items-center gap-2 mb-3">
              {getRiskIcon(estimate.risk_factors.level)}
              <h4 className="font-medium text-gray-900">Risk Assessment</h4>
              <span className={`px-2 py-1 text-xs font-medium rounded-full ${getRiskLevelColor(estimate.risk_factors.level)}`}>
                {estimate.risk_factors.level.toUpperCase()}
              </span>
            </div>
            <ul className="space-y-2">
              {estimate.risk_factors.factors.map((factor, idx) => (
                <li key={idx} className="flex items-start gap-2 text-sm text-gray-700">
                  <AlertTriangle className="h-4 w-4 text-yellow-600 mt-0.5 flex-shrink-0" />
                  <span>{factor}</span>
                </li>
              ))}
            </ul>
          </div>

          {/* Confidence */}
          <div className="bg-blue-50 rounded-lg p-4 border border-blue-200">
            <div className="flex items-center gap-3">
              <Info className="h-5 w-5 text-blue-600" />
              <div className="text-sm text-blue-700">
                <span className="font-medium">{estimate.confidence}%</span> confidence in this estimate.
                The AI model analyzed {estimate.methodology}.
              </div>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'breakdown' && (
        <div className="space-y-4">
          <h3 className="font-medium text-gray-900 mb-4">Cost Breakdown</h3>
          {estimate.breakdown.map((item, idx) => (
            <div key={idx} className="border border-gray-200 rounded-lg p-4">
              <div className="flex items-center justify-between mb-2">
                <span className="font-medium text-gray-900">{item.category}</span>
                <span className="font-semibold text-gray-900">{formatCurrency(item.amount)}</span>
              </div>
              <div className="w-full bg-gray-200 rounded-full h-2">
                <div
                  className="bg-primary-600 h-2 rounded-full"
                  style={{ width: `${item.percentage}%` }}
                />
              </div>
              <div className="text-sm text-gray-500 mt-1">{item.percentage}% of total</div>
            </div>
          ))}
        </div>
      )}

      {activeTab === 'timeline' && (
        <div className="space-y-6">
          {/* Timeline */}
          <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
            <div className="flex items-center gap-2 mb-4">
              <Clock className="h-5 w-5 text-gray-600" />
              <h3 className="font-medium text-gray-900">Project Timeline</h3>
            </div>
            <div className="grid grid-cols-3 gap-4">
              <div className="text-center">
                <div className="text-2xl font-bold text-green-700">{estimate.timeline.min_weeks}</div>
                <div className="text-sm text-gray-600">Best Case</div>
                <div className="text-xs text-gray-500">weeks</div>
              </div>
              <div className="text-center">
                <div className="text-2xl font-bold text-primary-700">{estimate.timeline.expected_weeks}</div>
                <div className="text-sm text-gray-600">Expected</div>
                <div className="text-xs text-gray-500">weeks</div>
              </div>
              <div className="text-center">
                <div className="text-2xl font-bold text-red-700">{estimate.timeline.max_weeks}</div>
                <div className="text-sm text-gray-600">Worst Case</div>
                <div className="text-xs text-gray-500">weeks</div>
              </div>
            </div>
          </div>

          {/* Team Size */}
          <div className="bg-gray-50 rounded-lg p-4 border border-gray-200">
            <div className="flex items-center gap-2 mb-4">
              <Users className="h-5 w-5 text-gray-600" />
              <h3 className="font-medium text-gray-900">Team Size</h3>
            </div>
            <div className="grid grid-cols-3 gap-4">
              <div className="text-center">
                <div className="text-2xl font-bold text-green-700">{estimate.team_size.min}</div>
                <div className="text-sm text-gray-600">Minimum</div>
                <div className="text-xs text-gray-500">people</div>
              </div>
              <div className="text-center">
                <div className="text-2xl font-bold text-primary-700">{estimate.team_size.expected}</div>
                <div className="text-sm text-gray-600">Expected</div>
                <div className="text-xs text-gray-500">people</div>
              </div>
              <div className="text-center">
                <div className="text-2xl font-bold text-red-700">{estimate.team_size.max}</div>
                <div className="text-sm text-gray-600">Maximum</div>
                <div className="text-xs text-gray-500">people</div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Navigation */}
      <div className="flex justify-between mt-6 pt-6 border-t border-gray-200">
        <button
          onClick={onBack}
          className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
        >
          ← Back
        </button>
        <button
          onClick={onNext}
          disabled={predicting || !prediction}
          className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          Save as Baseline →
        </button>
      </div>
    </div>
  );
}
