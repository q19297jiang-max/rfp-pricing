import { useParams, useNavigate } from 'react-router-dom';
import EstimationWizard from '../components/estimation/EstimationWizard';

export default function ProjectEstimationPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  return (
    <EstimationWizard
      onComplete={() => navigate(`/bank/projects/${id}`)}
      onCancel={() => navigate(`/bank/projects/${id}`)}
    />
  );
}
