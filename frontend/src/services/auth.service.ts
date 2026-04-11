import api from './api';
import type { UserCreate, UserLogin, TokenResponse } from '../types';

export const authService = {
  async register(data: UserCreate) {
    const response = await api.post<TokenResponse>('/auth/register', data);
    return response.data;
  },

  async login(data: UserLogin) {
    const response = await api.post<TokenResponse>('/auth/login', data);
    return response.data;
  },

  async verifyToken(token: string) {
    const response = await api.post('/auth/verify', { token });
    return response.data;
  },

  saveAuth(tokenResponse: TokenResponse) {
    localStorage.setItem('access_token', tokenResponse.access_token);
    localStorage.setItem('user', JSON.stringify(tokenResponse.user));
  },

  logout() {
    localStorage.removeItem('access_token');
    localStorage.removeItem('user');
  },

  getToken(): string | null {
    return localStorage.getItem('access_token');
  },

  getUser(): TokenResponse['user'] | null {
    const userStr = localStorage.getItem('user');
    return userStr ? JSON.parse(userStr) : null;
  },

  isAuthenticated(): boolean {
    return !!this.getToken();
  },
};
