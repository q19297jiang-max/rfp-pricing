import api from './api';

// Types
export interface BenchmarkProject {
  id: number;
  name: string;
  customer_name: string;
  region?: string;
  opportunity_type?: string;
  status: string;
  created_at: string;
  baseline?: {
    id: number;
    name: string;
    estimated_cost: number;
    estimated_weeks: number;
  };
}

export interface BaselineBenchmark {
  id: number;
  project_id: number;
  baseline_name: string;
  description?: string;
  estimated_cost: number;
  estimated_hours?: number;
  estimated_weeks?: number;
  confidence_level?: string;
  project_type?: string;
  created_at: string;
}

export interface QuotationBenchmark {
  id: number;
  project_id: number;
  quotation_code: string;
  total_price: number;
  subtotal: number;
  margin_percentage: number;
  gross_margin: number;
  currency: string;
  created_at: string;
}

export interface BenchmarkComparison {
  project_id: number;
  baseline_id?: number;
  project_cost: number;
  comparable_count: number;
  statistics: {
    min: number;
    max: number;
    mean: number;
    median: number;
  };
  percentiles: {
    p25: number;
    p50: number;
    p75: number;
    p90: number;
  };
  project_percentile?: number;
  position?: {
    index?: number;
    total: number;
  };
}

export interface CostStatisticsByType {
  project_type: string;
  count: number;
  min_cost: number;
  max_cost: number;
  avg_cost: number;
  median_cost: number;
}

export interface VolumeCostData {
  baseline_id: number;
  project_id: number;
  project_type?: string;
  estimated_cost: number;
  estimated_weeks?: number;
  cards?: string;
  countries?: string;
  transactions?: string;
}

export interface SavedBenchmark {
  id: number;
  name: string;
  description?: string;
  tags?: string[];
  baseline_id: number;
  project_id: number;
  estimated_cost: number;
  created_at: string;
}

// Benchmark Service
export const benchmarksService = {
  // Get benchmark projects
  async getBenchmarkProjects(filters?: {
    project_type?: string;
    region?: string;
    limit?: number;
  }): Promise<BenchmarkProject[]> {
    const { data } = await api.get<BenchmarkProject[]>('/bank/benchmarks/projects', {
      params: filters,
    });
    return data;
  },

  // Get baseline benchmarks
  async getBaselineBenchmarks(filters?: {
    project_type?: string;
    min_cost?: number;
    max_cost?: number;
    limit?: number;
  }): Promise<BaselineBenchmark[]> {
    const { data } = await api.get<BaselineBenchmark[]>('/bank/benchmarks/baselines', {
      params: filters,
    });
    return data;
  },

  // Get quotation benchmarks
  async getQuotationBenchmarks(filters?: {
    project_type?: string;
    region?: string;
    limit?: number;
  }): Promise<QuotationBenchmark[]> {
    const { data } = await api.get<QuotationBenchmark[]>('/bank/benchmarks/quotations', {
      params: filters,
    });
    return data;
  },

  // Compare project to benchmarks
  async compareToBenchmarks(request: {
    project_id: number;
    baseline_id?: number;
    comparison_metrics?: string[];
  }): Promise<BenchmarkComparison> {
    const { data } = await api.post<BenchmarkComparison>('/bank/benchmarks/compare', request);
    return data;
  },

  // Get cost statistics by project type
  async getCostStatisticsByType(): Promise<CostStatisticsByType[]> {
    const { data } = await api.get<CostStatisticsByType[]>('/bank/benchmarks/statistics/cost-by-type');
    return data;
  },

  // Get volume vs cost analysis
  async getVolumeVsCostAnalysis(filters?: {
    project_type?: string;
    limit?: number;
  }): Promise<VolumeCostData[]> {
    const { data } = await api.get<VolumeCostData[]>('/bank/benchmarks/statistics/volume-vs-cost', {
      params: filters,
    });
    return data;
  },

  // Save benchmark reference
  async saveBenchmark(request: {
    project_id: number;
    baseline_id: number;
    name: string;
    description?: string;
    tags?: string[];
  }): Promise<SavedBenchmark> {
    const { data } = await api.post<SavedBenchmark>('/bank/benchmarks/save', null, {
      params: request,
    });
    return data;
  },

  // Get saved benchmarks
  async getSavedBenchmarks(limit: number = 50): Promise<SavedBenchmark[]> {
    const { data } = await api.get<SavedBenchmark[]>('/bank/benchmarks/saved', {
      params: { limit },
    });
    return data;
  },

  // Delete saved benchmark
  async deleteSavedBenchmark(benchmarkId: number): Promise<void> {
    await api.delete(`/bank/benchmarks/saved/${benchmarkId}`);
  },
};

export default benchmarksService;
