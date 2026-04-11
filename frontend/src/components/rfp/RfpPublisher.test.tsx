import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import RfpPublisher from './RfpPublisher';
import { projectsService } from '../../services/projects.service';
import { rfpService } from '../../services/rfp.service';
import { userService } from '../../services/user.service';

vi.mock('../../services/projects.service', () => ({
  projectsService: {
    getProject: vi.fn(),
  },
}));

vi.mock('../../services/rfp.service', () => ({
  rfpService: {
    getDraft: vi.fn(),
    createDraft: vi.fn(),
    publishRfp: vi.fn(),
  },
}));

vi.mock('../../services/user.service', () => ({
  userService: {
    getSuppliers: vi.fn(),
  },
}));

const fakeProject = {
  id: 1,
  name: 'Digital Wallet Refresh',
  customer_name: 'ACME Bank',
  region: 'SG',
  deadline: '2031-03-31',
};

const fakeSuppliers = [
  { id: 1, full_name: 'TechCorp Solutions', email: 'techcorp@example.com' },
  { id: 2, full_name: 'FinTech Innovations', email: 'fintech@example.com' },
];

describe('RfpPublisher', () => {
  beforeEach(() => {
    (projectsService.getProject as any).mockResolvedValue(fakeProject);
    (rfpService.getDraft as any).mockResolvedValue(null);
    (rfpService.createDraft as any).mockResolvedValue({ id: 11 });
    (rfpService.publishRfp as any).mockResolvedValue({ ok: true });
    (userService.getSuppliers as any).mockResolvedValue(fakeSuppliers);
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  const renderPage = () => render(
    <MemoryRouter initialEntries={['/projects/1/publish']}>
      <Routes>
        <Route path="/projects/:id/publish" element={<RfpPublisher />} />
      </Routes>
    </MemoryRouter>
  );

  it('renders the four-step workflow', async () => {
    renderPage();

    await waitFor(() => expect(screen.getByRole('heading', { name: 'Publish RFP' })).toBeInTheDocument());
    expect(screen.getByText('Review Requirements')).toBeInTheDocument();
    expect(screen.getByText('Select Suppliers')).toBeInTheDocument();
    expect(screen.getByText('Configure RFP')).toBeInTheDocument();
    expect(screen.getByText('Preview & Publish')).toBeInTheDocument();
  });

  it('requires supplier selection before moving past step 2', async () => {
    renderPage();

    await waitFor(() => expect(screen.getByText('Review Requirements & Budget')).toBeInTheDocument());
    await userEvent.click(screen.getByRole('button', { name: /Next: Select Suppliers/i }));

    const nextButton = await screen.findByRole('button', { name: /Next: Configure RFP/i });
    expect(nextButton).toBeDisabled();

    await userEvent.click(screen.getByRole('button', { name: /TechCorp Solutions/i }));
    expect(nextButton).toBeEnabled();
  });

  it('inserts the evaluation template in step 3', async () => {
    renderPage();

    await waitFor(() => expect(screen.getByText('Review Requirements & Budget')).toBeInTheDocument());
    await userEvent.click(screen.getByRole('button', { name: /Next: Select Suppliers/i }));
    await userEvent.click(screen.getByRole('button', { name: /TechCorp Solutions/i }));
    await userEvent.click(screen.getByRole('button', { name: /Next: Configure RFP/i }));

    await userEvent.click(screen.getByRole('button', { name: /Insert Template/i }));
    expect(screen.getByDisplayValue(/Technical Solution \(30%\)/i)).toBeInTheDocument();
  });

  it('publishes after completing required fields', async () => {
    renderPage();

    await waitFor(() => expect(screen.getByText('Review Requirements & Budget')).toBeInTheDocument());
    await userEvent.clear(screen.getByLabelText(/RFP Title/i));
    await userEvent.type(screen.getByLabelText(/RFP Title/i), 'Wallet Modernization RFP');
    await userEvent.type(screen.getByLabelText(/Requirements Summary/i), 'Need a new wallet platform');
    await userEvent.click(screen.getByRole('button', { name: /Next: Select Suppliers/i }));
    await userEvent.click(screen.getByRole('button', { name: /TechCorp Solutions/i }));
    await userEvent.click(screen.getByRole('button', { name: /Next: Configure RFP/i }));
    await userEvent.click(screen.getByRole('button', { name: /Next: Preview & Publish/i }));
    await userEvent.type(screen.getByLabelText(/Proposal Deadline/i), '2031-02-15');
    await userEvent.click(screen.getAllByRole('button', { name: /Publish RFP/i })[1]);

    await waitFor(() => expect(rfpService.createDraft).toHaveBeenCalled());
    await waitFor(() => expect(rfpService.publishRfp).toHaveBeenCalledWith(expect.objectContaining({
      project_id: 1,
      deadline: '2031-02-15',
      supplier_ids: [1],
      requirements_summary: 'Need a new wallet platform',
    })));

    expect(screen.getByText(/RFP Published Successfully/i)).toBeInTheDocument();
  });
});
