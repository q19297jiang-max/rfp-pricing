import { useEffect, useState, useCallback } from 'react';
import type { Document } from '../types';
import { projectsService } from '../services/projects.service';

export function useProjectDocuments(
  projectId: number | null,
  enabled: boolean,
  enablePolling: boolean = enabled
) {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const hasNonTerminal = documents.some((d) =>
    d.parse_status === 'pending' || d.parse_status === 'processing'
  );
  const polling = enabled && enablePolling && hasNonTerminal;

  const fetchDocuments = useCallback(async () => {
    if (!projectId || !enabled) return;
    try {
      setLoading(true);
      const data = await projectsService.getProjectDocuments(projectId);
      setDocuments(data);
      setError(null);
    } catch (e) {
      setError('Failed to load documents');
    } finally {
      setLoading(false);
    }
  }, [projectId, enabled]);

  const upload = useCallback(
    async (file: File) => {
      if (!projectId) return;
      try {
        setUploading(true);
        await projectsService.uploadDocument(projectId, file);
        await fetchDocuments();
      } catch (e) {
        setError('Failed to upload document');
      } finally {
        setUploading(false);
      }
    },
    [projectId, fetchDocuments]
  );

  useEffect(() => {
    if (!enabled || !projectId) return;
    fetchDocuments();
  }, [enabled, projectId, fetchDocuments]);

  useEffect(() => {
    if (!polling || !projectId) return;

    const interval = setInterval(() => {
      fetchDocuments();
    }, 5000);

    return () => clearInterval(interval);
  }, [polling, projectId, fetchDocuments]);

  return {
    documents,
    loading,
    uploading,
    error,
    polling,
    refresh: fetchDocuments,
    upload,
  };
}
