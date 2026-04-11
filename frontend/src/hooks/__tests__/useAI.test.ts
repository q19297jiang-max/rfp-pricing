import { describe, it, expect, beforeEach, vi } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useAI } from '../../hooks/useAI';
import * as aiService from '../../services/ai.service';

// Mock the AI service
vi.mock('../../services/ai.service');

describe('useAI Hook', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('should initialize with empty state', () => {
    const { result } = renderHook(() => useAI());

    expect(result.current.prediction).toBeNull();
    expect(result.current.loading).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it('should call predict API when predict is called', async () => {
    const mockPrediction = {
      estimated_cost: 1000000,
      effort_hours: 8000,
      duration_weeks: 52,
      confidence_level: 'high' as const,
      breakdown: {
        hardware: 300000,
        software: 400000,
        customization: 200000,
        implementation: 100000,
      },
      key_risk_factors: ['High volume requirements'],
      assumptions: ['Standard deployment'],
    };

    vi.mocked(aiService.aiService.predictProjectSize).mockResolvedValue(mockPrediction);

    const { result } = renderHook(() => useAI());

    await act(async () => {
      await result.current.predict({
        projectType: 'credit_card',
        volumeMetrics: {
          cards: '1000000',
          countries: '5',
          transactions: '100000',
        },
        features: ['fraud_detection'],
        customizations: [],
      });
    });

    expect(aiService.aiService.predictProjectSize).toHaveBeenCalled();
    expect(result.current.prediction).toBeDefined();
    expect(result.current.prediction?.total_cost).toBeDefined();
  });

  it('should transform prediction result to wizard format', async () => {
    const mockPrediction = {
      estimated_cost: 1000000,
      effort_hours: 8000,
      duration_weeks: 52,
      confidence_level: 'high' as const,
      breakdown: {
        hardware: 300000,
        software: 400000,
        customization: 200000,
        implementation: 100000,
      },
      key_risk_factors: ['High volume'],
      assumptions: ['Standard'],
    };

    vi.mocked(aiService.aiService.predictProjectSize).mockResolvedValue(mockPrediction);

    const { result } = renderHook(() => useAI());

    await act(async () => {
      await result.current.predict({
        projectType: 'credit_card',
        volumeMetrics: { cards: '1000000', countries: '5', transactions: '100000' },
        features: [],
        customizations: [],
      });
    });

    expect(result.current.prediction).toMatchObject({
      total_cost: expect.objectContaining({
        low: expect.any(Number),
        expected: 1000000,
        high: expect.any(Number),
      }),
      timeline: expect.objectContaining({
        expected_weeks: 52,
      }),
      team_size: expect.any(Object),
      risk_factors: expect.any(Object),
      confidence: expect.any(Number),
    });
  });

  it('should reset state when reset is called', () => {
    const { result } = renderHook(() => useAI());

    // Reset
    act(() => {
      result.current.reset();
    });

    expect(result.current.prediction).toBeNull();
    expect(result.current.error).toBeNull();
  });
});
