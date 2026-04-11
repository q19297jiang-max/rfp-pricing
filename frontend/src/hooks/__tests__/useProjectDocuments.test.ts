import { act, renderHook, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useProjectDocuments } from '../useProjectDocuments';
import { projectsService } from '../../services/projects.service';

vi.mock('../../services/projects.service', () => ({
  projectsService: {
    getProjectDocuments: vi.fn(),
    uploadDocument: vi.fn(),
  },
}));
const mockGetDocs = projectsService.getProjectDocuments as any;
const mockUpload = projectsService.uploadDocument as any;

describe('useProjectDocuments', () => {
  const projectId = 1;

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('fetches documents on mount when enabled', async () => {
    mockGetDocs.mockResolvedValueOnce([]);

    const { result } = renderHook(() => useProjectDocuments(projectId, true));

    expect(result.current.loading).toBe(true);

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(mockGetDocs).toHaveBeenCalledWith(projectId);
    expect(result.current.documents).toEqual([]);
    expect(result.current.error).toBeNull();
  });

  it('uploads document and refreshes list', async () => {
    mockGetDocs.mockResolvedValueOnce([]).mockResolvedValueOnce([
      { id: 1, project_id: 1, filename: 'test.txt', file_type: 'txt', s3_key: 's3://x', uploaded_at: new Date().toISOString(), parse_status: 'pending' },
    ]);
    mockUpload.mockResolvedValueOnce({});

    const { result } = renderHook(() => useProjectDocuments(projectId, true));

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    const file = new File(['hello'], 'test.txt', { type: 'text/plain' });
    await act(async () => {
      await result.current.upload(file);
    });

    expect(mockUpload).toHaveBeenCalled();
    expect(mockGetDocs).toHaveBeenCalledTimes(2);
    await waitFor(() => {
      expect(result.current.documents).toHaveLength(1);
    });
  });

  it('starts polling when there are non-terminal documents', async () => {
    let intervalCallback: (() => void) | null = null;
    const setIntervalSpy = vi
      .spyOn(globalThis, 'setInterval')
      .mockImplementation((cb: TimerHandler) => {
        intervalCallback = cb as () => void;
        return 1 as unknown as ReturnType<typeof setInterval>;
      });
    const clearIntervalSpy = vi
      .spyOn(globalThis, 'clearInterval')
      .mockImplementation(() => {});

    mockGetDocs
      .mockResolvedValueOnce([
        { id: 1, project_id: 1, filename: 'test.txt', file_type: 'txt', s3_key: 's3://x', uploaded_at: new Date().toISOString(), parse_status: 'pending' },
      ])
      .mockResolvedValueOnce([
        { id: 1, project_id: 1, filename: 'test.txt', file_type: 'txt', s3_key: 's3://x', uploaded_at: new Date().toISOString(), parse_status: 'processing' },
      ]);

    renderHook(() => useProjectDocuments(projectId, true));

    await waitFor(() => {
      expect(mockGetDocs).toHaveBeenCalledTimes(1);
    });
    expect(setIntervalSpy).toHaveBeenCalled();

    await act(async () => {
      intervalCallback?.();
    });

    await waitFor(() => {
      expect(mockGetDocs).toHaveBeenCalledTimes(2);
    });

    setIntervalSpy.mockRestore();
    clearIntervalSpy.mockRestore();
  });
});
