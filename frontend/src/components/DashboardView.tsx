import React, { useState } from 'react';
import {
  Film,
  Sparkles,
  Plus,
  Play,
  Trash2,
  Upload,
  Cpu,
  CheckCircle2,
  FolderOpen,
  Wand2,
} from 'lucide-react';
import { api } from '../lib/api';
import { useStudioStore } from '../store/useStudioStore';
import type { HardwareMode } from '../types/studio';

const STYLE_PRESETS = [
  '2D Stylized Cinematic',
  'Watercolor Storybook',
  'Minimalist Vector Sci-Fi',
  'Dark Neo-Noir Ink',
  'Warm Ghibli-Inspired Matte',
];

const QUICK_IDEAS = [
  {
    title: 'Lantern of the Sky Valley',
    idea: 'A young lantern-maker rescues a fallen star across misty floating bridges before midnight.',
    style: '2D Stylized Cinematic',
    mood: 'warm hopeful cinematic',
  },
  {
    title: 'Clockwork Sprout',
    idea: 'A lonely maintenance robot tends the last glowing sprout inside a quiet orbital greenhouse.',
    style: 'Minimalist Vector Sci-Fi',
    mood: 'gentle wonder futuristic',
  },
  {
    title: 'Midnight Paper Boat',
    idea: 'During a summer monsoon, an origami boat sails through neon puddles carrying a secret wish.',
    style: 'Watercolor Storybook',
    mood: 'nostalgic calm atmospheric',
  },
];

export const DashboardView: React.FC = () => {
  const {
    projects,
    activeProjectId,
    hardware,
    selectProject,
    refreshProjects,
    setActiveTab,
    pushToast,
    setBusy,
    busyAction,
  } = useStudioStore();

  const [title, setTitle] = useState('Lantern of the Sky Valley');
  const [userIdea, setUserIdea] = useState(
    'A young lantern-maker rescues a fallen star across misty floating bridges before midnight.'
  );
  const [style, setStyle] = useState('2D Stylized Cinematic');
  const [mood, setMood] = useState('warm cinematic hopeful');
  const [audience, setAudience] = useState('All Ages');
  const [language, setLanguage] = useState('en');
  const [duration, setDuration] = useState(18);
  const [aspectRatio, setAspectRatio] = useState('16:9');
  const [resolution, setResolution] = useState('480p');
  const [fps, setFps] = useState(24);
  const [hwMode, setHwMode] = useState<HardwareMode>(hardware?.recommended_mode || 'local_low_resource');
  const [requireApprovals, setRequireApprovals] = useState(false);

  const handleCreate = async (autoRun: boolean) => {
    if (!title.trim() || !userIdea.trim()) {
      pushToast('error', 'Title and story idea are required.');
      return;
    }
    setBusy(autoRun ? 'Creating project & launching 11-agent pipeline...' : 'Creating project...');
    try {
      const res = await api.createProject({
        title,
        user_idea: userIdea,
        animation_style: style,
        mood,
        target_audience: audience,
        language,
        target_duration_sec: duration,
        aspect_ratio: aspectRatio,
        resolution,
        fps,
        hardware_mode: hwMode,
        require_stage_approvals: requireApprovals,
      });
      await refreshProjects();
      await selectProject(res.project.id);
      if (autoRun) {
        await api.startWorkflow(res.project.id);
        setActiveTab('workflow');
        pushToast('success', `Launched full 11-stage animation pipeline for "${res.project.title}"`);
      } else {
        setActiveTab('workflow');
        pushToast('success', `Created project "${res.project.title}"`);
      }
    } catch (err) {
      pushToast('error', (err as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const json = JSON.parse(text);
      const res = await api.importProject(json);
      await refreshProjects();
      await selectProject(res.project.id);
      pushToast('success', `Imported project "${res.project.title}"`);
    } catch (err) {
      pushToast('error', `Import failed: ${(err as Error).message}`);
    } finally {
      e.target.value = '';
    }
  };

  const handleDelete = async (pid: string, pTitle: string) => {
    if (!window.confirm(`Delete project "${pTitle}" and its generated files?`)) return;
    try {
      await api.deleteProject(pid);
      await refreshProjects();
      pushToast('info', `Deleted "${pTitle}"`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
      {/* Left: New Animation Project Creator */}
      <div className="xl:col-span-7 bg-[#111723] border border-[#232f46] rounded-xl p-6 shadow-xl">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-cyan-500/15 text-cyan-400 border border-cyan-500/30">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-white">New Animated Film Project</h2>
              <p className="text-xs text-slate-400">
                Zero-cost multi-agent pipeline: Idea → Story → Script → Characters → Storyboard → Visuals → 2.5D/AI Motion → Voice → Audio → MP4
              </p>
            </div>
          </div>
          <label className="cursor-pointer inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#1a2233] hover:bg-[#222d42] border border-[#2c3a55] text-xs text-slate-300">
            <Upload className="w-3.5 h-3.5" />
            Import JSON
            <input type="file" accept=".json" onChange={handleImport} className="hidden" />
          </label>
        </div>

        {/* Quick Starter Ideas */}
        <div className="mb-4">
          <span className="text-[11px] uppercase tracking-wider text-slate-400 block mb-2">Starter Prompts</span>
          <div className="flex flex-wrap gap-2">
            {QUICK_IDEAS.map((q) => (
              <button
                key={q.title}
                onClick={() => {
                  setTitle(q.title);
                  setUserIdea(q.idea);
                  setStyle(q.style);
                  setMood(q.mood);
                }}
                className="text-left px-3 py-1.5 rounded-lg bg-[#172031] hover:bg-[#1f2b42] border border-[#29364f] text-xs text-cyan-200 transition"
              >
                <Wand2 className="w-3 h-3 inline mr-1 text-cyan-400" />
                {q.title}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Project Title</label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white focus:border-cyan-500 focus:outline-none"
                placeholder="e.g. Lantern of the Sky Valley"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Visual Style</label>
              <select
                value={style}
                onChange={(e) => setStyle(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white focus:border-cyan-500 focus:outline-none"
              >
                {STYLE_PRESETS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Story Idea / Creative Brief</label>
            <textarea
              rows={3}
              value={userIdea}
              onChange={(e) => setUserIdea(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white focus:border-cyan-500 focus:outline-none"
              placeholder="Describe your characters, setting, conflict, and mood..."
            />
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Duration (sec)</label>
              <input
                type="number"
                min={8}
                max={300}
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Aspect Ratio</label>
              <select
                value={aspectRatio}
                onChange={(e) => setAspectRatio(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white"
              >
                <option value="16:9">16:9 Landscape</option>
                <option value="9:16">9:16 Vertical</option>
                <option value="1:1">1:1 Square</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Resolution</label>
              <select
                value={resolution}
                onChange={(e) => setResolution(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white"
              >
                <option value="480p">480p Fast Draft</option>
                <option value="720p">720p HD</option>
                <option value="1080p">1080p Full HD</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">FPS</label>
              <select
                value={fps}
                onChange={(e) => setFps(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white"
              >
                <option value={24}>24 fps Film</option>
                <option value={30}>30 fps Smooth</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Mood / Tone</label>
              <input
                value={mood}
                onChange={(e) => setMood(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Audience</label>
              <input
                value={audience}
                onChange={(e) => setAudience(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Language</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white"
              >
                <option value="en">English (en)</option>
                <option value="id">Indonesian (id)</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-1">
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Hardware Execution Mode</label>
              <select
                value={hwMode}
                onChange={(e) => setHwMode(e.target.value as HardwareMode)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] text-sm text-white"
              >
                <option value="local_low_resource">Mode A: Local Low Resource (CPU Only, $0 Offline)</option>
                <option value="local_gpu">Mode B: Local GPU (ComfyUI + Kokoro + Ollama)</option>
                <option value="hybrid">Mode C: Hybrid Free Tier APIs + Local Render</option>
              </select>
            </div>
            <label className="flex items-center gap-2.5 px-3 py-2 rounded-lg bg-[#0b1019] border border-[#26334a] cursor-pointer self-end">
              <input
                type="checkbox"
                checked={requireApprovals}
                onChange={(e) => setRequireApprovals(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900 text-cyan-500"
              />
              <div>
                <div className="text-xs font-medium text-slate-200">Pause for Stage Approvals</div>
                <div className="text-[11px] text-slate-400">Review Story, Script, Characters & Storyboard</div>
              </div>
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button
              disabled={Boolean(busyAction)}
              onClick={() => void handleCreate(true)}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-semibold text-sm shadow-lg shadow-cyan-900/30 disabled:opacity-50"
            >
              <Play className="w-4 h-4 fill-current" />
              Create & Run Full 11-Agent Pipeline
            </button>
            <button
              disabled={Boolean(busyAction)}
              onClick={() => void handleCreate(false)}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#1a2233] hover:bg-[#232e45] border border-[#2e3c57] text-slate-200 font-medium text-sm disabled:opacity-50"
            >
              <Plus className="w-4 h-4" />
              Create Draft Only
            </button>
          </div>
        </div>
      </div>

      {/* Right: Existing Projects & System Profile */}
      <div className="xl:col-span-5 space-y-6">
        {hardware && (
          <div className="bg-[#111723] border border-[#232f46] rounded-xl p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Cpu className="w-4 h-4 text-emerald-400" />
                <h3 className="text-sm font-semibold text-white">Detected Studio Runtime</h3>
              </div>
              <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-emerald-950/70 text-emerald-300 border border-emerald-700/60">
                $0 Local Ready
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
              <div className="p-2.5 rounded-lg bg-[#0b1019] border border-[#1f293d]">
                <div className="text-slate-400">CPU / RAM</div>
                <div className="font-mono text-slate-100 mt-0.5">
                  {hardware.cpu_cores} vCPU · {hardware.total_ram_gb} GB
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#0b1019] border border-[#1f293d]">
                <div className="text-slate-400">GPU</div>
                <div className="font-mono text-slate-100 mt-0.5 truncate">
                  {hardware.gpu_detected ? `${hardware.gpu_name}` : 'None (CPU Mode A)'}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#0b1019] border border-[#1f293d]">
                <div className="text-slate-400">FFmpeg / TTS</div>
                <div className="font-mono text-emerald-300 mt-0.5">
                  {hardware.ffmpeg_available ? 'FFmpeg OK' : 'No FFmpeg'} · {hardware.espeak_ng_available ? 'eSpeak OK' : 'TTS Check'}
                </div>
              </div>
            </div>
          </div>
        )}

        <div className="bg-[#111723] border border-[#232f46] rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Film className="w-4 h-4 text-cyan-400" />
              <h3 className="text-sm font-semibold text-white">Studio Projects ({projects.length})</h3>
            </div>
          </div>

          {projects.length === 0 ? (
            <div className="text-center py-8 text-xs text-slate-400 border border-dashed border-[#27344d] rounded-lg">
              No projects yet. Launch your first short animation on the left!
            </div>
          ) : (
            <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
              {projects.map((p) => {
                const isActive = p.id === activeProjectId;
                return (
                  <div
                    key={p.id}
                    className={`p-3.5 rounded-lg border transition ${
                      isActive
                        ? 'bg-[#172133] border-cyan-500/60'
                        : 'bg-[#0b1019] border-[#212c42] hover:border-[#324363]'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <button
                        onClick={() => {
                          void selectProject(p.id);
                          setActiveTab('workflow');
                        }}
                        className="text-left flex-1"
                      >
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-sm text-white">{p.title}</span>
                          {p.latest_render?.status === 'completed' && (
                            <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-emerald-950/70 text-emerald-300 text-[10px] border border-emerald-700/50">
                              <CheckCircle2 className="w-2.5 h-2.5" /> MP4 Ready
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-400 line-clamp-1 mt-0.5">{p.user_idea}</p>
                        <div className="flex flex-wrap gap-2 mt-2 text-[11px] font-mono text-slate-400">
                          <span>{p.aspect_ratio}</span>
                          <span>· {p.resolution}</span>
                          <span>· {p.completed_stages || 0}/{p.total_stages || 11} stages</span>
                          <span>· {p.scene_count || 0} scenes</span>
                          <span>· {p.asset_count || 0} assets</span>
                        </div>
                      </button>

                      <div className="flex items-center gap-1">
                        <button
                          title="Open Workspace"
                          onClick={() => {
                            void selectProject(p.id);
                            setActiveTab('workflow');
                          }}
                          className="p-1.5 rounded bg-[#182235] hover:bg-cyan-600/30 text-cyan-300"
                        >
                          <FolderOpen className="w-3.5 h-3.5" />
                        </button>
                        <button
                          title="Delete Project"
                          onClick={() => void handleDelete(p.id, p.title)}
                          className="p-1.5 rounded bg-[#182235] hover:bg-rose-600/30 text-rose-400"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
