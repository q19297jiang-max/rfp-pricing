import { useState, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { vendorService } from '../services/vendor.service';
import type { VendorInvitation } from '../types';

export default function VendorRFPDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [invitation, setInvitation] = useState<VendorInvitation | null>(null);
  const [loading, setLoading] = useState(true);
  const [accepting, setAccepting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    vendorService.getInvitation(Number(id))
      .then(setInvitation)
      .catch(() => setError('Failed to load invitation details'))
      .finally(() => setLoading(false));
  }, [id]);

  const handleStartQuote = async () => {
    if (!invitation) return;
    try {
      setAccepting(true);
      const result = await vendorService.acceptInvitation(invitation.id);
      navigate(`/vendor/projects/${result.vendor_project_id}?tab=quotations`);
    } catch {
      setError('Failed to start quote. Please try again.');
    } finally {
      setAccepting(false);
    }
  };

  const handleContinueQuote = () => {
    if (invitation?.vendor_project_id) {
      navigate(`/vendor/projects/${invitation.vendor_project_id}?tab=quotations`);
    }
  };

  const formatDate = (dateStr?: string | null) => {
    if (!dateStr) return '—';
    const d = new Date(dateStr);
    return isNaN(d.getTime()) ? '—' : d.toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' });
  };

  const formatNumber = (n?: number | null) => {
    if (n == null) return '—';
    return n.toLocaleString();
  };

  if (loading) {
    return (
      <div className="p-8 text-center">
        <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-indigo-600 mx-auto"></div>
        <p className="mt-3 text-gray-500">Loading invitation...</p>
      </div>
    );
  }

  if (error || !invitation) {
    return (
      <div className="p-8">
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700">
          {error || 'Invitation not found'}
        </div>
        <button onClick={() => navigate('/vendor/invitations')} className="mt-4 text-indigo-600 hover:text-indigo-700 font-medium">
          ← Back to Invitations
        </button>
      </div>
    );
  }

  const { bank_project, rfp_draft } = invitation;

  return (
    <div className="p-8 max-w-4xl mx-auto">
      {/* Back link */}
      <button
        onClick={() => navigate('/vendor/invitations')}
        className="flex items-center gap-1 text-sm text-indigo-600 hover:text-indigo-700 font-medium mb-6"
      >
        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
        </svg>
        Back to Invitations
      </button>

      {/* Header */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6 mb-6">
        <div className="flex items-start justify-between">
          <div>
            <h1 className="text-2xl font-bold text-gray-900">
              {bank_project?.name || rfp_draft?.title || `RFP Invitation #${invitation.id}`}
            </h1>
            {bank_project?.project_code && (
              <p className="text-sm text-gray-500 mt-1">{bank_project.project_code}</p>
            )}
            {bank_project?.customer_name && (
              <p className="text-gray-700 mt-1">
                <span className="font-medium">Bank / Customer:</span> {bank_project.customer_name}
                {bank_project.region && <span className="text-gray-500"> · {bank_project.region}</span>}
              </p>
            )}
          </div>
          <span className={`px-3 py-1 text-sm font-medium rounded-full capitalize
            ${invitation.status === 'accepted' ? 'bg-green-100 text-green-700' :
              invitation.status === 'viewed' ? 'bg-indigo-100 text-indigo-700' :
              'bg-yellow-100 text-yellow-700'}`}>
            {invitation.status}
          </span>
        </div>

        {bank_project?.rfp_deadline && (
          <div className="mt-4 flex items-center gap-2 text-sm text-red-600 font-medium">
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
            </svg>
            RFP Deadline: {formatDate(bank_project.rfp_deadline)}
          </div>
        )}
      </div>

      {/* Volume Metrics for Quote Sizing */}
      {bank_project && (bank_project.card_volume_forecast_5y > 0 || bank_project.transaction_volume_forecast_5y > 0) && (
        <div className="bg-indigo-50 border border-indigo-200 rounded-lg p-6 mb-6">
          <h2 className="text-lg font-semibold text-indigo-900 mb-3">Volume Metrics (for Quote Sizing)</h2>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <p className="text-sm text-indigo-700 font-medium">Card Volume (5Y Forecast)</p>
              <p className="text-xl font-bold text-indigo-900">{formatNumber(bank_project.card_volume_forecast_5y)}</p>
            </div>
            <div>
              <p className="text-sm text-indigo-700 font-medium">Transaction Volume (5Y Forecast)</p>
              <p className="text-xl font-bold text-indigo-900">{formatNumber(bank_project.transaction_volume_forecast_5y)}</p>
            </div>
          </div>
        </div>
      )}

      {/* RFP Document */}
      {rfp_draft && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 mb-6">
          <div className="p-4 border-b border-gray-200">
            <h2 className="text-lg font-semibold text-gray-900">RFP Document</h2>
          </div>
          <div className="p-6 space-y-6">
            {rfp_draft.cover_letter && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-2">Cover Letter</h3>
                <p className="text-gray-700 whitespace-pre-wrap">{rfp_draft.cover_letter}</p>
              </div>
            )}
            {rfp_draft.requirements_summary && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-2">Requirements Summary</h3>
                <p className="text-gray-700 whitespace-pre-wrap">{rfp_draft.requirements_summary}</p>
              </div>
            )}
            {rfp_draft.scope_of_work && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-2">Scope of Work</h3>
                <p className="text-gray-700 whitespace-pre-wrap">{rfp_draft.scope_of_work}</p>
              </div>
            )}
            {rfp_draft.technical_requirements && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-2">Technical Requirements</h3>
                <p className="text-gray-700 whitespace-pre-wrap">{rfp_draft.technical_requirements}</p>
              </div>
            )}
            {rfp_draft.compliance_requirements && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-2">Compliance Requirements</h3>
                <p className="text-gray-700 whitespace-pre-wrap">{rfp_draft.compliance_requirements}</p>
              </div>
            )}
            {rfp_draft.evaluation_criteria && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-2">Evaluation Criteria</h3>
                <p className="text-gray-700 whitespace-pre-wrap">{rfp_draft.evaluation_criteria}</p>
              </div>
            )}
            {rfp_draft.timeline && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-2">Timeline</h3>
                <p className="text-gray-700 whitespace-pre-wrap">{rfp_draft.timeline}</p>
              </div>
            )}
            {rfp_draft.pricing_requirements && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-2">Pricing Requirements</h3>
                <p className="text-gray-700 whitespace-pre-wrap">{rfp_draft.pricing_requirements}</p>
              </div>
            )}
            {rfp_draft.terms_and_conditions && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide mb-2">Terms & Conditions</h3>
                <p className="text-gray-700 whitespace-pre-wrap">{rfp_draft.terms_and_conditions}</p>
              </div>
            )}
            {!rfp_draft.cover_letter && !rfp_draft.scope_of_work && !rfp_draft.requirements_summary && (
              <p className="text-gray-500 italic">RFP document details not yet available.</p>
            )}
          </div>
        </div>
      )}

      {/* CTA */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
        <h2 className="text-lg font-semibold text-gray-900 mb-2">Ready to Bid?</h2>
        <p className="text-gray-600 mb-4">
          {invitation.vendor_project_id
            ? 'You have already started a quote for this RFP. Continue where you left off.'
            : 'Accept this invitation to create your project workspace and start building your quotation.'}
        </p>

        {error && (
          <div className="mb-4 bg-red-50 border border-red-200 rounded p-3 text-red-700 text-sm">{error}</div>
        )}

        <div className="flex gap-3">
          {invitation.vendor_project_id ? (
            <button
              onClick={handleContinueQuote}
              className="px-6 py-2.5 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors font-medium"
            >
              Continue My Quote →
            </button>
          ) : (
            <button
              onClick={handleStartQuote}
              disabled={accepting}
              className="px-6 py-2.5 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors font-medium flex items-center gap-2"
            >
              {accepting && <span className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></span>}
              {accepting ? 'Starting...' : 'Start My Quote'}
            </button>
          )}
          <button
            onClick={() => navigate('/vendor/invitations')}
            className="px-6 py-2.5 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 transition-colors font-medium"
          >
            Back
          </button>
        </div>
      </div>
    </div>
  );
}
