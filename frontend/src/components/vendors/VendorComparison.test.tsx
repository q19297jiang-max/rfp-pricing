import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import VendorComparison from './VendorComparison';
import { projectsService } from '../../services/projects.service';
import { vendorsService } from '../../services/vendors.service';

const mockNavigate = vi.fn();

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

vi.mock('../../services/projects.service', () => ({
  projectsService: {
    getProject: vi.fn(),
  },
}));

vi.mock('../../services/vendors.service', () => ({
  vendorsService: {
    getProjectQuotations: vi.fn(),
    rankVendors: vi.fn(),
    selectVendor: vi.fn(),
    generateAIAnalysis: vi.fn(),
    pollAIAnalysis: vi.fn(),
    createAssessment: vi.fn(),
    updateAssessment: vi.fn(),
  },
}));

const fakeProject = {
  id: 1,
  name: 'Core Banking Upgrade',
};

const fakeQuotations = [
  {
    id: 11,
    quotation_code: 'Q-002',
    project_id: 1,
    total_price: 120000,
    subtotal: 100000,
    margin_percentage: 20,
    gross_margin: 20000,
    currency: 'USD',
    status: 'submitted',
    created_at: new Date().toISOString(),
    created_by: 501,
    assessment: {
      id: 21,
      quotation_id: 11,
      technical_score: 88,
      commercial_score: 84,
      risk_score: 25,
      overall_score: 84,
      rank_position: 1,
    },
  },
  {
    id: 12,
    quotation_code: 'Q-001',
    project_id: 1,
    total_price: 110000,
    subtotal: 92000,
    margin_percentage: 19,
    gross_margin: 18000,
    currency: 'USD',
    status: 'submitted',
    created_at: new Date().toISOString(),
    created_by: 502,
    assessment: {
      id: 22,
      quotation_id: 12,
      technical_score: 75,
      commercial_score: 78,
      risk_score: 35,
      overall_score: 74,
      rank_position: 2,
    },
  },
];

describe('VendorComparison', () => {
  beforeEach(() => {
    mockNavigate.mockReset();
    (projectsService.getProject as any).mockResolvedValue(fakeProject);
    (vendorsService.getProjectQuotations as any).mockResolvedValue(fakeQuotations);
    (vendorsService.rankVendors as any).mockResolvedValue({});
    (vendorsService.selectVendor as any).mockResolvedValue({});
    (vendorsService.generateAIAnalysis as any).mockResolvedValue({ status: 'pending' });
    (vendorsService.pollAIAnalysis as any).mockResolvedValue({ decision: 'analyzed', overall_score: 82 });
    (vendorsService.createAssessment as any).mockResolvedValue({});
    (vendorsService.updateAssessment as any).mockResolvedValue({});
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  const renderPage = () => render(
    <MemoryRouter initialEntries={['/projects/1/comparison']}>
      <Routes>
        <Route path="/projects/:id/comparison" element={<VendorComparison />} />
      </Routes>
    </MemoryRouter>
  );

  it('shows the leading quotation summary', async () => {
    renderPage();

    await waitFor(() => expect(screen.getByText('Vendor Comparison')).toBeInTheDocument());
    expect(screen.getByText('Current leading proposal')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Q-002' })).toBeInTheDocument();
    expect(screen.getByText(/Selection justification/i)).toBeInTheDocument();
  });

  it('ranks vendors when ranking is requested', async () => {
    renderPage();

    await waitFor(() => expect(screen.getByRole('button', { name: /Rank Vendors/i })).toBeInTheDocument());
    await userEvent.click(screen.getByRole('button', { name: /Rank Vendors/i }));

    await waitFor(() => expect(vendorsService.rankVendors).toHaveBeenCalledWith(1));
    await waitFor(() => expect(vendorsService.getProjectQuotations).toHaveBeenCalledTimes(2));
  });

  it('requires justification before selecting the leading vendor', async () => {
    renderPage();

    await waitFor(() => expect(screen.getByRole('button', { name: /Select Leading Vendor/i })).toBeInTheDocument());
    const selectButton = screen.getByRole('button', { name: /Select Leading Vendor/i });
    expect(selectButton).toBeDisabled();

    await userEvent.type(screen.getByPlaceholderText(/Explain why this vendor should win/i), 'Best commercial balance');
    expect(selectButton).toBeEnabled();
    await userEvent.click(selectButton);

    await waitFor(() => expect(vendorsService.selectVendor).toHaveBeenCalledWith({
      project_id: 1,
      quotation_id: 11,
      vendor_id: 501,
      justification: 'Best commercial balance',
    }));
    expect(mockNavigate).toHaveBeenCalledWith('/projects/1');
  });

  it('queues AI analysis from the comparison table', async () => {
    renderPage();

    await waitFor(() => expect(screen.getAllByTitle(/Run AI analysis/i).length).toBeGreaterThan(0));
    await userEvent.click(screen.getAllByTitle(/Run AI analysis/i)[0]);

    await waitFor(() => expect(vendorsService.generateAIAnalysis).toHaveBeenCalledWith(11));
  });
});
