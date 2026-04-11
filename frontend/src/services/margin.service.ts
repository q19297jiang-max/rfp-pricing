import api from './api';
import type {
  MarginRule,
  MarginRuleCreate,
  MarginRuleApplication,
  MarginRulePLSummary,
  MarginRuleBinding,
  MarginRuleBindingCreate,
} from '../types';

export const marginService = {
  async getMarginRules(activeOnly = false) {
    const response = await api.get<MarginRule[]>('/margin-rules/', {
      params: { active_only: activeOnly },
    });
    return response.data;
  },

  async getMarginRule(id: number) {
    const response = await api.get<MarginRule>(`/margin-rules/${id}`);
    return response.data;
  },

  async createMarginRule(data: MarginRuleCreate) {
    const response = await api.post<MarginRule>('/margin-rules/', data);
    return response.data;
  },

  async updateMarginRule(id: number, data: Partial<MarginRuleCreate>) {
    const response = await api.put<MarginRule>(`/margin-rules/${id}`, data);
    return response.data;
  },

  async deleteMarginRule(id: number) {
    await api.delete(`/margin-rules/${id}`);
  },

  async submitForReview(id: number) {
    const response = await api.post<MarginRule>(`/margin-rules/${id}/submit-review`);
    return response.data;
  },

  async releaseMarginRule(id: number) {
    const response = await api.post<MarginRule>(`/margin-rules/${id}/release`);
    return response.data;
  },

  async archiveMarginRule(id: number) {
    const response = await api.post<MarginRule>(`/margin-rules/${id}/archive`);
    return response.data;
  },

  async applyMarginRule(ruleId: number, projectId: number, quotationId: number) {
    const response = await api.post<MarginRuleApplication>(
      `/margin-rules/${ruleId}/apply/projects/${projectId}/quotations/${quotationId}`
    );
    return response.data;
  },

  async getMarginRuleBindings(params?: { rule_id?: number; target_type?: string; target_id?: number }) {
    const response = await api.get<MarginRuleBinding[]>('/margin-rules/bindings', { params });
    return response.data;
  },

  async bindMarginRuleGlobal(ruleId: number, data: MarginRuleBindingCreate = {}) {
    const response = await api.post<MarginRuleBinding>(`/margin-rules/${ruleId}/bindings/global`, data);
    return response.data;
  },

  async bindMarginRuleProject(ruleId: number, projectId: number, data: MarginRuleBindingCreate = {}) {
    const response = await api.post<MarginRuleBinding>(`/margin-rules/${ruleId}/bindings/projects/${projectId}`, data);
    return response.data;
  },

  async bindMarginRuleQuotation(ruleId: number, quotationId: number, data: MarginRuleBindingCreate = {}) {
    const response = await api.post<MarginRuleBinding>(`/margin-rules/${ruleId}/bindings/quotations/${quotationId}`, data);
    return response.data;
  },

  async deleteMarginRuleBinding(bindingId: number) {
    await api.delete(`/margin-rules/bindings/${bindingId}`);
  },

  async getPLSummary() {
    const response = await api.get<MarginRulePLSummary>('/margin-rules/pl-summary');
    return response.data;
  },

  async testMarginRule(id: number, testData: Record<string, unknown>) {
    const response = await api.post('/margin-rules/test', testData, { params: { rule_id: id } });
    return response.data;
  },
};
