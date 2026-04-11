import api from './api';
import type {
  PricingCategory,
  PricingItem,
  PricingItemCreate,
} from '../types';

export const pricingService = {
  // Categories
  async getCategories(parentId?: number) {
    const params = parentId ? { parent_id: parentId } : {};
    const response = await api.get<PricingCategory[]>('/catalog/categories', { params });
    return response.data;
  },

  async getCategory(id: number) {
    const response = await api.get<PricingCategory>(`/catalog/categories/${id}`);
    return response.data;
  },

  async createCategory(data: any) {
    const response = await api.post<PricingCategory>('/catalog/categories', data);
    return response.data;
  },

  async updateCategory(id: number, data: any) {
    const response = await api.put<PricingCategory>(`/catalog/categories/${id}`, data);
    return response.data;
  },

  async deleteCategory(id: number) {
    await api.delete(`/catalog/categories/${id}`);
  },

  // Items
  async getPricingItems(categoryId?: number, costType?: string, activeOnly = true) {
    const params: Record<string, unknown> = { active_only: activeOnly };
    if (categoryId) params.category_id = categoryId;
    if (costType) params.cost_type = costType;
    const response = await api.get<PricingItem[]>('/catalog/items', { params });
    return response.data;
  },

  async getPricingItem(id: number) {
    const response = await api.get<PricingItem>(`/catalog/items/${id}`);
    return response.data;
  },

  async createPricingItem(data: PricingItemCreate) {
    const response = await api.post<PricingItem>('/catalog/items', data);
    return response.data;
  },

  async updatePricingItem(id: number, data: PricingItemCreate) {
    const response = await api.put<PricingItem>(`/catalog/items/${id}`, data);
    return response.data;
  },

  async deletePricingItem(id: number) {
    await api.delete(`/catalog/items/${id}`);
  },

  async bulkCreatePricingItems(items: PricingItemCreate[]) {
    const response = await api.post<PricingItem[]>('/catalog/items/bulk', items);
    return response.data;
  },

  async importPricingItems(file: File) {
    const formData = new FormData();
    formData.append('file', file);
    const response = await api.post<{
      created: number;
      skipped: number;
      errors: Array<{ row: number; error: string }>;
    }>('/catalog/items/import', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  async exportPricingItems(params?: {
    category_id?: number;
    cost_type?: string;
    search?: string;
    active_only?: boolean;
  }) {
    const response = await api.get<Blob>('/catalog/export/items', {
      params,
      responseType: 'blob',
    });
    return response.data;
  },
};
