import { describe, expect, it, vi, beforeEach } from 'vitest';
import api from './api';
import { marginService } from './margin.service';

vi.mock('./api', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}));

describe('marginService', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('calls list endpoint with trailing slash', async () => {
    (api.get as any).mockResolvedValue({ data: [] });

    await marginService.getMarginRules();

    expect(api.get).toHaveBeenCalledWith('/margin-rules/', {
      params: { active_only: false },
    });
  });

  it('calls create endpoint with trailing slash', async () => {
    const payload = {
      rule_name: 'Rule',
      priority: 1,
      conditions: { cost_type: 'hardware' },
      action: { markup_percentage: 20 },
      is_active: true,
    };
    (api.post as any).mockResolvedValue({ data: { id: 1, ...payload } });

    await marginService.createMarginRule(payload as any);

    expect(api.post).toHaveBeenCalledWith('/margin-rules/', payload);
  });

  it('calls apply endpoint with explicit project and quotation IDs', async () => {
    (api.post as any).mockResolvedValue({ data: { id: 1 } });

    await marginService.applyMarginRule(7, 3, 12);

    expect(api.post).toHaveBeenCalledWith('/margin-rules/7/apply/projects/3/quotations/12');
  });

  it('calls list bindings endpoint with filters', async () => {
    (api.get as any).mockResolvedValue({ data: [] });

    await marginService.getMarginRuleBindings({ rule_id: 8, target_type: 'project', target_id: 5 });

    expect(api.get).toHaveBeenCalledWith('/margin-rules/bindings', {
      params: { rule_id: 8, target_type: 'project', target_id: 5 },
    });
  });

  it('calls project binding endpoint', async () => {
    (api.post as any).mockResolvedValue({ data: { id: 10 } });

    await marginService.bindMarginRuleProject(9, 6, { priority_override: 100 });

    expect(api.post).toHaveBeenCalledWith('/margin-rules/9/bindings/projects/6', { priority_override: 100 });
  });

  it('calls quotation binding endpoint', async () => {
    (api.post as any).mockResolvedValue({ data: { id: 11 } });

    await marginService.bindMarginRuleQuotation(9, 66, {});

    expect(api.post).toHaveBeenCalledWith('/margin-rules/9/bindings/quotations/66', {});
  });
});
