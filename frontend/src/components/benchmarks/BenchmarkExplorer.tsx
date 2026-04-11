import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Search, Filter, TrendingUp, TrendingDown, BarChart3,
  Download, RefreshCw, Bookmark, X, Info, DollarSign, Calendar,
  Building, Hash, ChevronDown, ChevronUp
} from 'lucide-react';
import { benchmarksService, CostStatisticsByType, SavedBenchmark } from '../../services/benchmarks.service';

interface BenchmarkExplorerProps {
  compareProjectId?: number;
}

const PROJECT_TYPES = [
  { value: 'credit_card', label: 'Credit Card Issuance' },
  { value: 'digital_wallet', label: 'Digital Wallet' },
  { value: 'payment_gateway', label: 'Payment Gateway' },
  { value: 'mobile_banking', label: 'Mobile Banking' },
  { value: 'core_banking', label: 'Core Banking' },
  { value: 'card_processing', label: 'Card Processing' },
];

const REGIONS = ['North America', 'Europe', 'Asia Pacific', 'Latin America', 'Middle East'];

export default function BenchmarkExplorer({ compareProjectId }: BenchmarkExplorerProps) {
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Data
  const [costStats, setCostStats] = useState<CostStatisticsByType[]>([]);
  const [benchmarks, setBenchmarks] = useState<any[]>([]);
  const [savedBenchmarks, setSavedBenchmarks] = useState<SavedBenchmark[]>([]);
  const [comparison, setComparison] = useState<any>(null);

  // Filters
  const [filters, setFilters] = useState({
    projectType: '',
    region: '',
    minCost: '',
    maxCost: '',
  });

  // View modes
  const [viewMode, setViewMode] = useState<'overview' | 'comparison' | 'volume'>('overview');
  const [expandedSections, setExpandedSections] = useState<Set<string>>(new Set(['overview']));

  // Save benchmark dialog
  const [savingBenchmark, setSavingBenchmark] = useState(false);
  const [benchmarkName, setBenchmarkName] = useState('');

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    if (compareProjectId) {
      loadComparison();
    }
  }, [compareProjectId]);

  const loadData = async () => {
    setLoading(true);
    setError(null);

    try {
      const [statsData, savedData] = await Promise.all([
        benchmarksService.getCostStatisticsByType(),
        benchmarksService.getSavedBenchmarks(),
      ]);

      setCostStats(statsData);
      setSavedBenchmarks(savedData);
    } catch (err: any) {
      setError(err.message || 'Failed to load benchmarks');
    } finally {
      setLoading(false);
    }
  };

  const loadComparison = async () => {
    if (!compareProjectId) return;

    try {
      const result = await benchmarksService.compareToBenchmarks({
        project_id: compareProjectId,
      });
      setComparison(result);
    } catch (err: any) {
      console.error('Failed to load comparison:', err);
    }
  };

  const handleSearch = async () => {
    setLoading(true);
    try {
      const data = await benchmarksService.getBaselineBenchmarks({
        project_type: filters.projectType || undefined,
        min_cost: filters.minCost ? parseFloat(filters.minCost) : undefined,
        max_cost: filters.maxCost ? parseFloat(filters.maxCost) : undefined,
        limit: 100,
      });
      setBenchmarks(data);
    } catch (err: any) {
      setError(err.message || 'Search failed');
    } finally {
      setLoading(false);
    }
  };

  const handleSaveBenchmark = async (benchmarkId: number) => {
    if (!compareProjectId) {
      setError('Cannot save a benchmark without a project context. Open the benchmark explorer from a project page.');
      return;
    }
    setSavingBenchmark(true);
    try {
      await benchmarksService.saveBenchmark({
        project_id: compareProjectId,
        baseline_id: benchmarkId,
        name: benchmarkName,
        description: `Reference benchmark from ${new Date().toLocaleDateString()}`,
      });
      setSavingBenchmark(false);
      setBenchmarkName('');
      // Reload saved benchmarks
      const updated = await benchmarksService.getSavedBenchmarks();
      setSavedBenchmarks(updated);
    } catch (err: any) {
      setError(err.message || 'Failed to save benchmark');
      setSavingBenchmark(false);
    }
  };

  const handleDeleteSaved = async (savedId: number) => {
    try {
      await benchmarksService.deleteSavedBenchmark(savedId);
      setSavedBenchmarks(prev => prev.filter(b => b.id !== savedId));
    } catch (err: any) {
      setError(err.message || 'Failed to delete saved benchmark');
    }
  };

  const toggleSection = (section: string) => {
    setExpandedSections(prev => {
      const newSet = new Set(prev);
      if (newSet.has(section)) {
        newSet.delete(section);
      } else {
        newSet.add(section);
      }
      return newSet;
    });
  };

  const formatCurrency = (amount: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(amount);
  };

  const getPercentileColor = (percentile?: number) => {
    if (!percentile) return 'text-gray-600';
    if (percentile >= 75) return 'text-green-600';
    if (percentile >= 50) return 'text-yellow-600';
    return 'text-red-600';
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <div className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold text-gray-900">Benchmark Explorer</h1>
              <p className="text-sm text-gray-500">
                Compare against historical project data and industry benchmarks
              </p>
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={loadData}
                className="flex items-center gap-2 px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
              >
                <RefreshCw className="h-4 w-4" />
                Refresh
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Error Display */}
        {error && (
          <div className="mb-6 bg-red-50 border border-red-200 rounded-lg p-4 flex items-start gap-3">
            <Info className="h-5 w-5 text-red-600 mt-0.5 flex-shrink-0" />
            <p className="text-sm text-red-700">{error}</p>
          </div>
        )}

        {/* Filters */}
        <div className="mb-6 bg-white rounded-lg shadow-sm p-4">
          <div className="flex items-center gap-4">
            <Filter className="h-5 w-5 text-gray-400" />
            <select
              value={filters.projectType}
              onChange={(e) => setFilters({ ...filters, projectType: e.target.value })}
              className="rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
            >
              <option value="">All Project Types</option>
              {PROJECT_TYPES.map(pt => (
                <option key={pt.value} value={pt.value}>{pt.label}</option>
              ))}
            </select>

            <input
              type="number"
              placeholder="Min Cost"
              value={filters.minCost}
              onChange={(e) => setFilters({ ...filters, minCost: e.target.value })}
              className="w-32 rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
            />

            <input
              type="number"
              placeholder="Max Cost"
              value={filters.maxCost}
              onChange={(e) => setFilters({ ...filters, maxCost: e.target.value })}
              className="w-32 rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
            />

            <button
              onClick={handleSearch}
              className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700"
            >
              Search
            </button>
          </div>
        </div>

        {/* Comparison Card (if comparing) */}
        {comparison && (
          <div className="mb-6 bg-white rounded-lg shadow-sm p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-gray-900">Project Comparison</h2>
              <button
                onClick={() => setComparison(null)}
                className="p-1 hover:bg-gray-100 rounded-lg"
              >
                <X className="h-5 w-5 text-gray-400" />
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              <div className="bg-gray-50 rounded-lg p-4">
                <div className="text-sm text-gray-500 mb-1">Your Cost</div>
                <div className="text-2xl font-bold text-gray-900">
                  {formatCurrency(comparison.project_cost)}
                </div>
              </div>

              <div className="bg-gray-50 rounded-lg p-4">
                <div className="text-sm text-gray-500 mb-1">Average</div>
                <div className="text-2xl font-bold text-blue-600">
                  {formatCurrency(comparison.statistics.mean)}
                </div>
              </div>

              <div className="bg-gray-50 rounded-lg p-4">
                <div className="text-sm text-gray-500 mb-1">Median</div>
                <div className="text-2xl font-bold text-purple-600">
                  {formatCurrency(comparison.statistics.median)}
                </div>
              </div>

              <div className="bg-gray-50 rounded-lg p-4">
                <div className="text-sm text-gray-500 mb-1">Your Percentile</div>
                <div className={`text-2xl font-bold ${getPercentileColor(comparison.project_percentile)}`}>
                  {comparison.project_percentile?.toFixed(0)}%
                </div>
              </div>
            </div>

            {/* Percentile Bars */}
            <div className="mt-6">
              <div className="text-sm text-gray-500 mb-2">Cost Distribution</div>
              <div className="relative h-8 bg-gray-200 rounded-full overflow-hidden">
                <div
                  className="absolute inset-y-0 left-0 bg-green-500"
                  style={{ width: `${comparison.percentiles?.p25 || 25}%` }}
                />
                <div
                  className="absolute inset-y-0 bg-yellow-500"
                  style={{ left: `${comparison.percentiles?.p25 || 25}%`, width: `${(comparison.percentiles?.p75 || 75) - (comparison.percentiles?.p25 || 25)}%` }}
                />
                <div
                  className="absolute inset-y-0 right-0 bg-red-500"
                  style={{ left: `${comparison.percentiles?.p75 || 75}%`, width: `${100 - (comparison.percentiles?.p75 || 75)}%` }}
                />
                {/* Your position indicator */}
                <div
                  className="absolute top-0 bottom-0 w-0.5 bg-black"
                  style={{ left: `${comparison.project_percentile || 50}%` }}
                />
              </div>
              <div className="flex justify-between mt-2 text-xs text-gray-500">
                <span>25th Percentile</span>
                <span>Median</span>
                <span>75th Percentile</span>
              </div>
            </div>
          </div>
        )}

        {/* Cost Statistics by Type */}
        <div className="mb-6 bg-white rounded-lg shadow-sm">
          <div
            onClick={() => toggleSection('overview')}
            className="px-6 py-4 border-b border-gray-200 flex items-center justify-between cursor-pointer"
          >
            <h2 className="text-lg font-semibold text-gray-900">Cost Statistics by Project Type</h2>
            {expandedSections.has('overview') ? <ChevronUp className="h-5 w-5 text-gray-400" /> : <ChevronDown className="h-5 w-5 text-gray-400" />}
          </div>

          {expandedSections.has('overview') && (
            <div className="p-6">
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-gray-200">
                      <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">Project Type</th>
                      <th className="text-right py-3 px-4 text-sm font-medium text-gray-500">Count</th>
                      <th className="text-right py-3 px-4 text-sm font-medium text-gray-500">Min</th>
                      <th className="text-right py-3 px-4 text-sm font-medium text-gray-500">Max</th>
                      <th className="text-right py-3 px-4 text-sm font-medium text-gray-500">Average</th>
                      <th className="text-right py-3 px-4 text-sm font-medium text-gray-500">Median</th>
                    </tr>
                  </thead>
                  <tbody>
                    {costStats.map(stat => (
                      <tr key={stat.project_type} className="border-b border-gray-100 hover:bg-gray-50">
                        <td className="py-3 px-4">
                          <div className="font-medium text-gray-900">
                            {PROJECT_TYPES.find(pt => pt.value === stat.project_type)?.label || stat.project_type}
                          </div>
                        </td>
                        <td className="text-right py-3 px-4 text-gray-700">{stat.count}</td>
                        <td className="text-right py-3 px-4 text-gray-700">{formatCurrency(stat.min_cost)}</td>
                        <td className="text-right py-3 px-4 text-gray-700">{formatCurrency(stat.max_cost)}</td>
                        <td className="text-right py-3 px-4 font-medium text-gray-900">{formatCurrency(stat.avg_cost)}</td>
                        <td className="text-right py-3 px-4 text-gray-700">{formatCurrency(stat.median_cost)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Bar Chart Visualization */}
              <div className="mt-6">
                <h3 className="text-sm font-medium text-gray-700 mb-4">Average Cost by Type</h3>
                <div className="space-y-3">
                  {costStats.map(stat => {
                    const maxAvg = Math.max(...costStats.map(s => s.avg_cost));
                    const width = (stat.avg_cost / maxAvg) * 100;
                    return (
                      <div key={stat.project_type} className="flex items-center gap-3">
                        <div className="w-48 text-sm text-gray-600 truncate">
                          {PROJECT_TYPES.find(pt => pt.value === stat.project_type)?.label || stat.project_type}
                        </div>
                        <div className="flex-1 bg-gray-200 rounded-full h-6">
                          <div
                            className="bg-primary-600 h-6 rounded-full flex items-center justify-end px-2"
                            style={{ width: `${Math.min(width, 100)}%` }}
                          >
                            <span className="text-xs font-medium text-white">
                              {formatCurrency(stat.avg_cost)}
                            </span>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Search Results */}
        {benchmarks.length > 0 && (
          <div className="mb-6 bg-white rounded-lg shadow-sm">
            <div className="px-6 py-4 border-b border-gray-200">
              <h2 className="text-lg font-semibold text-gray-900">
                Search Results ({benchmarks.length})
              </h2>
            </div>

            <div className="divide-y divide-gray-200">
              {benchmarks.map(benchmark => (
                <div key={benchmark.id} className="p-6 flex items-start justify-between hover:bg-gray-50">
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-2">
                      <h3 className="font-medium text-gray-900">{benchmark.baseline_name}</h3>
                      <span className="px-2 py-1 text-xs bg-blue-100 text-blue-700 rounded">
                        {PROJECT_TYPES.find(pt => pt.value === benchmark.project_type)?.label}
                      </span>
                    </div>
                    <p className="text-sm text-gray-500 mb-3">{benchmark.description}</p>
                    <div className="flex items-center gap-6 text-sm">
                      <div>
                        <span className="text-gray-500">Cost:</span>{' '}
                        <span className="font-medium text-gray-900">{formatCurrency(benchmark.estimated_cost)}</span>
                      </div>
                      <div>
                        <span className="text-gray-500">Duration:</span>{' '}
                        <span className="font-medium text-gray-900">{benchmark.estimated_weeks} weeks</span>
                      </div>
                      <div>
                        <span className="text-gray-500">Confidence:</span>{' '}
                        <span className="font-medium text-gray-900 capitalize">{benchmark.confidence_level}</span>
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 ml-4">
                    <button
                      onClick={() => {
                        setBenchmarkName(`${benchmark.baseline_name} - Reference`);
                        handleSaveBenchmark(benchmark.id);
                      }}
                      disabled={savingBenchmark}
                      className="p-2 hover:bg-gray-100 rounded-lg"
                      title="Save as Benchmark"
                    >
                      <Bookmark className="h-4 w-4 text-gray-400" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Saved Benchmarks */}
        {savedBenchmarks.length > 0 && (
          <div className="bg-white rounded-lg shadow-sm">
            <div
              onClick={() => toggleSection('saved')}
              className="px-6 py-4 border-b border-gray-200 flex items-center justify-between cursor-pointer"
            >
              <h2 className="text-lg font-semibold text-gray-900">Saved Benchmarks ({savedBenchmarks.length})</h2>
              {expandedSections.has('saved') ? <ChevronUp className="h-5 w-5 text-gray-400" /> : <ChevronDown className="h-5 w-5 text-gray-400" />}
            </div>

            {expandedSections.has('saved') && (
              <div className="divide-y divide-gray-200">
                {savedBenchmarks.map(saved => (
                  <div key={saved.id} className="p-4 flex items-start justify-between hover:bg-gray-50">
                    <div className="flex-1">
                      <h3 className="font-medium text-gray-900">{saved.name}</h3>
                      <p className="text-sm text-gray-500">{saved.description}</p>
                      <div className="mt-2">
                        <span className="text-sm text-gray-500">
                          Reference Cost: <span className="font-medium text-gray-900">{formatCurrency(saved.estimated_cost)}</span>
                        </span>
                      </div>
                      {saved.tags && saved.tags.length > 0 && (
                        <div className="mt-2 flex gap-1">
                          {saved.tags.map(tag => (
                            <span key={tag} className="px-2 py-1 text-xs bg-gray-100 text-gray-600 rounded">
                              {tag}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="ml-4">
                      <button
                        onClick={() => handleDeleteSaved(saved.id)}
                        className="p-2 hover:bg-red-50 rounded-lg text-gray-400 hover:text-red-600"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Empty State */}
        {costStats.length === 0 && benchmarks.length === 0 && !loading && (
          <div className="bg-white rounded-lg shadow-sm p-12 text-center">
            <BarChart3 className="h-16 w-16 text-gray-300 mx-auto mb-4" />
            <p className="text-gray-500">No benchmark data available</p>
            <p className="text-sm text-gray-400 mt-2">
              Select filters and click Search to find comparable projects
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
