import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import ProjectListPage from './ProjectListPage';
import { projectsService } from '../services/projects.service';

vi.mock('../services/projects.service', () => ({
  projectsService: {
    getProjects: vi.fn(),
    createProject: vi.fn(),
    updateProject: vi.fn(),
    deleteProject: vi.fn(),
  },
}));

describe('ProjectListPage', () => {
  it('loads projects and allows creating new project', async () => {
    (projectsService.getProjects as any).mockResolvedValue([
      {
        id: 1,
        name: 'Existing Project',
        customer_name: 'Bank A',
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
    ]);

    (projectsService.createProject as any).mockResolvedValue({
      id: 2,
      name: 'New Project',
      customer_name: 'Bank B',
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
    });

    render(
      <MemoryRouter initialEntries={['/projects']}>
        <Routes>
          <Route path="/projects" element={<ProjectListPage />} />
          <Route path="/projects/:id" element={<div>Project Detail Route</div>} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText('Existing Project')).toBeInTheDocument());

    await userEvent.click(screen.getByRole('button', { name: /New Project/i }));

    const nameInput = screen.getByPlaceholderText(/Core Banking Platform/i);
    const customerInput = screen.getByPlaceholderText(/Bank of Singapore/i);

    await userEvent.clear(nameInput);
    await userEvent.type(nameInput, 'New Project');
    await userEvent.clear(customerInput);
    await userEvent.type(customerInput, 'Bank B');

    const card5yInput = screen.getByText('Card Volume Forecast (5Y)').parentElement?.querySelector('input') as HTMLInputElement;
    const card10yInput = screen.getByText('Card Volume Forecast (10Y)').parentElement?.querySelector('input') as HTMLInputElement;
    const txn5yInput = screen.getByText('Transaction Forecast (5Y)').parentElement?.querySelector('input') as HTMLInputElement;
    const txn10yInput = screen.getByText('Transaction Forecast (10Y)').parentElement?.querySelector('input') as HTMLInputElement;

    await userEvent.clear(card5yInput);
    await userEvent.type(card5yInput, '100000');
    await userEvent.clear(card10yInput);
    await userEvent.type(card10yInput, '220000');
    await userEvent.clear(txn5yInput);
    await userEvent.type(txn5yInput, '5000000');
    await userEvent.clear(txn10yInput);
    await userEvent.type(txn10yInput, '12000000');

    expect(card5yInput).toHaveValue('100,000');
    expect(card10yInput).toHaveValue('220,000');
    expect(txn5yInput).toHaveValue('5,000,000');
    expect(txn10yInput).toHaveValue('12,000,000');

    await userEvent.click(screen.getByRole('button', { name: /Create Project/i }));

    await waitFor(() => expect(projectsService.createProject).toHaveBeenCalled());
    expect(projectsService.createProject).toHaveBeenCalledWith(
      expect.objectContaining({
        card_volume_forecast_5y: 100000,
        card_volume_forecast_10y: 220000,
        transaction_volume_forecast_5y: 5000000,
        transaction_volume_forecast_10y: 12000000,
      })
    );
    expect(screen.getByText('Bank B')).toBeInTheDocument();

    const workflowProgress = screen.getByLabelText(/Workflow progress for Existing Project/i);
    expect(within(workflowProgress).getByText('D = Draft, R = Under Review, S = Submitted')).toBeInTheDocument();
    const currentStep = workflowProgress.querySelector('[aria-current="step"]');
    expect(currentStep).not.toBeNull();
    expect(within(currentStep as HTMLElement).getByText('D')).toBeInTheDocument();
  });

  it('opens create modal when action query param is provided', async () => {
    (projectsService.getProjects as any).mockResolvedValue([]);

    render(
      <MemoryRouter initialEntries={['/projects?action=new-project']}>
        <Routes>
          <Route path="/projects" element={<ProjectListPage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(
      await screen.findByRole('heading', { name: /Create Project/i, level: 2 })
    ).toBeInTheDocument();
  });
});
