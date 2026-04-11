import api from './api';

// Types
export interface VendorQuotation {
  id: number;
  quotation_code: string;
  project_id: number;
  version_number: number;
  total_price: number;
  currency: string;
  status: string;
  created_at: string;
  created_by: number;
  assessment?: VendorAssessment;
}

export interface QuotationDetails extends VendorQuotation {
  subtotal: number;
  discount_percentage: number;
  margin_percentage: number;
  gross_margin: number;
  line_items: QuotationLineItem[];
}

export interface QuotationLineItem {
  id: number;
  name: string;
  description?: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  category?: string;
  cost_type: string;
  sku?: string;
}

export interface VendorAssessment {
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
  assessed_by?: number;
  created_at?: string;
  updated_at?: string;
}

export interface VendorSelectionRequest {
  project_id: number;
  quotation_id: number;
  vendor_id: number;
  justification: string;
}

// Vendor Service
export const vendorsService = {
  // Quotations
  async getProjectQuotations(projectId: number, includeAssessments: boolean = true): Promise<VendorQuotation[]> {
    const { data } = await api.get<VendorQuotation[]>(`/bank/vendors/project/${projectId}/quotations`, {
      params: { include_assessments: includeAssessments },
    });
    return data;
  },

  async getQuotationDetails(quotationId: number): Promise<QuotationDetails> {
    const { data } = await api.get<QuotationDetails>(`/bank/vendors/quotation/${quotationId}/details`);
    return data;
  },

  // Assessments
  async createAssessment(request: VendorAssessment): Promise<VendorAssessment> {
    const { data } = await api.post<VendorAssessment>('/bank/vendors/assessments', request);
    return data;
  },

  async getAssessment(assessmentId: number): Promise<VendorAssessment> {
    const { data } = await api.get<VendorAssessment>(`/bank/vendors/assessments/${assessmentId}`);
    return data;
  },

  async updateAssessment(assessmentId: number, updates: Partial<VendorAssessment>): Promise<VendorAssessment> {
    const { data } = await api.put<VendorAssessment>(`/bank/vendors/assessments/${assessmentId}`, updates);
    return data;
  },

  // Comparison
  async compareQuotations(projectId: number, quotationIds: number[]): Promise<QuotationDetails[]> {
    const { data } = await api.post<QuotationDetails[]>('/bank/vendors/compare', {
      project_id: projectId,
      quotation_ids: quotationIds,
    });
    return data;
  },

  async rankVendors(projectId: number): Promise<any> {
    const { data } = await api.post('/bank/vendors/rank-vendors', null, {
      params: { project_id: projectId },
    });
    return data;
  },

  // Vendor Selection
  async selectVendor(request: VendorSelectionRequest): Promise<any> {
    const { data } = await api.post('/bank/vendors/select-vendor', request);
    return data;
  },

  async getSelectedVendor(projectId: number): Promise<any> {
    const { data } = await api.get(`/bank/vendors/project/${projectId}/selected-vendor`);
    return data;
  },

  // AI Analysis
  async generateAIAnalysis(quotationId: number): Promise<any> {
    const { data } = await api.post(`/bank/vendors/quotation/${quotationId}/ai-analysis`);
    return data;
  },

  /**
   * Poll for AI analysis result.
   * Resolves when decision is no longer "pending" or after maxAttempts.
   */
  async pollAIAnalysis(
    quotationId: number,
    { intervalMs = 2000, maxAttempts = 15 }: { intervalMs?: number; maxAttempts?: number } = {}
  ): Promise<any> {
    for (let attempt = 0; attempt < maxAttempts; attempt++) {
      const { data } = await api.get(`/bank/vendors/quotation/${quotationId}/assessment`);
      if (data?.decision && data.decision !== 'pending') {
        return data;
      }
      if (attempt < maxAttempts - 1) {
        await new Promise((res) => setTimeout(res, intervalMs));
      }
    }
    // Return whatever was last received (may still be pending)
    const { data } = await api.get(`/bank/vendors/quotation/${quotationId}/assessment`);
    return data;
  },
};

export default vendorsService;
