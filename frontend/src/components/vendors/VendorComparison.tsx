import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  ArrowLeft, TrendingUp, TrendingDown, Minus, Star, MessageSquare,
  CheckCircle2, AlertTriangle, Download, Eye,
  Award, Users, DollarSign, FileText, Brain, Trophy
} from 'lucide-react';
import { vendorsService } from '../../services/vendors.service';
import { projectsService } from '../../services/projects.service';

interface VendorComparisonProps {
  onCancel?: () => void;
}

interface VendorQuotation {
  id: number;
  quotation_code: string;
  project_id: number;
  total_price: number;
  subtotal: number;
  margin_percentage: number;
  gross_margin: number;
  currency: string;
  status: string;
  created_at: string;
  created_by: number;
  assessment?: VendorAssessment;
}

interface VendorAssessment {
  id?: number;
  quotation_id: number;
  technical_score?: number;
  commercial_score?: number;
  risk_score?: number;
  overall_score?: number;
  strengths?: string[];
  weaknesses?: string[];
  risks?: string[];
  recommendations?: string;
  notes?: string;
  rank_position?: number;
}

export default function VendorComparison({ onCancel }: VendorComparisonProps) {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [project, setProject] = useState<any>(null);
  const [quotations, setQuotations] = useState<VendorQuotation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [ranking, setRanking] = useState(false);
  const [selectingVendorId, setSelectingVendorId] = useState<number | null>(null);
  const [runningAnalysisId, setRunningAnalysisId] = useState<number | null>(null);
  const [selectionJustification, setSelectionJustification] = useState('');

  const [selectedQuotation, setSelectedQuotation] = useState<VendorQuotation | null>(null);

  // Assessment form
  const [assessmentForm, setAssessmentForm] = useState<Partial<VendorAssessment>>({});
  const [savingAssessment, setSavingAssessment] = useState(false);

  const reloadQuotations = async (projectId: number) => {
    const updated = await vendorsService.getProjectQuotations(projectId);
    setQuotations(updated);
  };

  useEffect(() => {
    const fetchData = async () => {
      if (!id) return;
      try {
        const projectId = parseInt(id);
        const [projectData, quotationsData] = await Promise.all([
          projectsService.getProject(projectId),
          vendorsService.getProjectQuotations(projectId),
        ]);

        setProject(projectData);
        setQuotations(quotationsData);
      } catch (err: any) {
        setError(err.message || 'Failed to load data');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [id]);

  const handleRankVendors = async () => {
    if (!id) return;
    try {
      setRanking(true);
      setError(null);
      const projectId = parseInt(id);
      await vendorsService.rankVendors(projectId);
      await reloadQuotations(projectId);
    } catch (err: any) {
      setError(err.message || 'Failed to rank vendors');
    } finally {
      setRanking(false);
    }
  };

  const handleSelectVendor = async (quotation: VendorQuotation) => {
    if (!id || !quotation.assessment || !selectionJustification.trim()) {
      setError('Add a justification before selecting the winning vendor.');
      return;
    }

    try {
      setSelectingVendorId(quotation.id);
      setError(null);
      await vendorsService.selectVendor({
        project_id: parseInt(id),
        quotation_id: quotation.id,
        vendor_id: quotation.created_by,
        justification: selectionJustification.trim(),
      });
      navigate(`/bank/projects/${id}`);
    } catch (err: any) {
      setError(err.message || 'Failed to select vendor');
    } finally {
      setSelectingVendorId(null);
    }
  };

  const handleGenerateAnalysis = async (quotationId: number) => {
    try {
      setRunningAnalysisId(quotationId);
      setError(null);
      await vendorsService.generateAIAnalysis(quotationId);

      // Poll for completion
      const result = await vendorsService.pollAIAnalysis(quotationId, {
        intervalMs: 2500,
        maxAttempts: 12,
      });

      if (result?.decision === 'analyzed' || result?.decision === 'error') {
        // Refresh the full quotation list so the new assessment is visible
        await reloadQuotations(parseInt(id!));
      }
    } catch (err: any) {
      setError(err.message || 'Failed to start AI analysis');
    } finally {
      setRunningAnalysisId(null);
    }
  };

  const handleSaveAssessment = async (quotationId: number) => {
    setSavingAssessment(true);
    setError(null);

    try {
      const existingAssessment = quotations.find(q => q.id === quotationId)?.assessment;

      if (existingAssessment?.id) {
        await vendorsService.updateAssessment(existingAssessment.id, assessmentForm);
      } else {
        await vendorsService.createAssessment({
          quotation_id: quotationId,
          ...assessmentForm,
        } as any);
      }

      await reloadQuotations(parseInt(id!));
      setAssessmentForm({});
      setSavingAssessment(false);
    } catch (err: any) {
      setError(err.message || 'Failed to save assessment');
      setSavingAssessment(false);
    }
  };

  const getScoreColor = (score?: number) => {
    if (!score) return 'bg-gray-100 text-gray-800';
    if (score >= 80) return 'bg-green-100 text-green-800';
    if (score >= 60) return 'bg-yellow-100 text-yellow-800';
    return 'bg-red-100 text-red-800';
  };

  const handleExport = () => {
    if (rankedQuotations.length === 0) return;

    const rows = [
      ['Quotation', 'Total Price', 'Subtotal', 'Margin %', 'Technical Score', 'Commercial Score', 'Risk Score', 'Overall Score', 'Rank'],
      ...rankedQuotations.map(q => [
        q.quotation_code,
        q.total_price,
        q.subtotal,
        q.margin_percentage,
        q.assessment?.technical_score ?? '',
        q.assessment?.commercial_score ?? '',
        q.assessment?.risk_score ?? '',
        q.assessment?.overall_score ?? '',
        q.assessment?.rank_position ?? '',
      ]),
    ];

    const csv = rows.map(r => r.map(String).map(v => `"${v.toString().replace(/"/g, '""')}"`).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `vendor-comparison-${project?.name?.replace(/\s+/g, '-') ?? 'export'}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const getPriceChange = (price: number, baseline?: number) => {
    if (!baseline) return null;
    const pct = ((price - baseline) / baseline) * 100;
    return {
      pct,
      icon: pct > 0 ? TrendingUp : pct < 0 ? TrendingDown : Minus,
      color: pct > 0 ? 'text-red-600' : pct < 0 ? 'text-green-600' : 'text-gray-600',
    };
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600" />
      </div>
    );
  }

  // Calculate baseline price (average)
  const avgPrice = quotations.length > 0
    ? quotations.reduce((sum, q) => sum + q.total_price, 0) / quotations.length
    : 0;

  // Get ranked quotations
  const rankedQuotations = [...quotations].sort((a, b) => {
    const rankA = a.assessment?.rank_position ?? Number.MAX_SAFE_INTEGER;
    const rankB = b.assessment?.rank_position ?? Number.MAX_SAFE_INTEGER;
    if (rankA !== rankB) {
      return rankA - rankB;
    }
    return a.total_price - b.total_price;
  });

  const assessedCount = quotations.filter(q => q.assessment?.overall_score !== undefined).length;
  const rankedCount = quotations.filter(q => q.assessment?.rank_position !== undefined).length;
  const leadingQuotation = rankedQuotations.find(q => q.assessment?.rank_position === 1) || null;

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <div className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <button
                onClick={() => onCancel ? onCancel() : navigate(`/bank/projects/${id}`)}
                className="p-2 hover:bg-gray-100 rounded-lg"
              >
                <ArrowLeft className="h-5 w-5 text-gray-600" />
              </button>
              <div>
                <h1 className="text-2xl font-bold text-gray-900">Vendor Comparison</h1>
                <p className="text-sm text-gray-500">{project?.name}</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={handleRankVendors}
                disabled={ranking || assessedCount === 0}
                className="flex items-center gap-2 px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50 disabled:opacity-50"
              >
                <Award className="h-4 w-4" />
                {ranking ? 'Ranking...' : 'Rank Vendors'}
              </button>
              <button
                onClick={handleExport}
                disabled={rankedQuotations.length === 0}
                className="flex items-center gap-2 px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50 disabled:opacity-50"
              >
                <Download className="h-4 w-4" />
                Export
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Error Display */}
        {error && (
          <div className="mb-6 bg-red-50 border border-red-200 rounded-lg p-4 flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-red-600 mt-0.5 flex-shrink-0" />
            <p className="text-sm text-red-700">{error}</p>
          </div>
        )}

        {leadingQuotation && (
          <div className="mb-6 rounded-xl border border-green-200 bg-green-50 p-5">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div>
                <div className="flex items-center gap-2 text-green-800">
                  <Trophy className="h-5 w-5" />
                  <span className="text-sm font-medium">Current leading proposal</span>
                </div>
                <h2 className="mt-2 text-xl font-semibold text-gray-900">{leadingQuotation.quotation_code}</h2>
                <p className="mt-1 text-sm text-gray-600">
                  Overall score {leadingQuotation.assessment?.overall_score ?? '—'}/100 · Total price ${leadingQuotation.total_price.toFixed(0).replace(/\B(?=(\d{3})+(?!\d))/g, ',')}
                </p>
              </div>
              <div className="w-full max-w-xl space-y-3 rounded-lg border border-green-200 bg-white p-4">
                <label className="block text-sm font-medium text-gray-700">
                  Selection justification
                </label>
                <textarea
                  value={selectionJustification}
                  onChange={(e) => setSelectionJustification(e.target.value)}
                  rows={3}
                  placeholder="Explain why this vendor should win, including commercial and delivery rationale..."
                  className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                />
                <div className="flex justify-end">
                  <button
                    onClick={() => handleSelectVendor(leadingQuotation)}
                    disabled={selectingVendorId === leadingQuotation.id || !selectionJustification.trim()}
                    className="inline-flex items-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50"
                  >
                    <Trophy className="h-4 w-4" />
                    {selectingVendorId === leadingQuotation.id ? 'Selecting...' : 'Select Leading Vendor'}
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Summary Stats */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
          <div className="bg-white rounded-lg shadow-sm p-4">
            <div className="flex items-center gap-3">
              <div className="p-2 bg-blue-100 rounded-lg">
                <Users className="h-5 w-5 text-blue-600" />
              </div>
              <div>
                <div className="text-sm text-gray-500">Proposals</div>
                <div className="text-2xl font-bold text-gray-900">{quotations.length}</div>
              </div>
            </div>
          </div>

          <div className="bg-white rounded-lg shadow-sm p-4">
            <div className="flex items-center gap-3">
              <div className="p-2 bg-green-100 rounded-lg">
                <DollarSign className="h-5 w-5 text-green-600" />
              </div>
              <div>
                <div className="text-sm text-gray-500">Avg. Price</div>
                <div className="text-2xl font-bold text-gray-900">
                  ${avgPrice.toFixed(0).replace(/\B(?=(\d{3})+(?!\d))/g, ',')}
                </div>
              </div>
            </div>
          </div>

          <div className="bg-white rounded-lg shadow-sm p-4">
            <div className="flex items-center gap-3">
              <div className="p-2 bg-purple-100 rounded-lg">
                <Star className="h-5 w-5 text-purple-600" />
              </div>
              <div>
                <div className="text-sm text-gray-500">Assessed</div>
                <div className="text-2xl font-bold text-gray-900">
                  {assessedCount}
                </div>
              </div>
            </div>
          </div>

          <div className="bg-white rounded-lg shadow-sm p-4">
            <div className="flex items-center gap-3">
              <div className="p-2 bg-amber-100 rounded-lg">
                <Award className="h-5 w-5 text-amber-600" />
              </div>
              <div>
                <div className="text-sm text-gray-500">Ranked</div>
                <div className="text-2xl font-bold text-gray-900">
                  {rankedCount}
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="mb-6 grid grid-cols-1 xl:grid-cols-3 gap-6">
          <div className="xl:col-span-2 bg-white rounded-lg shadow-sm overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200">
              <h2 className="text-lg font-semibold text-gray-900">Side-by-Side Comparison</h2>
              <p className="mt-1 text-sm text-gray-500">Compare cost, margin, and assessment signals across submitted quotations.</p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      Metric
                    </th>
                    {rankedQuotations.map(q => (
                      <th key={q.id} className="px-6 py-3 text-center text-xs font-medium text-gray-500 uppercase tracking-wider">
                        <div className="flex flex-col items-center gap-1">
                          <span>{q.quotation_code}</span>
                          {q.assessment?.rank_position && (
                            <span className="text-primary-600">#{q.assessment.rank_position}</span>
                          )}
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="bg-white divide-y divide-gray-200">
                  {/* Total Price */}
                  <tr className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      Total Price
                    </td>
                    {rankedQuotations.map(q => {
                      const change = getPriceChange(q.total_price, avgPrice);
                      return (
                        <td key={q.id} className="px-6 py-4 whitespace-nowrap text-center">
                          <div className="flex flex-col items-center gap-1">
                            <span className="text-lg font-bold text-gray-900">
                              ${q.total_price.toFixed(0).replace(/\B(?=(\d{3})+(?!\d))/g, ',')}
                            </span>
                            {change && (
                              <div className={`flex items-center gap-1 text-xs ${change.color}`}>
                                <change.icon className="h-3 w-3" />
                                {Math.abs(change.pct).toFixed(1)}% vs avg
                              </div>
                            )}
                          </div>
                        </td>
                      );
                    })}
                  </tr>

                  {/* Subtotal */}
                  <tr className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      Subtotal (before margin)
                    </td>
                    {rankedQuotations.map(q => (
                      <td key={q.id} className="px-6 py-4 whitespace-nowrap text-center text-sm text-gray-700">
                        ${q.subtotal.toFixed(0).replace(/\B(?=(\d{3})+(?!\d))/g, ',')}
                      </td>
                    ))}
                  </tr>

                  {/* Margin */}
                  <tr className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      Margin %
                    </td>
                    {rankedQuotations.map(q => (
                      <td key={q.id} className="px-6 py-4 whitespace-nowrap text-center text-sm text-gray-700">
                        {q.margin_percentage.toFixed(1)}%
                      </td>
                    ))}
                  </tr>

                  {/* Gross Margin */}
                  <tr className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      Gross Margin
                    </td>
                    {rankedQuotations.map(q => (
                      <td key={q.id} className="px-6 py-4 whitespace-nowrap text-center text-sm text-gray-700">
                        ${q.gross_margin.toFixed(0).replace(/\B(?=(\d{3})+(?!\d))/g, ',')}
                      </td>
                    ))}
                  </tr>

                  {/* Technical Score */}
                  <tr className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      Technical Score
                    </td>
                    {rankedQuotations.map(q => (
                      <td key={q.id} className="px-6 py-4 whitespace-nowrap text-center">
                        {q.assessment?.technical_score !== undefined ? (
                          <span className={`px-3 py-1 rounded-full text-sm font-medium ${getScoreColor(q.assessment.technical_score)}`}>
                            {q.assessment.technical_score}/100
                          </span>
                        ) : (
                          <span className="text-gray-400">—</span>
                        )}
                      </td>
                    ))}
                  </tr>

                  {/* Commercial Score */}
                  <tr className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      Commercial Score
                    </td>
                    {rankedQuotations.map(q => (
                      <td key={q.id} className="px-6 py-4 whitespace-nowrap text-center">
                        {q.assessment?.commercial_score !== undefined ? (
                          <span className={`px-3 py-1 rounded-full text-sm font-medium ${getScoreColor(q.assessment.commercial_score)}`}>
                            {q.assessment.commercial_score}/100
                          </span>
                        ) : (
                          <span className="text-gray-400">—</span>
                        )}
                      </td>
                    ))}
                  </tr>

                  {/* Risk Score */}
                  <tr className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      Risk Score
                    </td>
                    {rankedQuotations.map(q => (
                      <td key={q.id} className="px-6 py-4 whitespace-nowrap text-center">
                        {q.assessment?.risk_score !== undefined ? (
                          <span className={`px-3 py-1 rounded-full text-sm font-medium ${getScoreColor(q.assessment.risk_score)}`}>
                            {q.assessment.risk_score}/100
                          </span>
                        ) : (
                          <span className="text-gray-400">—</span>
                        )}
                      </td>
                    ))}
                  </tr>

                  {/* Overall Score */}
                  <tr className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      Overall Score
                    </td>
                    {rankedQuotations.map(q => (
                      <td key={q.id} className="px-6 py-4 whitespace-nowrap text-center">
                        {q.assessment?.overall_score !== undefined ? (
                          <span className={`px-3 py-1 rounded-full text-sm font-bold ${getScoreColor(q.assessment.overall_score)}`}>
                            {q.assessment.overall_score}/100
                          </span>
                        ) : (
                          <span className="text-gray-400">—</span>
                        )}
                      </td>
                    ))}
                  </tr>

                  {/* Actions */}
                  <tr className="hover:bg-gray-50">
                    <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                      Actions
                    </td>
                    {rankedQuotations.map(q => (
                      <td key={q.id} className="px-6 py-4 whitespace-nowrap text-center">
                        <div className="flex items-center justify-center gap-2">
                          <button
                            onClick={() => {
                              setSelectedQuotation(q);
                              setAssessmentForm(q.assessment || {});
                            }}
                            className="p-2 hover:bg-gray-100 rounded-lg"
                            title="Assess"
                          >
                            <MessageSquare className="h-4 w-4 text-gray-600" />
                          </button>
                          <button
                            onClick={() => navigate(`/bank/projects/${id}?tab=quotations&quotation=${q.id}`)}
                            className="p-2 hover:bg-gray-100 rounded-lg"
                            title="View Details"
                          >
                            <Eye className="h-4 w-4 text-gray-600" />
                          </button>
                          <button
                            onClick={() => handleGenerateAnalysis(q.id)}
                            disabled={runningAnalysisId === q.id}
                            className="p-2 hover:bg-gray-100 rounded-lg disabled:opacity-50"
                            title="Run AI analysis"
                          >
                            <Brain className="h-4 w-4 text-gray-600" />
                          </button>
                        </div>
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>

            {quotations.length === 0 && (
              <div className="p-12 text-center">
                <FileText className="h-12 w-12 text-gray-300 mx-auto mb-4" />
                <p className="text-gray-500">No quotations received yet</p>
              </div>
            )}
          </div>

          <div className="bg-white rounded-lg shadow-sm p-6 space-y-5">
            <div>
              <h2 className="text-lg font-semibold text-gray-900">Decision support</h2>
              <p className="mt-1 text-sm text-gray-500">Use assessments and ranking to identify the best-fit vendor before selection.</p>
            </div>

            <div className="rounded-lg border border-gray-200 p-4">
              <div className="text-sm font-medium text-gray-900">Recommended process</div>
              <ol className="mt-3 space-y-2 text-sm text-gray-600">
                <li>1. Assess each quotation using technical, commercial, and risk scores.</li>
                <li>2. Rank vendors after all serious contenders have been assessed.</li>
                <li>3. Review the top-ranked quotation and record a clear selection rationale.</li>
              </ol>
            </div>

            <div className="rounded-lg border border-gray-200 p-4">
              <div className="flex items-center gap-2 text-sm font-medium text-gray-900">
                <Brain className="h-4 w-4 text-primary-600" />
                AI analysis status
              </div>
              <p className="mt-2 text-sm text-gray-600">
                AI analysis can be queued from the comparison table for deeper recommendation support. The backend currently returns a queued placeholder response.
              </p>
            </div>

            <div className="rounded-lg border border-gray-200 p-4">
              <div className="text-sm font-medium text-gray-900">Current leader</div>
              {leadingQuotation ? (
                <div className="mt-3 space-y-1 text-sm text-gray-600">
                  <p><span className="font-medium text-gray-900">Quotation:</span> {leadingQuotation.quotation_code}</p>
                  <p><span className="font-medium text-gray-900">Rank:</span> #{leadingQuotation.assessment?.rank_position}</p>
                  <p><span className="font-medium text-gray-900">Overall:</span> {leadingQuotation.assessment?.overall_score ?? '—'}/100</p>
                </div>
              ) : (
                <p className="mt-2 text-sm text-gray-500">No ranked leader yet.</p>
              )}
            </div>
          </div>
        </div>

        {/* Assessment Panel */}
        {selectedQuotation && (
          <div className="mt-6 bg-white rounded-lg shadow-sm">
            <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-gray-900">
                Assess: {selectedQuotation.quotation_code}
              </h2>
              <button
                onClick={() => setSelectedQuotation(null)}
                className="p-2 hover:bg-gray-100 rounded-lg"
              >
                ×
              </button>
            </div>

            <div className="p-6 space-y-6">
              {/* Score Inputs */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Technical Score (0-100)
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    value={assessmentForm.technical_score ?? ''}
                    onChange={(e) => setAssessmentForm({ ...assessmentForm, technical_score: parseInt(e.target.value) || 0 })}
                    className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Commercial Score (0-100)
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    value={assessmentForm.commercial_score ?? ''}
                    onChange={(e) => setAssessmentForm({ ...assessmentForm, commercial_score: parseInt(e.target.value) || 0 })}
                    className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Risk Score (0-100)
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    value={assessmentForm.risk_score ?? ''}
                    onChange={(e) => setAssessmentForm({ ...assessmentForm, risk_score: parseInt(e.target.value) || 0 })}
                    className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                  />
                </div>
              </div>

              {/* Auto-calculate overall */}
              {assessmentForm.technical_score !== undefined &&
               assessmentForm.commercial_score !== undefined &&
               assessmentForm.risk_score !== undefined && (
                <div className="bg-blue-50 p-4 rounded-lg">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium text-blue-900">Overall Score:</span>
                    <span className="text-2xl font-bold text-blue-600">
                      {Math.round(
                        (assessmentForm.technical_score * 0.4 +
                         assessmentForm.commercial_score * 0.4 +
                         (100 - assessmentForm.risk_score) * 0.2)
                      )}/100
                    </span>
                  </div>
                </div>
              )}

              {/* Strengths */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Strengths
                </label>
                <textarea
                  value={assessmentForm.strengths?.join('\n') || ''}
                  onChange={(e) => setAssessmentForm({ ...assessmentForm, strengths: e.target.value.split('\n').filter(s => s.trim()) })}
                  rows={3}
                  placeholder="Enter one strength per line..."
                  className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                />
              </div>

              {/* Weaknesses */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Weaknesses
                </label>
                <textarea
                  value={assessmentForm.weaknesses?.join('\n') || ''}
                  onChange={(e) => setAssessmentForm({ ...assessmentForm, weaknesses: e.target.value.split('\n').filter(s => s.trim()) })}
                  rows={3}
                  placeholder="Enter one weakness per line..."
                  className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                />
              </div>

              {/* Risks */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Risks
                </label>
                <textarea
                  value={assessmentForm.risks?.join('\n') || ''}
                  onChange={(e) => setAssessmentForm({ ...assessmentForm, risks: e.target.value.split('\n').filter(s => s.trim()) })}
                  rows={3}
                  placeholder="Enter one risk per line..."
                  className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                />
              </div>

              {/* Recommendations */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Recommendations
                </label>
                <textarea
                  value={assessmentForm.recommendations || ''}
                  onChange={(e) => setAssessmentForm({ ...assessmentForm, recommendations: e.target.value })}
                  rows={3}
                  placeholder="Your assessment recommendation..."
                  className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                />
              </div>

              {/* Notes */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Internal Notes
                </label>
                <textarea
                  value={assessmentForm.notes || ''}
                  onChange={(e) => setAssessmentForm({ ...assessmentForm, notes: e.target.value })}
                  rows={2}
                  placeholder="Additional notes for internal use..."
                  className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                />
              </div>

              {/* Actions */}
              <div className="flex justify-end gap-3">
                <button
                  onClick={() => setSelectedQuotation(null)}
                  className="px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
                >
                  Cancel
                </button>
                <button
                  onClick={() => handleSaveAssessment(selectedQuotation.id)}
                  disabled={savingAssessment}
                  className="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
                >
                  {savingAssessment ? 'Saving...' : 'Save Assessment'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
