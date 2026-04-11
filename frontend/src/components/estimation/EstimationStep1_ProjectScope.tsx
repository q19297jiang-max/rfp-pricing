import { useState, useEffect } from 'react';
import { Info } from 'lucide-react';

interface ProjectScopeProps {
  data: {
    projectType: string;
    primaryObjective: string;
    targetTimeline: string;
  };
  onUpdate: (data: any) => void;
  onNext: () => void;
}

const PROJECT_TYPES = [
  { value: 'credit_card', label: 'Credit Card Issuance', hint: 'Cards, accounts, PIN management' },
  { value: 'digital_wallet', label: 'Digital Wallet', hint: 'P2P payments, QR codes, mobile app' },
  { value: 'payment_gateway', label: 'Payment Gateway', hint: 'Merchant processing, settlements' },
  { value: 'mobile_banking', label: 'Mobile Banking', hint: 'iOS/Android app, account management' },
  { value: 'core_banking', label: 'Core Banking', hint: 'Ledgers, accounts, processing' },
  { value: 'card_processing', label: 'Card Processing', hint: 'Authorization, clearing, settlement' },
];

const OBJECTIVES = [
  { value: 'new_market', label: 'New Market Entry', hint: 'Expanding to new geographic or customer segment' },
  { value: 'replace_legacy', label: 'Replace Legacy System', hint: 'Modernizing existing infrastructure' },
  { value: 'add_features', label: 'Add New Features', hint: 'Enhancing existing capabilities' },
  { value: 'compliance', label: 'Compliance Requirement', hint: 'Regulatory or compliance-driven' },
];

export default function EstimationStep1_ProjectScope({ data, onUpdate, onNext }: ProjectScopeProps) {
  const [selectedType, setSelectedType] = useState(data.projectType || 'credit_card');
  const [selectedObjective, setSelectedObjective] = useState(data.primaryObjective || '');
  const [timeline, setTimeline] = useState(data.targetTimeline || '');

  useEffect(() => {
    onUpdate({
      projectType: selectedType,
      primaryObjective: selectedObjective,
      targetTimeline: timeline,
    });
  }, [selectedType, selectedObjective, timeline, onUpdate]);

  const selectedProjectType = PROJECT_TYPES.find(t => t.value === selectedType);

  return (
    <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Project Scope</h2>
      <p className="text-sm text-gray-600 mb-6">Tell us about your project objectives</p>

      {/* Project Type Selection */}
      <div className="mb-6">
        <label className="block text-sm font-medium text-gray-700 mb-3">
          What are you launching?
          <span className="text-red-500 ml-1">*</span>
        </label>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {PROJECT_TYPES.map((type) => (
            <button
              key={type.value}
              type="button"
              onClick={() => setSelectedType(type.value)}
              className={`p-4 text-left rounded-lg border-2 transition-all ${
                selectedType === type.value
                  ? 'border-primary-500 bg-primary-50 ring-2 ring-primary-500'
                  : 'border-gray-200 hover:border-gray-300'
              }`}
            >
              <div className="font-medium text-gray-900">{type.label}</div>
              <div className="text-sm text-gray-500 mt-1">{type.hint}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Primary Objective */}
      <div className="mb-6">
        <label className="block text-sm font-medium text-gray-700 mb-3">
          Primary Objective
          <span className="text-red-500 ml-1">*</span>
        </label>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {OBJECTIVES.map((objective) => (
            <button
              key={objective.value}
              type="button"
              onClick={() => setSelectedObjective(objective.value)}
              className={`p-4 text-left rounded-lg border-2 transition-all ${
                selectedObjective === objective.value
                  ? 'border-primary-500 bg-primary-50 ring-2 ring-primary-500'
                  : 'border-gray-200 hover:border-gray-300'
              }`}
            >
              <div className="font-medium text-gray-900">{objective.label}</div>
              <div className="text-sm text-gray-500 mt-1">{objective.hint}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Target Timeline */}
      <div className="mb-6">
        <label className="block text-sm font-medium text-gray-700 mb-3">
          Target Timeline
          <span className="text-red-500 ml-1">*</span>
        </label>
        <input
          type="date"
          value={timeline}
          onChange={(e) => setTimeline(e.target.value)}
          min={new Date().toISOString().split('T')[0]}
          className="w-full max-w-md rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
        />
        <p className="text-sm text-gray-500 mt-2">
          When do you plan to launch this project?
        </p>
      </div>

      {/* Project Type Hint */}
      {selectedProjectType && (
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 flex items-start gap-3">
          <Info className="h-5 w-5 text-blue-600 mt-0.5 flex-shrink-0" />
          <div className="text-sm text-blue-700">
            <p className="font-medium">Project Type: {selectedProjectType.label}</p>
            <p className="mt-1">
              {selectedProjectType.hint}. This helps the AI provide more accurate cost estimates.
            </p>
          </div>
        </div>
      )}

      {/* Continue Button */}
      <div className="flex justify-end">
        <button
          onClick={onNext}
          disabled={!selectedType || !selectedObjective || !timeline}
          className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          Continue to Volume Metrics →
        </button>
      </div>
    </div>
  );
}
