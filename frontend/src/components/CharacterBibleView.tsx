import React, { useState } from 'react';
import { Users, Lock, Unlock, Volume2, Sparkles, Plus, Save, CheckCircle2 } from 'lucide-react';
import { api, resolveMediaUrl } from '../lib/api';
import { useStudioStore } from '../store/useStudioStore';
import type { Character } from '../types/studio';

export const CharacterBibleView: React.FC = () => {
  const { workspace, voices, refreshWorkspace, pushToast } = useStudioStore();
  const [newName, setNewName] = useState('');
  const [newRole, setNewRole] = useState('Supporting');
  const [newAppearance, setNewAppearance] = useState('');
  const [previewAudioUrl, setPreviewAudioUrl] = useState<string | null>(null);
  const [previewCharName, setPreviewCharName] = useState<string>('');

  if (!workspace) {
    return <div className="text-sm text-slate-400 p-8 text-center">Select a project first.</div>;
  }

  const pid = workspace.project.id;
  const assetsById = Object.fromEntries(workspace.assets.map((a) => [a.id, a]));
  const flatVoices = Object.entries(voices).flatMap(([provId, list]) =>
    list.map((v) => ({ ...v, provider_id: provId }))
  );

  const handleAddCharacter = async () => {
    if (!newName.trim()) return;
    try {
      await api.createCharacter(pid, {
        name: newName.trim(),
        role: newRole,
        appearance: newAppearance || 'Distinct silhouette and consistent animated style',
        color_palette: ['#1e293b', '#38bdf8', '#f59e0b'],
        voice_profile: { provider: 'espeak_ng', voice_id: 'en+f3', speed: 1.0, pitch: 52, tone: 'Warm' },
        reference_prompt: `Character reference sheet for ${newName.trim()}, ${newAppearance}`,
      });
      setNewName('');
      setNewAppearance('');
      await refreshWorkspace();
      pushToast('success', 'Character added to Bible.');
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  const handleVoicePreview = async (ch: Character) => {
    try {
      const vp = ch.voice_profile || {};
      const res = await api.previewVoice(pid, {
        text: `Hello, I am ${ch.name}. Ready for our scene in ${workspace.project.title}.`,
        voice_id: vp.voice_id || 'en+f3',
        provider_id: vp.provider || undefined,
        speed: vp.speed || 1.0,
        pitch: vp.pitch || 50,
      });
      setPreviewAudioUrl(`${res.url_path}?t=${Date.now()}`);
      setPreviewCharName(`${ch.name} (${res.provider_id})`);
      await refreshWorkspace();
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-[#111723] border border-[#232f46] rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Users className="w-4 h-4 text-cyan-400" />
            <h2 className="text-sm font-semibold text-white">
              Character Bible & Visual Consistency ({workspace.characters.length})
            </h2>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Approved & locked characters preserve their color palettes and reference sheets across downstream re-runs.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Character name..."
            className="px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#253249] text-xs text-white"
          />
          <input
            value={newRole}
            onChange={(e) => setNewRole(e.target.value)}
            placeholder="Role"
            className="w-28 px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#253249] text-xs text-white"
          />
          <input
            value={newAppearance}
            onChange={(e) => setNewAppearance(e.target.value)}
            placeholder="Appearance traits..."
            className="w-48 px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#253249] text-xs text-white"
          />
          <button
            onClick={() => void handleAddCharacter()}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold"
          >
            <Plus className="w-3.5 h-3.5" /> Add Character
          </button>
        </div>
      </div>

      {previewAudioUrl && (
        <div className="bg-[#121e2f] border border-cyan-500/50 rounded-xl p-3 flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs text-cyan-200 font-medium">Voice Audition: {previewCharName}</div>
          <audio controls autoPlay src={resolveMediaUrl(previewAudioUrl)} className="h-8" />
        </div>
      )}

      {workspace.characters.length === 0 ? (
        <div className="bg-[#111723] border border-dashed border-[#27344d] rounded-xl p-10 text-center text-xs text-slate-400">
          No characters yet. Run the Character Designer stage or add a character above.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {workspace.characters.map((ch) => (
            <CharacterCard
              key={ch.id}
              projectId={pid}
              character={ch}
              refAsset={ch.reference_asset_id ? assetsById[ch.reference_asset_id] : undefined}
              voices={flatVoices}
              onRefresh={refreshWorkspace}
              onPreviewVoice={() => void handleVoicePreview(ch)}
              pushToast={pushToast}
            />
          ))}
        </div>
      )}
    </div>
  );
};

const CharacterCard: React.FC<{
  projectId: string;
  character: Character;
  refAsset?: { url_path: string; source_provider: string; source_model: string };
  voices: Array<{ id: string; label: string; lang: string; provider_id: string }>;
  onRefresh: () => Promise<void>;
  onPreviewVoice: () => void;
  pushToast: (k: 'info' | 'success' | 'error', msg: string) => void;
}> = ({ projectId, character, refAsset, voices, onRefresh, onPreviewVoice, pushToast }) => {
  const [appearance, setAppearance] = useState(character.appearance);
  const [clothing, setClothing] = useState(character.clothing);
  const [voiceId, setVoiceId] = useState(character.voice_profile?.voice_id || 'en+f3');
  const [voiceProvider, setVoiceProvider] = useState(character.voice_profile?.provider || 'espeak_ng');
  const [busy, setBusy] = useState(false);

  const toggleLock = async () => {
    try {
      const nextLock = !character.locked;
      await api.updateCharacter(projectId, character.id, { locked: nextLock, approved: nextLock });
      await onRefresh();
      pushToast('info', `${character.name} ${nextLock ? 'locked & approved' : 'unlocked'}.`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  const saveChar = async () => {
    try {
      await api.updateCharacter(projectId, character.id, {
        appearance,
        clothing,
        voice_profile: {
          ...character.voice_profile,
          provider: voiceProvider,
          voice_id: voiceId,
        },
      });
      await onRefresh();
      pushToast('success', `Saved ${character.name}`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  const genRef = async (force = false) => {
    setBusy(true);
    try {
      await api.generateCharacterRef(projectId, character.id, force);
      await onRefresh();
      pushToast('success', `Generated reference sheet for ${character.name}`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="bg-[#111723] border border-[#232f46] rounded-xl overflow-hidden flex flex-col">
      <div className="p-4 border-b border-[#1f293d] flex items-center justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-semibold text-white">{character.name}</h3>
            <span className="px-2 py-0.5 rounded bg-[#182235] text-[11px] text-cyan-300 border border-[#2a3954]">
              {character.role}
            </span>
            {Boolean(character.locked) && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-950/70 text-emerald-300 border border-emerald-700/60 text-[10px]">
                <CheckCircle2 className="w-3 h-3" /> Locked Bible
              </span>
            )}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">
            {character.age_desc} · {character.proportions}
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            onClick={() => void toggleLock()}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs border ${
              character.locked
                ? 'bg-emerald-950/60 text-emerald-300 border-emerald-700/60'
                : 'bg-[#182235] text-slate-300 border-[#2b3a57]'
            }`}
          >
            {character.locked ? <Lock className="w-3 h-3" /> : <Unlock className="w-3 h-3" />}
            {character.locked ? 'Locked' : 'Lock'}
          </button>
          <button
            disabled={busy}
            onClick={() => void genRef(Boolean(character.locked))}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-medium disabled:opacity-50"
          >
            <Sparkles className="w-3 h-3" /> {busy ? 'Generating...' : 'Gen Sheet'}
          </button>
        </div>
      </div>

      {/* Reference Image */}
      <div className="bg-[#090d14] border-b border-[#1f293d] aspect-video flex items-center justify-center overflow-hidden relative">
        {refAsset ? (
          <>
            <img src={resolveMediaUrl(`${refAsset.url_path}?v=${character.updated_at}`)} alt={character.name} className="w-full h-full object-contain" />
            <span className="absolute bottom-2 right-2 px-2 py-0.5 rounded bg-black/70 text-[10px] font-mono text-slate-300">
              {refAsset.source_provider} · {refAsset.source_model}
            </span>
          </>
        ) : (
          <div className="text-xs text-slate-500">No character sheet generated yet.</div>
        )}
      </div>

      <div className="p-4 space-y-3 text-xs">
        <div className="flex items-center gap-2">
          <span className="text-slate-400">Palette:</span>
          {(character.color_palette || []).map((c, i) => (
            <span key={i} className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#0b1019] border border-[#243149] font-mono text-[10px]">
              <span className="w-3 h-3 rounded-sm inline-block" style={{ backgroundColor: c }} />
              {c}
            </span>
          ))}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="text-[11px] text-slate-400">Appearance</label>
            <textarea
              rows={2}
              value={appearance}
              onChange={(e) => setAppearance(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#243149] text-slate-200 mt-0.5"
            />
          </div>
          <div>
            <label className="text-[11px] text-slate-400">Clothing / Silhouette</label>
            <textarea
              rows={2}
              value={clothing}
              onChange={(e) => setClothing(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#243149] text-slate-200 mt-0.5"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-end justify-between gap-2 pt-1 border-t border-[#1f293d]">
          <div className="flex items-center gap-2 flex-1 min-w-[200px]">
            <div className="flex-1">
              <label className="text-[11px] text-slate-400">Assigned Voice Profile</label>
              <select
                value={`${voiceProvider}:${voiceId}`}
                onChange={(e) => {
                  const [prov, ...rest] = e.target.value.split(':');
                  setVoiceProvider(prov);
                  setVoiceId(rest.join(':'));
                }}
                className="w-full px-2.5 py-1.5 rounded bg-[#0b1019] border border-[#243149] text-slate-200 mt-0.5"
              >
                {voices.map((v) => (
                  <option key={`${v.provider_id}:${v.id}`} value={`${v.provider_id}:${v.id}`}>
                    [{v.provider_id}] {v.label} ({v.lang})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={onPreviewVoice}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-[#182235] hover:bg-[#24324d] border border-[#2b3c5c] text-cyan-300"
            >
              <Volume2 className="w-3.5 h-3.5" /> Test Voice
            </button>
            <button
              onClick={() => void saveChar()}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-emerald-700 hover:bg-emerald-600 text-white font-medium"
            >
              <Save className="w-3.5 h-3.5" /> Save
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
