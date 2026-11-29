import React, { useState } from 'react';
import { LayoutGrid, Image as ImageIcon, Film, Sparkles, Save, Camera } from 'lucide-react';
import { api, resolveMediaUrl } from '../lib/api';
import { useStudioStore } from '../store/useStudioStore';
import type { Asset, Scene, Shot } from '../types/studio';

const MOTION_PRESETS = [
  { id: 'parallax_25d', label: '2.5D BG/FG Parallax Composite (FFmpeg)' },
  { id: 'ken_burns_in', label: 'Ken Burns Push-In Zoom' },
  { id: 'ken_burns_out', label: 'Ken Burns Pull-Out' },
  { id: 'pan_left', label: 'Smooth Pan Left' },
  { id: 'pan_right', label: 'Smooth Pan Right' },
];

export const StoryboardShotsView: React.FC = () => {
  const { workspace, refreshWorkspace, pushToast } = useStudioStore();

  if (!workspace) {
    return <div className="text-sm text-slate-400 p-8 text-center">Select a project first.</div>;
  }

  const scenesById = Object.fromEntries(workspace.scenes.map((s) => [s.id, s]));
  const assetsById = Object.fromEntries(workspace.assets.map((a) => [a.id, a]));

  return (
    <div className="space-y-5">
      <div className="bg-[#111723] border border-[#232f46] rounded-xl p-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <LayoutGrid className="w-4 h-4 text-cyan-400" />
            <h2 className="text-sm font-semibold text-white">
              Storyboard, Visual Frames & Motion Shots ({workspace.shots.length})
            </h2>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Inspect or regenerate Storyboard sketches, Scene key visuals, and 2.5D/AI animated clips per shot.
          </p>
        </div>
      </div>

      {workspace.shots.length === 0 ? (
        <div className="bg-[#111723] border border-dashed border-[#27344d] rounded-xl p-10 text-center text-xs text-slate-400">
          No shots planned yet. Run Script Breakdown & Storyboard stages first.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {workspace.shots.map((sh) => (
            <ShotCard
              key={sh.id}
              projectId={workspace.project.id}
              shot={sh}
              scene={scenesById[sh.scene_id]}
              assetsById={assetsById}
              onRefresh={refreshWorkspace}
              pushToast={pushToast}
            />
          ))}
        </div>
      )}
    </div>
  );
};

const ShotCard: React.FC<{
  projectId: string;
  shot: Shot;
  scene?: Scene;
  assetsById: Record<string, Asset>;
  onRefresh: () => Promise<void>;
  pushToast: (k: 'info' | 'success' | 'error', msg: string) => void;
}> = ({ projectId, shot, scene, assetsById, onRefresh, pushToast }) => {
  const [viewMode, setViewMode] = useState<'animation' | 'visual' | 'storyboard'>(
    shot.animation_asset_id ? 'animation' : shot.visual_asset_id ? 'visual' : 'storyboard'
  );
  const [prompt, setPrompt] = useState(shot.image_prompt);
  const [motionPreset, setMotionPreset] = useState(shot.motion_preset || 'parallax_25d');
  const [busy, setBusy] = useState<string | null>(null);

  const sbAsset = shot.storyboard_asset_id ? assetsById[shot.storyboard_asset_id] : undefined;
  const visAsset = shot.visual_asset_id ? assetsById[shot.visual_asset_id] : undefined;
  const animAsset = shot.animation_asset_id ? assetsById[shot.animation_asset_id] : undefined;

  const generate = async (target: 'storyboard' | 'visual' | 'animation') => {
    setBusy(target);
    try {
      await api.updateShot(projectId, shot.id, { image_prompt: prompt, motion_preset: motionPreset });
      await api.generateShotAsset(projectId, shot.id, target);
      await onRefresh();
      setViewMode(target);
      pushToast('success', `${shot.shot_code}: Generated ${target}`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const saveShot = async () => {
    try {
      await api.updateShot(projectId, shot.id, { image_prompt: prompt, motion_preset: motionPreset, approved: true });
      await onRefresh();
      pushToast('success', `Saved ${shot.shot_code}`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  return (
    <div className="bg-[#111723] border border-[#232f46] rounded-xl overflow-hidden flex flex-col">
      <div className="p-3.5 border-b border-[#1f293d] flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded bg-cyan-950/80 text-cyan-300 border border-cyan-700/60 text-xs font-mono">
              {shot.shot_code}
            </span>
            <span className="text-xs font-semibold text-white truncate">{scene?.title || 'Scene'}</span>
          </div>
          <div className="flex items-center gap-2 text-[11px] text-slate-400 mt-1">
            <Camera className="w-3 h-3 text-amber-400" />
            <span>{shot.camera_angle}</span>
            <span>· {shot.camera_movement}</span>
            <span>· {shot.duration_sec}s</span>
          </div>
        </div>

        {/* Media Switcher Tabs */}
        <div className="flex items-center gap-1 bg-[#0b1019] p-1 rounded-lg border border-[#1f293d] text-[11px]">
          <button
            onClick={() => setViewMode('storyboard')}
            className={`px-2 py-1 rounded ${viewMode === 'storyboard' ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-white'}`}
          >
            Board
          </button>
          <button
            onClick={() => setViewMode('visual')}
            className={`px-2 py-1 rounded ${viewMode === 'visual' ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-white'}`}
          >
            Visual
          </button>
          <button
            onClick={() => setViewMode('animation')}
            className={`px-2 py-1 rounded ${viewMode === 'animation' ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-white'}`}
          >
            Motion
          </button>
        </div>
      </div>

      {/* Preview Frame */}
      <div className="bg-[#070a10] border-b border-[#1f293d] aspect-video flex items-center justify-center relative overflow-hidden">
        {viewMode === 'animation' && animAsset ? (
          <>
            <video src={resolveMediaUrl(animAsset.url_path)} controls loop muted playsInline className="w-full h-full object-contain" />
            <span className="absolute top-2 left-2 px-2 py-0.5 rounded bg-amber-950/85 border border-amber-600/70 text-[10px] font-mono text-amber-200">
              {animAsset.metadata?.is_generative_ai ? 'AI Video' : `FFmpeg Motion Fallback (${String(animAsset.metadata?.motion_mode || motionPreset)})`}
            </span>
          </>
        ) : viewMode === 'visual' && visAsset ? (
          <>
            <img src={resolveMediaUrl(visAsset.url_path)} alt={shot.shot_code} className="w-full h-full object-contain" />
            <span className="absolute bottom-2 right-2 px-2 py-0.5 rounded bg-black/75 text-[10px] font-mono text-slate-300">
              {visAsset.source_provider} · {visAsset.source_model}
            </span>
          </>
        ) : sbAsset ? (
          <>
            <img src={resolveMediaUrl(sbAsset.url_path)} alt={shot.shot_code} className="w-full h-full object-contain" />
            <span className="absolute bottom-2 right-2 px-2 py-0.5 rounded bg-black/75 text-[10px] font-mono text-slate-300">
              Storyboard · {sbAsset.source_provider}
            </span>
          </>
        ) : (
          <div className="text-xs text-slate-500">No {viewMode} generated yet for this shot.</div>
        )}
      </div>

      {/* Controls */}
      <div className="p-4 space-y-3 text-xs">
        <div>
          <label className="text-[11px] text-slate-400">Shot Visual Prompt</label>
          <textarea
            rows={2}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#243149] text-slate-200 mt-0.5"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 items-end">
          <div>
            <label className="text-[11px] text-slate-400">Motion Preset</label>
            <select
              value={motionPreset}
              onChange={(e) => setMotionPreset(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#243149] text-slate-200 mt-0.5"
            >
              {MOTION_PRESETS.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap gap-1.5 justify-end">
            <button
              disabled={Boolean(busy)}
              onClick={() => void generate('storyboard')}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-[#182235] hover:bg-[#23324d] border border-[#2b3c5c] text-slate-200 disabled:opacity-50"
            >
              <ImageIcon className="w-3 h-3" /> {busy === 'storyboard' ? '...' : 'Board'}
            </button>
            <button
              disabled={Boolean(busy)}
              onClick={() => void generate('visual')}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-cyan-700 hover:bg-cyan-600 text-white disabled:opacity-50"
            >
              <Sparkles className="w-3 h-3" /> {busy === 'visual' ? '...' : 'Visual'}
            </button>
            <button
              disabled={Boolean(busy)}
              onClick={() => void generate('animation')}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-amber-600 hover:bg-amber-500 text-white disabled:opacity-50"
            >
              <Film className="w-3 h-3" /> {busy === 'animation' ? '...' : 'Animate'}
            </button>
            <button
              onClick={() => void saveShot()}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-emerald-700 hover:bg-emerald-600 text-white"
            >
              <Save className="w-3 h-3" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
