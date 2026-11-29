import type {
  HardwareProfile,
  ProjectSummary,
  ProjectWorkspace,
  ProviderConfig,
  QCReport,
  WorkflowState,
} from '../types/studio';

const BACKEND_STORAGE_KEY = 'ai_animation_studio_backend_url';

// Support optional ?backend=https://... parameter for remote cloud/Vercel frontend + Colab/HF backend
if (typeof window !== 'undefined') {
  try {
    const params = new URLSearchParams(window.location.search);
    const paramUrl = params.get('backend');
    if (paramUrl !== null) {
      const cleaned = paramUrl.trim().replace(/\/+$/, '');
      if (cleaned) {
        window.localStorage.setItem(BACKEND_STORAGE_KEY, cleaned);
      } else {
        window.localStorage.removeItem(BACKEND_STORAGE_KEY);
      }
    }
  } catch {
    // ignore storage errors
  }
}

export function getBackendBaseUrl(): string {
  if (typeof window === 'undefined') return '';
  try {
    return (window.localStorage.getItem(BACKEND_STORAGE_KEY) || '').trim().replace(/\/+$/, '');
  } catch {
    return '';
  }
}

export function setBackendBaseUrl(url: string): void {
  if (typeof window === 'undefined') return;
  const cleaned = url.trim().replace(/\/+$/, '');
  try {
    if (cleaned) {
      window.localStorage.setItem(BACKEND_STORAGE_KEY, cleaned);
    } else {
      window.localStorage.removeItem(BACKEND_STORAGE_KEY);
    }
  } catch {
    // ignore
  }
}

export function resolveApiUrl(path: string): string {
  const base = getBackendBaseUrl();
  if (!base) return path;
  return `${base}${path.startsWith('/') ? path : `/${path}`}`;
}

export function resolveMediaUrl(path: string): string {
  if (!path) return path;
  if (/^https?:\/\//i.test(path)) return path;
  const base = getBackendBaseUrl();
  if (!base) return path;
  return `${base}${path.startsWith('/') ? path : `/${path}`}`;
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(resolveApiUrl(url), {
    headers: {
      ...(options?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...options?.headers,
    },
    ...options,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = data?.detail || data?.message || detail;
    } catch {
      detail = await res.text().catch(() => detail);
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHardware: () => request<HardwareProfile>('/api/hardware'),

  listProviders: (category?: string) =>
    request<{ providers: ProviderConfig[] }>(category ? `/api/providers?category=${encodeURIComponent(category)}` : '/api/providers'),

  listVoices: () =>
    request<{ voices: Record<string, Array<{ id: string; label: string; lang: string }>> }>('/api/providers/voices'),

  updateProvider: (
    providerId: string,
    payload: {
      enabled?: boolean;
      base_url?: string;
      selected_model?: string;
      api_key?: string;
      extra_secret?: string;
      config?: Record<string, unknown>;
    }
  ) =>
    request<{ provider: ProviderConfig }>(`/api/providers/${providerId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  testProvider: (providerId: string) =>
    request<{ ok: boolean; status: string; message: string; latency_ms?: number }>(`/api/providers/${providerId}/test`, {
      method: 'POST',
    }),

  downloadKokoro: () => request<{ ok: boolean }>('/api/providers/kokoro/download', { method: 'POST' }),

  listProjects: () => request<{ projects: ProjectSummary[] }>('/api/projects'),

  createProject: (payload: Record<string, unknown>) =>
    request<{ project: ProjectSummary }>('/api/projects', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getWorkspace: (projectId: string) => request<ProjectWorkspace>(`/api/projects/${projectId}`),

  updateProject: (projectId: string, payload: Record<string, unknown>) =>
    request<{ project: ProjectSummary }>(`/api/projects/${projectId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteProject: (projectId: string) =>
    request<{ ok: boolean }>(`/api/projects/${projectId}`, { method: 'DELETE' }),

  exportProject: (projectId: string) => request<Record<string, unknown>>(`/api/projects/${projectId}/export`),

  importProject: (bundle: Record<string, unknown>) =>
    request<{ project: ProjectSummary }>('/api/projects/import', {
      method: 'POST',
      body: JSON.stringify(bundle),
    }),

  // Workflow controls
  startWorkflow: (projectId: string) =>
    request<WorkflowState>(`/api/projects/${projectId}/workflow/start`, { method: 'POST' }),

  pauseWorkflow: (projectId: string) =>
    request<WorkflowState>(`/api/projects/${projectId}/workflow/pause`, { method: 'POST' }),

  resumeWorkflow: (projectId: string) =>
    request<WorkflowState>(`/api/projects/${projectId}/workflow/resume`, { method: 'POST' }),

  cancelWorkflow: (projectId: string) =>
    request<WorkflowState>(`/api/projects/${projectId}/workflow/cancel`, { method: 'POST' }),

  runStage: (projectId: string, stageKey: string) =>
    request<WorkflowState>(`/api/projects/${projectId}/stages/${stageKey}/run`, { method: 'POST' }),

  retryStage: (projectId: string, stageKey: string) =>
    request<WorkflowState>(`/api/projects/${projectId}/stages/${stageKey}/retry`, { method: 'POST' }),

  retryFromStage: (projectId: string, stageKey: string, autoStart = true) =>
    request<WorkflowState>(`/api/projects/${projectId}/stages/${stageKey}/retry-from?auto_start=${autoStart}`, {
      method: 'POST',
    }),

  skipStage: (projectId: string, stageKey: string) =>
    request<WorkflowState>(`/api/projects/${projectId}/stages/${stageKey}/skip`, { method: 'POST' }),

  approveStage: (projectId: string, stageKey: string, decision: 'approved' | 'rejected', comment = '') =>
    request<WorkflowState>(`/api/projects/${projectId}/stages/${stageKey}/approve`, {
      method: 'POST',
      body: JSON.stringify({ decision, comment }),
    }),

  editStageOutput: (projectId: string, stageKey: string, output: Record<string, unknown>, comment = '') =>
    request<WorkflowState>(`/api/projects/${projectId}/stages/${stageKey}/output`, {
      method: 'PUT',
      body: JSON.stringify({ output, comment }),
    }),

  updateStageConfig: (
    projectId: string,
    stageKey: string,
    payload: { provider_id?: string; model_name?: string; system_prompt?: string; params?: Record<string, unknown> }
  ) =>
    request<WorkflowState>(`/api/projects/${projectId}/stages/${stageKey}/config`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  // Story, Characters, Scenes, Shots
  updateStory: (projectId: string, payload: Record<string, unknown>) =>
    request<{ story: unknown }>(`/api/projects/${projectId}/story`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  createCharacter: (projectId: string, payload: Record<string, unknown>) =>
    request<{ character: unknown }>(`/api/projects/${projectId}/characters`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateCharacter: (projectId: string, charId: string, payload: Record<string, unknown>) =>
    request<{ character: unknown }>(`/api/projects/${projectId}/characters/${charId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  generateCharacterRef: (projectId: string, charId: string, force = false) =>
    request<{ asset_id: string }>(`/api/projects/${projectId}/characters/${charId}/generate-ref?force=${force}`, {
      method: 'POST',
    }),

  createScene: (projectId: string, payload: Record<string, unknown>) =>
    request<{ scene: unknown }>(`/api/projects/${projectId}/scenes`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateScene: (projectId: string, sceneId: string, payload: Record<string, unknown>) =>
    request<{ scene: unknown }>(`/api/projects/${projectId}/scenes/${sceneId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteScene: (projectId: string, sceneId: string) =>
    request<{ ok: boolean }>(`/api/projects/${projectId}/scenes/${sceneId}`, { method: 'DELETE' }),

  reorderScenes: (projectId: string, sceneIds: string[]) =>
    request<{ scenes: unknown[] }>(`/api/projects/${projectId}/scenes/reorder`, {
      method: 'POST',
      body: JSON.stringify({ scene_ids: sceneIds }),
    }),

  updateShot: (projectId: string, shotId: string, payload: Record<string, unknown>) =>
    request<{ shot: unknown }>(`/api/projects/${projectId}/shots/${shotId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  generateShotAsset: (projectId: string, shotId: string, target: 'storyboard' | 'visual' | 'animation') =>
    request<{ ok: boolean; asset_id: string }>(`/api/projects/${projectId}/shots/${shotId}/generate?target=${target}`, {
      method: 'POST',
    }),

  // Timeline
  updateVideoTrack: (projectId: string, trackId: string, payload: Record<string, unknown>) =>
    request<{ ok: boolean }>(`/api/projects/${projectId}/timeline/video/${trackId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  updateAudioTrack: (projectId: string, trackId: string, payload: Record<string, unknown>) =>
    request<{ ok: boolean }>(`/api/projects/${projectId}/timeline/audio/${trackId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  updateSubtitleTrack: (projectId: string, subId: string, payload: Record<string, unknown>) =>
    request<{ ok: boolean }>(`/api/projects/${projectId}/timeline/subtitles/${subId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  // Assets, Audio, Voice
  uploadAsset: (projectId: string, file: File, assetType = 'image') => {
    const fd = new FormData();
    fd.append('asset_type', assetType);
    fd.append('file', file);
    return request<{ ok: boolean; asset_id: string; url_path: string }>(`/api/projects/${projectId}/assets/upload`, {
      method: 'POST',
      body: fd,
    });
  },

  previewVoice: (
    projectId: string,
    payload: { text: string; voice_id?: string; provider_id?: string; language?: string; speed?: number; pitch?: number }
  ) =>
    request<{ ok: boolean; url_path: string; duration_sec: number; provider_id: string }>(`/api/projects/${projectId}/voice/preview`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  generateAudio: (
    projectId: string,
    payload: { prompt: string; kind: string; mood: string; duration_sec: number; provider_id?: string }
  ) =>
    request<{ ok: boolean; url_path: string; duration_sec: number; license: string }>(`/api/projects/${projectId}/audio/generate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Render & QC
  triggerRender: (projectId: string, payload: Record<string, unknown>) =>
    request<{ render_job: unknown }>(`/api/projects/${projectId}/render`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runQC: (projectId: string) => request<{ qc_report: QCReport; logs: string[] }>(`/api/projects/${projectId}/qc`, { method: 'POST' }),
};

export function subscribeProjectEvents(projectId: string, onEvent: (ev: { type: string; payload: Record<string, unknown> }) => void): () => void {
  let closed = false;
  let ws: WebSocket | null = null;
  let es: EventSource | null = null;

  const startSSE = () => {
    if (closed) return;
    es = new EventSource(resolveApiUrl(`/api/projects/${projectId}/events`));
    es.onmessage = (m) => {
      try {
        const parsed = JSON.parse(m.data);
        onEvent(parsed);
      } catch {
        // ignore keepalives
      }
    };
  };

  try {
    const base = getBackendBaseUrl();
    let wsUrl = '';
    if (base) {
      const parsed = new URL(base);
      const wsProto = parsed.protocol === 'https:' ? 'wss:' : 'ws:';
      wsUrl = `${wsProto}//${parsed.host}/ws/projects/${projectId}`;
    } else {
      const wsProto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      wsUrl = `${wsProto}//${window.location.host}/ws/projects/${projectId}`;
    }
    ws = new WebSocket(wsUrl);
    ws.onmessage = (m) => {
      try {
        const parsed = JSON.parse(m.data);
        onEvent(parsed);
      } catch {
        // ignore
      }
    };
    ws.onerror = () => {
      ws?.close();
      startSSE();
    };
  } catch {
    startSSE();
  }

  return () => {
    closed = true;
    ws?.close();
    es?.close();
  };
}
