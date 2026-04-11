import api from './api';

// AI Service Types
export interface AIHealthCheck {
  status: string;
  ollama_reachable: boolean;
  available_models: string[];
  current_model: string;
}

export interface VolumeMetrics {
  cards?: number;
  countries?: number;
  transactions?: number;
  accounts?: number;
}

export interface Customization {
  type: string;
  complexity?: 'low' | 'medium' | 'high';
  description?: string;
}

export interface ProjectPredictionRequest {
  project_type: string;
  volume_metrics: VolumeMetrics;
  features: string[];
  customizations: Customization[];
}

export interface CostBreakdown {
  hardware: number;
  software: number;
  customization: number;
  implementation: number;
  other: number;
}

export interface ProjectPrediction {
  estimated_cost: number;
  effort_hours: number;
  duration_weeks: number;
  confidence_level: 'high' | 'medium' | 'low';
  breakdown: CostBreakdown;
  key_risk_factors: string[];
  assumptions: string[];
  // Extended fields for wizard
  total_cost?: {
    low: number;
    expected: number;
    high: number;
    currency: string;
  };
  timeline?: {
    min_weeks: number;
    expected_weeks: number;
    max_weeks: number;
  };
  team_size?: {
    min: number;
    expected: number;
    max: number;
  };
  risk_factors?: {
    level: 'low' | 'medium' | 'high';
    factors: string[];
  };
  confidence?: number;
  methodology?: string;
}

export interface RequirementExtraction {
  features: string[];
  volume_metrics: {
    cards?: number;
    accounts?: number;
    countries?: number;
    languages?: number;
    transactions_per_day?: number;
  };
  customizations: Customization[];
  technical_requirements: string[];
  compliance_requirements: string[];
  timeline: {
    target_launch_date?: string;
    phases?: string[];
  };
  confidence_score: number;
  error?: string;
}

export interface QuoteAnalysisRequest {
  quotation_id: number;
  baseline_id?: number;
}

export interface PriceAnomaly {
  item: string;
  issue: string;
  baseline_price?: number;
  quoted_price?: number;
  variance_pct?: number;
  severity: 'low' | 'medium' | 'high';
  explanation: string;
}

export interface RiskFactor {
  type: string;
  severity: 'low' | 'medium' | 'high';
  description: string;
}

export interface QuoteAnalysis {
  total_price_vs_baseline: 'below' | 'within_range' | 'above';
  variance_percentage: number;
  variance_amount: number;
  anomalies: PriceAnomaly[];
  missing_items: string[];
  risk_factors: RiskFactor[];
  strengths: string[];
  recommendation: 'recommended' | 'conditional' | 'not_recommended';
  justification: string;
}

export interface ChatRequest {
  prompt: string;
  temperature?: number;
  max_tokens?: number;
}

export interface ChatResponse {
  response: string;
  model: string;
}

// AI Service
export const aiService = {
  // Health check
  async getHealthCheck(): Promise<AIHealthCheck> {
    const { data } = await api.get<AIHealthCheck>('/ai/health');
    return data;
  },

  // Project size prediction
  async predictProjectSize(request: ProjectPredictionRequest): Promise<ProjectPrediction> {
    const { data } = await api.post<ProjectPrediction>('/ai/predict-size', request);
    return data;
  },

  // Requirement extraction from file
  async extractRequirementsFromFile(file: File): Promise<RequirementExtraction> {
    const formData = new FormData();
    formData.append('file', file);

    const { data } = await api.post<RequirementExtraction>(
      '/ai/extract-requirements',
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      }
    );
    return data;
  },

  // Requirement extraction from text
  async extractRequirementsFromText(
    text: string,
    docType: string = '.txt'
  ): Promise<RequirementExtraction> {
    const { data } = await api.post<RequirementExtraction>(
      '/ai/extract-requirements/text',
      { text, doc_type: docType }
    );
    return data;
  },

  // Quote analysis
  async analyzeQuote(request: QuoteAnalysisRequest): Promise<QuoteAnalysis> {
    const { data } = await api.post<QuoteAnalysis>('/ai/analyze-quote', request);
    return data;
  },

  // Direct LLM chat (for testing/admin)
  async chatWithLLM(request: ChatRequest): Promise<ChatResponse> {
    const { data } = await api.post<ChatResponse>('/ai/chat', request);
    return data;
  },
};
