import { cleanup, render, screen } from '@testing-library/react';
import { waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import DashboardPage from './DashboardPage';
import { projectsService } from '../services/projects.service';

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    user: { username: 'admin' },
  }),
}));

vi.mock('../hooks/useDashboard', () => ({
  useDashboardStats: () => ({
    stats: {
      active_projects: 3,
      pending_quotations: 2,
      win_rate: 66.6,
      total_quotation_value: 100000,
    },
    loading: false,
    error: null,
    refetch: vi.fn(),
  }),
}));

vi.mock('../services/projects.service', () => ({
  projectsService: {
    getProjects: vi.fn().mockResolvedValue([
      {
        id: 1,
        name: 'Recent Project',
        customer_name: 'Demo Bank',
        region: 'Singapore',
        opportunity_type: 'RFP',
        rfp_pricing_model: 'managed_service',
        card_volume_forecast_5y: 0,
        card_volume_forecast_10y: 0,
        transaction_volume_forecast_5y: 0,
        transaction_volume_forecast_10y: 0,
        status: 'draft',
        owner_id: 1,
        created_at: new Date().toISOString(),
      },
    ]),
  },
}));

describe('DashboardPage', () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  const renderDashboard = () =>
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/projects" element={<div>Projects Route</div>} />
          <Route path="/projects/:id" element={<div>Project Detail Route</div>} />
          <Route path="/catalog" element={<div>Catalog Route</div>} />
          <Route path="/finance-intelligence" element={<div>Finance Intelligence Route</div>} />
        </Routes>
      </MemoryRouter>
    );

  it('navigates New Project to projects route', async () => {
    renderDashboard();

    await userEvent.click(screen.getByRole('button', { name: /New Project/i }));
    expect(screen.getByText('Projects Route')).toBeInTheDocument();
  });

  it('navigates New Quote to recent project quotations tab route', async () => {
    renderDashboard();

    await userEvent.click(screen.getByRole('button', { name: /New Quote/i }));
    expect(screen.getByText('Project Detail Route')).toBeInTheDocument();
  });

  it('navigates Upload Catalog to catalog route', async () => {
    renderDashboard();

    await userEvent.click(screen.getByRole('button', { name: /Upload Catalog/i }));
    expect(screen.getByText('Catalog Route')).toBeInTheDocument();
  });

  it('navigates AI Chat to project chat tab when recent project exists', async () => {
    renderDashboard();

    await waitFor(() => expect(screen.getByText('Recent Project')).toBeInTheDocument());

    await userEvent.click(screen.getByRole('button', { name: /AI Chat/i }));
    expect(screen.getByText('Project Detail Route')).toBeInTheDocument();
  });

  it('navigates Finance Intelligence to finance intelligence route', async () => {
    renderDashboard();

    await userEvent.click(screen.getByRole('button', { name: /Finance Intelligence/i }));
    expect(screen.getByText('Finance Intelligence Route')).toBeInTheDocument();
  });

  it('shows recent projects sorted by latest time first', async () => {
    (projectsService.getProjects as any).mockResolvedValueOnce([
      {
        id: 10,
        name: 'Project Old',
        customer_name: 'Alpha Bank',
        region: 'Singapore',
        opportunity_type: 'RFP',
        rfp_pricing_model: 'managed_service',
        card_volume_forecast_5y: 0,
        card_volume_forecast_10y: 0,
        transaction_volume_forecast_5y: 0,
        transaction_volume_forecast_10y: 0,
        status: 'draft',
        owner_id: 1,
        created_at: '2026-01-10T00:00:00.000Z',
        updated_at: '2026-01-12T00:00:00.000Z',
      },
      {
        id: 20,
        name: 'Project Latest',
        customer_name: 'Beta Bank',
        region: 'Malaysia',
        opportunity_type: 'RFP',
        rfp_pricing_model: 'managed_service',
        card_volume_forecast_5y: 0,
        card_volume_forecast_10y: 0,
        transaction_volume_forecast_5y: 0,
        transaction_volume_forecast_10y: 0,
        status: 'submitted',
        owner_id: 1,
        created_at: '2026-01-15T00:00:00.000Z',
        updated_at: '2026-02-28T00:00:00.000Z',
      },
      {
        id: 30,
        name: 'Project Mid',
        customer_name: 'Gamma Bank',
        region: 'Thailand',
        opportunity_type: 'RFP',
        rfp_pricing_model: 'managed_service',
        card_volume_forecast_5y: 0,
        card_volume_forecast_10y: 0,
        transaction_volume_forecast_5y: 0,
        transaction_volume_forecast_10y: 0,
        status: 'under_review',
        owner_id: 1,
        created_at: '2026-01-20T00:00:00.000Z',
        updated_at: '2026-02-01T00:00:00.000Z',
      },
    ]);

    renderDashboard();

    await waitFor(() => expect(screen.getByText('Project Latest')).toBeInTheDocument());
    const projectNameElements = screen
      .getAllByText(/Project (Latest|Mid|Old)/)
      .map((element) => element.textContent);

    expect(projectNameElements).toEqual(['Project Latest', 'Project Mid', 'Project Old']);
    expect(screen.getByText('Created: 2026-01-15 · Updated: 2026-02-28')).toBeInTheDocument();
  });
});
