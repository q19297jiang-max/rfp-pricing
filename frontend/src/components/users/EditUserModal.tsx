import { useState } from 'react';
import type { User, UserUpdate } from '../../types';

interface EditUserModalProps {
  user: User;
  onClose: () => void;
  onSubmit: (data: UserUpdate) => Promise<boolean>;
  loading: boolean;
  error?: string | null;
}

export default function EditUserModal({ user, onClose, onSubmit, loading, error }: EditUserModalProps) {
  const [formData, setFormData] = useState<UserUpdate>({
    email: user.email,
    role: user.role,
    is_active: user.is_active,
  });
  const [errors, setErrors] = useState<Partial<Record<keyof UserUpdate, string>>>({});
  const [apiError, setApiError] = useState<string | null>(null);

  const validateForm = (): boolean => {
    const newErrors: Partial<Record<keyof UserUpdate, string>> = {};

    if (formData.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formData.email)) {
      newErrors.email = 'Please enter a valid email address';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setApiError(null);

    if (!validateForm()) {
      return;
    }

    const success = await onSubmit(formData);
    if (!success) {
      setApiError(error || 'Failed to update user. Please try again.');
    }
  };

  const roleDescriptions: Record<User['role'], string> = {
    admin: 'Full system access, user management, catalog administration',
    bank_admin: 'Full bank workflow access: estimation, baseline approval (all stages), RFP publish — ideal for demos',
    bank_user: 'Create projects, run AI estimation, submit baselines for approval',
    bank_executive: 'Executive sign-off on baselines, access financial dashboards',
    sales: 'Vendor side: receive RFP invitations, manage quotations, submit bids',
    finance: 'Access P&L dashboards, financial reports, margin analysis',
    architect: 'Technical review: approve baseline technical stage, solution configuration',
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-md mx-4">
        {/* Header */}
        <div className="flex items-center justify-between p-6 border-b border-gray-200">
          <h2 className="text-xl font-semibold text-gray-900">Edit User</h2>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600 transition-colors"
            disabled={loading}
          >
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* User Info */}
        <div className="px-6 pt-4 pb-2 bg-gray-50">
          <p className="text-sm text-gray-600">
            Editing: <span className="font-medium text-gray-900">{user.username}</span>
          </p>
        </div>

        {/* API Error Message */}
        {apiError && (
          <div className="px-6 pt-4">
            <div className="p-3 bg-red-50 text-red-600 text-sm rounded-md">
              {apiError}
            </div>
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit}>
          <div className="p-6 space-y-4">
            {/* Email */}
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-gray-700 mb-1">
                Email
              </label>
              <input
                type="email"
                id="email"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                className={`w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500 ${
                  errors.email ? 'border-red-500' : 'border-gray-300'
                }`}
                placeholder="user@example.com"
                disabled={loading}
              />
              {errors.email && <p className="mt-1 text-sm text-red-600">{errors.email}</p>}
            </div>

            {/* Role */}
            <div>
              <label htmlFor="role" className="block text-sm font-medium text-gray-700 mb-1">
                Role
              </label>
              <select
                id="role"
                value={formData.role}
                onChange={(e) => setFormData({ ...formData, role: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary-500"
                disabled={loading}
              >
                <option value="bank_admin">Bank Admin (Demo)</option>
                <option value="bank_user">Bank User</option>
                <option value="bank_executive">Bank Executive</option>
                <option value="sales">Sales (Vendor)</option>
                <option value="architect">Architect</option>
                <option value="finance">Finance</option>
                <option value="admin">System Admin</option>
              </select>
              <p className="mt-1 text-sm text-gray-500">{roleDescriptions[formData.role as User['role']]}</p>
            </div>

            {/* Status */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Status
              </label>
              <div className="flex items-center space-x-4">
                <label className="flex items-center">
                  <input
                    type="radio"
                    name="status"
                    checked={formData.is_active === true}
                    onChange={() => setFormData({ ...formData, is_active: true })}
                    className="w-4 h-4 text-primary-600 border-gray-300 focus:ring-primary-500"
                    disabled={loading}
                  />
                  <span className="ml-2 text-sm text-gray-700">Active</span>
                </label>
                <label className="flex items-center">
                  <input
                    type="radio"
                    name="status"
                    checked={formData.is_active === false}
                    onChange={() => setFormData({ ...formData, is_active: false })}
                    className="w-4 h-4 text-primary-600 border-gray-300 focus:ring-primary-500"
                    disabled={loading}
                  />
                  <span className="ml-2 text-sm text-gray-700">Inactive</span>
                </label>
              </div>
              {!formData.is_active && (
                <p className="mt-2 text-sm text-amber-600 flex items-center">
                  <svg className="w-4 h-4 mr-1" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
                  </svg>
                  User will not be able to log in
                </p>
              )}
            </div>

            {/* Password Reset (placeholder) */}
            <div className="pt-2 border-t border-gray-200">
              <button
                type="button"
                className="text-sm text-primary-600 hover:text-primary-700 font-medium disabled:opacity-50"
                disabled={loading}
              >
                + Reset Password (coming soon)
              </button>
            </div>
          </div>

          {/* Actions */}
          <div className="flex justify-end gap-3 p-6 border-t border-gray-200">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-gray-700 bg-gray-100 rounded-md hover:bg-gray-200 transition-colors"
              disabled={loading}
            >
              Cancel
            </button>
                <button
              type="submit"
              className="px-4 py-2 text-white bg-primary-600 rounded-md hover:bg-primary-700 transition-colors disabled:opacity-50"
              disabled={loading}
            >
              {loading ? 'Saving...' : 'Save Changes'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
