import { create } from 'zustand';
import { api, subscribeProjectEvents } from '../lib/api';
import type {
  HardwareProfile,
  ProjectSummary,
  ProjectWorkspace,
  ProviderConfig,
  QCReport,
  StudioTab,
} from '../types/studio';

interface ToastMessage {
  id: string;
  kind: 'info' | 'success' | 'error';
  text: string;
}

interface StudioStore {
  projects: ProjectSummary[];
  activeProjectId: string | null;
  workspace: ProjectWorkspace | null;
  hardware: HardwareProfile | null;
  providers: ProviderConfig[];
  voices: Record<string, Array<{ id: string; label: string; lang: string }>>;
  activeTab: StudioTab;
  selectedStageKey: string;
  qcReport: QCReport | null;
  loading: boolean;
  backendConnected: boolean;
  backendError: string | null;
  busyAction: string | null;
  toasts: ToastMessage[];
  unsubscribeEvents: (() => void) | null;

  pushToast: (kind: ToastMessage['kind'], text: string) => void;
  dismissToast: (id: string) => void;
  setActiveTab: (tab: StudioTab) => void;
  setSelectedStageKey: (stageKey: string) => void;
  bootstrap: () => Promise<void>;
  refreshProjects: () => Promise<void>;
  selectProject: (projectId: string) => Promise<void>;
  refreshWorkspace: () => Promise<void>;
  refreshProvidersAndHardware: () => Promise<void>;
  setQcReport: (report: QCReport | null) => void;
  setBusy: (label: string | null) => void;
}

export const useStudioStore = create<StudioStore>((set, get) => ({
  projects: [],
  activeProjectId: null,
  workspace: null,
  hardware: null,
  providers: [],
  voices: {},
  activeTab: 'dashboard',
  selectedStageKey: 'creative_director',
  qcReport: null,
  loading: false,
  backendConnected: true,
  backendError: null,
  busyAction: null,
  toasts: [],
  unsubscribeEvents: null,

  pushToast: (kind, text) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    set((s) => ({ toasts: [...s.toasts.slice(-4), { id, kind, text }] }));
    setTimeout(() => {
      set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }));
    }, 5000);
  },

  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),

  setActiveTab: (tab) => set({ activeTab: tab }),
  setSelectedStageKey: (stageKey) => set({ selectedStageKey: stageKey }),
  setQcReport: (report) => set({ qcReport: report }),
  setBusy: (label) => set({ busyAction: label }),

  bootstrap: async () => {
    set({ loading: true });
    try {
      const [hw, provRes, voiceRes, projRes] = await Promise.all([
        api.getHardware(),
        api.listProviders(),
        api.listVoices(),
        api.listProjects(),
      ]);
      set({
        hardware: hw,
        providers: provRes.providers,
        voices: voiceRes.voices,
        projects: projRes.projects,
        backendConnected: true,
        backendError: null,
      });
      if (projRes.projects.length > 0 && !get().activeProjectId) {
        await get().selectProject(projRes.projects[0].id);
      }
    } catch (err) {
      set({
        backendConnected: false,
        backendError: (err as Error).message,
      });
      get().pushToast('error', `Backend offline / unreachable: ${(err as Error).message}`);
    } finally {
      set({ loading: false });
    }
  },

  refreshProjects: async () => {
    const res = await api.listProjects();
    set({ projects: res.projects });
  },

  refreshProvidersAndHardware: async () => {
    const [hw, provRes, voiceRes] = await Promise.all([
      api.getHardware(),
      api.listProviders(),
      api.listVoices(),
    ]);
    set({ hardware: hw, providers: provRes.providers, voices: voiceRes.voices });
  },

  selectProject: async (projectId) => {
    const prevUnsub = get().unsubscribeEvents;
    if (prevUnsub) prevUnsub();

    set({ activeProjectId: projectId, qcReport: null });
    const ws = await api.getWorkspace(projectId);
    const qcStage = ws.workflow.stages.find((s) => s.stage_key === 'quality_control');
    const qcOut = qcStage?.output && typeof qcStage.output.score === 'number' ? (qcStage.output as unknown as QCReport) : null;

    const unsub = subscribeProjectEvents(projectId, (ev) => {
      if (
        ev.type === 'stage_started' ||
        ev.type === 'stage_completed' ||
        ev.type === 'stage_failed' ||
        ev.type === 'workflow_completed' ||
        ev.type === 'workflow_paused' ||
        ev.type === 'workflow_cancelled' ||
        ev.type === 'workflow_waiting_approval' ||
        ev.type === 'render_progress' ||
        ev.type === 'render_completed' ||
        ev.type === 'render_failed'
      ) {
        void get().refreshWorkspace();
      }
      if (ev.type === 'render_completed') {
        get().pushToast('success', 'Video render finished! Open Render or Timeline tab to watch.');
      } else if (ev.type === 'workflow_completed') {
        get().pushToast('success', 'All 11 AI Animation Studio stages finished!');
      } else if (ev.type === 'stage_failed') {
        get().pushToast('error', `Stage failed: ${String(ev.payload?.error || '')}`);
      }
    });

    set({ workspace: ws, qcReport: qcOut, unsubscribeEvents: unsub });
  },

  refreshWorkspace: async () => {
    const pid = get().activeProjectId;
    if (!pid) return;
    try {
      const ws = await api.getWorkspace(pid);
      const qcStage = ws.workflow.stages.find((s) => s.stage_key === 'quality_control');
      const qcOut = qcStage?.output && typeof qcStage.output.score === 'number' ? (qcStage.output as unknown as QCReport) : get().qcReport;
      set({ workspace: ws, qcReport: qcOut });
      void get().refreshProjects();
    } catch {
      // ignore transient polling error
    }
  },
}));
