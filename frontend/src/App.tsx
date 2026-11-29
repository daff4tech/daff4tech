import React, { useEffect } from 'react';
import {
  Sparkles,
  GitBranch,
  BookOpen,
  Users,
  LayoutGrid,
  SlidersHorizontal,
  FolderArchive,
  Clapperboard,
  Cpu,
  Play,
  Pause,
  Square,
  Download,
  RefreshCw,
  X,
  Link2,
  Copy,
  Rocket,
} from 'lucide-react';
import { api, getBackendBaseUrl, setBackendBaseUrl } from './lib/api';
import { useStudioStore } from './store/useStudioStore';
import type { StudioTab } from './types/studio';
import { DashboardView } from './components/DashboardView';
import { WorkflowView } from './components/WorkflowView';
import { StoryScriptView } from './components/StoryScriptView';
import { CharacterBibleView } from './components/CharacterBibleView';
import { StoryboardShotsView } from './components/StoryboardShotsView';
import { TimelineView } from './components/TimelineView';
import { AssetLibraryView } from './components/AssetLibraryView';
import { RenderQCView } from './components/RenderQCView';
import { ProvidersHardwareView } from './components/ProvidersHardwareView';

const NAV_ITEMS: Array<{ id: StudioTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'dashboard', label: 'Projects & New', icon: Sparkles },
  { id: 'workflow', label: 'Agent Pipeline', icon: GitBranch },
  { id: 'story', label: 'Story & Script', icon: BookOpen },
  { id: 'characters', label: 'Character Bible', icon: Users },
  { id: 'storyboard', label: 'Storyboard & Shots', icon: LayoutGrid },
  { id: 'timeline', label: 'Timeline & Player', icon: SlidersHorizontal },
  { id: 'assets', label: 'Asset Library', icon: FolderArchive },
  { id: 'render', label: 'Render & QC', icon: Clapperboard },
  { id: 'providers', label: 'Providers & Hardware', icon: Cpu },
];

export function App() {
  const {
    projects,
    activeProjectId,
    workspace,
    hardware,
    activeTab,
    backendConnected,
    backendError,
    busyAction,
    toasts,
    setActiveTab,
    bootstrap,
    selectProject,
    refreshWorkspace,
    pushToast,
    dismissToast,
  } = useStudioStore();

  const [showConnectModal, setShowConnectModal] = React.useState(false);
  const [backendUrlInput, setBackendUrlInput] = React.useState(() => getBackendBaseUrl());

  const saveBackendUrl = async (urlVal: string) => {
    setBackendBaseUrl(urlVal);
    setBackendUrlInput(urlVal.trim().replace(/\/+$/, ''));
    setShowConnectModal(false);
    await bootstrap();
  };

  const copyCmd = async (txt: string) => {
    try {
      await navigator.clipboard.writeText(txt);
      pushToast('success', 'Command copied to clipboard!');
    } catch {
      pushToast('info', txt);
    }
  };

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  const wf = workspace?.workflow;
  const isRunning = wf?.workflow_status === 'running' || (wf?.running_count || 0) > 0;
  const isPaused = wf?.workflow_status === 'paused';

  const handleStartOrResume = async () => {
    if (!activeProjectId) return;
    try {
      await api.startWorkflow(activeProjectId);
      await refreshWorkspace();
      pushToast('info', 'Multi-agent pipeline running...');
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  const handlePause = async () => {
    if (!activeProjectId) return;
    await api.pauseWorkflow(activeProjectId);
    await refreshWorkspace();
    pushToast('info', 'Pause requested.');
  };

  const handleCancel = async () => {
    if (!activeProjectId) return;
    await api.cancelWorkflow(activeProjectId);
    await refreshWorkspace();
    pushToast('info', 'Pipeline cancelled.');
  };

  const handleExportJson = async () => {
    if (!activeProjectId || !workspace) return;
    const data = await api.exportProject(activeProjectId);
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${workspace.project.title.toLowerCase().replace(/[^a-z0-9]+/g, '_')}_studio.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#090d14] text-slate-100">
      {/* Top Studio Header */}
      <header className="h-14 border-b border-[#1d273b] bg-[#0d121c]/95 backdrop-blur px-4 flex items-center justify-between gap-4 sticky top-0 z-30">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center shadow-lg shadow-cyan-950/50 shrink-0">
            <Clapperboard className="w-4 h-4 text-white" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="font-bold text-sm tracking-tight text-white">AI Animation Studio</span>
              <span className="hidden sm:inline-block px-1.5 py-0.5 rounded bg-emerald-950/80 border border-emerald-700/60 text-[10px] font-mono text-emerald-300">
                $0 Zero-Cost Core
              </span>
            </div>
          </div>

          {projects.length > 0 && (
            <select
              value={activeProjectId || ''}
              onChange={(e) => void selectProject(e.target.value)}
              className="ml-2 px-2.5 py-1 rounded-lg bg-[#141c2b] border border-[#27354f] text-xs text-white max-w-[210px]"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
          )}
        </div>

        {/* Pipeline Status & Controls */}
        <div className="flex items-center gap-2">
          {workspace && wf && (
            <>
              <div className="hidden md:flex items-center gap-2 px-3 py-1 rounded-lg bg-[#121927] border border-[#222f47] text-xs">
                <span className="text-slate-400">Pipeline:</span>
                <span className="font-mono text-cyan-300">{wf.progress_pct}%</span>
                <span className="text-slate-500">({wf.completed_count}/{wf.total_stages})</span>
              </div>

              {isRunning ? (
                <>
                  <button
                    onClick={() => void handlePause()}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold"
                  >
                    <Pause className="w-3.5 h-3.5" /> Pause
                  </button>
                  <button
                    onClick={() => void handleCancel()}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-700 hover:bg-rose-600 text-white text-xs font-semibold"
                  >
                    <Square className="w-3.5 h-3.5" /> Cancel
                  </button>
                </>
              ) : (
                <button
                  onClick={() => void handleStartOrResume()}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold"
                >
                  <Play className="w-3.5 h-3.5 fill-current" /> {isPaused ? 'Resume' : 'Run All Stages'}
                </button>
              )}

              <button
                onClick={() => void refreshWorkspace()}
                title="Refresh Workspace"
                className="p-1.5 rounded-lg bg-[#141c2b] hover:bg-[#1e2a40] border border-[#26334d] text-slate-300"
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => void handleExportJson()}
                title="Export Project JSON"
                className="p-1.5 rounded-lg bg-[#141c2b] hover:bg-[#1e2a40] border border-[#26334d] text-slate-300"
              >
                <Download className="w-3.5 h-3.5" />
              </button>
            </>
          )}

          <button
            onClick={() => setShowConnectModal(true)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs font-medium ${
              backendConnected
                ? 'bg-emerald-950/50 border-emerald-700/60 text-emerald-300 hover:bg-emerald-900/50'
                : 'bg-amber-950/60 border-amber-600/70 text-amber-200 hover:bg-amber-900/60'
            }`}
            title="Connect Backend Server or View Easy Launch Options"
          >
            <Link2 className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">{backendConnected ? 'Server Ready' : 'Connect Server'}</span>
          </button>

          {hardware && (
            <span className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#121927] border border-[#222f47] text-[11px] font-mono text-slate-300">
              {workspace?.project.hardware_mode || hardware.recommended_mode}
            </span>
          )}
        </div>
      </header>

      {/* Main Studio Shell */}
      <div className="flex-1 flex flex-col lg:flex-row">
        {/* Left Navigation Dock */}
        <aside className="lg:w-56 border-b lg:border-b-0 lg:border-r border-[#1d273b] bg-[#0c111b] p-2.5 flex lg:flex-col gap-1 overflow-x-auto shrink-0">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            const badge =
              item.id === 'story' && workspace?.scenes.length
                ? workspace.scenes.length
                : item.id === 'characters' && workspace?.characters.length
                ? workspace.characters.length
                : item.id === 'storyboard' && workspace?.shots.length
                ? workspace.shots.length
                : item.id === 'assets' && workspace?.assets.length
                ? workspace.assets.length
                : null;

            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`flex items-center justify-between gap-2 px-3 py-2 rounded-lg text-xs font-medium whitespace-nowrap transition ${
                  active
                    ? 'bg-cyan-600/20 text-cyan-300 border border-cyan-500/40'
                    : 'text-slate-400 hover:text-slate-100 hover:bg-[#141c2b] border border-transparent'
                }`}
              >
                <span className="flex items-center gap-2">
                  <Icon className="w-4 h-4 shrink-0" />
                  {item.label}
                </span>
                {badge !== null && (
                  <span className="px-1.5 py-0.5 rounded bg-[#162033] text-[10px] font-mono text-slate-300">{badge}</span>
                )}
              </button>
            );
          })}
        </aside>

        {/* Active Studio Pane */}
        <main className="flex-1 p-4 md:p-6 overflow-y-auto max-w-[1600px] w-full mx-auto">
          {!backendConnected && (
            <div className="mb-5 p-4 rounded-xl bg-amber-950/40 border border-amber-600/60 flex flex-wrap items-center justify-between gap-3">
              <div className="text-xs text-amber-100 space-y-1">
                <div className="font-semibold flex items-center gap-1.5">
                  <Rocket className="w-4 h-4 text-amber-400" />
                  Backend Python/FFmpeg belum tersambung ({backendError || 'offline'})
                </div>
                <p className="text-amber-200/80">
                  Jalankan 1-klik di lokal/Docker/Google Colab (GPU gratis)/Hugging Face Spaces, lalu tempel URL backend atau jalankan langsung di port 8000.
                </p>
              </div>
              <button
                onClick={() => setShowConnectModal(true)}
                className="px-3.5 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs shrink-0"
              >
                Panduan & Hubungkan Backend
              </button>
            </div>
          )}

          {busyAction && (
            <div className="mb-4 px-4 py-2.5 rounded-lg bg-cyan-950/70 border border-cyan-500/50 text-xs text-cyan-200 flex items-center gap-2">
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
              <span>{busyAction}</span>
            </div>
          )}

          {activeTab === 'dashboard' && <DashboardView />}
          {activeTab === 'workflow' && <WorkflowView />}
          {activeTab === 'story' && <StoryScriptView />}
          {activeTab === 'characters' && <CharacterBibleView />}
          {activeTab === 'storyboard' && <StoryboardShotsView />}
          {activeTab === 'timeline' && <TimelineView />}
          {activeTab === 'assets' && <AssetLibraryView />}
          {activeTab === 'render' && <RenderQCView />}
          {activeTab === 'providers' && <ProvidersHardwareView />}
        </main>
      </div>

      {/* Easy Launch & Backend URL Modal */}
      {showConnectModal && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#111723] border border-[#283652] rounded-2xl max-w-2xl w-full p-6 space-y-5 shadow-2xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Rocket className="w-5 h-5 text-cyan-400" />
                <h2 className="text-base font-bold text-white">Easy Launch & Backend Connection</h2>
              </div>
              <button onClick={() => setShowConnectModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-3.5 rounded-xl bg-[#0b1019] border border-[#22304a] space-y-2.5">
              <label className="block text-xs font-semibold text-slate-200">
                Remote Studio Backend URL (kosongkan jika dibuka langsung dari server port 8000 / Docker / HF Spaces)
              </label>
              <div className="flex gap-2">
                <input
                  value={backendUrlInput}
                  onChange={(e) => setBackendUrlInput(e.target.value)}
                  placeholder="https://your-colab-or-hf-space-url.trycloudflare.com"
                  className="flex-1 px-3 py-2 rounded-lg bg-[#111723] border border-[#2b3b5a] text-xs text-white font-mono"
                />
                <button
                  onClick={() => void saveBackendUrl(backendUrlInput)}
                  className="px-4 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold"
                >
                  Connect
                </button>
                {backendUrlInput && (
                  <button
                    onClick={() => void saveBackendUrl('')}
                    className="px-3 py-2 rounded-lg bg-[#1a2233] text-slate-300 text-xs"
                  >
                    Reset
                  </button>
                )}
              </div>
            </div>

            <div className="space-y-3 text-xs">
              <div className="font-semibold text-slate-200">4 Cara Termudah Menjalankan AI Animation Studio ($0):</div>

              {[
                {
                  title: '1. Google Colab Gratis (NVIDIA T4 GPU + URL Publik Otomatis)',
                  desc: 'Buka notebook deploy/AI_Animation_Studio_Colab.ipynb di Google Colab, klik Run All, lalu salin link trycloudflare.com yang muncul.',
                  cmd: 'deploy/AI_Animation_Studio_Colab.ipynb',
                },
                {
                  title: '2. Windows (Klik 2x Tanpa Ribet)',
                  desc: 'Jalankan file batch Windows; otomatis install, build, jalankan server & buka browser:',
                  cmd: 'scripts\\start_studio.bat',
                },
                {
                  title: '3. Linux / macOS (1 Perintah Terminal)',
                  desc: 'Langsung siap di http://127.0.0.1:8000:',
                  cmd: './scripts/start_studio.sh',
                },
                {
                  title: '4. Docker 1-Baris (Data Tersimpan Permanen) / Hugging Face Spaces',
                  desc: 'Gunakan Docker Compose lokal atau push ke Hugging Face Spaces (Docker SDK gratis 16 GB RAM):',
                  cmd: 'docker compose -f docker-compose.studio.yml up --build',
                },
              ].map((item) => (
                <div key={item.title} className="p-3 rounded-lg bg-[#0b1019] border border-[#1f2a3e] space-y-1.5">
                  <div className="font-semibold text-cyan-300">{item.title}</div>
                  <div className="text-slate-400">{item.desc}</div>
                  <div className="flex items-center justify-between gap-2 bg-[#070a0f] border border-[#1b2436] rounded px-2.5 py-1.5 font-mono text-[11px] text-emerald-300">
                    <span className="truncate">{item.cmd}</span>
                    <button onClick={() => void copyCmd(item.cmd)} className="text-slate-400 hover:text-white shrink-0" title="Copy">
                      <Copy className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Toast Stack */}
      <div className="fixed bottom-4 right-4 z-50 space-y-2 max-w-sm">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`px-3.5 py-2.5 rounded-lg border shadow-xl text-xs flex items-center justify-between gap-3 ${
              t.kind === 'error'
                ? 'bg-rose-950/95 border-rose-600 text-rose-100'
                : t.kind === 'success'
                ? 'bg-emerald-950/95 border-emerald-600 text-emerald-100'
                : 'bg-[#152033]/95 border-cyan-600/60 text-cyan-100'
            }`}
          >
            <span>{t.text}</span>
            <button onClick={() => dismissToast(t.id)} className="opacity-70 hover:opacity-100">
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

export default App;
