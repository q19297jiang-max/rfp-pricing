import api from './api';
import type { User, UserCreate, UserUpdate } from '../types';

export const userService = {
  /**
   * Get all users with optional pagination and role filter
   */
  async getUsers(skip: number = 0, limit: number = 100, role?: string): Promise<User[]> {
    const response = await api.get<User[]>('/users/', {
      params: { skip, limit, ...(role ? { role } : {}) },
    });
    return response.data;
  },

  /**
   * Get all supplier / vendor users for RFP invitation lists.
   * Returns users with role 'sales' (standard vendor) AND 'admin' (vendor super-user).
   */
  async getSuppliers(): Promise<User[]> {
    const [salesUsers, adminUsers] = await Promise.all([
      userService.getUsers(0, 100, 'sales'),
      userService.getUsers(0, 100, 'admin'),
    ]);
    return [...salesUsers, ...adminUsers];
  },

  /**
   * Get a single user by ID
   */
  async getUser(id: number): Promise<User> {
    const response = await api.get<User>(`/users/${id}`);
    return response.data;
  },

  /**
   * Create a new user
   */
  async createUser(data: UserCreate): Promise<User> {
    const response = await api.post<User>('/auth/register', data);
    return response.data;
  },

  /**
   * Update an existing user
   */
  async updateUser(id: number, data: UserUpdate): Promise<User> {
    const response = await api.put<User>(`/users/${id}`, data);
    return response.data;
  },

  /**
   * Delete a user
   */
  async deleteUser(id: number): Promise<void> {
    await api.delete(`/users/${id}`);
  },
};
