import { useEffect, useState } from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2 } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { financialIntelligenceService } from '../services/financial-intelligence.service';
import type {
  FinanceIntelligenceAlerts,
  FinanceIntelligenceDrilldown,
  FinanceIntelligenceForecast,
  FinanceIntelligenceFunnel,
  FinanceIntelligenceSegments,
  FinanceIntelligenceSummary,
  FinanceIntelligenceTrends,
} from '../types';

export default function FinanceIntelligencePage() {
  const [days, setDays] = useState(90);
  const [segmentDimension, setSegmentDimension] = useState<'region' | 'channel' | 'owner'>('region');
  const [summary, setSummary] = useState<FinanceIntelligenceSummary | null>(null);
  const [trends, setTrends] = useState<FinanceIntelligenceTrends | null>(null);
  const [funnel, setFunnel] = useState<FinanceIntelligenceFunnel | null>(null);
  const [alerts, setAlerts] = useState<FinanceIntelligenceAlerts | null>(null);
  const [segments, setSegments] = useState<FinanceIntelligenceSegments | null>(null);
  const [forecast, setForecast] = useState<FinanceIntelligenceForecast | null>(null);
  const [drilldown, setDrilldown] = useState<FinanceIntelligenceDrilldown | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const formatCurrency = (value: number): string => {
    return `$${(value / 1000000).toFixed(2)}M`;
  };

  const getPercentTone = (value: number, goodThreshold: number, warnThreshold: number) => {
    if (value >= goodThreshold) {
      return 'text-green-700 bg-green-50 border-green-200';
    }
    if (value >= warnThreshold) {
      return 'text-amber-700 bg-amber-50 border-amber-200';
    }
    return 'text-red-700 bg-red-50 border-red-200';
  };

  const getStatusPillClass = (status: string) => {
    const normalized = status.toLowerCase();
    if (normalized.includes('won') || normalized.includes('approved')) {
      return 'bg-green-100 text-green-700';
    }
    if (normalized.includes('lost') || normalized.includes('rejected')) {
      return 'bg-red-100 text-red-700';
    }
    return 'bg-blue-100 text-blue-700';
  };

  const getBarWidth = (value: number, max: number): string => {
    if (max <= 0) return '0%';
    const ratio = Math.min(Math.abs(value) / max, 1);
    return `${(ratio * 100).toFixed(1)}%`;
  };

  const buildTrendPath = (values: number[], width: number, height: number): string => {
    if (values.length <= 1) {
      return `M 0 ${height / 2}`;
    }
    const min = Math.min(...values);
    const max = Math.max(...values);
    const range = Math.max(max - min, 1);

    return values
      .map((value, index) => {
        const x = (index / (values.length - 1)) * width;
        const normalized = (value - min) / range;
        const y = height - normalized * height;
        return `${index === 0 ? 'M' : 'L'} ${x.toFixed(2)} ${y.toFixed(2)}`;
      })
      .join(' ');
  };

  const formatCompact = (value: number): string => {
    return `${(value / 1000000).toFixed(1)}M`;
  };

  const getStatusBadgeClass = (status: 'good' | 'warn' | 'bad') => {
    if (status === 'good') return 'bg-green-100 text-green-700';
    if (status === 'warn') return 'bg-yellow-100 text-yellow-700';
    return 'bg-red-100 text-red-700';
  };

  const getAlertCardClass = (severity: 'good' | 'warn' | 'bad') => {
    if (severity === 'bad') return 'border-red-300 bg-red-50';
    if (severity === 'warn') return 'border-amber-300 bg-amber-50';
    return 'border-green-300 bg-green-50';
  };

  const getAlertIcon = (severity: 'good' | 'warn' | 'bad') => {
    if (severity === 'bad') {
      return <AlertCircle className="h-5 w-5 text-red-600" aria-hidden="true" />;
    }
    if (severity === 'warn') {
      return <AlertTriangle className="h-5 w-5 text-amber-600" aria-hidden="true" />;
    }
    return <CheckCircle2 className="h-5 w-5 text-green-600" aria-hidden="true" />;
  };

  const toNumber = (value: unknown): number => {
    const converted = typeof value === 'number' ? value : Number(value);
    return Number.isFinite(converted) ? converted : 0;
  };

  const toText = (value: unknown): string => {
    if (typeof value === 'string') return value;
    if (typeof value === 'number') return String(value);
    return '';
  };

  const loadIntelligence = async () => {
    try {
      setLoading(true);
      const [summaryData, trendsData, funnelData, alertsData, segmentsData, forecastData, drilldownData] = await Promise.all([
        financialIntelligenceService.getSummary(days),
        financialIntelligenceService.getTrends(days),
        financialIntelligenceService.getFunnel(days),
        financialIntelligenceService.getAlerts(days),
        financialIntelligenceService.getSegments(days, segmentDimension),
        financialIntelligenceService.getForecast(days),
        financialIntelligenceService.getDrilldown(days, 15),
      ]);
      setSummary(summaryData);
      setTrends(trendsData);
      setFunnel(funnelData);
      setAlerts(alertsData);
      setSegments(segmentsData);
      setForecast(forecastData);
      setDrilldown(drilldownData);
      setError(null);
    } catch {
      setSummary(null);
      setTrends(null);
      setFunnel(null);
      setAlerts(null);
      setSegments(null);
      setForecast(null);
      setDrilldown(null);
      setError('Failed to load finance intelligence data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadIntelligence();
  }, [days, segmentDimension]);

  const _funnelMaxCount = Math.max(...(funnel?.stages ?? []).map((stage) => stage.count), 0);
  const plMaxValue = Math.max(...(summary?.pl_bridge ?? []).map((item) => Math.abs(item.value)), 0);
  const _segmentMaxRevenue = Math.max(...(segments?.items ?? []).map((item) => item.revenue), 0);
  const _forecastMaxRevenue = Math.max(
    forecast?.base.revenue ?? 0,
    forecast?.upside.revenue ?? 0,
    forecast?.downside.revenue ?? 0,
  );
  const _trendRevenuePath = buildTrendPath((trends?.points ?? []).map((point) => point.net_revenue), 100, 36);
  const _trendProfitPath = buildTrendPath((trends?.points ?? []).map((point) => point.gross_profit), 100, 36);
  const revenueMixData = [
    { name: 'Gross Profit', value: Math.max(summary?.kpis.gross_profit ?? 0, 0), color: '#16a34a' },
    { name: 'COGS', value: Math.max(summary?.kpis.total_cogs ?? 0, 0), color: '#64748b' },
  ];
  const trendChartData = (trends?.points ?? []).map((point) => ({
    period: point.period,
    revenue: point.net_revenue,
    profit: point.gross_profit,
    quotes: point.quotation_count,
  }));
  const funnelChartData = (funnel?.stages ?? []).map((stage) => ({
    stage: stage.name,
    count: stage.count,
  }));
  const segmentChartData = (segments?.items ?? [])
    .slice(0, 6)
    .map((item) => ({
      segment: item.segment,
      revenue: item.revenue,
      winRate: item.win_rate,
      gm: item.gross_margin_pct,
    }));
  const scenarioChartData = [
    {
      name: 'Base',
      profit: Math.max(forecast?.base.gross_profit ?? 0, 0),
      cogs: Math.max((forecast?.base.revenue ?? 0) - (forecast?.base.gross_profit ?? 0), 0),
    },
    {
      name: 'Upside',
      profit: Math.max(forecast?.upside.gross_profit ?? 0, 0),
      cogs: Math.max((forecast?.upside.revenue ?? 0) - (forecast?.upside.gross_profit ?? 0), 0),
    },
    {
      name: 'Downside',
      profit: Math.max(forecast?.downside.gross_profit ?? 0, 0),
      cogs: Math.max((forecast?.downside.revenue ?? 0) - (forecast?.downside.gross_profit ?? 0), 0),
    },
  ];

  return (
    <div className="p-8">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Finance Intelligence</h1>
          <p className="mt-1 text-gray-600">Comprehensive P/L analytics, KPI scorecards, and executive insights</p>
        </div>
        <div className="flex items-center gap-2">
          {[30, 90, 180].map((value) => (
            <button
              key={value}
              onClick={() => setDays(value)}
              className={`px-3 py-2 rounded-md border text-sm ${
                days === value
                  ? 'bg-primary-600 text-white border-primary-600'
                  : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
              }`}
            >
              {value}d
            </button>
          ))}
          <select
            value={segmentDimension}
            onChange={(event) => setSegmentDimension(event.target.value as 'region' | 'channel' | 'owner')}
            className="px-3 py-2 rounded-md border border-gray-300 bg-white text-sm text-gray-700"
          >
            <option value="region">By Region</option>
            <option value="channel">By Channel</option>
            <option value="owner">By Owner</option>
          </select>
          <button
            onClick={loadIntelligence}
            className="px-4 py-2 bg-primary-600 text-white rounded-md hover:bg-primary-700 transition-colors"
          >
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-4 px-4 py-2 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-md">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-4 mb-8">
        <div className="rounded-lg border border-blue-200 bg-gradient-to-br from-blue-50 to-white p-4">
          <p className="text-xs text-blue-700 font-medium">C-Suite: Net Revenue</p>
          <p className="text-lg font-semibold text-gray-900">{loading ? '—' : formatCurrency(summary?.kpis.net_revenue ?? 0)}</p>
          <p className="mt-1 text-xs text-blue-700">Portfolio scale {loading ? '—' : formatCompact(summary?.kpis.net_revenue ?? 0)}</p>
        </div>
        <div className="rounded-lg border border-green-200 bg-gradient-to-br from-green-50 to-white p-4">
          <p className="text-xs text-green-700 font-medium">CFO: Gross Profit</p>
          <p className={`text-lg font-semibold ${(summary?.kpis.gross_profit ?? 0) < 0 ? 'text-red-700' : 'text-gray-900'}`}>
            {loading ? '—' : formatCurrency(summary?.kpis.gross_profit ?? 0)}
          </p>
          <p className="mt-1 text-xs text-green-700">Contribution after COGS</p>
        </div>
        <div className="rounded-lg border border-gray-200 bg-gradient-to-br from-gray-50 to-white p-4">
          <p className="text-xs text-gray-700 font-medium">CFO: Total COGS</p>
          <p className="text-lg font-semibold text-gray-900">{loading ? '—' : formatCurrency(summary?.kpis.total_cogs ?? 0)}</p>
          <p className="mt-1 text-xs text-gray-600">Cost pressure baseline</p>
        </div>
        <div
          className={`rounded-lg border p-4 ${getPercentTone(summary?.kpis.gross_margin_pct ?? 0, 35, 20)}`}
        >
          <p className="text-xs font-medium">CFO: Gross Margin %</p>
          <p className="text-lg font-semibold">{loading ? '—' : `${(summary?.kpis.gross_margin_pct ?? 0).toFixed(1)}%`}</p>
          <div className="mt-2 h-1.5 rounded-full bg-white/60 overflow-hidden">
            <div className="h-full rounded-full bg-current" style={{ width: `${Math.min(Math.max(summary?.kpis.gross_margin_pct ?? 0, 0), 100)}%` }} />
          </div>
        </div>
        <div className="rounded-lg border border-indigo-200 bg-gradient-to-br from-indigo-50 to-white p-4">
          <p className="text-xs text-indigo-700 font-medium">Sales: Weighted Pipeline</p>
          <p className="text-lg font-semibold text-gray-900">{loading ? '—' : formatCurrency(summary?.kpis.weighted_pipeline ?? 0)}</p>
          <p className="mt-1 text-xs text-indigo-700">Near-term revenue potential</p>
        </div>
        <div
          className={`rounded-lg border p-4 ${getPercentTone(summary?.kpis.win_rate ?? 0, 40, 20)}`}
        >
          <p className="text-xs font-medium">Marketing & Sales: Win Rate</p>
          <p className="text-lg font-semibold">{loading ? '—' : `${(summary?.kpis.win_rate ?? 0).toFixed(1)}%`}</p>
          <div className="mt-2 h-1.5 rounded-full bg-white/60 overflow-hidden">
            <div className="h-full rounded-full bg-current" style={{ width: `${Math.min(Math.max(summary?.kpis.win_rate ?? 0, 0), 100)}%` }} />
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 mb-6">
        <div className="bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-3">Revenue Mix (CFO View)</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={revenueMixData} dataKey="value" nameKey="name" innerRadius={56} outerRadius={92} paddingAngle={2}>
                  {revenueMixData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip formatter={(value: unknown) => formatCurrency(toNumber(value))} />
                <Legend verticalAlign="bottom" height={30} wrapperStyle={{ fontSize: '12px' }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="xl:col-span-2 bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-3">Trend Momentum (C-Suite)</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trendChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <YAxis tickFormatter={(value) => `$${(value / 1000000).toFixed(1)}M`} tick={{ fontSize: 11 }} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <Tooltip formatter={(value: unknown) => formatCurrency(toNumber(value))} />
                <Legend />
                <Bar dataKey="revenue" fill="#2563eb" radius={[6, 6, 0, 0]} maxBarSize={28} name="Revenue" />
                <Bar dataKey="profit" fill="#16a34a" radius={[6, 6, 0, 0]} maxBarSize={28} name="Gross Profit" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 mb-6">
        <div className="xl:col-span-2 bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">P/L Bridge</h2>
          <div className="space-y-3">
            {(summary?.pl_bridge ?? []).map((item) => (
              <div key={item.stage} className="space-y-1">
                <div className="flex items-center justify-between">
                  <p className="text-sm text-gray-600">{item.stage}</p>
                  <p className={`text-sm font-semibold ${item.value < 0 ? 'text-red-700' : 'text-green-700'}`}>
                    {item.value < 0 ? '-' : ''}{formatCurrency(Math.abs(item.value))}
                  </p>
                </div>
                <div className="h-2 rounded-full bg-gray-100 overflow-hidden">
                  <div
                    className={`h-full rounded-full ${item.value < 0 ? 'bg-red-400' : 'bg-green-500'}`}
                    style={{ width: getBarWidth(item.value, plMaxValue) }}
                  />
                </div>
              </div>
            ))}
            {!loading && (summary?.pl_bridge?.length ?? 0) === 0 && (
              <p className="text-sm text-gray-500">No P/L bridge data available for selected period.</p>
            )}
          </div>
        </div>

        <div className="bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Executive Scorecards</h2>
          <div className="space-y-3">
            {(summary?.scorecards ?? []).map((card) => (
              <div key={card.metric} className="border border-gray-100 rounded-md p-3">
                <div className="flex items-center justify-between mb-1">
                  <p className="text-sm font-medium text-gray-900">{card.metric}</p>
                  <span className={`px-2 py-0.5 text-xs rounded-full ${getStatusBadgeClass(card.status)}`}>
                    {card.status}
                  </span>
                </div>
                <p className="text-sm text-gray-700">
                  {card.actual.toFixed(1)}{card.unit} vs target {card.target.toFixed(1)}{card.unit}
                </p>
                <p className="text-xs text-gray-500 mt-1">{card.insight}</p>
              </div>
            ))}
            {!loading && (summary?.scorecards?.length ?? 0) === 0 && (
              <p className="text-sm text-gray-500">No scorecard data available.</p>
            )}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 mb-6">
        <div className="bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Pipeline Funnel</h2>
          <div className="h-72 mb-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={funnelChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
                <XAxis dataKey="stage" tick={{ fontSize: 11 }} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <Tooltip />
                <Bar dataKey="count" radius={[8, 8, 0, 0]} maxBarSize={64}>
                  {funnelChartData.map((item, index) => (
                    <Cell
                      key={`${item.stage}-${index}`}
                      fill={index === 0 ? '#2563eb' : index === 1 ? '#4f46e5' : index === 2 ? '#7c3aed' : '#db2777'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="border-t border-gray-100 pt-3 grid grid-cols-1 md:grid-cols-3 gap-2">
            <div className={`px-2 py-2 rounded border text-xs ${getPercentTone(funnel?.conversion.project_to_quote_pct ?? 0, 60, 35)}`}>
              Project → Quote: {(funnel?.conversion.project_to_quote_pct ?? 0).toFixed(1)}%
            </div>
            <div className={`px-2 py-2 rounded border text-xs ${getPercentTone(funnel?.conversion.quote_to_approved_pct ?? 0, 55, 30)}`}>
              Quote → Approved/Sent: {(funnel?.conversion.quote_to_approved_pct ?? 0).toFixed(1)}%
            </div>
            <div className={`px-2 py-2 rounded border text-xs ${getPercentTone(funnel?.conversion.approved_to_win_pct ?? 0, 45, 20)}`}>
              Approved/Sent → Won: {(funnel?.conversion.approved_to_win_pct ?? 0).toFixed(1)}%
            </div>
          </div>
        </div>

        <div className="bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Revenue & Profit Trends</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trendChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <YAxis tickFormatter={(value) => `$${(value / 1000000).toFixed(1)}M`} tick={{ fontSize: 11 }} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <Tooltip formatter={(value: unknown) => formatCurrency(toNumber(value))} />
                <Legend />
                <Line type="monotone" dataKey="revenue" stroke="#2563eb" strokeWidth={3} dot={false} activeDot={{ r: 5 }} name="Revenue" />
                <Line type="monotone" dataKey="profit" stroke="#16a34a" strokeWidth={3} dot={false} activeDot={{ r: 5 }} name="Gross Profit" />
              </LineChart>
            </ResponsiveContainer>
          </div>
          {!loading && (trends?.points?.length ?? 0) === 0 && (
            <p className="text-sm text-gray-500 mt-3">No trend points available.</p>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 mb-6">
        <div className="bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Segment Performance (Marketing/Sales)</h2>
          <div className="h-80 mb-4">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={segmentChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
                <XAxis dataKey="segment" tick={{ fontSize: 11 }} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <YAxis yAxisId="left" tickFormatter={(value) => `${(value / 1000000).toFixed(1)}M`} tick={{ fontSize: 11 }} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <YAxis yAxisId="right" orientation="right" tickFormatter={(value) => `${value}%`} tick={{ fontSize: 11 }} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <Tooltip
                  formatter={(value: unknown, name: unknown) => {
                    const numericValue = toNumber(value);
                    const seriesName = toText(name).toLowerCase();
                    return seriesName.includes('revenue') ? formatCurrency(numericValue) : `${numericValue.toFixed(1)}%`;
                  }}
                />
                <Legend />
                <Bar yAxisId="left" dataKey="revenue" fill="#4f46e5" radius={[8, 8, 0, 0]} maxBarSize={48} name="Revenue" />
                <Line yAxisId="right" type="monotone" dataKey="winRate" stroke="#0891b2" strokeWidth={2} name="Win Rate" />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-2 max-h-36 overflow-auto pr-2">
            {(segments?.items ?? []).slice(0, 4).map((item, index) => (
              <div key={item.segment} className="border border-gray-100 rounded-md p-2 text-xs text-gray-700 flex items-center justify-between">
                <p className="font-medium">#{index + 1} {item.segment}</p>
                <p>Revenue {formatCurrency(item.revenue)} · GM {item.gross_margin_pct.toFixed(1)}% · Win {item.win_rate.toFixed(1)}%</p>
              </div>
            ))}
            {!loading && (segments?.items?.length ?? 0) === 0 && (
              <p className="text-sm text-gray-500">No segment scorecard data available.</p>
            )}
          </div>
        </div>

        <div className="bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Scenario Forecast</h2>
          <div className="h-80 mb-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={scenarioChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
                <XAxis dataKey="name" tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <YAxis tickFormatter={(value) => `$${(value / 1000000).toFixed(1)}M`} tickLine={false} axisLine={{ stroke: '#d1d5db' }} />
                <Tooltip formatter={(value: unknown) => formatCurrency(toNumber(value))} />
                <Legend />
                <Bar dataKey="cogs" stackId="a" fill="#94a3b8" name="COGS" maxBarSize={60} />
                <Bar dataKey="profit" stackId="a" fill="#16a34a" name="Gross Profit" radius={[8, 8, 0, 0]} maxBarSize={60} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-3">
            {[
              { key: 'base', label: 'Base' },
              { key: 'upside', label: 'Upside' },
              { key: 'downside', label: 'Downside' },
            ].map((scenario) => {
              const data = forecast?.[scenario.key as 'base' | 'upside' | 'downside'];
              const scenarioColor = scenario.key === 'upside' ? 'green' : scenario.key === 'downside' ? 'red' : 'blue';
              const scenarioVsBasePct =
                scenario.key === 'base' || !forecast?.base.revenue
                  ? 0
                  : (((data?.revenue ?? 0) - forecast.base.revenue) / forecast.base.revenue) * 100;
              return (
                <div key={scenario.key} className="border border-gray-100 rounded-md p-3">
                  <div className="flex items-center justify-between mb-1">
                    <p className="text-sm font-medium text-gray-900">{scenario.label}</p>
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded-full ${
                        scenarioColor === 'green'
                          ? 'bg-green-100 text-green-700'
                          : scenarioColor === 'red'
                            ? 'bg-red-100 text-red-700'
                            : 'bg-blue-100 text-blue-700'
                      }`}
                    >
                      {scenarioColor}
                    </span>
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-xs text-gray-600">
                    <p>Revenue: {formatCurrency(data?.revenue ?? 0)}</p>
                    <p>Profit: {formatCurrency(data?.gross_profit ?? 0)}</p>
                    <p>GM: {(data?.gross_margin_pct ?? 0).toFixed(1)}%</p>
                  </div>
                  {scenario.key !== 'base' && (
                    <p className={`mt-1 text-xs ${scenarioVsBasePct >= 0 ? 'text-green-700' : 'text-red-700'}`}>
                      {scenarioVsBasePct >= 0 ? '+' : ''}{scenarioVsBasePct.toFixed(1)}% vs Base revenue
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="bg-white rounded-lg border border-gray-200 p-6 mb-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Deal Drilldown</h2>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead>
              <tr className="text-left text-gray-500 border-b border-gray-200">
                <th className="py-2 pr-3">Project</th>
                <th className="py-2 pr-3">Customer</th>
                <th className="py-2 pr-3">Region</th>
                <th className="py-2 pr-3">Channel</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3 text-right">Revenue</th>
                <th className="py-2 pr-3 text-right">GM%</th>
                <th className="py-2 pr-3 text-right">Discount%</th>
              </tr>
            </thead>
            <tbody>
              {(drilldown?.rows ?? []).map((row) => (
                <tr key={row.quotation_id} className="border-b border-gray-100 text-gray-700">
                  <td className="py-2 pr-3">{row.project_name}</td>
                  <td className="py-2 pr-3">{row.customer_name}</td>
                  <td className="py-2 pr-3">{row.region}</td>
                  <td className="py-2 pr-3">{row.channel}</td>
                  <td className="py-2 pr-3">
                    <span className={`px-2 py-0.5 text-xs rounded-full ${getStatusPillClass(row.status)}`}>{row.status}</span>
                  </td>
                  <td className="py-2 pr-3 text-right">{formatCurrency(row.revenue)}</td>
                  <td className={`py-2 pr-3 text-right ${row.gross_margin_pct < 15 ? 'text-red-700' : row.gross_margin_pct < 30 ? 'text-amber-700' : 'text-green-700'}`}>
                    {row.gross_margin_pct.toFixed(1)}%
                  </td>
                  <td className="py-2 pr-3 text-right">{row.discount_pct.toFixed(1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!loading && (drilldown?.rows?.length ?? 0) === 0 && (
            <p className="text-sm text-gray-500 mt-2">No drilldown data available.</p>
          )}
        </div>
      </div>

      <div className="bg-white rounded-lg border border-gray-200 p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-gray-900">Risk & Action Alerts</h2>
          <div className="flex items-center gap-2 text-xs text-gray-600">
            <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2 py-0.5 text-red-700">
              <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
              {(alerts?.alerts ?? []).filter((item) => item.severity === 'bad').length}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-amber-700">
              <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
              {(alerts?.alerts ?? []).filter((item) => item.severity === 'warn').length}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-green-100 px-2 py-0.5 text-green-700">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              {(alerts?.alerts ?? []).filter((item) => item.severity === 'good').length}
            </span>
          </div>
        </div>
        <div className="space-y-3">
          {(alerts?.alerts ?? []).map((alert) => (
            <div key={`${alert.severity}-${alert.title}`} className={`border rounded-md p-4 border-l-4 ${getAlertCardClass(alert.severity)}`}>
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  {getAlertIcon(alert.severity)}
                  <p className="text-sm font-semibold text-gray-900 tracking-wide">{alert.title}</p>
                </div>
                <span className={`px-2.5 py-1 text-xs font-semibold rounded-full capitalize ${getStatusBadgeClass(alert.severity)}`}>
                  {alert.severity}
                </span>
              </div>
              <p className="text-sm text-gray-800 mb-1">{alert.message}</p>
              <p className="text-xs text-gray-700 font-medium">Recommended action: {alert.action}</p>
            </div>
          ))}
          {!loading && (alerts?.alerts?.length ?? 0) === 0 && (
            <p className="text-sm text-gray-500">No alerts available.</p>
          )}
        </div>
      </div>
    </div>
  );
}
