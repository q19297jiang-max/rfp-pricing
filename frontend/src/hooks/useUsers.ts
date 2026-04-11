import { useState, useEffect, useCallback } from 'react';
import { userService } from '../services/user.service';
import type { User, UserCreate, UserUpdate } from '../types';

/**
 * Hook for fetching and managing users
 */
export function useUsers() {
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchUsers = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await userService.getUsers();
      setUsers(data);
    } catch (err) {
      setError('Failed to fetch users');
      console.error('Error fetching users:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchUsers();
  }, [fetchUsers]);

  return { users, loading, error, refetch: fetchUsers };
}

/**
 * Hook for creating a new user
 */
export function useCreateUser() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const createUser = async (data: UserCreate): Promise<User | null> => {
    try {
      setLoading(true);
      setError(null);
      const newUser = await userService.createUser(data);
      return newUser;
    } catch (err: any) {
      const errorMessage = err.response?.data?.detail || 'Failed to create user';
      setError(errorMessage);
      return null;
    } finally {
      setLoading(false);
    }
  };

  return { createUser, loading, error };
}

/**
 * Hook for updating an existing user
 */
export function useUpdateUser() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const updateUser = async (id: number, data: UserUpdate): Promise<User | null> => {
    try {
      setLoading(true);
      setError(null);
      const updatedUser = await userService.updateUser(id, data);
      return updatedUser;
    } catch (err: any) {
      const errorMessage = err.response?.data?.detail || 'Failed to update user';
      setError(errorMessage);
      return null;
    } finally {
      setLoading(false);
    }
  };

  return { updateUser, loading, error };
}

/**
 * Hook for deleting a user
 */
export function useDeleteUser() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const deleteUser = async (id: number): Promise<boolean> => {
    try {
      setLoading(true);
      setError(null);
      await userService.deleteUser(id);
      return true;
    } catch (err: any) {
      const errorMessage = err.response?.data?.detail || 'Failed to delete user';
      setError(errorMessage);
      return false;
    } finally {
      setLoading(false);
    }
  };

  return { deleteUser, loading, error };
}
