import { useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowRight, Info } from 'lucide-react';

/**
 * Customization Builder Page
 *
 * Note: The customization builder has been integrated into the
 * AI Estimation Wizard as Step 4. This page redirects to the wizard.
 */
export default function CustomizationBuilderPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  useEffect(() => {
    if (id) {
      navigate(`/bank/projects/${id}/estimate`, { replace: true });
    }
  }, [id, navigate]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50">
      <div className="max-w-md w-full bg-white rounded-lg shadow-lg p-8 text-center">
        <Info className="h-12 w-12 text-primary-600 mx-auto mb-4" />
        <h2 className="text-xl font-bold text-gray-900 mb-2">
          Customization Builder Moved
        </h2>
        <p className="text-gray-600 mb-6">
          The customization builder is now part of the AI Estimation Wizard.
          You can manage customizations in Step 4 of the estimation workflow.
        </p>
        <button
          onClick={() => id && navigate(`/bank/projects/${id}/estimate`)}
          className="inline-flex items-center gap-2 px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700"
        >
          Go to Estimation Wizard
          <ArrowRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
