import api from './api';
import type { VendorInvitation, VendorBidStatus, Project } from '../types';

export const vendorService = {
  async getInvitations(): Promise<VendorInvitation[]> {
    const response = await api.get<VendorInvitation[]>('/vendor/invitations');
    return response.data;
  },

  async getInvitation(id: number): Promise<VendorInvitation> {
    const response = await api.get<VendorInvitation>(`/vendor/invitations/${id}`);
    return response.data;
  },

  async acceptInvitation(id: number): Promise<{ vendor_project_id: number; invitation_status: string; created: boolean }> {
    const response = await api.post(`/vendor/invitations/${id}/accept`);
    return response.data;
  },

  async getProjects(): Promise<Project[]> {
    const response = await api.get<Project[]>('/vendor/projects');
    return response.data;
  },

  async getProject(id: number): Promise<Project> {
    const response = await api.get<Project>(`/vendor/projects/${id}`);
    return response.data;
  },

  async getBidStatus(): Promise<VendorBidStatus> {
    const response = await api.get<VendorBidStatus>('/vendor/bid-status');
    return response.data;
  },
};
