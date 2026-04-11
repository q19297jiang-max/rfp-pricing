import { renderHook, waitFor } from '@testing-library/react';
import { act } from 'react';
import { beforeEach, describe, expect, test, vi } from 'vitest';
import { useDashboardStats } from '../useDashboard';
import { dashboardService } from '../../services/dashboard.service';
import type { DashboardStats } from '../../services/dashboard.service';

// Mock the dashboard service
vi.mock('../../services/dashboard.service');

// Mock dashboardService.getStats
const mockGetStats = dashboardService.getStats as any;

describe('useDashboardStats', () => {
  const mockStats: DashboardStats = {
    active_projects: 5,
    pending_quotations: 12,
    win_rate: 68.5,
    total_quotation_value: 150000,
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  test('should fetch stats successfully', async () => {
    // Arrange
    mockGetStats.mockResolvedValue(mockStats);

    // Act
    const { result } = renderHook(() => useDashboardStats());

    // Assert - initial loading state
    expect(result.current.loading).toBe(true);
    expect(result.current.stats).toBe(null);
    expect(result.current.error).toBe(null);

    // Assert - after stats are loaded
    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(mockGetStats).toHaveBeenCalledTimes(1);
    expect(result.current.stats).toEqual(mockStats);
    expect(result.current.error).toBe(null);
  });

  test('should handle error', async () => {
    // Arrange
    const errorMessage = 'Network error';
    mockGetStats.mockRejectedValue(new Error(errorMessage));

    // Act
    const { result } = renderHook(() => useDashboardStats());

    // Assert - after error occurs
    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(mockGetStats).toHaveBeenCalledTimes(1);
    expect(result.current.stats).toBe(null);
    expect(result.current.error).toBe('Failed to fetch dashboard statistics');
  });

  test('should refetch stats when calling refetch', async () => {
    // Arrange
    const updatedStats: DashboardStats = {
      active_projects: 8,
      pending_quotations: 15,
      win_rate: 72.0,
      total_quotation_value: 200000,
    };

    // First call returns initial stats, second call returns updated stats
    mockGetStats
      .mockResolvedValueOnce(mockStats)
      .mockResolvedValueOnce(updatedStats);

    // Act
    const { result } = renderHook(() => useDashboardStats());

    // Assert - initial fetch
    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(mockGetStats).toHaveBeenCalledTimes(1);
    expect(result.current.stats).toEqual(mockStats);

    // Act - call refetch
    await act(async () => {
      await result.current.refetch();
    });

    // Assert - after refetch
    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(mockGetStats).toHaveBeenCalledTimes(2);
    expect(result.current.stats).toEqual(updatedStats);
    expect(result.current.error).toBe(null);
  });
});
