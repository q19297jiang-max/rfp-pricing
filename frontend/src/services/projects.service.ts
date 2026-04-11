import api from './api';
import type {
  Project,
  ProjectCreate,
  Document,
  Quotation,
  QuotationCreate,
  QuotationUpdate,
  QuotationLineItem,
  ResourceSizingAssumptions,
} from '../types';

export type ChatPricingResult = {
  sku?: string | null;
  matched_item?: string | null;
  quantity?: string | null;
  unit_price?: string | null;
  currency?: string | null;
  total_price?: string | null;
  formula?: string | null;
};

export type ChatSourceAttribution = {
  source_type: 'catalog' | 'document' | string;
  source_ref: string;
  evidence_snippet?: string | null;
};

export type ProjectChatResponse = {
  response: string;
  pricing_result?: ChatPricingResult | null;
  sources?: ChatSourceAttribution[] | null;
  fallback_used?: boolean | null;
  confidence?: string | null;
  agent_mode?: string | null;
  agent_trace?: string[] | null;
};

export const projectsService = {
  async getProjects(status?: string, customerName?: string, showArchived?: boolean) {
    const params: Record<string, unknown> = {};
    if (status) params.status = status;
    if (customerName) params.customer_name = customerName;
    if (showArchived) params.show_archived = showArchived;
    const response = await api.get<Project[]>('/projects/', { params });
    return response.data;
  },

  async getProject(id: number) {
    const response = await api.get<Project>(`/projects/${id}`);
    return response.data;
  },

  async createProject(data: ProjectCreate) {
    const response = await api.post<Project>('/projects/', data);
    return response.data;
  },

  async updateProject(id: number, data: Partial<ProjectCreate>) {
    const response = await api.put<Project>(`/projects/${id}`, data);
    return response.data;
  },

  async deleteProject(id: number) {
    await api.delete(`/projects/${id}`);
  },

  // Documents
  async getProjectDocuments(projectId: number) {
    const response = await api.get<Document[]>(`/projects/${projectId}/documents`);
    return response.data;
  },

  async uploadDocument(projectId: number, file: File) {
    const formData = new FormData();
    formData.append('file', file);
    const response = await api.post<Document>(
      `/projects/${projectId}/documents`,
      formData,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
      }
    );
    return response.data;
  },

  async getDocument(documentId: number) {
    const response = await api.get<Document>(`/documents/${documentId}`);
    return response.data;
  },

  async getDocumentStatus(documentId: number) {
    const response = await api.get<{ status: string }>(
      `/documents/${documentId}/status`
    );
    return response.data;
  },

  async deleteDocument(projectId: number, documentId: number) {
    await api.delete(`/projects/${projectId}/documents/${documentId}`);
  },

  async chat(projectId: number, message: string) {
    const response = await api.post<ProjectChatResponse>(`/projects/${projectId}/chat`, {
      message,
    });
    return response.data;
  },
  async archiveProject(id: number) {
    const response = await api.post<Project>(`/projects/${id}/archive`);
    return response.data;
  },

  async unarchiveProject(id: number) {
    const response = await api.post<Project>(`/projects/${id}/unarchive`);
    return response.data;
  }
};

export const quotationsService = {
  async getQuotations(projectId?: number, status?: string) {
    const params: Record<string, unknown> = {};
    if (projectId) params.project_id = projectId;
    if (status) params.status = status;
    const response = await api.get<Quotation[]>('/quotations/', { params });
    return response.data;
  },

  async getQuotation(id: number) {
    const response = await api.get<Quotation>(`/quotations/${id}`);
    return response.data;
  },

  async createQuotation(data: QuotationCreate) {
    const response = await api.post<Quotation>('/quotations/', data);
    return response.data;
  },

  async updateQuotation(id: number, data: QuotationUpdate) {
    const response = await api.put<Quotation>(`/quotations/${id}`, data);
    return response.data;
  },

  async updateQuotationFactors(id: number, otcFactor: number, mrcFactor: number) {
    const response = await api.put<Quotation>(`/quotations/${id}`, {
      otc_factor: otcFactor,
      mrc_factor: mrcFactor,
    });
    return response.data;
  },

  async deleteQuotation(id: number) {
    await api.delete(`/quotations/${id}`);
  },

  // Line Items
  async getQuotationItems(quotationId: number) {
    const response = await api.get<QuotationLineItem[]>(
      `/quotations/${quotationId}/items`
    );
    return response.data;
  },

  async addQuotationItem(quotationId: number, item: Partial<QuotationLineItem>) {
    const response = await api.post<QuotationLineItem>(
      `/quotations/${quotationId}/items`,
      item
    );
    return response.data;
  },

  async updateQuotationItem(quotationId: number, itemId: number, item: Partial<QuotationLineItem>) {
    const response = await api.put<QuotationLineItem>(
      `/quotations/${quotationId}/items/${itemId}`,
      item
    );
    return response.data;
  },

  async deleteQuotationItem(quotationId: number, itemId: number) {
    await api.delete(`/quotations/${quotationId}/items/${itemId}`);
  },

  async exportQuotationPdf(quotationId: number) {
    const response = await api.get(`/quotations/${quotationId}/export/pdf`);
    return response.data;
  },

  async getResourceSizingAssumptions() {
    const response = await api.get<ResourceSizingAssumptions>('/resource-sizing/assumptions');
    return response.data;
  },

  async updateResourceSizingAssumptions(data: Omit<ResourceSizingAssumptions, 'source'>) {
    const response = await api.put<ResourceSizingAssumptions>('/resource-sizing/assumptions', data);
    return response.data;
  },

  async recalculateQuotationFromFactors(projectId: number, otcFactor = 1, mrcFactor = 1) {
    const response = await api.post<{ otc_amount: number; mrc_amount: number }>(
      `/quotations/recalculate-from-factors/${projectId}`,
      {},
      { params: { otc_factor: otcFactor, mrc_factor: mrcFactor } }
    );
    return response.data;
  },
};

