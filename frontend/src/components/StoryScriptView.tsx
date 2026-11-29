import React, { useEffect, useState } from 'react';
import { BookOpen, Plus, Save, ArrowUp, ArrowDown, Trash2, CheckCircle2, Clapperboard } from 'lucide-react';
import { api } from '../lib/api';
import { useStudioStore } from '../store/useStudioStore';
import type { Scene } from '../types/studio';

export const StoryScriptView: React.FC = () => {
  const { workspace, refreshWorkspace, pushToast } = useStudioStore();

  const story = workspace?.story;
  const scenes = workspace?.scenes || [];

  const [title, setTitle] = useState('');
  const [logline, setLogline] = useState('');
  const [synopsis, setSynopsis] = useState('');
  const [theme, setTheme] = useState('');
  const [conflict, setConflict] = useState('');
  const [narration, setNarration] = useState('');
  const [approved, setApproved] = useState(false);

  const [newSceneTitle, setNewSceneTitle] = useState('');
  const [newSceneLoc, setNewSceneLoc] = useState('Misty Valley');
  const [newSceneDur, setNewSceneDur] = useState(5);

  useEffect(() => {
    if (story) {
      setTitle(story.title || '');
      setLogline(story.logline || '');
      setSynopsis(story.synopsis || '');
      setTheme(story.theme || '');
      setConflict(story.conflict || '');
      setNarration(story.full_narration || '');
      setApproved(Boolean(story.approved));
    }
  }, [story?.id, story?.updated_at]);

  if (!workspace) {
    return <div className="text-sm text-slate-400 p-8 text-center">Select a project first.</div>;
  }

  const pid = workspace.project.id;

  const saveStory = async (markApproved?: boolean) => {
    try {
      await api.updateStory(pid, {
        title,
        logline,
        synopsis,
        theme,
        conflict,
        full_narration: narration,
        approved: markApproved !== undefined ? markApproved : approved,
      });
      await refreshWorkspace();
      pushToast('success', 'Story bible saved.');
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  const addScene = async () => {
    if (!newSceneTitle.trim()) return;
    try {
      await api.createScene(pid, {
        title: newSceneTitle.trim(),
        location: newSceneLoc,
        duration_sec: newSceneDur,
        narration: `Scene unfolding at ${newSceneLoc}.`,
        visual_description: `${newSceneTitle.trim()} set in ${newSceneLoc}`,
      });
      setNewSceneTitle('');
      await refreshWorkspace();
      pushToast('success', 'Scene added.');
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  const moveScene = async (index: number, delta: number) => {
    const target = index + delta;
    if (target < 0 || target >= scenes.length) return;
    const ids = scenes.map((s) => s.id);
    const tmp = ids[index];
    ids[index] = ids[target];
    ids[target] = tmp;
    await api.reorderScenes(pid, ids);
    await refreshWorkspace();
  };

  const saveSceneField = async (sc: Scene, patch: Record<string, unknown>) => {
    try {
      await api.updateScene(pid, sc.id, patch);
      await refreshWorkspace();
      pushToast('success', `Updated ${sc.scene_code}`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
      {/* Left: Story Bible */}
      <div className="xl:col-span-5 bg-[#111723] border border-[#232f46] rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-cyan-400" />
            <h2 className="text-sm font-semibold text-white">Story Development Bible</h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => void saveStory(true)}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-medium border ${
                approved
                  ? 'bg-emerald-950/70 text-emerald-300 border-emerald-700'
                  : 'bg-[#182235] text-slate-300 border-[#2b3a57] hover:border-emerald-600'
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5" /> {approved ? 'Approved' : 'Approve Story'}
            </button>
            <button
              onClick={() => void saveStory()}
              className="inline-flex items-center gap-1 px-3 py-1 rounded bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold"
            >
              <Save className="w-3.5 h-3.5" /> Save
            </button>
          </div>
        </div>

        <div className="space-y-3 text-xs">
          <div>
            <label className="block text-slate-400 mb-1">Story Title</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#253249] text-white"
            />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Logline</label>
            <textarea
              rows={2}
              value={logline}
              onChange={(e) => setLogline(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#253249] text-white"
            />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Synopsis</label>
            <textarea
              rows={4}
              value={synopsis}
              onChange={(e) => setSynopsis(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#253249] text-white"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-400 mb-1">Theme</label>
              <input
                value={theme}
                onChange={(e) => setTheme(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#253249] text-white"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Central Conflict</label>
              <input
                value={conflict}
                onChange={(e) => setConflict(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#253249] text-white"
              />
            </div>
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Full Narration Draft</label>
            <textarea
              rows={4}
              value={narration}
              onChange={(e) => setNarration(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#0b1019] border border-[#253249] text-slate-200"
            />
          </div>
        </div>
      </div>

      {/* Right: Scene Script Breakdown */}
      <div className="xl:col-span-7 bg-[#111723] border border-[#232f46] rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Clapperboard className="w-4 h-4 text-amber-400" />
            <h2 className="text-sm font-semibold text-white">Scene-by-Scene Script Breakdown ({scenes.length} scenes)</h2>
          </div>

          <div className="flex items-center gap-2">
            <input
              value={newSceneTitle}
              onChange={(e) => setNewSceneTitle(e.target.value)}
              placeholder="New scene title..."
              className="px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#253249] text-xs text-white"
            />
            <input
              value={newSceneLoc}
              onChange={(e) => setNewSceneLoc(e.target.value)}
              placeholder="Location"
              className="w-28 px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#253249] text-xs text-white"
            />
            <input
              type="number"
              min={2}
              max={60}
              value={newSceneDur}
              onChange={(e) => setNewSceneDur(Number(e.target.value))}
              className="w-16 px-2 py-1.5 rounded bg-[#0b1019] border border-[#253249] text-xs text-white"
            />
            <button
              onClick={() => void addScene()}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold"
            >
              <Plus className="w-3.5 h-3.5" /> Add Scene
            </button>
          </div>
        </div>

        {scenes.length === 0 ? (
          <div className="text-center py-12 text-xs text-slate-400 border border-dashed border-[#27344d] rounded-lg">
            No scenes broken down yet. Run the Story Writer & Script Breakdown agents or add scenes manually.
          </div>
        ) : (
          <div className="space-y-3">
            {scenes.map((sc, idx) => (
              <SceneCardEditor
                key={sc.id}
                scene={sc}
                canMoveUp={idx > 0}
                canMoveDown={idx < scenes.length - 1}
                onMoveUp={() => void moveScene(idx, -1)}
                onMoveDown={() => void moveScene(idx, 1)}
                onSave={(patch) => void saveSceneField(sc, patch)}
                onDelete={async () => {
                  await api.deleteScene(pid, sc.id);
                  await refreshWorkspace();
                }}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

const SceneCardEditor: React.FC<{
  scene: Scene;
  canMoveUp: boolean;
  canMoveDown: boolean;
  onMoveUp: () => void;
  onMoveDown: () => void;
  onSave: (patch: Record<string, unknown>) => void;
  onDelete: () => void;
}> = ({ scene, canMoveUp, canMoveDown, onMoveUp, onMoveDown, onSave, onDelete }) => {
  const [title, setTitle] = useState(scene.title);
  const [location, setLocation] = useState(scene.location);
  const [narration, setNarration] = useState(scene.narration);
  const [visual, setVisual] = useState(scene.visual_description);
  const [duration, setDuration] = useState(scene.duration_sec);
  const [tone, setTone] = useState(scene.emotional_tone);

  useEffect(() => {
    setTitle(scene.title);
    setLocation(scene.location);
    setNarration(scene.narration);
    setVisual(scene.visual_description);
    setDuration(scene.duration_sec);
    setTone(scene.emotional_tone);
  }, [scene.id, scene.title, scene.narration, scene.duration_sec]);

  return (
    <div className="p-4 rounded-lg bg-[#0b1019] border border-[#222f47] space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="px-2 py-0.5 rounded bg-cyan-950/80 text-cyan-300 border border-cyan-700/60 text-xs font-mono">
            {scene.scene_code}
          </span>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="px-2 py-1 rounded bg-[#131b2b] border border-[#283652] text-sm font-medium text-white"
          />
          <span className="text-[11px] text-slate-400 font-mono">{scene.time_of_day}</span>
        </div>

        <div className="flex items-center gap-1.5">
          <button disabled={!canMoveUp} onClick={onMoveUp} className="p-1.5 rounded bg-[#162033] text-slate-300 disabled:opacity-30">
            <ArrowUp className="w-3.5 h-3.5" />
          </button>
          <button disabled={!canMoveDown} onClick={onMoveDown} className="p-1.5 rounded bg-[#162033] text-slate-300 disabled:opacity-30">
            <ArrowDown className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() =>
              onSave({
                title,
                location,
                narration,
                visual_description: visual,
                duration_sec: Number(duration),
                emotional_tone: tone,
                approved: true,
              })
            }
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-700 hover:bg-emerald-600 text-white text-xs font-medium"
          >
            <Save className="w-3 h-3" /> Save
          </button>
          <button onClick={onDelete} className="p-1.5 rounded bg-[#162033] hover:bg-rose-700/50 text-rose-400">
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-xs">
        <div>
          <label className="text-[11px] text-slate-400">Location</label>
          <input
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5"
          />
        </div>
        <div>
          <label className="text-[11px] text-slate-400">Emotional Tone</label>
          <input
            value={tone}
            onChange={(e) => setTone(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5"
          />
        </div>
        <div>
          <label className="text-[11px] text-slate-400">Duration (sec)</label>
          <input
            type="number"
            step="0.5"
            min="2"
            value={duration}
            onChange={(e) => setDuration(Number(e.target.value))}
            className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
        <div>
          <label className="text-[11px] text-slate-400">Narration Line</label>
          <textarea
            rows={2}
            value={narration}
            onChange={(e) => setNarration(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5"
          />
        </div>
        <div>
          <label className="text-[11px] text-slate-400">Visual Description</label>
          <textarea
            rows={2}
            value={visual}
            onChange={(e) => setVisual(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5"
          />
        </div>
      </div>

      {scene.dialogue && scene.dialogue.length > 0 && (
        <div className="pt-1 flex flex-wrap gap-2">
          {scene.dialogue.map((d, i) => (
            <div key={i} className="px-2.5 py-1 rounded bg-[#131d2f] border border-[#273856] text-[11px] text-slate-200">
              <span className="font-semibold text-amber-300">{d.speaker}:</span> "{d.text}"
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
