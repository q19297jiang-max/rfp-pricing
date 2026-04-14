import { useState, useEffect, useMemo } from 'react';
import { TrendingUp, AlertTriangle, Info, RefreshCw } from 'lucide-react';
import { projectsService } from '../../services/projects.service';

interface VolumeMetricsProps {
  data: {
    projectType: string;
    volumeMetrics: {
      cards?: string;
      countries?: string;
      transactions?: string;
    };
  };
  /** Full project object — used to show where pre-filled values came from */
  project?: any;
  onUpdate: (data: any) => void;
  onNext: () => void;
  onBack: () => void;
}

interface VolumeRange {
  min: number;
  max: number;
  typical: number;
  unit: string;
}

// Ranges for each project type
const PROJECT_RANGES: Record<string, { cards: VolumeRange; countries: VolumeRange; transactions: VolumeRange }> = {
  credit_card: {
    cards: { min: 100000, max: 5000000, typical: 1000000, unit: 'cards' },
    countries: { min: 1, max: 20, typical: 5, unit: 'countries' },
    transactions: { min: 10000, max: 1000000, typical: 100000, unit: 'per day' },
  },
  digital_wallet: {
    cards: { min: 50000, max: 2000000, typical: 500000, unit: 'accounts' },
    countries: { min: 1, max: 10, typical: 3, unit: 'countries' },
    transactions: { min: 5000, max: 500000, typical: 50000, unit: 'per day' },
  },
  payment_gateway: {
    cards: { min: 500000, max: 20000000, typical: 5000000, unit: 'transactions' },
    countries: { min: 5, max: 50, typical: 20, unit: 'countries' },
    transactions: { min: 100000, max: 10000000, typical: 1000000, unit: 'per day' },
  },
  mobile_banking: {
    cards: { min: 100000, max: 3000000, typical: 1000000, unit: 'accounts' },
    countries: { min: 1, max: 15, typical: 5, unit: 'countries' },
    transactions: { min: 20000, max: 500000, typical: 100000, unit: 'per day' },
  },
  core_banking: {
    cards: { min: 1000000, max: 50000000, typical: 10000000, unit: 'accounts' },
    countries: { min: 5, max: 50, typical: 20, unit: 'countries' },
    transactions: { min: 500000, max: 20000000, typical: 5000000, unit: 'per day' },
  },
  card_processing: {
    cards: { min: 1000000, max: 100000000, typical: 10000000, unit: 'transactions' },
    countries: { min: 5, max: 50, typical: 20, unit: 'countries' },
    transactions: { min: 100000, max: 50000000, typical: 5000000, unit: 'per day' },
  },
};

export default function EstimationStep2_VolumeMetrics({ data, project, onUpdate, onNext, onBack }: VolumeMetricsProps) {
  const [cards, setCards] = useState(data.volumeMetrics.cards || '');
  const [countries, setCountries] = useState(data.volumeMetrics.countries || '');
  const [transactions, setTransactions] = useState(data.volumeMetrics.transactions || '');
  const [touched, setTouched] = useState(false);
  const [syncSaving, setSyncSaving] = useState(false);
  const [syncError, setSyncError] = useState<string | null>(null);

  const projectType = data.projectType || 'credit_card';
  const ranges = PROJECT_RANGES[projectType] || PROJECT_RANGES.credit_card;

  // Determine whether values were pre-filled from the project record
  const projectCards = project?.card_volume_forecast_5y ?? 0;
  const projectTransactions = project?.transaction_volume_forecast_5y ?? 0;
  const isPreFilled = projectCards > 0 || projectTransactions > 0;

  // Keep parent state in sync whenever local fields change
  useEffect(() => {
    onUpdate({
      volumeMetrics: { cards, countries, transactions },
    });
  }, [cards, countries, transactions, onUpdate]);

  const getValueInRange = (value: string, range: VolumeRange): 'normal' | 'low' | 'high' => {
    const numValue = parseInt(value) || 0;
    if (!value) return 'normal';
    if (numValue < range.min * 0.8) return 'low';
    if (numValue > range.max * 1.2) return 'high';
    return 'normal';
  };

  const cardsStatus = getValueInRange(cards, ranges.cards);
  const transactionsStatus = getValueInRange(transactions, ranges.transactions);

  const hasAnyMetric = cards || countries || transactions;
  const canProceed = !!hasAnyMetric;

  const formatNumber = (num: number) => new Intl.NumberFormat('en-US').format(num);

  // Sync updated values back to the project record so the resource-sizing
  // engine always has fresh data (no second trip to edit the project).
  const syncToProject = async () => {
    if (!project?.id) return;
    const cardsNum = parseInt(cards) || 0;
    const txNum = parseInt(transactions) || 0;
    // Only save if the values have actually changed from what's on the project
    if (
      cardsNum === (project.card_volume_forecast_5y ?? 0) &&
      txNum === (project.transaction_volume_forecast_5y ?? 0)
    ) return;

    try {
      setSyncSaving(true);
      setSyncError(null);
      await projectsService.updateProject(project.id, {
        card_volume_forecast_5y: cardsNum,
        transaction_volume_forecast_5y: txNum,
      } as any);
    } catch {
      setSyncError('Could not save updated forecast to project — values will still be used for this estimation.');
    } finally {
      setSyncSaving(false);
    }
  };

  return (
    <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
      <h2 className="text-lg font-semibold text-gray-900 mb-1">Volume Metrics</h2>
      <p className="text-sm text-gray-600 mb-4">
        Operating volumes help determine infrastructure scale and capacity needs.
      </p>

      {/* Pre-fill notice */}
      {isPreFilled && (
        <div className="mb-5 flex items-start gap-3 rounded-lg bg-blue-50 border border-blue-200 px-4 py-3">
          <RefreshCw className="h-4 w-4 text-blue-500 mt-0.5 flex-shrink-0" />
          <div>
            <p className="text-sm font-medium text-blue-800">Pre-filled from your project forecasts</p>
            <p className="text-xs text-blue-700 mt-0.5">
              Card volume and transaction volume are carried over from the project you created.
              Update them here if needed — changes will be saved back to the project automatically.
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Cards / Accounts — maps to card_volume_forecast_5y */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            {projectType === 'payment_gateway' || projectType === 'card_processing' ? 'Transactions/Day' : 'Cards / Accounts (5Y)'}
            <span className="ml-1 text-xs font-normal text-gray-400">— from project</span>
          </label>
          <input
            type="number"
            value={cards}
            onChange={(e) => { setCards(e.target.value); setTouched(true); }}
            onBlur={syncToProject}
            placeholder={`e.g., ${formatNumber(ranges.cards.typical)}`}
            className={`w-full rounded-md shadow-sm focus:border-primary-500 focus:ring-primary-500 border-gray-300 ${
              cardsStatus === 'high' ? 'border-red-300 focus:border-red-500' :
              cardsStatus === 'low' ? 'border-yellow-300 focus:border-yellow-500' : ''
            }`}
          />
          <p className="text-xs text-gray-400 mt-1">Typical: {formatNumber(ranges.cards.min)}–{formatNumber(ranges.cards.max)} {ranges.cards.unit}</p>
          {cards && cardsStatus === 'high' && (
            <p className="text-xs text-red-600 mt-1 flex items-center gap-1">
              <AlertTriangle className="h-3 w-3" /> High volume may significantly impact cost
            </p>
          )}
          {cards && cardsStatus === 'low' && (
            <p className="text-xs text-yellow-600 mt-1">Below typical range</p>
          )}
        </div>

        {/* Countries — new field, not in creation form */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Countries
          </label>
          <input
            type="number"
            value={countries}
            onChange={(e) => { setCountries(e.target.value); setTouched(true); }}
            placeholder={`e.g., ${ranges.countries.typical}`}
            className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
          />
          <p className="text-xs text-gray-400 mt-1">Typical: {ranges.countries.min}–{ranges.countries.max} countries</p>
        </div>

        {/* Transactions/Day — maps to transaction_volume_forecast_5y */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Transactions / Day (5Y)
            <span className="ml-1 text-xs font-normal text-gray-400">— from project</span>
          </label>
          <input
            type="number"
            value={transactions}
            onChange={(e) => { setTransactions(e.target.value); setTouched(true); }}
            onBlur={syncToProject}
            placeholder={`e.g., ${formatNumber(ranges.transactions.typical)}`}
            className={`w-full rounded-md shadow-sm focus:border-primary-500 focus:ring-primary-500 border-gray-300 ${
              transactionsStatus === 'high' ? 'border-red-300 focus:border-red-500' :
              transactionsStatus === 'low' ? 'border-yellow-300 focus:border-yellow-500' : ''
            }`}
          />
          <p className="text-xs text-gray-400 mt-1">Typical: {formatNumber(ranges.transactions.min)}–{formatNumber(ranges.transactions.max)} {ranges.transactions.unit}</p>
          {transactions && transactionsStatus === 'high' && (
            <p className="text-xs text-red-600 mt-1 flex items-center gap-1">
              <AlertTriangle className="h-3 w-3" /> Requires significant scaling infrastructure
            </p>
          )}
        </div>
      </div>

      {/* Sync status */}
      {syncSaving && (
        <p className="mt-3 text-xs text-blue-600 flex items-center gap-1">
          <RefreshCw className="h-3 w-3 animate-spin" /> Saving to project…
        </p>
      )}
      {syncError && (
        <p className="mt-3 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-2 py-1">{syncError}</p>
      )}

      {/* Benchmark panel */}
      <div className="mt-6 bg-blue-50 border border-blue-200 rounded-lg p-4">
        <h3 className="text-sm font-medium text-blue-900 mb-3 flex items-center gap-2">
          <Info className="h-4 w-4" />
          Based on similar {projectType.replace(/_/g, ' ')} projects:
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
          <div>
            <span className="font-medium">Estimated Effort:</span>{' '}
            <span className="text-blue-700">
              {formatNumber(Math.round(ranges.cards.typical / 100))} – {formatNumber(Math.round(ranges.cards.typical / 40))} hours
            </span>
          </div>
          <div>
            <span className="font-medium">Typical Duration:</span>{' '}
            <span className="text-blue-700">
              {Math.round(ranges.cards.typical / 50000)} weeks
            </span>
          </div>
        </div>
        <p className="text-xs text-blue-600 mt-2">
          These will be refined by AI in later steps based on your specific requirements.
        </p>
      </div>

      {!hasAnyMetric && touched && (
        <div className="mt-4 bg-red-50 border border-red-200 rounded-lg p-4 text-sm text-red-700">
          Please provide at least one volume metric to continue.
        </div>
      )}

      <div className="flex justify-between mt-6">
        <button
          onClick={onBack}
          className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
        >
          ← Back
        </button>
        <button
          onClick={() => { if (!canProceed) { setTouched(true); return; } syncToProject(); onNext(); }}
          className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          Continue to Features →
        </button>
      </div>
    </div>
  );
}
