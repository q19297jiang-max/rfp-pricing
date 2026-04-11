import { useState, useEffect, useMemo } from 'react';
import { TrendingUp, AlertTriangle, Info } from 'lucide-react';

interface VolumeMetricsProps {
  data: {
    projectType: string;
    volumeMetrics: {
      cards?: string;
      countries?: string;
      transactions?: string;
    };
  };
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

export default function EstimationStep2_VolumeMetrics({ data, onUpdate, onNext, onBack }: VolumeMetricsProps) {
  const [cards, setCards] = useState(data.volumeMetrics.cards || '');
  const [countries, setCountries] = useState(data.volumeMetrics.countries || '');
  const [transactions, setTransactions] = useState(data.volumeMetrics.transactions || '');
  const [touched, setTouched] = useState(false);

  // Get project type from parent data
  const projectType = data.projectType || 'credit_card';
  const ranges = PROJECT_RANGES[projectType] || PROJECT_RANGES.credit_card;

  useEffect(() => {
    onUpdate({
      volumeMetrics: {
        cards,
        countries,
        transactions,
      },
    });
  }, [cards, countries, transactions, onUpdate]);

  const getValueInRange = (value: string, range: VolumeRange): { value: number; status: 'normal' | 'low' | 'high' } => {
    const numValue = parseInt(value) || 0;
    if (!value) return { value: 0, status: 'normal' };
    if (numValue < range.min * 0.8) return { value: numValue, status: 'low' };
    if (numValue > range.max * 1.2) return { value: numValue, status: 'high' };
    return { value: numValue, status: 'normal' };
  };

  const cardsAnalysis = getValueInRange(cards, ranges.cards);
  const countriesAnalysis = getValueInRange(countries, ranges.countries);
  const transactionsAnalysis = getValueInRange(transactions, ranges.transactions);

  const hasAnyMetric = cards || countries || transactions;
  const canProceed = hasAnyMetric && touched;

  const formatNumber = (num: number) => {
    return new Intl.NumberFormat('en-US').format(num);
  };

  return (
    <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Volume Metrics</h2>
      <p className="text-sm text-gray-600 mb-6">
        Expected volumes (Year 1-5 forecast) help determine infrastructure and capacity needs
      </p>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Cards/Accounts */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            {projectType === 'payment_gateway' || projectType === 'card_processing' ? 'Transactions/Day' : 'Cards/Accounts'}
          </label>
          <input
            type="number"
            value={cards}
            onChange={(e) => {
              setCards(e.target.value);
              setTouched(true);
            }}
            placeholder={`e.g., ${formatNumber(ranges.cards.typical)}`}
            className={`w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500 ${
              cardsAnalysis.status === 'high' ? 'border-red-300 focus:border-red-500' :
              cardsAnalysis.status === 'low' ? 'border-yellow-300 focus:border-yellow-500' :
              ''
            }`}
          />
          {cards && cardsAnalysis.status === 'high' && (
            <p className="text-xs text-red-600 mt-1 flex items-center gap-1">
              <AlertTriangle className="h-3 w-3" />
              High volume may significantly impact cost
            </p>
          )}
          {cards && cardsAnalysis.status === 'low' && (
            <p className="text-xs text-yellow-600 mt-1">
              Below typical range
            </p>
          )}
        </div>

        {/* Countries */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Countries
          </label>
          <input
            type="number"
            value={countries}
            onChange={(e) => {
              setCountries(e.target.value);
              setTouched(true);
            }}
            placeholder={`e.g., ${ranges.countries.typical}`}
            className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
          />
          <p className="text-xs text-gray-500 mt-1">
            {formatNumber(ranges.countries.min)} - {formatNumber(ranges.countries.max)}
          </p>
        </div>

        {/* Transactions/Day */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Transactions/Day
          </label>
          <input
            type="number"
            value={transactions}
            onChange={(e) => {
              setTransactions(e.target.value);
              setTouched(true);
            }}
            placeholder={`e.g., ${formatNumber(ranges.transactions.typical)}`}
            className={`w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500 ${
              transactionsAnalysis.status === 'high' ? 'border-red-300 focus:border-red-500' :
              transactionsAnalysis.status === 'low' ? 'border-yellow-300 focus:border-yellow-500' :
              ''
            }`}
          />
          {transactions && transactionsAnalysis.status === 'high' && (
            <p className="text-xs text-red-600 mt-1 flex items-center gap-1">
              <AlertTriangle className="h-3 w-3" />
              Requires significant scaling infrastructure
            </p>
          )}
        </div>
      </div>

      {/* Estimates based on similar projects */}
      <div className="mt-6 bg-blue-50 border border-blue-200 rounded-lg p-4">
        <h3 className="text-sm font-medium text-blue-900 mb-3 flex items-center gap-2">
          <Info className="h-4 w-4" />
          Based on similar {projectType.replace('_', ' ')} projects:
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
          <div>
            <span className="font-medium">Estimated Effort:</span>{' '}
            <span className="text-blue-700">
              {formatNumber(Math.round(ranges.cards.typical / 100))} - {formatNumber(Math.round(ranges.cards.typical / 40))} hours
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

      {/* Error if no metrics provided */}
      {!hasAnyMetric && touched && (
        <div className="mt-4 bg-red-50 border border-red-200 rounded-lg p-4 text-sm text-red-700">
          Please provide at least one volume metric to continue.
        </div>
      )}

      {/* Navigation */}
      <div className="flex justify-between mt-6">
        <button
          onClick={onBack}
          className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
        >
          ← Back
        </button>
        <button
          onClick={onNext}
          disabled={!canProceed}
          className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          Continue to Features →
        </button>
      </div>
    </div>
  );
}
