import api from './api';

export interface DashboardStats {
  active_projects: number;
  pending_quotations: number;
  win_rate: number;
  total_quotation_value: number;
}

export const dashboardService = {
  async getStats(): Promise<DashboardStats> {
    const response = await api.get<DashboardStats>('/dashboard/stats');
    return response.data;
  },
};
