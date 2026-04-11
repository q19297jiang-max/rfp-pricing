import axios from 'axios';

// Use relative path to leverage Vite proxy during development
const API_BASE_URL = import.meta.env.VITE_API_URL || '/api/v1';

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor to add auth token
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('access_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor to handle errors
api.interceptors.response.use(
  (response) => response,
  (error) => {
    // Only logout on 401 if it's a genuine authentication failure
    if (error.response?.status === 401) {
      const detail = error.response?.data?.detail || '';
      // Only clear auth and redirect for actual auth credential issues
      if (detail.includes('Invalid authentication') ||
          detail.includes('Invalid token') ||
          detail.includes('Not authenticated') ||
          error.config?.url?.includes('/auth/')) {
        localStorage.removeItem('access_token');
        localStorage.removeItem('user');
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export default api;
