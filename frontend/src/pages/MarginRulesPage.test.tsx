import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import MarginRulesPage from './MarginRulesPage';
import { marginService } from '../services/margin.service';

vi.mock('../services/margin.service', () => ({
  marginService: {
    getMarginRules: vi.fn(),
    getPLSummary: vi.fn(),
    createMarginRule: vi.fn(),
    updateMarginRule: vi.fn(),
    submitForReview: vi.fn(),
    releaseMarginRule: vi.fn(),
    archiveMarginRule: vi.fn(),
    applyMarginRule: vi.fn(),
  },
}));

describe('MarginRulesPage', () => {
  it('loads rules and creates a new rule', async () => {
    (marginService.getMarginRules as any).mockResolvedValue([
      {
        id: 1,
        rule_name: 'Hardware 20%',
        description: 'Base rule',
        priority: 10,
        conditions: { cost_type: 'hardware' },
        action: { markup_percentage: 20 },
        status: 'draft',
        reviewed_by: null,
        reviewed_at: null,
        released_by: null,
        released_at: null,
        is_active: true,
        active_from: new Date().toISOString(),
        created_at: new Date().toISOString(),
      },
    ]);

    (marginService.getPLSummary as any).mockResolvedValue({
      application_count: 0,
      total_revenue: 0,
      total_cogs: 0,
      total_profit: 0,
      profit_margin_pct: 0,
    });

    (marginService.createMarginRule as any).mockResolvedValue({
      id: 2,
      rule_name: 'Cloud 25%',
      description: 'Cloud rule',
      priority: 12,
      conditions: { cost_type: 'cloud' },
      action: { markup_percentage: 25 },
      status: 'draft',
      reviewed_by: null,
      reviewed_at: null,
      released_by: null,
      released_at: null,
      is_active: true,
      active_from: new Date().toISOString(),
      created_at: new Date().toISOString(),
    });

    render(<MarginRulesPage />);

    await waitFor(() => expect(screen.getByText('Hardware 20%')).toBeInTheDocument());

    await userEvent.click(screen.getByRole('button', { name: /Create Rule/i }));

    const nameInput = screen.getAllByRole('textbox')[0];
    await userEvent.clear(nameInput);
    await userEvent.type(nameInput, 'Cloud 25%');

    await userEvent.click(screen.getAllByRole('button', { name: /Create Rule/i })[1]);

    await waitFor(() => expect(marginService.createMarginRule).toHaveBeenCalled());
    expect(screen.getByText('Cloud 25%')).toBeInTheDocument();
    expect(screen.getAllByText(/Draft/i).length).toBeGreaterThan(0);
  });
});
