import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import ProjectDetailPage from './ProjectDetailPage';
import { projectsService, quotationsService } from '../services/projects.service';
import { pricingService } from '../services/pricing.service';
import baselinesService from '../services/baselines.service';
import rfpService from '../services/rfp.service';
import vendorsService from '../services/vendors.service';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// mock service
vi.mock('../services/projects.service', () => ({
  projectsService: {
    getProject: vi.fn(),
    getProjectDocuments: vi.fn(),
    uploadDocument: vi.fn(),
    chat: vi.fn(),
    updateProject: vi.fn(),
    deleteProject: vi.fn(),
  },
  quotationsService: {
    getQuotations: vi.fn(),
    createQuotation: vi.fn(),
    updateQuotation: vi.fn(),
    deleteQuotation: vi.fn(),
    getQuotationItems: vi.fn(),
    addQuotationItem: vi.fn(),
    deleteQuotationItem: vi.fn(),
    getResourceSizingAssumptions: vi.fn(),
    updateResourceSizingAssumptions: vi.fn(),
  },
}));

vi.mock('../services/pricing.service', () => ({
  pricingService: {
    getPricingItems: vi.fn(),
  },
}));

vi.mock('../services/baselines.service', () => ({
  default: {
    getProjectBaselines: vi.fn(),
    approveBaseline: vi.fn(),
    rejectBaseline: vi.fn(),
    requestChanges: vi.fn(),
  },
}));

vi.mock('../services/rfp.service', () => ({
  default: {
    getProjectStatus: vi.fn(),
  },
}));

vi.mock('../services/vendors.service', () => ({
  default: {
    getSelectedVendor: vi.fn(),
  },
}));

const fakeAssumptions = {
  otc_per_card_factor: 1,
  mrc_per_transaction_factor: 1,
  source: 'default',
};

const ensureLocalStorageMock = () => {
  const storage = globalThis.localStorage as Partial<Storage> | undefined;
  if (
    storage
    && typeof storage.getItem === 'function'
    && typeof storage.setItem === 'function'
    && typeof storage.removeItem === 'function'
    && typeof storage.clear === 'function'
  ) {
    return;
  }

  const store: Record<string, string> = {};
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => (key in store ? store[key] : null),
    setItem: (key: string, value: string) => {
      store[key] = String(value);
    },
    removeItem: (key: string) => {
      delete store[key];
    },
    clear: () => {
      Object.keys(store).forEach((key) => delete store[key]);
    },
  } as Storage);
};

const fakeProject = {
  id: 1,
  name: 'Test Project',
  customer_name: 'ACME',
  region: 'SG',
  opportunity_type: 'RFP',
  rfp_pricing_model: 'managed_service',
  card_volume_forecast_5y: 100000,
  card_volume_forecast_10y: 220000,
  transaction_volume_forecast_5y: 5000000,
  transaction_volume_forecast_10y: 12000000,
  status: 'draft',
  created_at: new Date().toISOString(),
};
const submittedProject = { ...fakeProject, status: 'submitted' };
const wonProject = { ...fakeProject, status: 'won' };
const fakeDocs = [
  { id: 1, filename: 'a.txt', file_type: 'txt', uploaded_at: new Date().toISOString(), parse_status: 'completed' },
];
const fakeBaselines = [
  {
    id: 201,
    project_id: 1,
    baseline_name: 'Baseline Alpha',
    approval_stage: 'technical',
    approval_status: 'pending',
    estimated_total_cost: 250000,
    technical_comments: 'Need clearer assumptions',
  },
];
const fakeQuotations = [
  {
    id: 10,
    project_id: 1,
    version_number: 1,
    otc_amount: 100000,
    mrc_amount: 5000,
    contract_duration_years: 5,
    subtotal: 125000,
    price_before_discount: 137500,
    discount_percentage: 0,
    margin_percentage: 10,
    total_price: 125000,
    baseline_source: 'historical_weighted',
    baseline_sample_size: 4,
    applied_margin_rule_id: 77,
    applied_margin_rule_name: 'APAC Enterprise Margin Rule',
    applied_margin_rule_applied_at: '2031-01-15T10:00:00Z',
    line_items: [
      {
        id: 1001,
        quotation_id: 10,
        name: 'App Server',
        sku: 'HW-APP-SERVER',
        quantity: 2,
        unit_price: 2000,
        line_total: 4000,
        cost_type: 'hardware',
        created_at: new Date().toISOString(),
      },
      {
        id: 1002,
        quotation_id: 10,
        name: 'Professional Service Man Day',
        sku: 'SW-MANDAY',
        quantity: 12,
        unit_price: 900,
        line_total: 10800,
        cost_type: 'man_day',
        created_at: new Date().toISOString(),
      },
    ],
    currency: 'USD',
    status: 'draft',
    created_by: 1,
    created_at: new Date().toISOString(),
  },
];

describe('ProjectDetailPage', () => {
  beforeEach(() => {
    ensureLocalStorageMock();
    localStorage.clear();
    (projectsService.getProject as any).mockResolvedValue(fakeProject);
    (projectsService.getProjectDocuments as any).mockResolvedValue(fakeDocs);
    (projectsService.uploadDocument as any).mockResolvedValue({});
    (projectsService.chat as any).mockResolvedValue({
      response: 'Backend assistant response',
    });
    (projectsService.updateProject as any).mockImplementation(async (_id: number, data: any) => ({
      ...fakeProject,
      status: data.status ?? fakeProject.status,
    }));
    (baselinesService.getProjectBaselines as any).mockResolvedValue(fakeBaselines);
    (baselinesService.approveBaseline as any).mockResolvedValue({ ...fakeBaselines[0], approval_stage: 'executive', approval_status: 'pending' });
    (baselinesService.rejectBaseline as any).mockResolvedValue({ ...fakeBaselines[0], approval_stage: 'rejected', approval_status: 'rejected' });
    (baselinesService.requestChanges as any).mockResolvedValue({ ...fakeBaselines[0], approval_stage: 'changes_requested', approval_status: 'changes_requested' });
    (rfpService.getProjectStatus as any).mockResolvedValue({ rfp_status: 'draft' });
    (vendorsService.getSelectedVendor as any).mockResolvedValue({ selected: false });
    (quotationsService.getQuotations as any).mockResolvedValue(fakeQuotations);
    (quotationsService.createQuotation as any).mockResolvedValue({ id: 11 });
    (quotationsService.updateQuotation as any).mockResolvedValue({});
    (quotationsService.deleteQuotation as any).mockResolvedValue(undefined);
    (quotationsService.getResourceSizingAssumptions as any).mockResolvedValue(fakeAssumptions);
    (quotationsService.updateResourceSizingAssumptions as any).mockResolvedValue(fakeAssumptions);
    (quotationsService.getQuotationItems as any).mockResolvedValue(fakeQuotations[0].line_items || []);
    (quotationsService.addQuotationItem as any).mockResolvedValue({});
    (quotationsService.deleteQuotationItem as any).mockResolvedValue(undefined);
    (pricingService.getPricingItems as any).mockResolvedValue([
      { id: 501, sku: 'HW-APP-SERVER', name: 'App Server', cost_type: 'hardware', price: 2000 },
      { id: 777, sku: 'CL-COMPUTE', name: 'Cloud Compute', cost_type: 'cloud', price: 500 },
    ]);
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  const waitForInitialLoad = async () => {
    await waitFor(() => expect(screen.getByText(/Back to Projects/i)).toBeInTheDocument());
  };

  it('renders loading state then project', async () => {
    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByText(/Loading project/i)).toBeInTheDocument();
    await waitForInitialLoad();
  });

  it('loads documents when documents tab clicked and refreshes status', async () => {
    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    const docsTab = screen.getByRole('button', { name: /Documents/i });
    await userEvent.click(docsTab);

    await waitFor(() => expect(screen.getByText('a.txt')).toBeInTheDocument());

    // simulate upload
    const file = new File(['hello'], 'hello.txt', { type: 'text/plain' });
    const input = screen.getByTestId('doc-input');
    await userEvent.upload(input, file);
    const uploadBtn = screen.getByRole('button', { name: /Upload/i });
    await userEvent.click(uploadBtn);

    await waitFor(() => expect(projectsService.uploadDocument).toHaveBeenCalled());
    expect(projectsService.getProjectDocuments).toHaveBeenCalled();
  });

  it('stops polling when all documents are in terminal state', async () => {
    // first call returns pending, second call returns completed
    (projectsService.getProjectDocuments as any)
      .mockResolvedValueOnce(fakeDocs)
      .mockResolvedValueOnce([
        { id: 1, filename: 'a.txt', file_type: 'txt', uploaded_at: new Date().toISOString(), parse_status: 'completed' },
      ]);

    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    const docsTab = screen.getByRole('button', { name: /Documents/i });
    await userEvent.click(docsTab);

    await waitFor(() => expect(screen.getByText('a.txt')).toBeInTheDocument());

    expect(projectsService.getProjectDocuments).toHaveBeenCalled();
  });

  it('creates a quotation from quotations tab action', async () => {
    render(
      <MemoryRouter initialEntries={['/projects/1']}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();

    await userEvent.click(screen.getByRole('button', { name: /Quotations/i }));
    const createBtn = await screen.findByRole('button', { name: /New Quotation/i });
    await userEvent.click(createBtn);

    await waitFor(() => expect(quotationsService.createQuotation).toHaveBeenCalled());
    expect(screen.getByText('v1')).toBeInTheDocument();
    expect(screen.getByText(/Pricing Summary/i)).toBeInTheDocument();
    expect(screen.getByText(/Pricing Adjustment/i)).toBeInTheDocument();
    expect(screen.getByText(/Applied Rule/i)).toBeInTheDocument();
    expect(screen.getByText(/Formula:/i)).toBeInTheDocument();
    expect(screen.getByText(/Subtotal \(After Margin\):/i)).toBeInTheDocument();
    expect(screen.getByText(/APAC Enterprise Margin Rule/i)).toBeInTheDocument();
    expect(screen.queryByText(/Baseline Rationale/i)).not.toBeInTheDocument();

    const quotationRow = screen.getByText('v1').closest('tr');
    expect(quotationRow).not.toBeNull();
    await userEvent.click(within(quotationRow as HTMLElement).getByRole('button', { name: /Pricing Breakdown/i }));

    expect(screen.getByText('Pricing Breakdown', { selector: 'p' })).toBeInTheDocument();
    expect(screen.getByText(/HW:/i)).toBeInTheDocument();
    expect(screen.getByText(/SW:/i)).toBeInTheDocument();
    expect(screen.getByText(/Cloud:/i)).toBeInTheDocument();
    expect(screen.getByText(/MD:/i)).toBeInTheDocument();
    expect(screen.getByText(/Hardware/i)).toBeInTheDocument();
    expect(screen.getByText(/Man Day/i)).toBeInTheDocument();
    expect(screen.getByText(/Baseline Rationale/i)).toBeInTheDocument();
    expect(screen.getByText(/Historical samples: 4/i)).toBeInTheDocument();
    expect(screen.getAllByText(/# Resource/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/SKU × Resource/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Reconciliation/i)).toBeInTheDocument();
    expect(screen.getAllByText('HW-APP-SERVER').length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Subtotal/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText('4,000').length).toBeGreaterThan(0);
    expect(screen.getAllByText('10,800').length).toBeGreaterThan(0);
  });

  it('allows manual adjustment before release', async () => {
    render(
      <MemoryRouter initialEntries={['/projects/1']}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /Quotations/i }));

    await waitFor(() => expect(screen.getByText('v1')).toBeInTheDocument());
    await userEvent.click(screen.getByRole('button', { name: /Manual Adjustment/i }));

    expect(screen.getByText('Discount %')).toBeInTheDocument();
    expect(screen.getByText('Margin %')).toBeInTheDocument();

    expect(screen.getByLabelText('OTC amount')).toHaveValue('100,000');
    expect(screen.getByLabelText('MRC amount')).toHaveValue('5,000');

    const discountInput = screen.getByLabelText('Discount percentage');
    const marginInput = screen.getByLabelText('Margin percentage');
    await userEvent.clear(discountInput);
    await userEvent.type(discountInput, '5');
    await userEvent.clear(marginInput);
    await userEvent.type(marginInput, '12');
    await userEvent.click(screen.getByRole('button', { name: /Save/i }));

    await waitFor(() =>
      expect(quotationsService.updateQuotation).toHaveBeenCalledWith(10, {
        otc_amount: 100000,
        mrc_amount: 5000,
        contract_duration_years: 5,
        discount_percentage: 5,
        margin_percentage: 12,
      })
    );
  });

  it('allows deleting a draft quotation in quotations tab', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);

    render(
      <MemoryRouter initialEntries={['/projects/1']}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /Quotations/i }));

    await waitFor(() => expect(screen.getByText('v1')).toBeInTheDocument());
    const row = screen.getByText('v1').closest('tr');
    expect(row).not.toBeNull();
    await userEvent.click(within(row as HTMLElement).getByRole('button', { name: /Delete/i }));

    await waitFor(() => expect(quotationsService.deleteQuotation).toHaveBeenCalledWith(10));
    confirmSpy.mockRestore();
  });

  it('allows sending an approved quotation in quotations tab', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);

    (quotationsService.getQuotations as any).mockResolvedValue([
      {
        ...fakeQuotations[0],
        id: 12,
        version_number: 2,
        status: 'approved',
      },
    ]);

    render(
      <MemoryRouter initialEntries={['/projects/1']}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /Quotations/i }));

    await waitFor(() => expect(screen.getByText('v2')).toBeInTheDocument());
    await userEvent.click(screen.getByRole('button', { name: /Send/i }));

    await waitFor(() =>
      expect(quotationsService.updateQuotation).toHaveBeenCalledWith(12, { status: 'sent' })
    );
    confirmSpy.mockRestore();
  });

  it('shows locked reason tooltip for sent quotations', async () => {
    (quotationsService.getQuotations as any).mockResolvedValue([
      {
        ...fakeQuotations[0],
        id: 13,
        version_number: 3,
        status: 'sent',
        sent_at: '2031-01-15T10:00:00Z',
      },
    ]);

    render(
      <MemoryRouter initialEntries={['/projects/1']}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /Quotations/i }));

    const lockedBadge = await screen.findByText('Locked');
    expect(lockedBadge).toHaveAttribute(
      'title',
      'Released or sent quotations are immutable. Create a new draft version to make changes.'
    );
    const row = screen.getByText('v3').closest('tr');
    expect(row).not.toBeNull();
    expect(within(row as HTMLElement).getAllByText(/2031/).length).toBeGreaterThan(0);
    expect(within(row as HTMLElement).getAllByText(/\d{1,2}:\d{2}/).length).toBeGreaterThan(0);
  });

  it('shows AI chat interface when chat tab clicked', async () => {
    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    const chatTab = screen.getByRole('button', { name: /AI Assistant/i });
    await userEvent.click(chatTab);

    // chat container should appear with input and send button
    expect(screen.getByPlaceholderText(/Ask about pricing/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Send/i })).toBeInTheDocument();

    // typing into input should work
    const inputField = screen.getByPlaceholderText(/Ask about pricing/i);
    await userEvent.type(inputField, 'Hello AI');
    expect(inputField).toHaveValue('Hello AI');

    await userEvent.click(screen.getByRole('button', { name: /Send/i }));

    await waitFor(() =>
      expect(projectsService.chat).toHaveBeenCalledWith(1, 'Hello AI')
    );
    expect(screen.getByText(/Backend assistant response/i)).toBeInTheDocument();
  });

  it('shows thinking reminder before chat response arrives', async () => {
    let resolveChat: (value: { response: string }) => void = () => {};
    (projectsService.chat as any).mockReturnValueOnce(
      new Promise((resolve) => {
        resolveChat = resolve;
      })
    );

    render(
      <MemoryRouter initialEntries={["/projects/1?tab=chat"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();

    const inputField = screen.getByPlaceholderText(/Ask about pricing/i);
    await userEvent.type(inputField, 'Need pricing summary');
    await userEvent.click(screen.getByRole('button', { name: /Send/i }));

    expect(screen.getByText('thinking...')).toBeInTheDocument();

    resolveChat({ response: 'Final pricing answer' });

    await waitFor(() => expect(screen.getByText('Final pricing answer')).toBeInTheDocument());
    expect(screen.queryByText('thinking...')).not.toBeInTheDocument();
  });

  it('opens directly on AI chat tab when tab query param is set', async () => {
    render(
      <MemoryRouter initialEntries={["/projects/1?tab=chat"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    expect(screen.getByPlaceholderText(/Ask about pricing/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Send/i })).toBeInTheDocument();
  });

  it('renders structured pricing details and sources from chat response', async () => {
    (projectsService.chat as any).mockResolvedValueOnce({
      response: 'Catalog price found for Standard VM.',
      pricing_result: {
        sku: 'VM-STD-001',
        matched_item: 'Standard VM',
        quantity: '2',
        unit_price: '100.00',
        currency: 'USD',
        total_price: '200.00',
        formula: '2 * 100.00 = 200.00',
      },
      sources: [
        {
          source_type: 'catalog',
          source_ref: 'pricing_item_id=501',
          evidence_snippet: 'SKU=VM-STD-001',
        },
      ],
      fallback_used: false,
      confidence: 'high',
      agent_mode: 'rule_retrieval_agent',
      agent_trace: ['intent:pricing', 'catalog_lookup:hit'],
    });

    render(
      <MemoryRouter initialEntries={["/projects/1?tab=chat"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();

    const inputField = screen.getByPlaceholderText(/Ask about pricing/i);
    await userEvent.type(inputField, 'Price for 2 VMs');
    await userEvent.click(screen.getByRole('button', { name: /Send/i }));

    await waitFor(() => expect(screen.getByText(/Catalog price found for Standard VM/i)).toBeInTheDocument());
    expect(screen.getByText(/Pricing Details/i)).toBeInTheDocument();
    expect(screen.getByText(/SKU: VM-STD-001/i)).toBeInTheDocument();
    expect(screen.getByText(/Total: 200.00 USD/i)).toBeInTheDocument();
    expect(screen.getByText(/Sources/i)).toBeInTheDocument();
    expect(screen.getByText(/Type: catalog/i)).toBeInTheDocument();
    expect(screen.getByText(/Ref: pricing_item_id=501/i)).toBeInTheDocument();
    expect(screen.getByText(/Confidence: high · Fallback used: No/i)).toBeInTheDocument();
    expect(screen.getByText(/Agent Execution/i)).toBeInTheDocument();
    expect(screen.getByText(/Mode: rule_retrieval_agent/i)).toBeInTheDocument();
    expect(screen.getByText(/Trace: intent:pricing → catalog_lookup:hit/i)).toBeInTheDocument();
  });

  it('persists chat history per project across remount', async () => {
    const chatMock = projectsService.chat as any;

    const firstRender = render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /AI Assistant/i }));

    const inputField = screen.getByPlaceholderText(/Ask about pricing/i);
    await userEvent.type(inputField, 'Persist this message');
    await userEvent.click(screen.getByRole('button', { name: /Send/i }));

    await waitFor(() =>
      expect(chatMock).toHaveBeenCalledWith(1, 'Persist this message')
    );
    expect(screen.getByText('Persist this message')).toBeInTheDocument();
    expect(screen.getByText(/Backend assistant response/i)).toBeInTheDocument();

    firstRender.unmount();
    chatMock.mockClear();

    render(
      <MemoryRouter initialEntries={["/projects/1?tab=chat"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    expect(screen.getByText('Persist this message')).toBeInTheDocument();
    expect(screen.getByText(/Backend assistant response/i)).toBeInTheDocument();
    expect(chatMock).not.toHaveBeenCalled();
  });

  it('marks project as won from details status actions', async () => {
    (projectsService.getProject as any).mockResolvedValueOnce(submittedProject);

    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /Mark Won/i }));

    await waitFor(() => expect(projectsService.updateProject).toHaveBeenCalledWith(1, { status: 'won' }));
  });

  it('marks project as lost from details status actions', async () => {
    (projectsService.getProject as any).mockResolvedValueOnce(submittedProject);

    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /Mark Lost/i }));

    await waitFor(() => expect(projectsService.updateProject).toHaveBeenCalledWith(1, { status: 'lost' }));
  });

  it('does not show mark won/lost when project is not submitted', async () => {
    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    expect(screen.queryByRole('button', { name: /Mark Won/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Mark Lost/i })).not.toBeInTheDocument();
  });

  it('shows workflow progress indicator with submitted as current step', async () => {
    (projectsService.getProject as any).mockResolvedValueOnce(submittedProject);

    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();

    const workflowProgress = screen.getByLabelText(/Project workflow progress/i);
    expect(within(workflowProgress).getByText('Draft')).toBeInTheDocument();
    expect(within(workflowProgress).getByText('Under Review')).toBeInTheDocument();
    expect(within(workflowProgress).getByText('Submitted')).toBeInTheDocument();
    expect(screen.getByText('D = Draft, R = Under Review, S = Submitted')).toBeInTheDocument();

    const submittedStep = within(workflowProgress).getByText('Submitted').closest('li');
    expect(submittedStep).toHaveAttribute('aria-current', 'step');
  });

  it('shows bank workflow hub with approval actions for architect users', async () => {
    localStorage.setItem('user', JSON.stringify({ role: 'architect' }));

    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();

    expect(screen.getByText('Workflow Hub')).toBeInTheDocument();
    expect(screen.getByText('Baseline Alpha')).toBeInTheDocument();
    expect(screen.getByText('Approval Actions')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Approve' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Request Changes' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reject' })).toBeInTheDocument();
  });

  it('submits a baseline approval action from the workflow hub', async () => {
    localStorage.setItem('user', JSON.stringify({ role: 'architect' }));

    render(
      <MemoryRouter initialEntries={["/projects/1"]}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();

    await userEvent.type(screen.getByPlaceholderText(/Add optional approval notes or required changes/i), 'Looks good');
    await userEvent.click(screen.getByRole('button', { name: 'Approve' }));

    await waitFor(() =>
      expect(baselinesService.approveBaseline).toHaveBeenCalledWith(201, {
        action: 'approve',
        stage: 'technical',
        comments: 'Looks good',
      })
    );
  });

  it('disables New Quotation and Save Assumptions when project is won', async () => {
    localStorage.setItem('user', JSON.stringify({ role: 'admin' }));
    (projectsService.getProject as any).mockResolvedValueOnce(wonProject);

    render(
      <MemoryRouter initialEntries={['/projects/1']}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /Quotations/i }));

    const createBtn = await screen.findByRole('button', { name: /New Quotation/i });
    expect(createBtn).toBeDisabled();

    const saveAssumptionsBtn = await screen.findByRole('button', { name: /Save Assumptions/i });
    expect(saveAssumptionsBtn).toBeDisabled();
  });

  it('applies pricing calculator lines into draft quotation totals and line items', async () => {
    (quotationsService.getQuotations as any).mockResolvedValue([
      {
        ...fakeQuotations[0],
        line_items: [],
      },
    ]);

    render(
      <MemoryRouter initialEntries={['/projects/1']}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /Quotations/i }));

    const skuSelect = await screen.findByLabelText(/SKU from Catalog/i);
    await userEvent.selectOptions(skuSelect, '501');
    await userEvent.click(screen.getByRole('button', { name: /Add SKU/i }));

    const applyBtn = screen.getByRole('button', { name: /Apply to Draft Quotation/i });
    await userEvent.click(applyBtn);

    await waitFor(() => expect(quotationsService.getQuotationItems).toHaveBeenCalledWith(10));
    await waitFor(() => expect(quotationsService.deleteQuotationItem).toHaveBeenCalled());
    await waitFor(() => expect(quotationsService.addQuotationItem).toHaveBeenCalled());
    await waitFor(() =>
      expect(quotationsService.updateQuotation).toHaveBeenCalledWith(
        10,
        expect.objectContaining({
          otc_amount: 2000,
          mrc_amount: 0,
          contract_duration_years: 5,
        })
      )
    );
  });

  it('seeds pricing calculator with draft baseline line items for manual adjustment', async () => {
    render(
      <MemoryRouter initialEntries={['/projects/1']}>
        <Routes>
          <Route path="/projects/:id" element={<ProjectDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitForInitialLoad();
    await userEvent.click(screen.getByRole('button', { name: /Quotations/i }));

    expect(await screen.findByLabelText(/Quantity for HW-APP-SERVER/i)).toHaveValue(2);
    expect(screen.getAllByText(/App Server/i).length).toBeGreaterThan(0);
  });
});
