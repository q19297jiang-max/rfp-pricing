import { useState, useEffect } from 'react';
import { aiService, ProjectPredictionRequest, ProjectPrediction, RequirementExtraction, QuoteAnalysis } from '../services/ai.service';

// ============================================
// Main AI Hook - aggregates common AI functionality
// ============================================
export function useAI() {
  const [prediction, setPrediction] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const predict = async (estimationData?: any) => {
    try {
      setLoading(true);
      setError(null);

      // Build request from estimation data
      const requestData = estimationData || prediction;

      // Transform data to match API expectations
      const apiRequest = {
        project_type: requestData?.projectType || 'credit_card',
        primary_objective: requestData?.primaryObjective || 'not specified',
        target_timeline: requestData?.targetTimeline || 'not specified',
        volume_metrics: {
          cards: requestData?.volumeMetrics?.cards ? parseInt(requestData.volumeMetrics.cards) : undefined,
          countries: requestData?.volumeMetrics?.countries ? parseInt(requestData.volumeMetrics.countries) : undefined,
          transactions: requestData?.volumeMetrics?.transactions ? parseInt(requestData.volumeMetrics.transactions) : undefined,
        },
        features: requestData?.features || [],
        customizations: requestData?.customizations?.map((c: any) => ({
          type: c.type,
          complexity: c.complexity,
        })) || [],
      };

      const result = await aiService.predictProjectSize(apiRequest);

      // Transform result to match wizard expectations
      const expectedWeeks = result.duration_weeks;
      // Derive expected team from effort_hours and duration — matches backend calculation
      const expectedTeam = Math.max(5, Math.round(result.effort_hours / (expectedWeeks * 40)));

      const transformedResult = {
        total_cost: {
          low: Math.round(result.estimated_cost * 0.85),
          expected: result.estimated_cost,
          high: Math.round(result.estimated_cost * 1.20),
          currency: 'USD',
        },
        breakdown: Object.entries(result.breakdown || {}).map(([key, value]) => ({
          category: key.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase()),
          amount: typeof value === 'number' ? value : 0,
          percentage: Math.round((typeof value === 'number' ? value : 0) / result.estimated_cost * 100),
        })),
        timeline: {
          min_weeks: Math.max(8, Math.round(expectedWeeks * 0.85)),
          expected_weeks: expectedWeeks,
          max_weeks: Math.round(expectedWeeks * 1.25),
        },
        team_size: {
          min: Math.max(3, Math.round(expectedTeam * 0.75)),
          expected: expectedTeam,
          max: Math.round(expectedTeam * 1.35),
        },
        risk_factors: {
          level: result.confidence_level === 'high' ? 'low' : result.confidence_level === 'low' ? 'high' : 'medium',
          factors: result.key_risk_factors || [],
        },
        confidence: result.confidence_level === 'high' ? 85 : result.confidence_level === 'low' ? 60 : 75,
        methodology: result.assumptions?.length
          ? `Based on ${result.assumptions.length} key assumptions`
          : 'Rule-based industry benchmark estimate',
      };

      setPrediction(transformedResult);
      return transformedResult;
    } catch (err: any) {
      const errorMsg = err.response?.data?.detail || 'Failed to generate prediction';
      setError(errorMsg);
      throw err;
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    setPrediction(null);
    setError(null);
  };

  return { prediction, loading, error, predict, reset };
}

// ============================================
// AI Health Check Hook
// ============================================
export function useAIHealth() {
  const [healthy, setHealthy] = useState<boolean | null>(null);
  const [models, setModels] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const checkHealth = async () => {
      try {
        setLoading(true);
        const result = await aiService.getHealthCheck();
        setHealthy(result.status === 'healthy');
        setModels(result.available_models);
        setError(null);
      } catch (err) {
        setHealthy(false);
        setError('Failed to check AI service health');
      } finally {
        setLoading(false);
      }
    };

    checkHealth();
  }, []);

  return { healthy, models, loading, error, refetch: () => checkHealth() };
}

// ============================================
// Project Prediction Hook
// ============================================
export function useProjectPrediction() {
  const [prediction, setPrediction] = useState<ProjectPrediction | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const predict = async (request: ProjectPredictionRequest) => {
    try {
      setLoading(true);
      setError(null);
      const result = await aiService.predictProjectSize(request);
      setPrediction(result);
      return result;
    } catch (err: any) {
      const errorMsg = err.response?.data?.detail || 'Failed to generate prediction';
      setError(errorMsg);
      throw err;
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    setPrediction(null);
    setError(null);
  };

  return { prediction, loading, error, predict, reset };
}

// ============================================
// Requirement Extraction Hook
// ============================================
export function useRequirementExtraction() {
  const [extraction, setExtraction] = useState<RequirementExtraction | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);

  const extractFromFile = async (file: File) => {
    try {
      setLoading(true);
      setError(null);
      setProgress(10);

      const result = await aiService.extractRequirementsFromFile(file);
      setProgress(50);

      setExtraction(result);
      setProgress(100);
      return result;
    } catch (err: any) {
      const errorMsg = err.response?.data?.detail || 'Failed to extract requirements';
      setError(errorMsg);
      throw err;
    } finally {
      setLoading(false);
      setProgress(0);
    }
  };

  const extractFromText = async (text: string, docType: string = '.txt') => {
    try {
      setLoading(true);
      setError(null);

      const result = await aiService.extractRequirementsFromText(text, docType);
      setExtraction(result);
      return result;
    } catch (err: any) {
      const errorMsg = err.response?.data?.detail || 'Failed to extract requirements';
      setError(errorMsg);
      throw err;
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    setExtraction(null);
    setError(null);
    setProgress(0);
  };

  return { extraction, loading, error, progress, extractFromFile, extractFromText, reset };
}

// ============================================
// Quote Analysis Hook
// ============================================
export function useQuoteAnalysis() {
  const [analysis, setAnalysis] = useState<QuoteAnalysis | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const analyze = async (quotationId: number, baselineId?: number) => {
    try {
      setLoading(true);
      setError(null);

      const result = await aiService.analyzeQuote({ quotation_id: quotationId, baseline_id: baselineId });
      setAnalysis(result);
      return result;
    } catch (err: any) {
      const errorMsg = err.response?.data?.detail || 'Failed to analyze quote';
      setError(errorMsg);
      throw err;
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    setAnalysis(null);
    setError(null);
  };

  return { analysis, loading, error, analyze, reset };
}

// ============================================
// LLM Chat Hook (for testing/admin)
// ============================================
export function useLLMChat() {
  const [response, setResponse] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const chat = async (prompt: string, temperature = 0.2, maxTokens = 1000) => {
    try {
      setLoading(true);
      setError(null);

      const result = await aiService.chatWithLLM({ prompt, temperature, max_tokens: maxTokens });
      setResponse(result.response);
      return result.response;
    } catch (err: any) {
      const errorMsg = err.response?.data?.detail || 'Failed to get LLM response';
      setError(errorMsg);
      throw err;
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    setResponse(null);
    setError(null);
  };

  return { response, loading, error, chat, reset };
}
