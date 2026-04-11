import { useState, useEffect } from 'react';
import { authService } from '../services/auth.service';
import type { User, TokenResponse } from '../types';

export function useAuth() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const currentUser = authService.getUser();
    setUser(currentUser);
    setLoading(false);
  }, []);

  const login = async (username: string, password: string): Promise<TokenResponse> => {
    const response = await authService.login({ username, password });
    authService.saveAuth(response);
    setUser(response.user);
    return response;
  };

  const logout = () => {
    authService.logout();
    setUser(null);
  };

  return {
    user,
    loading,
    login,
    logout,
    isAuthenticated: !!user, // Derive from user state instead of localStorage
  };
}
