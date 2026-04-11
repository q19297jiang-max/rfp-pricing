import api from './api';
import type {
  FinanceIntelligenceAlerts,
  FinanceIntelligenceDrilldown,
  FinanceIntelligenceForecast,
  FinanceIntelligenceFunnel,
  FinanceIntelligenceSegments,
  FinanceIntelligenceSummary,
  FinanceIntelligenceTrends,
} from '../types';

export const financialIntelligenceService = {
  async getSummary(days = 90): Promise<FinanceIntelligenceSummary> {
    const response = await api.get<FinanceIntelligenceSummary>('/financial-metrics/summary', {
      params: { days },
    });
    return response.data;
  },

  async getTrends(days = 180): Promise<FinanceIntelligenceTrends> {
    const response = await api.get<FinanceIntelligenceTrends>('/financial-metrics/trends', {
      params: { days },
    });
    return response.data;
  },

  async getFunnel(days = 180): Promise<FinanceIntelligenceFunnel> {
    const response = await api.get<FinanceIntelligenceFunnel>('/financial-metrics/funnel', {
      params: { days },
    });
    return response.data;
  },

  async getAlerts(days = 90): Promise<FinanceIntelligenceAlerts> {
    const response = await api.get<FinanceIntelligenceAlerts>('/financial-metrics/alerts', {
      params: { days },
    });
    return response.data;
  },

  async getSegments(days = 180, dimension: 'region' | 'channel' | 'owner' = 'region'): Promise<FinanceIntelligenceSegments> {
    const response = await api.get<FinanceIntelligenceSegments>('/financial-metrics/segments', {
      params: { days, dimension },
    });
    return response.data;
  },

  async getForecast(days = 180): Promise<FinanceIntelligenceForecast> {
    const response = await api.get<FinanceIntelligenceForecast>('/financial-metrics/forecast', {
      params: { days },
    });
    return response.data;
  },

  async getDrilldown(days = 180, limit = 20): Promise<FinanceIntelligenceDrilldown> {
    const response = await api.get<FinanceIntelligenceDrilldown>('/financial-metrics/drilldown', {
      params: { days, limit },
    });
    return response.data;
  },
};
