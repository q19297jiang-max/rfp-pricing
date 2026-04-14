import { useParams, useNavigate } from 'react-router-dom';
import RfpPublisher from '../components/rfp/RfpPublisher';

export default function RFPPublisherPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  return (
    <RfpPublisher
      onPublished={() => navigate(`/bank/projects/${id}`)}
      onCancel={() => navigate(`/bank/projects/${id}`)}
    />
  );
}
