import { useAuth } from '../hooks/useAuth';
import { useNavigate } from 'react-router-dom';
import { useState, useEffect } from 'react';
import { vendorService } from '../services/vendor.service';
import type { VendorInvitation, VendorBidStatus, Project } from '../types';

export default function VendorDashboardPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [invitations, setInvitations] = useState<VendorInvitation[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [bidStatus, setBidStatus] = useState<VendorBidStatus | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        const [invs, projs, bids] = await Promise.all([
          vendorService.getInvitations(),
          vendorService.getProjects(),
          vendorService.getBidStatus(),
        ]);
        setInvitations(invs.filter(i => ['pending', 'sent', 'viewed'].includes(i.status)).slice(0, 3));
        setProjects(projs.slice(0, 5));
        setBidStatus(bids);
      } catch {
        // graceful degradation
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  const getInvitationBadgeStyles = (status: VendorInvitation['status']) => {
    const styles: Record<string, string> = {
      pending: 'bg-yellow-100 text-yellow-700',
      sent: 'bg-blue-100 text-blue-700',
      viewed: 'bg-indigo-100 text-indigo-700',
      accepted: 'bg-green-100 text-green-700',
      declined: 'bg-red-100 text-red-700',
      responded: 'bg-purple-100 text-purple-700',
    };
    return styles[status] || 'bg-gray-100 text-gray-700';
  };

  const getProjectBadgeStyles = (status: Project['status']) => {
    const styles: Record<string, string> = {
      draft: 'bg-gray-100 text-gray-700',
      under_review: 'bg-yellow-100 text-yellow-700',
      submitted: 'bg-blue-100 text-blue-700',
      won: 'bg-green-100 text-green-700',
      lost: 'bg-red-100 text-red-700',
      archived: 'bg-gray-200 text-gray-500',
    };
    return styles[status] || 'bg-gray-100 text-gray-700';
  };

  const Skeleton = () => (
    <div className="animate-pulse space-y-3 p-4">
      {[1, 2, 3].map(i => (
        <div key={i} className="flex justify-between">
          <div className="flex-1">
            <div className="h-4 bg-gray-200 rounded w-3/4 mb-1"></div>
            <div className="h-3 bg-gray-200 rounded w-1/2"></div>
          </div>
          <div className="h-6 bg-gray-200 rounded-full w-16 ml-2"></div>
        </div>
      ))}
    </div>
  );

  return (
    <div className="p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Vendor Dashboard</h1>
        <p className="mt-1 text-gray-600">
          Welcome back, <span className="font-medium">{user?.username}</span> · Vendor Portal
        </p>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        {loading ? (
          <>
            {[1, 2, 3, 4].map(i => (
              <div key={i} className="bg-white rounded-lg shadow-sm p-6 border border-gray-200 animate-pulse">
                <div className="h-4 bg-gray-200 rounded w-24 mb-2"></div>
                <div className="h-8 bg-gray-200 rounded w-16 mt-3"></div>
              </div>
            ))}
          </>
        ) : bidStatus ? (
          <>
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Open Invitations</p>
              <p className="text-3xl font-bold text-indigo-700 mt-2">{bidStatus.invitations.open}</p>
              <p className="text-sm text-indigo-500 mt-1">Awaiting response</p>
            </div>
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Submitted Bids</p>
              <p className="text-3xl font-bold text-blue-700 mt-2">{bidStatus.bids.submitted}</p>
              <p className="text-sm text-blue-500 mt-1">Bids submitted</p>
            </div>
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Bids Won</p>
              <p className="text-3xl font-bold text-green-700 mt-2">{bidStatus.bids.won}</p>
              <p className="text-sm text-green-500 mt-1">Successful bids</p>
            </div>
            <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
              <p className="text-sm font-medium text-gray-600">Bids Lost</p>
              <p className="text-3xl font-bold text-red-600 mt-2">{bidStatus.bids.lost}</p>
              <p className="text-sm text-red-400 mt-1">Unsuccessful bids</p>
            </div>
          </>
        ) : null}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Active RFP Invitations */}
        <div className="bg-white rounded-lg shadow-sm border border-gray-200">
          <div className="p-4 border-b border-gray-200 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-gray-900">Active Invitations</h2>
            <button
              onClick={() => navigate('/vendor/invitations')}
              className="text-sm text-indigo-600 hover:text-indigo-700 font-medium"
            >
              View all
            </button>
          </div>
          <div className="divide-y divide-gray-200">
            {loading ? (
              <Skeleton />
            ) : invitations.length === 0 ? (
              <div className="p-4 text-center text-gray-500">
                <p>No pending invitations</p>
                <button
                  onClick={() => navigate('/vendor/invitations')}
                  className="mt-2 text-indigo-600 hover:text-indigo-700 font-medium text-sm"
                >
                  Check all invitations
                </button>
              </div>
            ) : (
              invitations.map(inv => (
                <div
                  key={inv.id}
                  onClick={() => navigate(`/vendor/invitations/${inv.id}`)}
                  className="p-4 hover:bg-gray-50 transition-colors cursor-pointer"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex-1 min-w-0">
                      <p className="font-medium text-gray-900 truncate">
                        {inv.bank_project?.name || `RFP #${inv.project_id}`}
                      </p>
                      <p className="text-sm text-gray-500 truncate">
                        {inv.bank_project?.customer_name || '—'}
                      </p>
                      {inv.bank_project?.rfp_deadline && (
                        <p className="text-xs text-red-500 mt-1">
                          Deadline: {new Date(inv.bank_project.rfp_deadline).toLocaleDateString()}
                        </p>
                      )}
                    </div>
                    <span className={`px-2 py-1 text-xs font-medium rounded-full ml-2 capitalize ${getInvitationBadgeStyles(inv.status)}`}>
                      {inv.status}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* My Bid Pipeline + Quick Actions */}
        <div className="space-y-6">
          {/* My Bid Pipeline */}
          <div className="bg-white rounded-lg shadow-sm border border-gray-200">
            <div className="p-4 border-b border-gray-200 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-gray-900">My Bid Pipeline</h2>
              <button
                onClick={() => navigate('/vendor/projects')}
                className="text-sm text-indigo-600 hover:text-indigo-700 font-medium"
              >
                View all
              </button>
            </div>
            <div className="divide-y divide-gray-200">
              {loading ? (
                <Skeleton />
              ) : projects.length === 0 ? (
                <div className="p-4 text-center text-gray-500">
                  <p>No projects yet</p>
                  <button
                    onClick={() => navigate('/vendor/invitations')}
                    className="mt-2 text-indigo-600 hover:text-indigo-700 font-medium text-sm"
                  >
                    Accept an invitation to start
                  </button>
                </div>
              ) : (
                projects.map(project => (
                  <div
                    key={project.id}
                    onClick={() => navigate(`/vendor/projects/${project.id}`)}
                    className="p-4 hover:bg-gray-50 transition-colors cursor-pointer"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex-1 min-w-0">
                        <p className="font-medium text-gray-900 truncate">{project.name}</p>
                        <p className="text-sm text-gray-500 truncate">{project.customer_name}</p>
                      </div>
                      <span className={`px-2 py-1 text-xs font-medium rounded-full ml-2 ${getProjectBadgeStyles(project.status)}`}>
                        {project.status?.replace('_', ' ')}
                      </span>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Quick Actions */}
          <div className="bg-white rounded-lg shadow-sm border border-gray-200">
            <div className="p-4 border-b border-gray-200">
              <h2 className="text-lg font-semibold text-gray-900">Quick Actions</h2>
            </div>
            <div className="p-4 grid grid-cols-2 gap-3">
              <button
                onClick={() => navigate('/vendor/invitations')}
                className="p-3 border-2 border-dashed border-gray-300 rounded-lg hover:border-indigo-400 hover:bg-indigo-50 transition-colors text-left"
              >
                <svg className="w-6 h-6 text-indigo-600 mb-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                </svg>
                <p className="font-medium text-gray-900 text-sm">View Invitations</p>
              </button>
              <button
                onClick={() => navigate('/vendor/projects')}
                className="p-3 border-2 border-dashed border-gray-300 rounded-lg hover:border-indigo-400 hover:bg-indigo-50 transition-colors text-left"
              >
                <svg className="w-6 h-6 text-indigo-600 mb-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                <p className="font-medium text-gray-900 text-sm">My Projects</p>
              </button>
              <button
                onClick={() => {
                  if (projects.length > 0) navigate(`/vendor/projects/${projects[0].id}?tab=chat`);
                  else navigate('/vendor/invitations');
                }}
                className="p-3 border-2 border-dashed border-gray-300 rounded-lg hover:border-indigo-400 hover:bg-indigo-50 transition-colors text-left col-span-2"
              >
                <svg className="w-6 h-6 text-indigo-600 mb-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
                </svg>
                <p className="font-medium text-gray-900 text-sm">AI Pricing Assistant</p>
                <p className="text-xs text-gray-500">Get cost estimates for your bid</p>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
