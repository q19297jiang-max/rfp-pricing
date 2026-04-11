import api from './api';

// Types
export interface RfpDraft {
  id?: number;
  project_id: number;
  title: string;
  cover_letter?: string;
  requirements_summary?: string;
  scope_of_work?: string;
  technical_requirements?: string;
  compliance_requirements?: string;
  pricing_requirements?: string;
  evaluation_criteria?: string;
  timeline?: string;
  terms_and_conditions?: string;
  status?: string;
  created_at?: string;
  updated_at?: string;
}

export interface RfpPublishRequest {
  project_id: number;
  deadline: string;
  budget_visibility: 'exact' | 'range' | 'hidden';
  supplier_ids: number[];
  questions_deadline?: string;
  decision_date?: string;
  cover_letter?: string;
  requirements_summary?: string;
}

export interface RfpInvitation {
  id: number;
  project_id: number;
  supplier_id: number;
  status: string;
  sent_at?: string;
  viewed_at?: string;
  responded_at?: string;
  message?: string;
}

export interface RfpDocument {
  id: number;
  project_id: number;
  document_id: number;
  document_type?: string;
  is_required: boolean;
  description?: string;
  order: number;
}

// RFP Service
export const rfpService = {
  // Draft Management
  async createDraft(request: RfpDraft): Promise<RfpDraft> {
    const { data } = await api.post<RfpDraft>('/bank/rfp/draft', request);
    return data;
  },

  async getDraft(projectId: number): Promise<RfpDraft> {
    const { data } = await api.get<RfpDraft>(`/bank/rfp/draft/${projectId}`);
    return data;
  },

  async updateDraft(projectId: number, updates: Partial<RfpDraft>): Promise<RfpDraft> {
    const { data } = await api.put<RfpDraft>(`/bank/rfp/draft/${projectId}`, updates);
    return data;
  },

  // Publishing
  async publishRfp(request: RfpPublishRequest): Promise<any> {
    const { data } = await api.post('/bank/rfp/publish', request);
    return data;
  },

  // Invitations
  async getInvitations(projectId: number): Promise<RfpInvitation[]> {
    const { data } = await api.get<RfpInvitation[]>(`/bank/rfp/project/${projectId}/invitations`);
    return data;
  },

  async createInvitation(projectId: number, supplierId: number, message?: string): Promise<RfpInvitation> {
    const { data } = await api.post<RfpInvitation>('/bank/rfp/invitations', {
      project_id: projectId,
      supplier_id: supplierId,
      message,
    });
    return data;
  },

  async sendInvitation(invitationId: number): Promise<RfpInvitation> {
    const { data } = await api.post<RfpInvitation>(`/bank/rfp/invitations/${invitationId}/send`);
    return data;
  },

  // Documents
  async getDocuments(projectId: number): Promise<RfpDocument[]> {
    const { data } = await api.get<RfpDocument[]>(`/bank/rfp/project/${projectId}/documents`);
    return data;
  },

  async addDocument(projectId: number, documentId: number, isRequired: boolean = true, description?: string): Promise<RfpDocument> {
    const { data } = await api.post<RfpDocument>('/bank/rfp/documents', {
      project_id: projectId,
      document_id: documentId,
      is_required: isRequired,
      description,
    });
    return data;
  },

  async removeDocument(documentId: number): Promise<void> {
    await api.delete(`/bank/rfp/documents/${documentId}`);
  },

  // Status
  async getProjectStatus(projectId: number): Promise<any> {
    const { data } = await api.get(`/bank/rfp/project/${projectId}/status`);
    return data;
  },

  async closeRfp(projectId: number, reason?: string): Promise<any> {
    const { data } = await api.post(`/bank/rfp/project/${projectId}/close`, null, {
      params: { reason },
    });
    return data;
  },
};

export default rfpService;
