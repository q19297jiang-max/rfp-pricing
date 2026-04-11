import api from './api';

// Types
export interface VolumeMetrics {
  cards?: string;
  countries?: string;
  transactions?: string;
}

export interface Customization {
  id: string;
  type: string;
  complexity: 'low' | 'medium' | 'high';
}

export interface EstimationData {
  projectType: string;
  primaryObjective: string;
  targetTimeline: string;
  volumeMetrics: VolumeMetrics;
  features: string[];
  customizations: Customization[];
}

export interface AIPrediction {
  total_cost: {
    low: number;
    expected: number;
    high: number;
    currency: string;
  };
  breakdown: Array<{
    category: string;
    amount: number;
    percentage: number;
  }>;
  timeline: {
    min_weeks: number;
    expected_weeks: number;
    max_weeks: number;
  };
  team_size: {
    min: number;
    expected: number;
    max: number;
  };
  risk_factors: {
    level: 'low' | 'medium' | 'high';
    factors: string[];
  };
  confidence: number;
  methodology: string;
}

export interface BaselineCreateRequest {
  project_id: number;
  baseline_name: string;
  description?: string;
  estimation_data?: EstimationData;
  ai_prediction?: AIPrediction;
  notes?: string;
  submit_for_approval: boolean;
}

export interface Baseline {
  id: number;
  project_id: number;
  baseline_name: string;
  description?: string;
  estimation_data?: EstimationData;
  ai_prediction?: AIPrediction;
  estimated_cost?: number;
  estimated_hours?: number;
  estimated_weeks?: number;
  confidence_level?: string;
  methodology?: string;
  notes?: string;
  approval_stage: string;
  approval_status: string;
  created_by: number;
  created_at?: string;
  technical_approver_id?: number;
  technical_approval_date?: string;
  technical_comments?: string;
  executive_approver_id?: number;
  executive_approval_date?: string;
  executive_comments?: string;
  change_request_details?: string;
}

export interface ApprovalRequest {
  stage: 'technical' | 'executive';
  action: 'approve' | 'reject' | 'request_changes';
  comments?: string;
  reason?: string;
  changes?: string;
}

// Baselines Service
export const baselinesService = {
  // Create a new baseline
  async createBaseline(request: BaselineCreateRequest): Promise<Baseline> {
    const { data } = await api.post<Baseline>('/bank/baselines/', request);
    return data;
  },

  // Get a baseline by ID
  async getBaseline(baselineId: number): Promise<Baseline> {
    const { data } = await api.get<Baseline>(`/bank/baselines/${baselineId}`);
    return data;
  },

  // Get all baselines for a project
  async getProjectBaselines(
    projectId: number,
    options: {
      include_approved?: boolean;
      include_pending?: boolean;
      include_rejected?: boolean;
    } = {}
  ): Promise<Baseline[]> {
    const { data } = await api.get<Baseline[]>('/bank/baselines/project/' + projectId, {
      params: options,
    });
    return data;
  },

  // Update a baseline
  async updateBaseline(
    baselineId: number,
    updates: Partial<BaselineCreateRequest>
  ): Promise<Baseline> {
    const { data } = await api.put<Baseline>(`/bank/baselines/${baselineId}`, updates);
    return data;
  },

  // Delete a baseline
  async deleteBaseline(baselineId: number): Promise<void> {
    await api.delete(`/bank/baselines/${baselineId}`);
  },

  // Submit baseline for approval
  async submitForApproval(baselineId: number): Promise<Baseline> {
    const { data } = await api.post<Baseline>(`/bank/baselines/${baselineId}/submit`);
    return data;
  },

  // Approve a baseline
  async approveBaseline(baselineId: number, request: ApprovalRequest): Promise<Baseline> {
    const { data } = await api.post<Baseline>(`/bank/baselines/${baselineId}/approve`, request);
    return data;
  },

  // Reject a baseline
  async rejectBaseline(baselineId: number, request: ApprovalRequest): Promise<Baseline> {
    const { data } = await api.post<Baseline>(`/bank/baselines/${baselineId}/reject`, request);
    return data;
  },

  // Request changes for a baseline
  async requestChanges(baselineId: number, request: ApprovalRequest): Promise<Baseline> {
    const { data } = await api.post<Baseline>(`/bank/baselines/${baselineId}/request-changes`, request);
    return data;
  },

  // Resubmit a baseline after changes
  async resubmitBaseline(baselineId: number): Promise<Baseline> {
    const { data } = await api.post<Baseline>(`/bank/baselines/${baselineId}/resubmit`);
    return data;
  },

  // Get pending approvals for a stage
  async getPendingApprovals(stage: 'technical' | 'executive'): Promise<Baseline[]> {
    const { data } = await api.get<Baseline[]>(`/bank/baselines/pending/${stage}`);
    return data;
  },

  // Get approval history for a baseline
  async getApprovalHistory(baselineId: number): Promise<any> {
    const { data } = await api.get(`/bank/baselines/${baselineId}/history`);
    return data;
  },

  // Compare multiple baselines
  async compareBaselines(baselineIds: number[]): Promise<any[]> {
    const { data } = await api.post('/bank/baselines/compare', { baseline_ids: baselineIds });
    return data;
  },

  // Set current baseline for a project
  async setCurrentBaseline(projectId: number, baselineId: number): Promise<any> {
    const { data } = await api.post(`/bank/baselines/project/${projectId}/set-current`, {
      baseline_id: baselineId,
    });
    return data;
  },
};

export default baselinesService;
