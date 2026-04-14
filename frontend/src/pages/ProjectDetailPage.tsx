import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate, useSearchParams, useLocation } from 'react-router-dom';
import { formatCurrency, formatDate, formatDateTime } from '../utils/format';
import { Quotation, ResourceSizingAssumptions } from '../types';
import { projectsService, quotationsService } from '../services/projects.service';
import { pricingService } from '../services/pricing.service';
import baselinesService from '../services/baselines.service';
import rfpService from '../services/rfp.service';
import vendorsService from '../services/vendors.service';
import { vendorService } from '../services/vendor.service';
import { useProjectDocuments } from '../hooks/useProjectDocuments';

type ChatPricingResult = {
  sku?: string;
  matchedItem?: string;
  quantity?: string;
  unitPrice?: string;
  currency?: string;
  totalPrice?: string;
  formula?: string;
};

type ChatSourceAttribution = {
  sourceType: string;
  sourceRef: string;
  evidenceSnippet?: string;
};

type ChatMessage = {
  role: 'assistant' | 'user';
  text: string;
  pricingResult?: ChatPricingResult;
  sources?: ChatSourceAttribution[];
  fallbackUsed?: boolean;
  confidence?: string;
  agentMode?: string;
  agentTrace?: string[];
};
type CalculatorLine = {
  pricing_item_id: number;
  sku: string;
  name: string;
  cost_type: 'hardware' | 'software' | 'cloud' | 'man_day';
  unit_price: number;
  quantity: string;
  charge_type: 'otc' | 'mrc';
};

const defaultChatMessages: ChatMessage[] = [
  {
    role: 'assistant',
    text: "Hello! I'm your RFP assistant. Upload project documents or ask me anything about this project — pricing, requirements, vendor comparison, or baseline estimation.",
  },
];

const getChatStorageKey = (projectId: number) => `project_chat_history_${projectId}`;

const loadChatMessages = (projectId: number): ChatMessage[] => {
  try {
    const raw = localStorage.getItem(getChatStorageKey(projectId));
    if (!raw) return defaultChatMessages;

    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return defaultChatMessages;

    const normalized = parsed
      .filter(
        (item): item is ChatMessage =>
          item &&
          (item.role === 'assistant' || item.role === 'user') &&
          typeof item.text === 'string'
      )
      .map((item) => ({
        role: item.role,
        text: item.text,
        pricingResult:
          item.pricingResult && typeof item.pricingResult === 'object'
            ? {
                sku: typeof item.pricingResult.sku === 'string' ? item.pricingResult.sku : undefined,
                matchedItem: typeof item.pricingResult.matchedItem === 'string' ? item.pricingResult.matchedItem : undefined,
                quantity: typeof item.pricingResult.quantity === 'string' ? item.pricingResult.quantity : undefined,
                unitPrice: typeof item.pricingResult.unitPrice === 'string' ? item.pricingResult.unitPrice : undefined,
                currency: typeof item.pricingResult.currency === 'string' ? item.pricingResult.currency : undefined,
                totalPrice: typeof item.pricingResult.totalPrice === 'string' ? item.pricingResult.totalPrice : undefined,
                formula: typeof item.pricingResult.formula === 'string' ? item.pricingResult.formula : undefined,
              }
            : undefined,
        sources: Array.isArray(item.sources)
          ? item.sources
              .filter((source): source is ChatSourceAttribution =>
                Boolean(source)
                && typeof source.sourceType === 'string'
                && typeof source.sourceRef === 'string'
              )
              .map((source) => ({
                sourceType: source.sourceType,
                sourceRef: source.sourceRef,
                evidenceSnippet:
                  typeof source.evidenceSnippet === 'string' ? source.evidenceSnippet : undefined,
              }))
          : undefined,
        fallbackUsed: typeof item.fallbackUsed === 'boolean' ? item.fallbackUsed : undefined,
        confidence: typeof item.confidence === 'string' ? item.confidence : undefined,
        agentMode: typeof item.agentMode === 'string' ? item.agentMode : undefined,
        agentTrace: Array.isArray(item.agentTrace)
          ? item.agentTrace.filter((step): step is string => typeof step === 'string')
          : undefined,
      }));

    return normalized.length > 0 ? normalized : defaultChatMessages;
  } catch {
    return defaultChatMessages;
  }
};

const defaultResourceSizingAssumptions: ResourceSizingAssumptions = {
  otc_per_card_factor: 1,
  mrc_per_transaction_factor: 1,
  source: 'default',
};

const resourceSizingPreviewFields: Array<{ key: keyof Omit<ResourceSizingAssumptions, 'source'>; label: string }> = [
  { key: 'otc_per_card_factor', label: 'OTC Factor ($/Card)' },
  { key: 'mrc_per_transaction_factor', label: 'MRC Factor ($/Transaction)' },
];

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const pid = parseInt(id || '1');
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();

  // Determine portal side from the URL first (fast, no async), confirmed by project.side once loaded.
  // Using the URL prevents a flash of bank-UI while the project record is loading.
  const isVendorPortalUrl = location.pathname.startsWith('/vendor');

  const resolveInitialTab = (): 'overview' | 'documents' | 'quotations' | 'chat' | 'estimate' | 'comparison' => {
    const tab = searchParams.get('tab');
    if (tab === 'documents' || tab === 'quotations' || tab === 'chat' || tab === 'estimate' || tab === 'comparison') {
      return tab;
    }
    return 'overview';
  };

  const [activeTab, setActiveTab] = useState<'overview' | 'documents' | 'quotations' | 'chat' | 'estimate' | 'comparison'>(resolveInitialTab);

  // real project data fetched from API
  const [project, setProject] = useState<any>(null);
  const [quotations, setQuotations] = useState<Quotation[]>([]);
  const [baselines, setBaselines] = useState<any[]>([]);
  const [rfpStatus, setRfpStatus] = useState<any>(null);
  const [selectedVendor, setSelectedVendor] = useState<any>(null);
  const [approvalBusy, setApprovalBusy] = useState<string | null>(null);
  const [approvalComment, setApprovalComment] = useState('');
  const [quotationsLoading, setQuotationsLoading] = useState(false);
  const [quotationsError, setQuotationsError] = useState<string | null>(null);
  const [creatingQuotation, setCreatingQuotation] = useState(false);
  const [editingQuotationId, setEditingQuotationId] = useState<number | null>(null);
  const [updatingQuotationId, setUpdatingQuotationId] = useState<number | null>(null);
  const [deletingQuotationId, setDeletingQuotationId] = useState<number | null>(null);
  const [expandedBreakdownQuotationId, setExpandedBreakdownQuotationId] = useState<number | null>(null);
  const [resourceSizingAssumptions, setResourceSizingAssumptions] = useState<ResourceSizingAssumptions>(defaultResourceSizingAssumptions);
  const [resourceSizingLoading, setResourceSizingLoading] = useState(false);
  const [resourceSizingSaving, setResourceSizingSaving] = useState(false);
  const [resourceSizingError, setResourceSizingError] = useState<string | null>(null);
  const [quotationEditForm, setQuotationEditForm] = useState({
    otc_amount: '0',
    mrc_amount: '0',
    contract_duration_years: '5',
    discount_percentage: '0',
    margin_percentage: '0',
  });
  const [actionError, setActionError] = useState<string | null>(null);
  const [isEditingProject, setIsEditingProject] = useState(false);
  const [savingProject, setSavingProject] = useState(false);
  const [changingStatus, setChangingStatus] = useState(false);
  const [editForm, setEditForm] = useState<{
    name: string;
    customer_name: string;
    region: string;
    opportunity_type: string;
    rfp_pricing_model: 'license' | 'managed_service';
    card_volume_forecast_5y: string;
    card_volume_forecast_10y: string;
    transaction_volume_forecast_5y: string;
    transaction_volume_forecast_10y: string;
    deadline: string;
  }>({
    name: '',
    customer_name: '',
    region: '',
    opportunity_type: '',
    rfp_pricing_model: 'managed_service',
    card_volume_forecast_5y: '0',
    card_volume_forecast_10y: '0',
    transaction_volume_forecast_5y: '0',
    transaction_volume_forecast_10y: '0',
    deadline: '',
  });
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [catalogItems, setCatalogItems] = useState<Array<{
    id: number;
    sku?: string;
    name: string;
    cost_type: 'hardware' | 'software' | 'cloud' | 'man_day';
    price: number;
  }>>([]);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [selectedCatalogItemId, setSelectedCatalogItemId] = useState<string>('');
  const [calculatorDurationYears, setCalculatorDurationYears] = useState('5');
  const [calculatorLines, setCalculatorLines] = useState<CalculatorLine[]>([]);
  const [seededCalculatorDraftId, setSeededCalculatorDraftId] = useState<number | null>(null);
  const [applyingCalculator, setApplyingCalculator] = useState(false);
  const [chatInput, setChatInput] = useState('');
  const [chatSending, setChatSending] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>(() => loadChatMessages(pid));
  const [thinkingDotsFrame, setThinkingDotsFrame] = useState(2);
  const chatScrollRef = useRef<HTMLDivElement | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const currentUser = (() => {
    try {
      return JSON.parse(localStorage.getItem('user') || 'null');
    } catch {
      return null;
    }
  })();
  const isAdmin = currentUser?.role === 'admin';
  const isArchitect = currentUser?.role === 'architect';
  const isExecutive = currentUser?.role === 'bank_executive';
  const isBankAdmin = currentUser?.role === 'bank_admin'; // Full-workflow demo role
  // URL is the authoritative source — project.side confirms once loaded.
  // This prevents a flash of bank-UI while the project record is in-flight.
  const isVendorSide = isVendorPortalUrl || project?.side === 'vendor';
  const projectBasePath = isVendorSide ? '/vendor/projects' : '/bank/projects';

  const {
    documents,
    uploading,
    error: documentsError,
    upload,
    refresh,
    polling,
  } = useProjectDocuments(project ? project.id : null, activeTab === 'documents', activeTab === 'documents');

  const fetchQuotations = async () => {
    if (!project) return;
    try {
      setQuotationsLoading(true);
      const data = await quotationsService.getQuotations(project.id);
      setQuotations(data);
      setQuotationsError(null);
    } catch (err) {
      setQuotationsError('Failed to load quotations');
      setQuotations([]);
    } finally {
      setQuotationsLoading(false);
    }
  };

  const fetchWorkflowHubData = async (projectId: number) => {
    const [baselinesResult, rfpStatusResult, selectedVendorResult] = await Promise.allSettled([
      baselinesService.getProjectBaselines(projectId),
      rfpService.getProjectStatus(projectId),
      vendorsService.getSelectedVendor(projectId),
    ]);

    setBaselines(baselinesResult.status === 'fulfilled' ? baselinesResult.value : []);
    setRfpStatus(rfpStatusResult.status === 'fulfilled' ? rfpStatusResult.value : null);
    setSelectedVendor(selectedVendorResult.status === 'fulfilled' ? selectedVendorResult.value : null);
  };

  // load project info once
  useEffect(() => {
    const loadProject = isVendorPortalUrl
      ? vendorService.getProject(pid)
      : projectsService.getProject(pid);

    loadProject
      .then(async (loadedProject) => {
        setProject(loadedProject);
        // Only fetch bank-side workflow data (baselines, RFP status, vendor selection)
        // for bank portal projects — vendor copies don't have these records.
        if (!isVendorPortalUrl) {
          await fetchWorkflowHubData(loadedProject.id);
        }
      })
      .catch((err) => {
        console.error('Failed to load project:', err);
        setProject(null);
      });
  }, [pid]);

  useEffect(() => {
    setActiveTab(resolveInitialTab());
  }, [searchParams]);

  useEffect(() => {
    setChatMessages(loadChatMessages(pid));
    setChatInput('');
    setChatError(null);
    setChatSending(false);
  }, [pid]);

  useEffect(() => {
    try {
      localStorage.setItem(getChatStorageKey(pid), JSON.stringify(chatMessages));
    } catch {
      // noop for environments where storage is unavailable/quota-limited
    }
  }, [pid, chatMessages]);

  useEffect(() => {
    if (!chatSending) return;

    setThinkingDotsFrame(2);
    const intervalId = window.setInterval(() => {
      setThinkingDotsFrame((prev) => (prev + 1) % 3);
    }, 350);

    return () => window.clearInterval(intervalId);
  }, [chatSending]);

  useEffect(() => {
    if (activeTab !== 'chat') return;

    const rafId = window.requestAnimationFrame(() => {
      const container = chatScrollRef.current;
      if (container) {
        container.scrollTop = container.scrollHeight;
      }
      chatEndRef.current?.scrollIntoView({ block: 'end' });
    });

    return () => window.cancelAnimationFrame(rafId);
  }, [activeTab, chatMessages, chatSending]);

  useEffect(() => {
    if (project && activeTab === 'quotations' && isVendorSide) {
      fetchQuotations();
    }
  }, [project, activeTab, isVendorSide]);

  useEffect(() => {
    if (activeTab !== 'quotations' || !isVendorSide) return;

    const loadCatalogItems = async () => {
      try {
        setCatalogLoading(true);
        const items = await pricingService.getPricingItems(undefined, undefined, true);
        setCatalogItems(items);
        setCatalogError(null);
      } catch {
        setCatalogError('Failed to load catalog SKUs for calculator.');
        setCatalogItems([]);
      } finally {
        setCatalogLoading(false);
      }
    };

    loadCatalogItems();
  }, [activeTab]);

  useEffect(() => {
    if (activeTab !== 'quotations' || !isVendorSide) {
      return;
    }

    const loadResourceSizingAssumptions = async () => {
      try {
        setResourceSizingLoading(true);
        const assumptions = await quotationsService.getResourceSizingAssumptions();
        setResourceSizingAssumptions(assumptions);
        setResourceSizingError(null);
      } catch {
        setResourceSizingError('Failed to load resource sizing assumptions.');
      } finally {
        setResourceSizingLoading(false);
      }
    };

    loadResourceSizingAssumptions();
  }, [activeTab]);

  useEffect(() => {
    if (!project) return;
    setEditForm({
      name: project.name || '',
      customer_name: project.customer_name || '',
      region: project.region || '',
      opportunity_type: project.opportunity_type || '',
      rfp_pricing_model: project.rfp_pricing_model || 'managed_service',
      card_volume_forecast_5y: formatPricingInteger(project.card_volume_forecast_5y ?? 0),
      card_volume_forecast_10y: formatPricingInteger(project.card_volume_forecast_10y ?? 0),
      transaction_volume_forecast_5y: formatPricingInteger(project.transaction_volume_forecast_5y ?? 0),
      transaction_volume_forecast_10y: formatPricingInteger(project.transaction_volume_forecast_10y ?? 0),
      deadline: project.deadline || '',
    });
  }, [project]);

  useEffect(() => {
    const draftQuotation = quotations.find((quote) => quote.status === 'draft');
    if (draftQuotation?.contract_duration_years) {
      setCalculatorDurationYears(String(draftQuotation.contract_duration_years));
    }
  }, [quotations]);

  useEffect(() => {
    if (activeTab !== 'quotations') return;

    const draftQuotation = quotations.find((quote) => quote.status === 'draft');
    if (!draftQuotation) {
      setSeededCalculatorDraftId(null);
      return;
    }

    if (seededCalculatorDraftId === draftQuotation.id || calculatorLines.length > 0) {
      return;
    }

    const catalogBySku = new Map(
      catalogItems
        .filter((item) => item.sku)
        .map((item) => [String(item.sku).toUpperCase(), item.id])
    );

    const seededLines = (draftQuotation.line_items || [])
      .map((item) => {
        const resolvedPricingItemId =
          item.pricing_item_id
          ?? (item.sku ? catalogBySku.get(String(item.sku).toUpperCase()) : undefined);

        if (!resolvedPricingItemId) {
          return null;
        }

        return {
          pricing_item_id: resolvedPricingItemId,
          sku: item.sku || `SKU-${resolvedPricingItemId}`,
          name: item.name,
          cost_type: item.cost_type,
          unit_price: Number(item.unit_price || 0),
          quantity: String(Math.max(Number(item.quantity || 0), 1)),
          charge_type: item.cost_type === 'cloud' ? 'mrc' : 'otc',
        } as CalculatorLine;
      })
      .filter((line): line is CalculatorLine => Boolean(line));

    if (!seededLines.length) {
      setSeededCalculatorDraftId(draftQuotation.id);
      return;
    }

    setCalculatorLines(seededLines);
    if (draftQuotation.contract_duration_years) {
      setCalculatorDurationYears(String(draftQuotation.contract_duration_years));
    }
    setSeededCalculatorDraftId(draftQuotation.id);
  }, [activeTab, quotations, catalogItems, calculatorLines.length, seededCalculatorDraftId]);

  if (!project) {
    return <div className="p-8">Loading project…</div>;
  }

  const statusTransitions: Record<string, string[]> = {
    draft: ['under_review'],
    under_review: ['submitted'],
    submitted: ['won', 'lost'],
    won: [],
    lost: [],
  };
  const statusActionLabel: Record<string, string> = {
    under_review: 'Send to Review',
    submitted: 'Submit Proposal',
    won: 'Mark Won',
    lost: 'Mark Lost',
  };
  const statusDisplayLabel: Record<string, string> = {
    draft: 'Draft',
    under_review: isVendorSide ? 'Under Review' : 'Pending Approval',
    submitted: isVendorSide ? 'Submitted' : 'Bids Received',
    won: 'Won',
    lost: 'Lost',
  };
  const workflowProgressStatuses: Array<'draft' | 'under_review' | 'submitted'> = ['draft', 'under_review', 'submitted'];
  const normalizedWorkflowStatus = project.status === 'won' || project.status === 'lost' ? 'submitted' : project.status;
  const currentWorkflowIndex = workflowProgressStatuses.indexOf(normalizedWorkflowStatus as 'draft' | 'under_review' | 'submitted');
  const projectOutcome = project.status === 'won' || project.status === 'lost' ? project.status : null;
  const isTerminalProjectOutcome = project.status === 'won' || project.status === 'lost';
  const nextStatuses = statusTransitions[project.status] || [];
  const workflowStatuses = nextStatuses.filter((status) => status !== 'won' && status !== 'lost');
  const canMarkOutcome = project.status === 'submitted';
  // Bank-side project is editable while in draft or under_review (approval in progress).
  // Once the RFP is published or project reaches a terminal state, editing is locked.
  const rfpAlreadyPublished = !isVendorSide && rfpStatus?.rfp_status === 'published';
  const isDraftProject = (project.status === 'draft' || (!isVendorSide && project.status === 'under_review')) && !rfpAlreadyPublished;
  const latestQuotation = quotations.length > 0 ? quotations[quotations.length - 1] : null;
  const latestBaseline = baselines.length > 0 ? baselines[0] : null;
  const approvedBaseline = baselines.find((baseline) => baseline.approval_stage === 'approved' || baseline.approval_status === 'approved') || null;
  // Once RFP is published the approval workflow is complete — suppress stale pending baselines
  // so the Baseline Approval card doesn't show lingering test/draft baselines as "needs action".
  const pendingBaseline = rfpAlreadyPublished
    ? null
    : (baselines.find((baseline) => baseline.approval_status === 'pending') || null);
  const pendingApprovalStage: 'technical' | 'executive' = pendingBaseline?.approval_stage === 'executive' ? 'executive' : 'technical';
  const canApproveTechnical = !!pendingBaseline && pendingApprovalStage === 'technical' && (isArchitect || isAdmin || isBankAdmin);
  const canApproveExecutive = !!pendingBaseline && pendingApprovalStage === 'executive' && (isExecutive || isAdmin || isBankAdmin);
  const workflowHubStages = [
    { key: 'project_created', label: 'Created', done: true, current: !latestBaseline },
    { key: 'estimation', label: 'Estimation', done: !!latestBaseline, current: !!latestBaseline && !approvedBaseline },
    { key: 'approval', label: 'Approval', done: !!approvedBaseline, current: !!pendingBaseline },
    { key: 'rfp_published', label: 'RFP Published', done: rfpStatus?.rfp_status === 'published', current: !!approvedBaseline && rfpStatus?.rfp_status !== 'published' },
    { key: 'vendor_selected', label: 'Vendor Selected', done: !!selectedVendor?.selected, current: rfpStatus?.rfp_status === 'published' && !selectedVendor?.selected },
  ];

  const handleEditProject = async () => {
    if (!isDraftProject || !isEditingProject) return;

    const payload = {
      name: editForm.name.trim(),
      customer_name: editForm.customer_name.trim(),
      region: editForm.region.trim() || undefined,
      opportunity_type: editForm.opportunity_type.trim() || undefined,
      rfp_pricing_model: editForm.rfp_pricing_model,
      card_volume_forecast_5y: parseIntegerInput(editForm.card_volume_forecast_5y) || 0,
      card_volume_forecast_10y: parseIntegerInput(editForm.card_volume_forecast_10y) || 0,
      transaction_volume_forecast_5y: parseIntegerInput(editForm.transaction_volume_forecast_5y) || 0,
      transaction_volume_forecast_10y: parseIntegerInput(editForm.transaction_volume_forecast_10y) || 0,
      deadline: editForm.deadline || undefined,
    };

    if (!payload.name || !payload.customer_name) {
      setActionError('Project name and customer name are required.');
      return;
    }

    try {
      setSavingProject(true);
      const updated = await projectsService.updateProject(project.id, payload);
      setProject(updated);
      setIsEditingProject(false);
      setActionError(null);
    } catch {
      setActionError('Failed to update project.');
    } finally {
      setSavingProject(false);
    }
  };

  const handleDeleteProject = async () => {
    if (!isDraftProject) return;

    const confirmed = window.confirm('Delete this draft project? This cannot be undone.');
    if (!confirmed) return;

    try {
      await projectsService.deleteProject(project.id);
      navigate(projectBasePath);
    } catch {
      setActionError('Failed to delete project.');
    }
  };

  const handleTransitionStatus = async (nextStatus: string) => {
    try {
      setChangingStatus(true);

      if (project.status === nextStatus) {
        return;
      }

      const updated = await projectsService.updateProject(project.id, { status: nextStatus });
      setProject(updated);

      setActionError(null);
    } catch {
      setActionError('Failed to update project status.');
    } finally {
      setChangingStatus(false);
    }
  };

  const handleBaselineApprovalAction = async (
    baselineId: number,
    action: 'approve' | 'reject' | 'request_changes',
    stage: 'technical' | 'executive'
  ) => {
    try {
      setApprovalBusy(`${baselineId}:${action}`);
      setActionError(null);

      if (action === 'approve') {
        await baselinesService.approveBaseline(baselineId, {
          action,
          stage,
          comments: approvalComment || undefined,
        });
      } else if (action === 'reject') {
        await baselinesService.rejectBaseline(baselineId, {
          action,
          stage,
          reason: approvalComment || 'Rejected from project detail page',
          comments: approvalComment || undefined,
        });
      } else {
        await baselinesService.requestChanges(baselineId, {
          action,
          stage,
          changes: approvalComment || 'Please review and update this baseline.',
          comments: approvalComment || undefined,
        });
      }

      await fetchWorkflowHubData(project.id);
      setApprovalComment('');
    } catch (error: any) {
      setActionError(error?.response?.data?.detail || 'Failed to update baseline approval.');
    } finally {
      setApprovalBusy(null);
    }
  };

  const createQuotation = async () => {
    if (!project) return;
    if (isTerminalProjectOutcome) {
      setQuotationsError('New quotations are disabled for projects marked as won or lost.');
      return;
    }
    try {
      setCreatingQuotation(true);
      await quotationsService.createQuotation({ project_id: project.id, currency: 'USD' });
      await fetchQuotations();
      setQuotationsError(null);
      setActiveTab('quotations');
    } catch (error) {
      const detail = (error as any)?.response?.data?.detail;
      setQuotationsError(detail || 'Failed to create quotation');
      setActiveTab('quotations');
    } finally {
      setCreatingQuotation(false);
    }
  };

  const beginEditQuotation = (quote: Quotation) => {
    if (quote.status !== 'draft') return;
    setEditingQuotationId(quote.id);
    setQuotationEditForm({
      otc_amount: formatPricingInteger(quote.otc_amount ?? 0),
      mrc_amount: formatPricingInteger(quote.mrc_amount ?? 0),
      contract_duration_years: String(quote.contract_duration_years ?? 5),
      discount_percentage: String(quote.discount_percentage ?? 0),
      margin_percentage: String(quote.margin_percentage ?? 0),
    });
    setQuotationsError(null);
  };

  const saveQuotationEdit = async (quotationId: number) => {
    const otc = parseIntegerInput(quotationEditForm.otc_amount);
    const mrc = parseIntegerInput(quotationEditForm.mrc_amount);
    const duration = parseIntegerInput(quotationEditForm.contract_duration_years);
    const discount = Number(quotationEditForm.discount_percentage);
    const margin = Number(quotationEditForm.margin_percentage);

    if (Number.isNaN(otc) || otc < 0 || !Number.isInteger(otc)) {
      setQuotationsError('OTC must be a non-negative integer.');
      return;
    }

    if (Number.isNaN(mrc) || mrc < 0 || !Number.isInteger(mrc)) {
      setQuotationsError('MRC must be a non-negative integer.');
      return;
    }

    if (!Number.isInteger(duration) || duration < 1) {
      setQuotationsError('Contract duration must be an integer year value of at least 1.');
      return;
    }

    if (Number.isNaN(discount) || discount < 0 || discount > 100) {
      setQuotationsError('Discount must be a number between 0 and 100.');
      return;
    }

    if (Number.isNaN(margin) || margin < 0 || margin > 100) {
      setQuotationsError('Margin must be a number between 0 and 100.');
      return;
    }

    try {
      setUpdatingQuotationId(quotationId);
      await quotationsService.updateQuotation(quotationId, {
        otc_amount: otc,
        mrc_amount: mrc,
        contract_duration_years: duration,
        discount_percentage: discount,
        margin_percentage: margin,
      });
      setEditingQuotationId(null);
      await fetchQuotations();
      setQuotationsError(null);
    } catch (error) {
      const detail = (error as any)?.response?.data?.detail;
      setQuotationsError(detail || 'Failed to update quotation');
    } finally {
      setUpdatingQuotationId(null);
    }
  };

  const releaseQuotation = async (quotationId: number) => {
    try {
      setUpdatingQuotationId(quotationId);
      await quotationsService.updateQuotation(quotationId, { status: 'approved' });
      setEditingQuotationId(null);
      await fetchQuotations();
      setQuotationsError(null);
    } catch (error) {
      const detail = (error as any)?.response?.data?.detail;
      setQuotationsError(detail || 'Failed to release quotation');
    } finally {
      setUpdatingQuotationId(null);
    }
  };

  const sendQuotation = async (quotationId: number) => {
    const confirmed = window.confirm('Send this approved quotation to customer? You will not be able to modify it after sending.');
    if (!confirmed) return;

    try {
      setUpdatingQuotationId(quotationId);
      await quotationsService.updateQuotation(quotationId, { status: 'sent' });
      setEditingQuotationId(null);
      await fetchQuotations();
      setQuotationsError(null);
    } catch (error) {
      const detail = (error as any)?.response?.data?.detail;
      setQuotationsError(detail || 'Failed to send quotation');
    } finally {
      setUpdatingQuotationId(null);
    }
  };

  const deleteDraftQuotation = async (quotationId: number) => {
    const confirmed = window.confirm('Delete this draft quotation? This cannot be undone.');
    if (!confirmed) return;

    try {
      setDeletingQuotationId(quotationId);
      await quotationsService.deleteQuotation(quotationId);
      if (editingQuotationId === quotationId) {
        setEditingQuotationId(null);
      }
      await fetchQuotations();
      setQuotationsError(null);
    } catch (error) {
      const detail = (error as any)?.response?.data?.detail;
      setQuotationsError(detail || 'Failed to delete quotation');
    } finally {
      setDeletingQuotationId(null);
    }
  };

  const sendChat = async () => {
    const trimmed = chatInput.trim();
    if (!trimmed || !project || chatSending) return;

    setChatError(null);
    setChatInput('');
    setChatSending(true);

    setChatMessages((prev) => [
      ...prev,
      { role: 'user', text: trimmed },
      { role: 'assistant', text: 'thinking...' },
    ]);

    try {
      const result = await projectsService.chat(project.id, trimmed);
      const responseText = result?.response?.trim() || 'No response received from AI assistant.';
      setChatMessages((prev) => {
        const updated = [...prev];
        let thinkingIndex = -1;
        for (let i = updated.length - 1; i >= 0; i -= 1) {
          if (updated[i].role === 'assistant' && updated[i].text === 'thinking...') {
            thinkingIndex = i;
            break;
          }
        }

        const assistantMessage: ChatMessage = {
          role: 'assistant',
          text: responseText,
          pricingResult: result?.pricing_result
            ? {
                sku: result.pricing_result.sku ?? undefined,
                matchedItem: result.pricing_result.matched_item ?? undefined,
                quantity: result.pricing_result.quantity ?? undefined,
                unitPrice: result.pricing_result.unit_price ?? undefined,
                currency: result.pricing_result.currency ?? undefined,
                totalPrice: result.pricing_result.total_price ?? undefined,
                formula: result.pricing_result.formula ?? undefined,
              }
            : undefined,
          sources: Array.isArray(result?.sources)
            ? result.sources.map((source) => ({
                sourceType: source.source_type,
                sourceRef: source.source_ref,
                evidenceSnippet: source.evidence_snippet ?? undefined,
              }))
            : undefined,
          fallbackUsed: typeof result?.fallback_used === 'boolean' ? result.fallback_used : undefined,
          confidence: result?.confidence ?? undefined,
          agentMode: result?.agent_mode ?? undefined,
          agentTrace: Array.isArray(result?.agent_trace)
            ? result.agent_trace.filter((step): step is string => typeof step === 'string')
            : undefined,
        };

        if (thinkingIndex >= 0) {
          updated[thinkingIndex] = assistantMessage;
          return updated;
        }

        return [...updated, assistantMessage];
      });
    } catch (error) {
      const detail = (error as any)?.response?.data?.detail;
      const errorText = detail || 'Unable to get AI response right now.';
      setChatError(errorText);
      setChatMessages((prev) => {
        const updated = [...prev];
        let thinkingIndex = -1;
        for (let i = updated.length - 1; i >= 0; i -= 1) {
          if (updated[i].role === 'assistant' && updated[i].text === 'thinking...') {
            thinkingIndex = i;
            break;
          }
        }

        const errorMessage: ChatMessage = {
          role: 'assistant',
          text: `AI assistant unavailable: ${errorText}`,
        };

        if (thinkingIndex >= 0) {
          updated[thinkingIndex] = errorMessage;
          return updated;
        }

        return [...updated, errorMessage];
      });
    } finally {
      setChatSending(false);
    }
  };

  const getBaselineSourceLabel = (source?: string) =>
    (source || 'manual').replace(/_/g, ' ');

  const getBaselineRationaleSummary = (quote: Quotation) => {
    const source = quote.baseline_source || 'manual';
    const sampleSize = quote.baseline_sample_size || 0;
    const modelLabel = (project.rfp_pricing_model || 'managed_service').replace(/_/g, ' ');

    if (source === 'forecast_catalog') {
      return `Generated ${sampleSize} resource line items from forecast-driven sizing and active catalog unit prices.`;
    }

    if (source === 'historical_weighted') {
      return `Matched ${sampleSize} released quotations using ${modelLabel} model and nearest forecast scale.`;
    }

    if (source === 'manual') {
      return 'No historical benchmark applied, so OTC and MRC are user-defined.';
    }

    return `Baseline derived from ${getBaselineSourceLabel(source)} source.`;
  };

  const formatPricingInteger = (value: number | string | null | undefined) => {
    const numeric = Number(value ?? 0);
    const rounded = Number.isFinite(numeric) ? Math.round(numeric) : 0;
    return rounded.toLocaleString('en-US');
  };

  const normalizeIntegerInput = (value: string) => {
    const digitsOnly = value.replace(/[^\d]/g, '');
    if (!digitsOnly) return '';
    return Number(digitsOnly).toLocaleString('en-US');
  };

  const parseIntegerInput = (value: string) => {
    const normalized = value.replace(/,/g, '').trim();
    if (!normalized) return Number.NaN;
    return Number(normalized);
  };

  const isManDayLineItem = (item: NonNullable<Quotation['line_items']>[number]) => {
    const text = `${item.name || ''} ${item.description || ''} ${item.category || ''}`.toLowerCase();
    return /(man\s*-?\s*days?|\bmd\b)/.test(text);
  };

  const getResourceTypeFromSku = (item: NonNullable<Quotation['line_items']>[number]) => {
    const sku = String(item.sku || '').toUpperCase();
    if (sku.startsWith('HW-')) return 'Hardware';
    if (sku.startsWith('SW-')) return 'Software';
    if (sku.startsWith('CL-')) return 'Cloud';
    if (sku.startsWith('MD-') || sku.includes('-MD')) return 'Man Day';

    const costType = String(item.cost_type || '').toLowerCase();
    if (costType === 'hardware') return 'Hardware';
    if (costType === 'cloud') return 'Cloud';
    if (costType === 'man_day') return 'Man Day';
    return 'Software';
  };

  const getLineItemsBreakdownTotal = (quote: Quotation) =>
    (quote.line_items || []).reduce((sum, item) => sum + Number(item.line_total || 0), 0);

  const getBreakdownGroups = (quote: Quotation) => {
    const groups = {
      hardware: [] as NonNullable<Quotation['line_items']>[number][],
      software: [] as NonNullable<Quotation['line_items']>[number][],
      cloud: [] as NonNullable<Quotation['line_items']>[number][],
      md: [] as NonNullable<Quotation['line_items']>[number][],
    };

    (quote.line_items || []).forEach((item) => {
      const resourceType = getResourceTypeFromSku(item);
      if (resourceType === 'Hardware') {
        groups.hardware.push(item);
      } else if (resourceType === 'Cloud') {
        groups.cloud.push(item);
      } else if (resourceType === 'Man Day') {
        groups.md.push(item);
      } else {
        groups.software.push(item);
      }
    });

    const bySkuThenName = (
      a: NonNullable<Quotation['line_items']>[number],
      b: NonNullable<Quotation['line_items']>[number]
    ) => {
      const skuA = String(a.sku || '').toUpperCase();
      const skuB = String(b.sku || '').toUpperCase();
      if (skuA !== skuB) {
        return skuA.localeCompare(skuB);
      }

      const nameA = String(a.name || '').toUpperCase();
      const nameB = String(b.name || '').toUpperCase();
      return nameA.localeCompare(nameB);
    };

    groups.hardware.sort(bySkuThenName);
    groups.software.sort(bySkuThenName);
    groups.cloud.sort(bySkuThenName);
    groups.md.sort(bySkuThenName);

    return groups;
  };

  const getPricingBreakdown = (quote: Quotation) => {
    return (quote.line_items || []).reduce(
      (acc, item) => {
        const total = Number(item.line_total || 0);
        const costType = String(item.cost_type || '').toLowerCase();

        if (costType === 'man_day') {
          acc.md += total;
          return acc;
        }

        if (isManDayLineItem(item)) {
          acc.md += total;
          return acc;
        }

        if (costType === 'hardware') {
          acc.hardware += total;
        } else if (costType === 'cloud') {
          acc.cloud += total;
        } else {
          acc.software += total;
        }

        return acc;
      },
      {
        hardware: 0,
        software: 0,
        cloud: 0,
        md: 0,
      }
    );
  };

  const updateResourceSizingField = (field: keyof Omit<ResourceSizingAssumptions, 'source'>, value: string) => {
    setResourceSizingAssumptions((prev) => ({
      ...prev,
      [field]: Number(value) || 0,
    }));
  };

  const saveResourceSizingAssumptions = async () => {
    if (isTerminalProjectOutcome) {
      setResourceSizingError('Save Assumptions is disabled for projects marked as won or lost.');
      return;
    }

    const payload = {
      otc_per_card_factor: Number(resourceSizingAssumptions.otc_per_card_factor),
      mrc_per_transaction_factor: Number(resourceSizingAssumptions.mrc_per_transaction_factor),
    };

    const invalidField = Object.values(payload).some((value) => Number.isNaN(value) || value <= 0);
    if (invalidField) {
      setResourceSizingError('All sizing assumptions must be numeric values greater than 0.');
      return;
    }

    try {
      setResourceSizingSaving(true);
      const updated = await quotationsService.updateResourceSizingAssumptions(payload);
      setResourceSizingAssumptions(updated);
      setResourceSizingError(null);
    } catch (error) {
      const detail = (error as any)?.response?.data?.detail;
      setResourceSizingError(detail || 'Failed to update resource sizing assumptions.');
    } finally {
      setResourceSizingSaving(false);
    }
  };

  const addCalculatorLine = () => {
    if (!selectedCatalogItemId) return;
    const selectedItem = catalogItems.find((item) => item.id === Number(selectedCatalogItemId));
    if (!selectedItem) return;

    setCalculatorLines((prev) => {
      const existing = prev.find((line) => line.pricing_item_id === selectedItem.id);
      if (existing) {
        return prev.map((line) =>
          line.pricing_item_id === selectedItem.id
            ? { ...line, quantity: String((Number(line.quantity) || 0) + 1) }
            : line
        );
      }

      return [
        ...prev,
        {
          pricing_item_id: selectedItem.id,
          sku: selectedItem.sku || `SKU-${selectedItem.id}`,
          name: selectedItem.name,
          cost_type: selectedItem.cost_type,
          unit_price: Number(selectedItem.price || 0),
          quantity: '1',
          charge_type: selectedItem.cost_type === 'cloud' ? 'mrc' : 'otc',
        },
      ];
    });
    setSelectedCatalogItemId('');
  };

  const removeCalculatorLine = (pricingItemId: number) => {
    setCalculatorLines((prev) => prev.filter((line) => line.pricing_item_id !== pricingItemId));
  };

  const updateCalculatorLine = (pricingItemId: number, patch: Partial<CalculatorLine>) => {
    setCalculatorLines((prev) =>
      prev.map((line) => (line.pricing_item_id === pricingItemId ? { ...line, ...patch } : line))
    );
  };

  const normalizedCalculatorLines = calculatorLines
    .map((line) => ({
      ...line,
      quantityNumber: Number(line.quantity || 0),
    }))
    .filter((line) => Number.isFinite(line.quantityNumber) && line.quantityNumber > 0);

  const calculatorOtc = normalizedCalculatorLines
    .filter((line) => line.charge_type === 'otc')
    .reduce((sum, line) => sum + line.unit_price * line.quantityNumber, 0);
  const calculatorMrc = normalizedCalculatorLines
    .filter((line) => line.charge_type === 'mrc')
    .reduce((sum, line) => sum + line.unit_price * line.quantityNumber, 0);
  const calculatorDuration = Math.max(Number(calculatorDurationYears || 0), 1);
  const calculatorSystemGenerated = calculatorOtc + (calculatorMrc * 12 * calculatorDuration);

  const applyCalculatorToDraftQuotation = async () => {
    if (!project) return;
    if (isTerminalProjectOutcome) {
      setQuotationsError('Pricing Calculator is disabled for projects marked as won or lost.');
      return;
    }
    if (!normalizedCalculatorLines.length) {
      setQuotationsError('Add at least one SKU with quantity before applying calculator.');
      return;
    }

    try {
      setApplyingCalculator(true);
      setQuotationsError(null);

      let draftQuotation = quotations.find((quote) => quote.status === 'draft');
      if (!draftQuotation) {
        await quotationsService.createQuotation({ project_id: project.id, currency: 'USD' });
        const refreshed = await quotationsService.getQuotations(project.id);
        setQuotations(refreshed);
        draftQuotation = refreshed.find((quote) => quote.status === 'draft');
      }

      if (!draftQuotation) {
        throw new Error('No draft quotation available.');
      }

      const existingItems = await quotationsService.getQuotationItems(draftQuotation.id);
      for (const item of existingItems) {
        await quotationsService.deleteQuotationItem(draftQuotation.id, item.id);
      }

      for (const line of normalizedCalculatorLines) {
        // Validate data before sending
        const quantity = Number(line.quantityNumber);
        const unitPrice = Number(line.unit_price);
        
        if (!Number.isFinite(quantity) || quantity <= 0) {
          console.error('Invalid quantity:', line.quantityNumber);
          continue;
        }
        if (!Number.isFinite(unitPrice) || unitPrice < 0) {
          console.error('Invalid unit_price:', line.unit_price);
          continue;
        }
        
        const itemData: any = {
          pricing_item_id: line.pricing_item_id,
          name: line.name,
          quantity: String(quantity),
          unit_price: String(unitPrice),
          cost_type: line.cost_type,
        };
        console.log('Adding quotation item:', itemData);
        await quotationsService.addQuotationItem(draftQuotation.id, itemData);
      }

      await quotationsService.updateQuotation(draftQuotation.id, {
        otc_amount: Math.round(calculatorOtc),
        mrc_amount: Math.round(calculatorMrc),
        contract_duration_years: calculatorDuration,
      });

      await fetchQuotations();
      setQuotationsError(null);
    } catch (error) {
      console.error('Error applying calculator:', error);
      const errorDetail = (error as any)?.response?.data?.detail;
      
      // Handle validation error array from backend
      let errorMessage = 'Failed to apply pricing calculator to quotation.';
      if (Array.isArray(errorDetail)) {
        // Log each validation error
        errorDetail.forEach((err: any, idx: number) => {
          console.error(`Validation error ${idx + 1}:`, err);
        });
        errorMessage = errorDetail.map((e: any) => {
          const loc = e.loc ? e.loc.join('.') : 'unknown';
          return `${loc}: ${e.msg}`;
        }).join('; ');
      } else if (typeof errorDetail === 'string') {
        errorMessage = errorDetail;
      }
      
      console.error('Error detail:', errorDetail);
      console.error('Error message:', errorMessage);
      setQuotationsError(errorMessage);
    } finally {
      setApplyingCalculator(false);
    }
  };

  return (
    <div className="p-6 lg:p-8 bg-gray-50 min-h-full">
      {/* Header */}
      <div className="mb-6 rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">
        <button
          onClick={() => navigate(`${projectBasePath}`)}
          className="text-sm text-gray-600 hover:text-gray-900 mb-4 flex items-center gap-1 transition-colors"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
          </svg>
          Back to Projects
        </button>

        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3">
              <span className="text-sm font-mono text-gray-600 bg-gray-100 px-2 py-1 rounded">
                {project.project_code || '-'}
              </span>
            </div>
            <h1 className="text-2xl lg:text-3xl font-bold tracking-tight text-gray-900 mt-2">{project.name}</h1>
            <div className="mt-2 flex items-center gap-4 text-sm text-gray-600">
              <span>{project.customer_name}</span>
              <span>•</span>
              <span>{project.region}</span>
              <span>•</span>
              <span>{project.opportunity_type}</span>
            </div>
          </div>
          <div className="flex gap-2">
            {/* Bank-side project management: Edit + Delete — never shown to vendors */}
            {isDraftProject && !isVendorSide && (
              <>
                <button
                  onClick={() => {
                    setActionError(null);
                    setIsEditingProject((prev) => !prev);
                    setActiveTab('overview');
                  }}
                  className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 transition-colors text-sm"
                >
                  {isEditingProject ? 'Cancel Edit' : 'Edit'}
                </button>
                <button
                  onClick={handleDeleteProject}
                  className="px-4 py-2 border border-red-300 text-red-700 rounded-lg hover:bg-red-50 transition-colors text-sm"
                >
                  Delete
                </button>
              </>
            )}
            {/* Vendor-side actions */}
            {isVendorSide && (
              <button
                onClick={() => setActiveTab('quotations')}
                className="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors flex items-center gap-2"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                My Quotation
              </button>
            )}
          </div>
        </div>

        {/* ── Bank-side 6-step Workflow Stepper ───────────────────────────── */}
        {!isVendorSide && (() => {
          const rfpPublished = rfpStatus?.rfp_status === 'published';
          const vendorSelected = !!selectedVendor?.selected;

          // Determine which steps are "done" based on real project data
          const isDone = (step: number): boolean => {
            // Step 1 (Initiate): always done — project exists
            if (step === 1) return true;
            // Step 2 (Define Scope): always done — project has name/customer by definition
            if (step === 2) return true;
            // Step 3 (Cost Estimation): done when any baseline exists
            if (step === 3) return !!(latestBaseline || pendingBaseline || approvedBaseline || rfpPublished || vendorSelected);
            // Step 4 (RFP Review): done when baseline approved, or RFP published, or vendor selected
            if (step === 4) return !!(approvedBaseline || rfpPublished || vendorSelected);
            // Step 5 (Publish & Send): done when RFP is published or vendor selected
            if (step === 5) return !!(rfpPublished || vendorSelected);
            // Step 6 (Evaluate & Select): done when vendor is selected
            if (step === 6) return !!vendorSelected;
            return false;
          };

          // Current active step: the first not-done step, or 6 if all done
          let activeStep = 6;
          for (let i = 1; i <= 6; i++) {
            if (!isDone(i)) { activeStep = i; break; }
          }
          if (vendorSelected) activeStep = 6;

          const steps = [
            {
              num: 1, label: 'Initiate',
              hint: 'Project created',
              route: `${projectBasePath}/${project.id}`,
            },
            {
              num: 2, label: 'Define Scope',
              hint: 'Requirements & scope set',
              route: `${projectBasePath}/${project.id}`,
            },
            {
              num: 3, label: 'Cost Estimation',
              hint: 'Run AI cost estimation',
              route: `${projectBasePath}/${project.id}/estimate`,
            },
            {
              num: 4, label: 'RFP Review',
              hint: 'Technical & executive approval',
              route: `${projectBasePath}/${project.id}`,
            },
            {
              num: 5, label: 'Publish & Send',
              hint: 'Distribute RFP to vendors',
              route: `${projectBasePath}/${project.id}/publish`,
            },
            {
              num: 6, label: 'Evaluate & Select',
              hint: 'Compare bids, award contract',
              route: `${projectBasePath}/${project.id}/comparison`,
            },
          ];

          return (
            <div className="mt-5 pt-5 border-t border-gray-100">
              {/* Step bar */}
              <nav aria-label="Workflow steps" className="flex items-center gap-0 overflow-x-auto pb-1">
                {steps.map((step, idx) => {
                  const done  = isDone(step.num);
                  const active = step.num === activeStep;

                  return (
                    <div key={step.num} className="flex items-center flex-shrink-0">
                      {/* Connector line */}
                      {idx > 0 && (
                        <div className={`w-6 h-0.5 flex-shrink-0 ${isDone(step.num - 1) ? 'bg-green-400' : 'bg-gray-200'}`} />
                      )}

                      <button
                        onClick={() => navigate(step.route)}
                        title={step.hint}
                        className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition-all whitespace-nowrap ${
                          done
                            ? 'bg-green-50 text-green-700 border-green-200 hover:bg-green-100 cursor-pointer'
                            : active
                            ? 'bg-primary-600 text-white border-primary-600 shadow-sm hover:bg-primary-700 cursor-pointer ring-2 ring-primary-200'
                            : 'bg-gray-50 text-gray-400 border-gray-200 hover:bg-gray-100 cursor-pointer'
                        }`}
                      >
                        {done ? (
                          <svg className="w-3 h-3 flex-shrink-0 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                          </svg>
                        ) : (
                          <span className={`w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-bold flex-shrink-0 ${
                            active ? 'bg-white text-primary-700' : 'bg-gray-300 text-gray-500'
                          }`}>
                            {step.num}
                          </span>
                        )}
                        <span>{step.label}</span>
                      </button>
                    </div>
                  );
                })}
              </nav>

              {/* CTA row — what to do next */}
              {(() => {
                let msg = '';
                let btnLabel = '';
                let btnRoute = '';
                let btnStyle = 'bg-primary-600 hover:bg-primary-700 text-white';

                if (vendorSelected) {
                  msg = `Contract awarded to ${selectedVendor.vendor_name || 'selected vendor'}.`;
                } else if (rfpPublished && (rfpStatus?.invitations_accepted ?? 0) > 0) {
                  msg = 'Vendor bids received. Evaluate and select a winner.';
                  btnLabel = 'Evaluate Bids →';
                  btnRoute = `${projectBasePath}/${project.id}/comparison`;
                  btnStyle = 'bg-green-600 hover:bg-green-700 text-white';
                } else if (rfpPublished) {
                  const n = rfpStatus?.invitations_sent ?? 0;
                  msg = `RFP published${n ? ` (${n} vendors invited)` : ''}. Waiting for vendor responses.`;
                } else if (approvedBaseline) {
                  msg = 'Baseline approved. Publish the RFP to invite vendor bids.';
                  btnLabel = 'Publish RFP →';
                  btnRoute = `${projectBasePath}/${project.id}/publish`;
                  btnStyle = 'bg-orange-600 hover:bg-orange-700 text-white';
                } else if (pendingBaseline) {
                  msg = 'Cost baseline submitted for review — awaiting approval.';
                  btnLabel = 'View Approval →';
                  btnRoute = `${projectBasePath}/${project.id}`;
                  btnStyle = 'bg-amber-600 hover:bg-amber-700 text-white';
                } else if (latestBaseline) {
                  msg = 'Previous baseline was not approved. Revise and re-run estimation.';
                  btnLabel = 'Re-run Estimation →';
                  btnRoute = `${projectBasePath}/${project.id}/estimate`;
                } else {
                  msg = 'Run AI cost estimation to build an internal pricing baseline.';
                  btnLabel = 'Run AI Estimation →';
                  btnRoute = `${projectBasePath}/${project.id}/estimate`;
                }

                return (
                  <div className="flex items-center gap-3 mt-3 flex-wrap">
                    <p className="text-sm text-gray-600 flex-1 min-w-0">{msg}</p>
                    {btnLabel && (
                      <button
                        onClick={() => navigate(btnRoute)}
                        className={`flex-shrink-0 px-4 py-1.5 rounded-lg text-sm font-medium transition-colors ${btnStyle}`}
                      >
                        {btnLabel}
                      </button>
                    )}
                    {vendorSelected && (
                      <span className="flex items-center gap-1.5 text-sm font-medium text-green-700 bg-green-50 border border-green-200 px-3 py-1.5 rounded-lg">
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                        Contract Awarded
                      </span>
                    )}
                  </div>
                );
              })()}
            </div>
          );
        })()}

        {actionError && (
          <div className="mt-4 px-4 py-2 text-sm text-red-700 bg-red-50 border border-red-200 rounded-md">
            {actionError}
          </div>
        )}
      </div>

      {/* Tabs */}
      <div className="border border-gray-200 rounded-xl bg-white px-4 mb-6 shadow-sm">
        <nav className="flex gap-8">
          {[
            { id: 'overview', label: 'Overview', show: true },
            { id: 'documents', label: 'Documents', show: true },
            { id: 'quotations', label: 'Quotations', show: isVendorSide },
            { id: 'chat', label: 'AI Assistant', show: true },
          ].filter(tab => tab.show).map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`pb-3 text-sm font-medium border-b-2 -mb-px transition-colors ${
                activeTab === tab.id
                  ? 'border-primary-600 text-primary-600'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>

      {/* Tab Content */}
      <div>
        {activeTab === 'overview' && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 bg-white rounded-xl shadow-sm border border-gray-200 p-6">
              <h3 className="text-lg font-semibold text-gray-900 mb-4">Project Details</h3>
              {isDraftProject && isEditingProject ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">Project Name</label>
                      <input
                        value={editForm.name}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, name: e.target.value }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      />
                    </div>
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">Customer Name</label>
                      <input
                        value={editForm.customer_name}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, customer_name: e.target.value }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      />
                    </div>
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">Region</label>
                      <input
                        value={editForm.region}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, region: e.target.value }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      />
                    </div>
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">Opportunity Type</label>
                      <input
                        value={editForm.opportunity_type}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, opportunity_type: e.target.value }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      />
                    </div>
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">Deadline</label>
                      <input
                        type="date"
                        value={editForm.deadline ? String(editForm.deadline).slice(0, 10) : ''}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, deadline: e.target.value }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      />
                    </div>
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">RFP Pricing Model</label>
                      <select
                        value={editForm.rfp_pricing_model}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, rfp_pricing_model: e.target.value as 'license' | 'managed_service' }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      >
                        <option value="managed_service">Managed Service</option>
                        <option value="license">License</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">Card Volume Forecast (5Y)</label>
                      <input
                        type="text"
                        inputMode="numeric"
                        value={editForm.card_volume_forecast_5y}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, card_volume_forecast_5y: normalizeIntegerInput(e.target.value) }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      />
                    </div>
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">Card Volume Forecast (10Y)</label>
                      <input
                        type="text"
                        inputMode="numeric"
                        value={editForm.card_volume_forecast_10y}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, card_volume_forecast_10y: normalizeIntegerInput(e.target.value) }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      />
                    </div>
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">Transaction Forecast (5Y)</label>
                      <input
                        type="text"
                        inputMode="numeric"
                        value={editForm.transaction_volume_forecast_5y}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, transaction_volume_forecast_5y: normalizeIntegerInput(e.target.value) }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      />
                    </div>
                    <div>
                      <label className="block text-sm text-gray-500 mb-1">Transaction Forecast (10Y)</label>
                      <input
                        type="text"
                        inputMode="numeric"
                        value={editForm.transaction_volume_forecast_10y}
                        onChange={(e) => setEditForm((prev) => ({ ...prev, transaction_volume_forecast_10y: normalizeIntegerInput(e.target.value) }))}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
                      />
                    </div>
                  </div>

                  <div className="flex gap-2">
                    <button
                      onClick={handleEditProject}
                      disabled={savingProject}
                      className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-60"
                    >
                      {savingProject ? 'Saving…' : 'Save Changes'}
                    </button>
                    <button
                      onClick={() => setIsEditingProject(false)}
                      className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <dl className="grid grid-cols-2 gap-4">
                  <div>
                    <dt className="text-sm text-gray-500">Status</dt>
                    <dd className="text-sm font-medium text-gray-900 mt-1 capitalize">
                      {project.status.replace('_', ' ')}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-sm text-gray-500">Deadline</dt>
                    <dd className="text-sm font-medium text-gray-900 mt-1">
                      {project.deadline || '-'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-sm text-gray-500">Created</dt>
                    <dd className="text-sm font-medium text-gray-900 mt-1">
                      {formatDate(project.created_at)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-sm text-gray-500">Owner</dt>
                    <dd className="text-sm font-medium text-gray-900 mt-1">Admin</dd>
                  </div>
                  <div>
                    <dt className="text-sm text-gray-500">RFP Pricing Model</dt>
                    <dd className="text-sm font-medium text-gray-900 mt-1">
                      {(project.rfp_pricing_model || 'managed_service').replace('_', ' ')}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-sm text-gray-500">Card Forecast</dt>
                    <dd className="text-sm font-medium text-gray-900 mt-1">
                      5Y {Number(project.card_volume_forecast_5y || 0).toLocaleString()} • 10Y {Number(project.card_volume_forecast_10y || 0).toLocaleString()}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-sm text-gray-500">Txn Forecast</dt>
                    <dd className="text-sm font-medium text-gray-900 mt-1">
                      5Y {Number(project.transaction_volume_forecast_5y || 0).toLocaleString()} • 10Y {Number(project.transaction_volume_forecast_10y || 0).toLocaleString()}
                    </dd>
                  </div>
                </dl>
              )}

              {/* Project Status + legacy workflow progress — vendor side only */}
              {isVendorSide && (
              <div className="mt-6 pt-4 border-t border-gray-200">
                <h4 className="text-sm font-semibold text-gray-900 mb-2">Project Status</h4>
                <p className="text-sm text-gray-600 mb-3 capitalize">
                  Current: {project.status.replace('_', ' ')}
                </p>
                <div className="mb-4">
                  <p className="text-xs font-medium uppercase tracking-wide text-gray-500 mb-2">Workflow Progress</p>
                  <div className="group relative">
                    <ol
                      aria-label="Project workflow progress"
                      className="grid grid-cols-1 gap-2 sm:grid-cols-3"
                    >
                      {workflowProgressStatuses.map((status, index) => {
                        const isDone = currentWorkflowIndex > index;
                        const isCurrent = currentWorkflowIndex === index;

                        return (
                          <li
                            key={status}
                            aria-current={isCurrent ? 'step' : undefined}
                            className={`flex items-center justify-between rounded-lg border px-3 py-2 ${
                              isCurrent
                                ? 'border-primary-300 bg-primary-50'
                                : isDone
                                  ? 'border-green-200 bg-green-50'
                                  : 'border-gray-200 bg-white'
                            }`}
                          >
                            <span className={`text-sm font-medium ${isCurrent ? 'text-primary-700' : isDone ? 'text-green-700' : 'text-gray-600'}`}>
                              {statusDisplayLabel[status]}
                            </span>
                            {isCurrent && (
                              <span className="text-xs font-medium text-primary-700">Current</span>
                            )}
                          </li>
                        );
                      })}
                    </ol>
                    <span className="pointer-events-none absolute left-0 top-full z-10 mt-1 hidden whitespace-nowrap rounded-md bg-gray-900 px-2 py-1 text-[10px] font-medium text-white group-hover:inline-block">
                      D = Draft, R = Under Review, S = Submitted
                    </span>
                  </div>
                  {projectOutcome && (
                    <p className="mt-2 text-sm text-gray-700">
                      Outcome: <span className="font-semibold">{statusDisplayLabel[projectOutcome]}</span>
                    </p>
                  )}
                </div>
                {canMarkOutcome || workflowStatuses.length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {workflowStatuses.map((nextStatus) => (
                      <button
                        key={nextStatus}
                        onClick={() => handleTransitionStatus(nextStatus)}
                        disabled={changingStatus}
                        className="px-3 py-1.5 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 disabled:opacity-60"
                      >
                        {changingStatus ? 'Updating…' : (statusActionLabel[nextStatus] || `Mark as ${nextStatus.replace('_', ' ')}`)}
                      </button>
                    ))}
                    {canMarkOutcome && (
                      <>
                        <button
                          onClick={() => handleTransitionStatus('won')}
                          disabled={changingStatus}
                          className="px-3 py-1.5 border border-green-300 text-green-700 rounded-lg hover:bg-green-50 disabled:opacity-60"
                        >
                          {changingStatus ? 'Updating…' : 'Mark Won'}
                        </button>
                        <button
                          onClick={() => handleTransitionStatus('lost')}
                          disabled={changingStatus}
                          className="px-3 py-1.5 border border-red-300 text-red-700 rounded-lg hover:bg-red-50 disabled:opacity-60"
                        >
                          {changingStatus ? 'Updating…' : 'Mark Lost'}
                        </button>
                      </>
                    )}
                  </div>
                ) : (
                  <p className="text-sm text-gray-500">This status is terminal.</p>
                )}
              </div>
              )}
            </div>

            <div className="space-y-6">
              {/* Vendor-side: show quotation quick-start card instead of workflow */}
              {isVendorSide && (
                <div className="bg-indigo-50 border border-indigo-200 rounded-xl p-6">
                  <h3 className="text-lg font-semibold text-indigo-900 mb-2">Vendor Bid Workspace</h3>
                  <p className="text-sm text-indigo-700 mb-4">
                    Build your quotation for this RFP. Use the Quotations tab to enter pricing and the AI Assistant for cost estimates.
                  </p>
                  <button
                    onClick={() => setActiveTab('quotations')}
                    className="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-medium"
                  >
                    Open Quotations Tab →
                  </button>
                </div>
              )}

              {/* Baseline Approval — bank side only */}
              {!isVendorSide && (
              <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
                <h3 className="text-lg font-semibold text-gray-900 mb-4">Baseline Approval</h3>
                {/* RFP already published — approval is complete, no further action needed */}
                {rfpAlreadyPublished ? (
                  <div className="flex items-center gap-3 rounded-lg bg-green-50 border border-green-200 px-4 py-3">
                    <svg className="w-5 h-5 text-green-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                    </svg>
                    <div>
                      <p className="text-sm font-medium text-green-800">Baseline approved &amp; RFP published</p>
                      <p className="text-xs text-green-700 mt-0.5">The cost baseline was approved and the RFP has been sent to vendors. No further approval action is needed.</p>
                    </div>
                  </div>
                ) : latestBaseline ? (
                  <div className="space-y-3">
                    <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                      <span className="text-sm text-gray-600">Latest Baseline</span>
                      <span className="text-sm font-medium text-gray-900">{latestBaseline.baseline_name || `Baseline #${latestBaseline.id}`}</span>
                    </div>
                    <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                      <span className="text-sm text-gray-600">Approval Stage</span>
                      <span className="text-sm font-medium text-gray-900 capitalize">{(latestBaseline.approval_stage || 'draft').replace('_', ' ')}</span>
                    </div>
                    <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                      <span className="text-sm text-gray-600">Approval Status</span>
                      <span className="text-sm font-medium text-gray-900 capitalize">{(latestBaseline.approval_status || 'draft').replace('_', ' ')}</span>
                    </div>
                    <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                      <span className="text-sm text-gray-600">Estimated Cost</span>
                      <span className="text-sm font-medium text-gray-900">{latestBaseline.estimated_total_cost ? formatCurrency(latestBaseline.estimated_total_cost, 'USD') : 'Not available'}</span>
                    </div>
                    {(latestBaseline.technical_comments || latestBaseline.executive_comments || latestBaseline.change_request_details) && (
                      <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2">
                        <p className="text-xs font-medium uppercase tracking-wide text-amber-700 mb-1">Reviewer Notes</p>
                        <p className="text-sm text-amber-800">{latestBaseline.change_request_details || latestBaseline.executive_comments || latestBaseline.technical_comments}</p>
                      </div>
                    )}
                    {(canApproveTechnical || canApproveExecutive) && (
                      <div className="rounded-lg border border-gray-200 p-3 space-y-3">
                        <div>
                          <p className="text-sm font-medium text-gray-900">Approval Actions</p>
                          <p className="text-xs text-gray-500 mt-1">
                            {canApproveTechnical ? 'You can complete the technical review for this baseline.' : 'You can complete the executive approval for this baseline.'}
                          </p>
                        </div>
                        <textarea
                          value={approvalComment}
                          onChange={(e) => setApprovalComment(e.target.value)}
                          rows={3}
                          placeholder="Add optional approval notes or required changes..."
                          className="w-full rounded-md border-gray-300 shadow-sm focus:border-primary-500 focus:ring-primary-500"
                        />
                        <div className="flex flex-wrap gap-2">
                          <button
                            onClick={() => handleBaselineApprovalAction(latestBaseline.id, 'approve', pendingApprovalStage)}
                            disabled={!!approvalBusy}
                            className="px-3 py-1.5 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 text-sm"
                          >
                            {approvalBusy === `${latestBaseline.id}:approve` ? 'Approving…' : 'Approve'}
                          </button>
                          <button
                            onClick={() => handleBaselineApprovalAction(latestBaseline.id, 'request_changes', pendingApprovalStage)}
                            disabled={!!approvalBusy}
                            className="px-3 py-1.5 bg-amber-600 text-white rounded-lg hover:bg-amber-700 disabled:opacity-50 text-sm"
                          >
                            {approvalBusy === `${latestBaseline.id}:request_changes` ? 'Submitting…' : 'Request Changes'}
                          </button>
                          <button
                            onClick={() => handleBaselineApprovalAction(latestBaseline.id, 'reject', pendingApprovalStage)}
                            disabled={!!approvalBusy}
                            className="px-3 py-1.5 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50 text-sm"
                          >
                            {approvalBusy === `${latestBaseline.id}:reject` ? 'Rejecting…' : 'Reject'}
                          </button>
                        </div>
                      </div>
                    )}
                    {/* Waiting-for-approval status panel — visible to submitter who cannot approve */}
                    {pendingBaseline && !canApproveTechnical && !canApproveExecutive && !isVendorSide && (
                      <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 space-y-2">
                        <div className="flex items-center gap-2">
                          <div className="h-2 w-2 rounded-full bg-blue-500 animate-pulse" />
                          <p className="text-sm font-medium text-blue-800">
                            Awaiting {pendingApprovalStage === 'technical' ? 'Technical Review' : 'Executive Approval'}
                          </p>
                        </div>
                        <p className="text-xs text-blue-700">
                          {pendingApprovalStage === 'technical'
                            ? 'Your baseline has been submitted and is pending review by a Technical Architect. Once approved it will move to executive sign-off.'
                            : 'Technical review passed. The baseline is now pending final sign-off by a Bank Executive.'}
                        </p>
                        <div className="rounded-md bg-white border border-blue-100 px-3 py-2 mt-1">
                          <p className="text-xs font-medium text-blue-900 mb-1">Who needs to act next</p>
                          <div className="flex items-start gap-2 text-xs text-blue-700">
                            <span className="font-semibold shrink-0">Role:</span>
                            <span>{pendingApprovalStage === 'technical' ? 'Technical Architect — log in as architect_user' : 'Bank Executive — log in as bank_exec'}</span>
                          </div>
                          <div className="flex items-start gap-2 text-xs text-blue-700 mt-0.5">
                            <span className="font-semibold shrink-0">Steps:</span>
                            <span>Open this project → Baseline Approval card → click <strong>Approve</strong></span>
                          </div>
                        </div>
                        {/* Two-stage progress indicator */}
                        <div className="flex items-center gap-2 pt-1">
                          <div className={`flex items-center gap-1 text-xs ${pendingApprovalStage === 'technical' ? 'text-blue-700 font-medium' : 'text-green-700'}`}>
                            {pendingApprovalStage === 'technical' ? (
                              <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-blue-600 text-white text-[10px]">1</span>
                            ) : (
                              <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-green-600 text-white text-[10px]">✓</span>
                            )}
                            Technical Review
                          </div>
                          <div className="h-px flex-1 bg-blue-200" />
                          <div className={`flex items-center gap-1 text-xs ${pendingApprovalStage === 'executive' ? 'text-blue-700 font-medium' : 'text-gray-400'}`}>
                            {pendingApprovalStage === 'executive' ? (
                              <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-blue-600 text-white text-[10px]">2</span>
                            ) : (
                              <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-gray-300 text-white text-[10px]">2</span>
                            )}
                            Executive Approval
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="text-sm text-gray-500">No baselines created yet.</p>
                )}
              </div>
              )}

              {/* RFP Status — bank side only */}
              {!isVendorSide && (
              <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
                <h3 className="text-lg font-semibold text-gray-900 mb-4">RFP Status</h3>
                <div className="space-y-3">
                  <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                    <span className="text-sm text-gray-600">Status</span>
                    <span className="text-sm font-medium text-gray-900 capitalize">{(rfpStatus?.rfp_status || 'not started').replace('_', ' ')}</span>
                  </div>
                  <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                    <span className="text-sm text-gray-600">Deadline</span>
                    <span className="text-sm font-medium text-gray-900">{rfpStatus?.rfp_deadline ? formatDate(rfpStatus.rfp_deadline) : 'Not set'}</span>
                  </div>
                  <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                    <span className="text-sm text-gray-600">Invitations Sent</span>
                    <span className="text-sm font-medium text-gray-900">{rfpStatus?.invitations_sent || 0}</span>
                  </div>
                  <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                    <span className="text-sm text-gray-600">Pending Responses</span>
                    <span className="text-sm font-medium text-gray-900">{rfpStatus?.invitations_pending || 0}</span>
                  </div>
                </div>
              </div>
              )}

              <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
                <h3 className="text-lg font-semibold text-gray-900 mb-4">{isVendorSide ? 'My Quotations' : 'Vendor Responses'}</h3>
                <div className="space-y-3">
                  <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                    <span className="text-sm text-gray-600">Documents</span>
                    <span className="text-sm font-medium text-gray-900">{documents.length}</span>
                  </div>
                  {/* Quotation count + latest quote: vendor-side only */}
                  {isVendorSide && (
                    <>
                      <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                        <span className="text-sm text-gray-600">Quotations</span>
                        <span className="text-sm font-medium text-gray-900">{quotations.length}</span>
                      </div>
                      <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                        <span className="text-sm text-gray-600">Latest Quote</span>
                        <span className="text-sm font-medium text-gray-900">
                          {latestQuotation ? formatCurrency(latestQuotation.total_price || 0, latestQuotation.currency || 'USD') : 'No quotes yet'}
                        </span>
                      </div>
                    </>
                  )}
                  {/* Vendor bids received: bank-side only */}
                  {!isVendorSide && (
                    <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                      <span className="text-sm text-gray-600">Bids Received</span>
                      <span className="text-sm font-medium text-gray-900">{rfpStatus?.invitations_accepted || 0}</span>
                    </div>
                  )}
                  <div className="flex justify-between rounded-lg bg-gray-50 border border-gray-200 px-3 py-2">
                    <span className="text-sm text-gray-600">Selected Vendor</span>
                    <span className="text-sm font-medium text-gray-900">{selectedVendor?.selected ? selectedVendor.vendor_name || 'Selected' : 'Not selected'}</span>
                  </div>
                </div>
              </div>

              <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
                <h3 className="text-lg font-semibold text-gray-900 mb-4">Recent Activity</h3>
                <ol className="space-y-3">
                  <li className="text-sm text-gray-700">Project created on {formatDate(project.created_at)}</li>
                  {!isVendorSide && latestBaseline && (
                    <li className="text-sm text-gray-700">Latest baseline saved with status {latestBaseline.approval_status || 'draft'}.</li>
                  )}
                  {!isVendorSide && rfpStatus?.rfp_status === 'published' && (
                    <li className="text-sm text-gray-700">RFP published with {rfpStatus?.invitations_sent || 0} supplier invitations.</li>
                  )}
                  {isVendorSide && quotations.length > 0 && (
                    <li className="text-sm text-gray-700">{quotations.length} quotation{quotations.length === 1 ? '' : 's'} submitted.</li>
                  )}
                  {selectedVendor?.selected && (
                    <li className="text-sm text-gray-700">Vendor selected: {selectedVendor.vendor_name || 'Unknown vendor'}.</li>
                  )}
                </ol>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'documents' && (
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="p-4 border-b border-gray-200 flex items-center justify-between">
              <h3 className="font-semibold text-gray-900">Documents</h3>
              <div className="flex items-center gap-2">
                <input
                  id="doc-upload"
                  data-testid="doc-input"
                  type="file"
                  className="hidden"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                />
                <button
                  onClick={() => document.getElementById('doc-upload')?.click()}
                  className="px-3 py-1.5 bg-primary-600 text-white text-sm rounded-md hover:bg-primary-700"
                >
                  Choose File
                </button>
                {selectedFile && (
                  <span className="text-sm text-gray-700">{selectedFile.name}</span>
                )}
                <button
                  disabled={!selectedFile || uploading}
                  onClick={async () => {
                    if (!selectedFile) return;
                    await upload(selectedFile);
                    setSelectedFile(null);
                  }}
                  className="px-3 py-1.5 bg-primary-600 text-white text-sm rounded-md hover:bg-primary-700 disabled:opacity-50"
                >
                  Upload
                </button>
              </div>
            </div>
            {polling && (
              <div className="px-4 py-1 text-xs text-gray-500 bg-gray-50 border-b border-gray-200">
                Refreshing document statuses • polling every 5 seconds
              </div>
            )}
            {documentsError && (
              <div className="px-4 py-2 text-sm text-red-700 bg-red-50 border-b border-red-200 flex items-center justify-between">
                <span>{documentsError}</span>
                <button
                  type="button"
                  className="text-xs font-medium text-red-800 underline"
                  onClick={() => {
                    refresh();
                  }}
                >
                  Retry
                </button>
              </div>
            )}
            <table className="w-full">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Version</th>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Final Price</th>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Subtotal</th>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Status</th>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Sent At</th>
                  <th className="px-4 py-2 text-right text-xs font-semibold text-gray-600 uppercase tracking-wide">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-gray-50">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <svg className="w-5 h-5 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                        </svg>
                        <span className="text-sm text-gray-900">{doc.filename}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-sm text-gray-600">{formatDate(doc.uploaded_at)}</td>
                    <td className="px-4 py-3 text-sm">
                      <span
                        className={`inline-flex px-2 py-1 text-xs font-medium rounded-full capitalize ${
                          doc.parse_status === 'completed'
                            ? 'bg-green-100 text-green-800'
                            : doc.parse_status === 'failed'
                            ? 'bg-red-100 text-red-800'
                            : doc.parse_status === 'processing'
                            ? 'bg-blue-100 text-blue-800'
                            : 'bg-yellow-100 text-yellow-800'
                        }`}
                      >
                        {doc.parse_status.replace('_', ' ')}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => alert(JSON.stringify(doc.extracted_data || {}, null, 2))}
                        className="text-primary-600 hover:text-primary-700 text-sm"
                      >
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {activeTab === 'quotations' && isVendorSide && (
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
            <div className="p-4 border-b border-gray-200 flex items-center justify-between">
              <div>
                <h3 className="font-semibold text-gray-900">Quotations</h3>
                <p className="text-xs text-gray-500 mt-1">Draft quotations support OTC/MRC/duration updates before release. System Generated = OTC + (MRC × 12 × duration), Subtotal = System Generated × (1 + margin), Final = Subtotal × (1 - discount).</p>
              </div>
              <button
                onClick={createQuotation}
                disabled={creatingQuotation || isTerminalProjectOutcome}
                className="px-3 py-1.5 bg-primary-600 text-white text-sm rounded-md hover:bg-primary-700 disabled:opacity-60"
              >
                New Quotation
              </button>
            </div>
            {isAdmin && (
              <div className="px-4 py-3 border-b border-gray-200 bg-gray-50">
                <div className="flex items-center justify-between mb-2">
                  <div>
                    <h4 className="text-sm font-semibold text-gray-900">Resource Sizing Assumptions</h4>
                    <p className="text-xs text-gray-600">Admin-configurable baseline factors used for two-layer cost estimation (forecast baseline + breakdown alignment).</p>
                  </div>
                  <button
                    type="button"
                    onClick={saveResourceSizingAssumptions}
                    disabled={resourceSizingSaving || resourceSizingLoading || isTerminalProjectOutcome}
                    className="px-3 py-1.5 text-xs bg-primary-600 text-white rounded-md hover:bg-primary-700 disabled:opacity-60"
                  >
                    {resourceSizingSaving ? 'Saving…' : 'Save Assumptions'}
                  </button>
                </div>
                {resourceSizingError && (
                  <div className="mb-2 text-xs text-red-700 bg-red-50 border border-red-200 rounded px-2 py-1">
                    {resourceSizingError}
                  </div>
                )}
                {resourceSizingLoading ? (
                  <p className="text-xs text-gray-500">Loading assumptions…</p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                    <label className="text-xs text-gray-700">OTC Factor ($/Card)
                      <input type="number" min={0.0001} step="0.0001" value={resourceSizingAssumptions.otc_per_card_factor} onChange={(e) => updateResourceSizingField('otc_per_card_factor', e.target.value)} className="mt-1 w-full px-2 py-1 border border-gray-300 rounded" />
                    </label>
                    <label className="text-xs text-gray-700">MRC Factor ($/Transaction)
                      <input type="number" min={0.0001} step="0.0001" value={resourceSizingAssumptions.mrc_per_transaction_factor} onChange={(e) => updateResourceSizingField('mrc_per_transaction_factor', e.target.value)} className="mt-1 w-full px-2 py-1 border border-gray-300 rounded" />
                    </label>
                  </div>
                )}
              </div>
            )}
            <div className="px-4 py-3 border-b border-gray-200 bg-gray-50">
              <div className="flex items-center justify-between mb-2">
                <div>
                  <h4 className="text-sm font-semibold text-gray-900">Export Preview: Resource Sizing Assumptions</h4>
                  <p className="text-xs text-gray-600">These values are included in quotation export payload assumptions.</p>
                </div>
                <span className="text-[11px] font-semibold uppercase tracking-wide text-gray-500">
                  Source: {(typeof resourceSizingAssumptions.source === 'string' ? resourceSizingAssumptions.source : 'default')}
                </span>
              </div>
              {resourceSizingLoading ? (
                <p className="text-xs text-gray-500">Loading assumptions preview…</p>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
                  {resourceSizingPreviewFields.map((field) => (
                    <div key={field.key} className="rounded border border-gray-200 bg-white px-2 py-1.5">
                      <p className="text-[11px] uppercase tracking-wide text-gray-500">{field.label}</p>
                      <p className="text-xs font-medium text-gray-900">
                        {Number(resourceSizingAssumptions[field.key] || 0).toLocaleString()}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
            {quotationsError && (
              <div className="px-4 py-2 text-sm text-amber-700 bg-amber-50 border-b border-amber-200 flex items-center justify-between">
                <span>{quotationsError}</span>
                <button
                  type="button"
                  className="text-xs font-medium text-amber-800 underline"
                  onClick={fetchQuotations}
                >
                  Retry
                </button>
              </div>
            )}
            <div className="px-4 py-3 border-b border-gray-200 bg-gray-50">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-sm font-semibold text-gray-900">Pricing Calculator</h4>
                  <p className="text-xs text-gray-600">Capture SKU quantities from catalog and sync OTC/MRC into draft quotation.</p>
                </div>
                <button
                  type="button"
                  onClick={applyCalculatorToDraftQuotation}
                  disabled={applyingCalculator || isTerminalProjectOutcome || normalizedCalculatorLines.length === 0}
                  className="px-3 py-1.5 text-xs bg-primary-600 text-white rounded-md hover:bg-primary-700 disabled:opacity-60"
                >
                  {applyingCalculator ? 'Applying…' : 'Apply to Draft Quotation'}
                </button>
              </div>

              {catalogError && (
                <p className="mt-2 text-xs text-red-600">{catalogError}</p>
              )}

              <div className="mt-3 grid grid-cols-1 lg:grid-cols-[2fr,1fr,auto] gap-2 items-end">
                <label className="text-xs text-gray-700">
                  SKU from Catalog
                  <select
                    value={selectedCatalogItemId}
                    onChange={(e) => setSelectedCatalogItemId(e.target.value)}
                    className="mt-1 w-full px-2 py-1 border border-gray-300 rounded text-xs"
                    disabled={catalogLoading}
                  >
                    <option value="">Select SKU...</option>
                    {catalogItems.map((item) => (
                      <option key={item.id} value={item.id}>
                        {(item.sku || `SKU-${item.id}`)} · {item.name} · ${Number(item.price || 0).toLocaleString()}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-xs text-gray-700">
                  Duration (Years)
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={calculatorDurationYears}
                    onChange={(e) => setCalculatorDurationYears(e.target.value)}
                    className="mt-1 w-full px-2 py-1 border border-gray-300 rounded text-xs"
                  />
                </label>
                <button
                  type="button"
                  onClick={addCalculatorLine}
                  disabled={!selectedCatalogItemId || catalogLoading}
                  className="px-3 py-1.5 text-xs border border-gray-300 text-gray-700 rounded-md hover:bg-white disabled:opacity-60"
                >
                  Add SKU
                </button>
              </div>

              <div className="mt-3 rounded border border-gray-200 bg-white overflow-hidden">
                <table className="w-full table-fixed">
                  <thead className="bg-gray-50 border-b border-gray-200">
                    <tr>
                      <th className="w-[18%] px-2 py-1 text-left text-[11px] font-semibold text-gray-600 uppercase tracking-wide">SKU</th>
                      <th className="w-[30%] px-2 py-1 text-left text-[11px] font-semibold text-gray-600 uppercase tracking-wide">Resource</th>
                      <th className="w-[12%] px-2 py-1 text-right text-[11px] font-semibold text-gray-600 uppercase tracking-wide">Unit</th>
                      <th className="w-[12%] px-2 py-1 text-right text-[11px] font-semibold text-gray-600 uppercase tracking-wide">Qty</th>
                      <th className="w-[12%] px-2 py-1 text-left text-[11px] font-semibold text-gray-600 uppercase tracking-wide">Type</th>
                      <th className="w-[12%] px-2 py-1 text-right text-[11px] font-semibold text-gray-600 uppercase tracking-wide">Line</th>
                      <th className="w-[4%] px-2 py-1 text-right text-[11px] font-semibold text-gray-600 uppercase tracking-wide"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {calculatorLines.length === 0 && (
                      <tr>
                        <td colSpan={7} className="px-2 py-2 text-xs text-gray-500">
                          No calculator lines yet. Add SKUs from catalog.
                        </td>
                      </tr>
                    )}
                    {calculatorLines.map((line) => {
                      const lineTotal = (Number(line.quantity || 0) || 0) * Number(line.unit_price || 0);
                      return (
                        <tr key={line.pricing_item_id}>
                          <td className="px-2 py-1 text-xs text-gray-700 truncate">{line.sku}</td>
                          <td className="px-2 py-1 text-xs text-gray-700 truncate">{line.name}</td>
                          <td className="px-2 py-1 text-xs text-right text-gray-700">{formatPricingInteger(line.unit_price)}</td>
                          <td className="px-2 py-1 text-right">
                            <input
                              type="number"
                              min={0}
                              step={1}
                              value={line.quantity}
                              onChange={(e) => updateCalculatorLine(line.pricing_item_id, { quantity: e.target.value })}
                              className="w-16 px-1 py-0.5 text-xs border border-gray-300 rounded text-right"
                              aria-label={`Quantity for ${line.sku}`}
                            />
                          </td>
                          <td className="px-2 py-1">
                            <select
                              value={line.charge_type}
                              onChange={(e) => updateCalculatorLine(line.pricing_item_id, { charge_type: e.target.value as 'otc' | 'mrc' })}
                              className="w-full px-1 py-0.5 text-xs border border-gray-300 rounded"
                              aria-label={`Charge type for ${line.sku}`}
                            >
                              <option value="otc">OTC</option>
                              <option value="mrc">MRC</option>
                            </select>
                          </td>
                          <td className="px-2 py-1 text-xs text-right text-gray-900">{formatPricingInteger(lineTotal)}</td>
                          <td className="px-2 py-1 text-right">
                            <button
                              type="button"
                              onClick={() => removeCalculatorLine(line.pricing_item_id)}
                              className="text-xs text-red-600 hover:text-red-700"
                              aria-label={`Remove ${line.sku}`}
                            >
                              ×
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="mt-2 grid grid-cols-1 md:grid-cols-3 gap-2 text-xs">
                <div className="rounded border border-gray-200 bg-white px-2 py-1">
                  <p className="text-gray-500 uppercase tracking-wide">OTC Total</p>
                  <p className="font-semibold text-gray-900">{formatPricingInteger(calculatorOtc)}</p>
                </div>
                <div className="rounded border border-gray-200 bg-white px-2 py-1">
                  <p className="text-gray-500 uppercase tracking-wide">MRC Total (Monthly)</p>
                  <p className="font-semibold text-gray-900">{formatPricingInteger(calculatorMrc)}</p>
                </div>
                <div className="rounded border border-gray-200 bg-white px-2 py-1">
                  <p className="text-gray-500 uppercase tracking-wide">System Generated Price</p>
                  <p className="font-semibold text-gray-900">{formatPricingInteger(calculatorSystemGenerated)}</p>
                </div>
              </div>
            </div>
            <table className="w-full table-fixed">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="w-16 px-3 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Version</th>
                  <th className="w-[38%] px-3 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Pricing Summary</th>
                  <th className="w-[18%] px-3 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Pricing Adjustment</th>
                  <th className="w-[16%] px-3 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Applied Rule</th>
                  <th className="w-[12%] px-3 py-2 text-left text-xs font-semibold text-gray-600 uppercase tracking-wide">Status</th>
                  <th className="w-[16%] px-3 py-2 text-right text-xs font-semibold text-gray-600 uppercase tracking-wide">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {quotationsLoading && (
                  <tr>
                    <td className="px-4 py-4 text-sm text-gray-500" colSpan={6}>
                      Loading quotations…
                    </td>
                  </tr>
                )}
                {!quotationsLoading && quotations.length === 0 && (
                  <tr>
                    <td className="px-4 py-4 text-sm text-gray-500" colSpan={6}>
                      No quotations yet.
                    </td>
                  </tr>
                )}
                {quotations.map((quote) => (
                  <tr key={quote.id} className="hover:bg-gray-50">
                    <td className="px-3 py-3 text-sm text-gray-900 align-top">v{quote.version_number}</td>
                    <td className="px-3 py-3 text-sm text-gray-900 align-top">
                      {quote.status === 'draft' && editingQuotationId === quote.id ? (
                        <div className="inline-flex flex-wrap items-start gap-2">
                          <div className="flex flex-col gap-1">
                            <label className="text-[11px] font-medium text-gray-600" htmlFor={`otc-amount-${quote.id}`}>
                              OTC
                            </label>
                            <input
                              id={`otc-amount-${quote.id}`}
                              type="text"
                              inputMode="numeric"
                              value={quotationEditForm.otc_amount}
                              onChange={(e) =>
                                setQuotationEditForm((prev) => ({ ...prev, otc_amount: normalizeIntegerInput(e.target.value) }))
                              }
                              className="w-28 px-2 py-1 text-xs border border-gray-300 rounded"
                              aria-label="OTC amount"
                            />
                          </div>
                          <div className="flex flex-col gap-1">
                            <label className="text-[11px] font-medium text-gray-600" htmlFor={`mrc-amount-${quote.id}`}>
                              MRC
                            </label>
                            <input
                              id={`mrc-amount-${quote.id}`}
                              type="text"
                              inputMode="numeric"
                              value={quotationEditForm.mrc_amount}
                              onChange={(e) =>
                                setQuotationEditForm((prev) => ({ ...prev, mrc_amount: normalizeIntegerInput(e.target.value) }))
                              }
                              className="w-28 px-2 py-1 text-xs border border-gray-300 rounded"
                              aria-label="MRC amount"
                            />
                          </div>
                          <div className="flex flex-col gap-1">
                            <label className="text-[11px] font-medium text-gray-600" htmlFor={`duration-years-${quote.id}`}>
                              Years
                            </label>
                            <input
                              id={`duration-years-${quote.id}`}
                              type="text"
                              inputMode="numeric"
                              value={quotationEditForm.contract_duration_years}
                              onChange={(e) =>
                                setQuotationEditForm((prev) => ({ ...prev, contract_duration_years: normalizeIntegerInput(e.target.value) }))
                              }
                              className="w-20 px-2 py-1 text-xs border border-gray-300 rounded"
                              aria-label="Contract duration years"
                            />
                          </div>
                        </div>
                      ) : (
                        <div className="space-y-1">
                          <span className="block text-xs font-medium text-gray-800">
                            Generated {formatPricingInteger(quote.price_before_discount || 0)} • Final {formatPricingInteger(quote.total_price)}
                          </span>
                          <span className="block text-xs text-gray-700">
                            OTC {formatPricingInteger(quote.otc_amount || 0)} • MRC {formatPricingInteger(quote.mrc_amount || 0)} × {quote.contract_duration_years || 5}y
                          </span>
                          <span className="block text-xs text-gray-500">
                            Subtotal (After Margin): {formatPricingInteger(quote.subtotal || 0)}
                          </span>
                          <span className="block text-xs text-gray-500">
                            Formula: {formatPricingInteger(quote.otc_amount || 0)} + ({formatPricingInteger(quote.mrc_amount || 0)} × 12 × {quote.contract_duration_years || 5}) = {formatPricingInteger(quote.price_before_discount || 0)}; subtotal with margin {Number(quote.margin_percentage || 0).toFixed(2)}%
                          </span>
                          {expandedBreakdownQuotationId === quote.id && (
                            <>
                              {(() => {
                                const pricingBreakdown = getPricingBreakdown(quote);
                                const hasPricingBreakdown = Object.values(pricingBreakdown).some((value) => Math.abs(value) > 0);
                                const breakdownTotal = getLineItemsBreakdownTotal(quote);
                                const systemGeneratedPrice = Number(quote.price_before_discount || 0);
                                const reconciliationDelta = Math.round(systemGeneratedPrice - breakdownTotal);

                                return (
                                  <div className="mt-1 rounded border border-gray-200 bg-gray-50 px-2 py-1">
                                    <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-600">Pricing Breakdown</p>
                                    <div className="mt-1 grid grid-cols-2 gap-1 md:grid-cols-4">
                                      <p className="text-xs text-gray-600">HW: {formatPricingInteger(pricingBreakdown.hardware)}</p>
                                      <p className="text-xs text-gray-600">SW: {formatPricingInteger(pricingBreakdown.software)}</p>
                                      <p className="text-xs text-gray-600">Cloud: {formatPricingInteger(pricingBreakdown.cloud)}</p>
                                      <p className="text-xs text-gray-600">MD: {formatPricingInteger(pricingBreakdown.md)}</p>
                                    </div>
                                    {!hasPricingBreakdown && (
                                      <p className="mt-1 text-xs text-gray-500">No line-item pricing mapped yet.</p>
                                    )}

                                    {!!quote.line_items?.length && (
                                      <div className="mt-2 space-y-2">
                                        {(() => {
                                          const grouped = getBreakdownGroups(quote);
                                          const sections: Array<{ key: keyof typeof grouped; label: string }> = [
                                            { key: 'hardware', label: 'Hardware' },
                                            { key: 'software', label: 'Software' },
                                            { key: 'cloud', label: 'Cloud' },
                                            { key: 'md', label: 'Man Day' },
                                          ];

                                          return sections.map((section) => {
                                            const items = grouped[section.key];
                                            if (!items.length) return null;
                                            const sectionSubtotal = items.reduce(
                                              (sum, item) => sum + Number(item.line_total || 0),
                                              0
                                            );

                                            return (
                                              <div key={section.key} className="rounded border border-gray-200 bg-white">
                                                <p className="border-b border-gray-100 px-2 py-1 text-[11px] font-semibold uppercase tracking-wide text-gray-600">
                                                  {section.label}
                                                </p>
                                                <div className="overflow-hidden">
                                                  <table className="w-full table-fixed divide-y divide-gray-100">
                                                    <thead className="bg-gray-50">
                                                      <tr>
                                                        <th className="px-2 py-1 text-left text-[11px] font-semibold uppercase tracking-wide text-gray-500">SKU</th>
                                                        <th className="px-2 py-1 text-left text-[11px] font-semibold uppercase tracking-wide text-gray-500">Resource Name</th>
                                                        <th className="px-2 py-1 text-right text-[11px] font-semibold uppercase tracking-wide text-gray-500"># Resource</th>
                                                        <th className="px-2 py-1 text-right text-[11px] font-semibold uppercase tracking-wide text-gray-500">Unit Price</th>
                                                        <th className="px-2 py-1 text-right text-[11px] font-semibold uppercase tracking-wide text-gray-500">SKU × Resource</th>
                                                      </tr>
                                                    </thead>
                                                    <tbody className="divide-y divide-gray-100">
                                                      {items.map((item) => (
                                                        <tr key={item.id}>
                                                          <td className="px-2 py-1 text-xs text-gray-700">{item.sku || '-'}</td>
                                                          <td className="px-2 py-1 text-xs text-gray-700 break-words">{item.name || '-'}</td>
                                                          <td className="px-2 py-1 text-right text-xs text-gray-700">{Number(item.quantity || 0).toLocaleString('en-US', { maximumFractionDigits: 2 })}</td>
                                                          <td className="px-2 py-1 text-right text-xs text-gray-700">{formatPricingInteger(item.unit_price || 0)}</td>
                                                          <td className="px-2 py-1 text-right text-xs text-gray-900">{formatPricingInteger(item.line_total || 0)}</td>
                                                        </tr>
                                                      ))}
                                                      <tr className="bg-gray-50">
                                                        <td className="px-2 py-1 text-xs font-semibold text-gray-700" colSpan={4}>
                                                          Subtotal
                                                        </td>
                                                        <td className="px-2 py-1 text-right text-xs font-semibold text-gray-900">
                                                          {formatPricingInteger(sectionSubtotal)}
                                                        </td>
                                                      </tr>
                                                    </tbody>
                                                  </table>
                                                </div>
                                              </div>
                                            );
                                          });
                                        })()}
                                      </div>
                                    )}

                                    <div className="mt-2 rounded border border-gray-200 bg-gray-50 px-2 py-1">
                                      <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-600">Reconciliation</p>
                                      <p className="text-xs text-gray-700">Σ(Resource Qty × Unit Price): {formatPricingInteger(breakdownTotal)}</p>
                                      <p className="text-xs text-gray-700">System Generated Price: {formatPricingInteger(systemGeneratedPrice)}</p>
                                      <p className="text-xs text-gray-700">Delta: {formatPricingInteger(reconciliationDelta)}</p>
                                    </div>
                                  </div>
                                );
                              })()}

                              <div className="mt-1 rounded border border-gray-200 bg-gray-50 px-2 py-1">
                                <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-600">Baseline Rationale</p>
                                <p className="text-xs text-gray-600">
                                  Source: {getBaselineSourceLabel(quote.baseline_source)} • {quote.baseline_source === 'forecast_catalog' ? 'Resource entries' : 'Historical samples'}: {quote.baseline_sample_size || 0}
                                </p>
                                <p className="text-xs text-gray-600">{getBaselineRationaleSummary(quote)}</p>
                                <p className="text-xs text-gray-600">
                                  Forecast context: Cards {Number(project.card_volume_forecast_5y || 0).toLocaleString()} (5Y) / {Number(project.card_volume_forecast_10y || 0).toLocaleString()} (10Y), Txns {Number(project.transaction_volume_forecast_5y || 0).toLocaleString()} (5Y) / {Number(project.transaction_volume_forecast_10y || 0).toLocaleString()} (10Y)
                                </p>
                              </div>
                            </>
                          )}
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-3 text-sm text-gray-900 align-top">
                      {quote.status === 'draft' ? (
                        editingQuotationId === quote.id ? (
                          <div className="inline-flex flex-wrap items-start gap-2">
                            <div className="flex flex-col gap-1">
                              <label className="text-[11px] font-medium text-gray-600" htmlFor={`discount-percentage-${quote.id}`}>
                                Discount %
                              </label>
                              <input
                                id={`discount-percentage-${quote.id}`}
                                type="number"
                                min={0}
                                max={100}
                                step="0.01"
                                value={quotationEditForm.discount_percentage}
                                onChange={(e) =>
                                  setQuotationEditForm((prev) => ({ ...prev, discount_percentage: e.target.value }))
                                }
                                className="w-24 px-2 py-1 text-xs border border-gray-300 rounded"
                                aria-label="Discount percentage"
                              />
                            </div>
                            <div className="flex flex-col gap-1">
                              <label className="text-[11px] font-medium text-gray-600" htmlFor={`margin-percentage-${quote.id}`}>
                                Margin %
                              </label>
                              <input
                                id={`margin-percentage-${quote.id}`}
                                type="number"
                                min={0}
                                max={100}
                                step="0.01"
                                value={quotationEditForm.margin_percentage}
                                onChange={(e) =>
                                  setQuotationEditForm((prev) => ({ ...prev, margin_percentage: e.target.value }))
                                }
                                className="w-24 px-2 py-1 text-xs border border-gray-300 rounded"
                                aria-label="Margin percentage"
                              />
                            </div>
                          </div>
                        ) : (
                          <span className="text-xs text-gray-700">
                            Discount {Number(quote.discount_percentage || 0).toFixed(2)}% • Margin {Number(quote.margin_percentage || 0).toFixed(2)}%
                          </span>
                        )
                      ) : (
                        <span className="text-xs text-gray-500">-</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-sm align-top">
                      {quote.applied_margin_rule_name ? (
                        <div className="space-y-1">
                          <p className="text-xs font-medium text-gray-800 break-words">{quote.applied_margin_rule_name}</p>
                          <p className="text-[11px] text-gray-500">
                            {quote.applied_margin_rule_applied_at ? formatDateTime(quote.applied_margin_rule_applied_at) : 'Applied'}
                          </p>
                        </div>
                      ) : (
                        <span className="text-xs text-gray-500">No applied rule</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-sm align-top">
                      <span className={`inline-flex px-2 py-1 text-xs font-medium rounded-full ${
                        quote.status === 'draft' ? 'bg-gray-100 text-gray-700' :
                        quote.status === 'approved' ? 'bg-green-100 text-green-700' :
                        'bg-blue-100 text-blue-700'
                      }`}>
                        {quote.status}
                      </span>
                      <p className="mt-1 text-[11px] text-gray-500">{quote.sent_at ? formatDateTime(quote.sent_at) : '-'}</p>
                    </td>
                    <td className="px-3 py-3 text-right align-top">
                      <div className="inline-flex flex-wrap items-center justify-end gap-x-2 gap-y-1">
                        <button
                          onClick={() =>
                            setExpandedBreakdownQuotationId((prev) => (prev === quote.id ? null : quote.id))
                          }
                          className="text-primary-600 hover:text-primary-700 text-xs"
                        >
                          Pricing Breakdown
                        </button>
                      {quote.status === 'draft' ? (
                        <>
                          {editingQuotationId === quote.id ? (
                            <>
                              <button
                                onClick={() => saveQuotationEdit(quote.id)}
                                disabled={updatingQuotationId === quote.id}
                                className="text-primary-600 hover:text-primary-700 text-xs disabled:opacity-60"
                              >
                                Save
                              </button>
                              <button
                                onClick={() => setEditingQuotationId(null)}
                                className="text-gray-600 hover:text-gray-800 text-xs"
                              >
                                Cancel
                              </button>
                            </>
                          ) : (
                            <>
                              <button
                                onClick={() => beginEditQuotation(quote)}
                                disabled={updatingQuotationId === quote.id || deletingQuotationId === quote.id}
                                className="text-primary-600 hover:text-primary-700 text-xs disabled:opacity-60"
                              >
                                Manual Adjustment
                              </button>
                              <button
                                onClick={() => releaseQuotation(quote.id)}
                                disabled={updatingQuotationId === quote.id || deletingQuotationId === quote.id}
                                className="text-green-600 hover:text-green-700 text-xs disabled:opacity-60"
                              >
                                Release
                              </button>
                              <button
                                onClick={() => deleteDraftQuotation(quote.id)}
                                disabled={deletingQuotationId === quote.id || updatingQuotationId === quote.id}
                                className="text-red-600 hover:text-red-700 text-xs disabled:opacity-60"
                              >
                                Delete
                              </button>
                            </>
                          )}
                        </>
                      ) : quote.status === 'approved' ? (
                        <button
                          onClick={() => sendQuotation(quote.id)}
                          disabled={updatingQuotationId === quote.id}
                          className="text-blue-600 hover:text-blue-700 text-xs disabled:opacity-60"
                        >
                          Send
                        </button>
                      ) : (
                        <span
                          className="text-xs text-gray-500"
                          title="Released or sent quotations are immutable. Create a new draft version to make changes."
                        >
                          Locked
                        </span>
                      )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {activeTab === 'chat' && (
          <div className="bg-white rounded-lg shadow-sm border border-gray-200 h-[calc(100vh-240px)] min-h-[460px] max-h-[760px] flex flex-col">
            <div className="p-4 border-b border-gray-200">
              <h3 className="font-semibold text-gray-900">AI Pricing Assistant</h3>
            </div>
            <div ref={chatScrollRef} className="flex-1 min-h-0 p-4 overflow-y-auto">
              {chatMessages.map((message, index) => (
                <div key={`${message.role}-${index}`} className="flex gap-3 mb-4">
                  <div
                    className={`w-8 h-8 rounded-full flex items-center justify-center text-sm ${
                      message.role === 'assistant'
                        ? 'bg-primary-100 text-primary-600'
                        : 'bg-gray-200 text-gray-700'
                    }`}
                  >
                    {message.role === 'assistant' ? 'AI' : 'You'}
                  </div>
                  <div className="bg-gray-100 rounded-lg px-4 py-2 max-w-md">
                    <p className="text-sm text-gray-900 whitespace-pre-line">
                      {message.role === 'assistant' && message.text === 'thinking...'
                        ? `thinking${'.'.repeat(thinkingDotsFrame + 1)}`
                        : message.text}
                    </p>
                    {message.role === 'assistant' && (
                      message.pricingResult
                      || (message.sources && message.sources.length > 0)
                      || message.agentMode
                      || (message.agentTrace && message.agentTrace.length > 0)
                    ) && (
                      <div className="mt-2 space-y-1 border-t border-gray-200 pt-2">
                        {message.pricingResult && (
                          <div className="text-xs text-gray-700 space-y-0.5">
                            <p className="font-medium text-gray-800">Pricing Details</p>
                            {message.pricingResult.matchedItem && <p>Item: {message.pricingResult.matchedItem}</p>}
                            {message.pricingResult.sku && <p>SKU: {message.pricingResult.sku}</p>}
                            {message.pricingResult.unitPrice && message.pricingResult.currency && (
                              <p>Unit: {message.pricingResult.unitPrice} {message.pricingResult.currency}</p>
                            )}
                            {message.pricingResult.quantity && <p>Quantity: {message.pricingResult.quantity}</p>}
                            {message.pricingResult.totalPrice && message.pricingResult.currency && (
                              <p>Total: {message.pricingResult.totalPrice} {message.pricingResult.currency}</p>
                            )}
                            {message.pricingResult.formula && <p>Formula: {message.pricingResult.formula}</p>}
                          </div>
                        )}

                        {message.sources && message.sources.length > 0 && (
                          <div className="text-xs text-gray-700 space-y-1">
                            <p className="font-medium text-gray-800">Sources</p>
                            {message.sources.map((source, sourceIndex) => (
                              <div key={`${source.sourceRef}-${sourceIndex}`} className="rounded bg-gray-50 border border-gray-200 px-2 py-1">
                                <p>Type: {source.sourceType}</p>
                                <p>Ref: {source.sourceRef}</p>
                                {source.evidenceSnippet && <p className="text-gray-600">Evidence: {source.evidenceSnippet}</p>}
                              </div>
                            ))}
                          </div>
                        )}

                        {(message.confidence || typeof message.fallbackUsed === 'boolean') && (
                          <p className="text-xs text-gray-500">
                            {message.confidence ? `Confidence: ${message.confidence}` : ''}
                            {message.confidence && typeof message.fallbackUsed === 'boolean' ? ' · ' : ''}
                            {typeof message.fallbackUsed === 'boolean' ? `Fallback used: ${message.fallbackUsed ? 'Yes' : 'No'}` : ''}
                          </p>
                        )}

                        {(message.agentMode || (message.agentTrace && message.agentTrace.length > 0)) && (
                          <div className="text-xs text-gray-600 space-y-0.5">
                            <p className="font-medium text-gray-800">Agent Execution</p>
                            {message.agentMode && <p>Mode: {message.agentMode}</p>}
                            {message.agentTrace && message.agentTrace.length > 0 && (
                              <p>Trace: {message.agentTrace.join(' → ')}</p>
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ))}
              <div ref={chatEndRef} />
            </div>
            <div className="p-3 border-t border-gray-200 bg-gray-50/60">
              <div className="flex gap-2 items-end">
                <textarea
                  placeholder="Ask about pricing, requirements, or TCO..."
                  value={chatInput}
                  disabled={chatSending}
                  rows={3}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                      e.preventDefault();
                      sendChat();
                    }
                  }}
                  className="flex-1 px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500 resize-y min-h-[72px] max-h-40"
                />
                <button
                  onClick={sendChat}
                  disabled={chatSending}
                  className="px-4 py-2 bg-primary-600 text-white rounded-md hover:bg-primary-700 disabled:opacity-60 disabled:cursor-not-allowed"
                >
                  {chatSending ? 'Sending...' : 'Send'}
                </button>
              </div>
              <p className="mt-1 text-xs text-gray-500">Use Ctrl+Enter (or Cmd+Enter on Mac) to send.</p>
              {chatError && <p className="mt-2 text-sm text-red-600">{chatError}</p>}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
