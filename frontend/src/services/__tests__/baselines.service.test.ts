import { describe, it, expect, beforeEach, vi } from 'vitest';
import { baselinesService, BaselineCreateRequest } from '../../services/baselines.service';
import api from '../../services/api';

// Mock the API module
vi.mock('../../services/api', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}));

const mockApi = api as {
  get: ReturnType<typeof vi.fn>;
  post: ReturnType<typeof vi.fn>;
  put: ReturnType<typeof vi.fn>;
  delete: ReturnType<typeof vi.fn>;
};

describe('Baselines Service', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe('createBaseline', () => {
    it('should create a baseline with correct payload', async () => {
      const request: BaselineCreateRequest = {
        project_id: 1,
        baseline_name: 'Test Baseline',
        description: 'Test description',
        estimation_data: {
          projectType: 'credit_card',
          primaryObjective: 'new_market',
          targetTimeline: '2024-12-31',
          volumeMetrics: { cards: '1000000' },
          features: ['fraud_detection'],
          customizations: [],
        },
        ai_prediction: {
          total_cost: {
            low: 850000,
            expected: 1000000,
            high: 1200000,
            currency: 'USD',
          },
        },
        notes: 'Test notes',
        submit_for_approval: true,
      };

      const mockResponse = {
        id: 1,
        baseline_name: 'Test Baseline',
        approval_stage: 'technical',
        approval_status: 'pending',
        created_at: '2024-01-01T00:00:00Z',
      };

      mockApi.post.mockResolvedValue({ data: mockResponse });

      const result = await baselinesService.createBaseline(request);

      expect(mockApi.post).toHaveBeenCalledWith('/bank/baselines/', request);
      expect(result).toEqual(mockResponse);
    });

    it('should create baseline as draft when submit_for_approval is false', async () => {
      const request: BaselineCreateRequest = {
        project_id: 1,
        baseline_name: 'Draft Baseline',
        submit_for_approval: false,
      };

      mockApi.post.mockResolvedValue({ data: { id: 1 } });

      await baselinesService.createBaseline(request);

      expect(mockApi.post).toHaveBeenCalledWith('/bank/baselines/', expect.objectContaining({
        submit_for_approval: false,
      }));
    });
  });

  describe('getBaseline', () => {
    it('should fetch baseline by ID', async () => {
      const mockBaseline = {
        id: 1,
        project_id: 1,
        baseline_name: 'Test Baseline',
        approval_stage: 'approved',
        approval_status: 'approved',
      };

      mockApi.get.mockResolvedValue({ data: mockBaseline });

      const result = await baselinesService.getBaseline(1);

      expect(mockApi.get).toHaveBeenCalledWith('/bank/baselines/1');
      expect(result).toEqual(mockBaseline);
    });
  });

  describe('getProjectBaselines', () => {
    it('should fetch all baselines for a project', async () => {
      const mockBaselines = [
        { id: 1, baseline_name: 'Baseline 1', approval_stage: 'approved' },
        { id: 2, baseline_name: 'Baseline 2', approval_stage: 'technical' },
      ];

      mockApi.get.mockResolvedValue({ data: mockBaselines });

      const result = await baselinesService.getProjectBaselines(1, {
        include_approved: true,
        include_pending: true,
      });

      expect(mockApi.get).toHaveBeenCalledWith('/bank/baselines/project/1', {
        params: {
          include_approved: true,
          include_pending: true,
        },
      });
      expect(result).toEqual(mockBaselines);
    });

    it('should filter baselines by status', async () => {
      mockApi.get.mockResolvedValue({ data: [] });

      await baselinesService.getProjectBaselines(1, {
        include_approved: true,
        include_pending: false,
        include_rejected: false,
      });

      expect(mockApi.get).toHaveBeenCalledWith('/bank/baselines/project/1', {
        params: expect.objectContaining({
          include_pending: false,
        }),
      });
    });
  });

  describe('submitForApproval', () => {
    it('should submit baseline for approval', async () => {
      const mockResponse = {
        id: 1,
        approval_stage: 'technical',
        approval_status: 'pending',
      };

      mockApi.post.mockResolvedValue({ data: mockResponse });

      const result = await baselinesService.submitForApproval(1);

      expect(mockApi.post).toHaveBeenCalledWith('/bank/baselines/1/submit');
      expect(result.approval_stage).toBe('technical');
    });
  });

  describe('approveBaseline', () => {
    it('should approve baseline at technical stage', async () => {
      const mockResponse = {
        id: 1,
        approval_stage: 'executive',
        approval_status: 'pending',
      };

      mockApi.post.mockResolvedValue({ data: mockResponse });

      const result = await baselinesService.approveBaseline(1, {
        stage: 'technical',
        action: 'approve',
        comments: 'Looks good',
      });

      expect(mockApi.post).toHaveBeenCalledWith('/bank/baselines/1/approve', {
        stage: 'technical',
        action: 'approve',
        comments: 'Looks good',
      });
      expect(result.approval_stage).toBe('executive');
    });
  });

  describe('rejectBaseline', () => {
    it('should reject baseline at executive stage', async () => {
      const mockResponse = {
        id: 1,
        approval_stage: 'rejected',
        approval_status: 'rejected',
      };

      mockApi.post.mockResolvedValue({ data: mockResponse });

      const result = await baselinesService.rejectBaseline(1, {
        stage: 'executive',
        action: 'reject',
        reason: 'Cost too high',
      });

      expect(mockApi.post).toHaveBeenCalledWith('/bank/baselines/1/reject', {
        stage: 'executive',
        action: 'reject',
        reason: 'Cost too high',
      });
      expect(result.approval_stage).toBe('rejected');
    });
  });

  describe('getPendingApprovals', () => {
    it('should fetch pending approvals for technical stage', async () => {
      const mockBaselines = [
        { id: 1, baseline_name: 'Pending 1' },
        { id: 2, baseline_name: 'Pending 2' },
      ];

      mockApi.get.mockResolvedValue({ data: mockBaselines });

      const result = await baselinesService.getPendingApprovals('technical');

      expect(mockApi.get).toHaveBeenCalledWith('/bank/baselines/pending/technical');
      expect(result).toEqual(mockBaselines);
    });
  });

  describe('compareBaselines', () => {
    it('should compare multiple baselines', async () => {
      const mockComparison = [
        { id: 1, name: 'Baseline 1', estimated_cost: 1000000 },
        { id: 2, name: 'Baseline 2', estimated_cost: 1200000 },
      ];

      mockApi.post.mockResolvedValue({ data: mockComparison });

      const result = await baselinesService.compareBaselines([1, 2]);

      expect(mockApi.post).toHaveBeenCalledWith('/bank/baselines/compare', {
        baseline_ids: [1, 2],
      });
      expect(result).toEqual(mockComparison);
    });
  });
});
