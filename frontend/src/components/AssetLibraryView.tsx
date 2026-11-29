import React, { useState } from 'react';
import { FolderArchive, Upload, Music, Download, ExternalLink, ShieldCheck } from 'lucide-react';
import { api, resolveMediaUrl } from '../lib/api';
import { useStudioStore } from '../store/useStudioStore';

const FILTERS = ['all', 'render', 'video', 'image', 'storyboard', 'char_ref', 'voice', 'sfx', 'music', 'subtitle', 'bg_layer', 'fg_layer'];

export const AssetLibraryView: React.FC = () => {
  const { workspace, refreshWorkspace, pushToast } = useStudioStore();
  const [filter, setFilter] = useState('all');
  const [audioPrompt, setAudioPrompt] = useState('gentle celestial wind chime');
  const [audioKind, setAudioKind] = useState('sfx');
  const [audioDur, setAudioDur] = useState(3);
  const [busyAudio, setBusyAudio] = useState(false);

  if (!workspace) {
    return <div className="text-sm text-slate-400 p-8 text-center">Select a project first.</div>;
  }

  const pid = workspace.project.id;
  const filtered = filter === 'all' ? workspace.assets : workspace.assets.filter((a) => a.asset_type === filter);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const guessType = file.type.startsWith('audio/') ? 'sfx' : file.type.startsWith('video/') ? 'video' : 'image';
      await api.uploadAsset(pid, file, guessType);
      await refreshWorkspace();
      pushToast('success', `Uploaded ${file.name}`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    } finally {
      e.target.value = '';
    }
  };

  const handleGenAudio = async () => {
    setBusyAudio(true);
    try {
      const res = await api.generateAudio(pid, {
        prompt: audioPrompt,
        kind: audioKind,
        mood: workspace.project.mood || 'warm',
        duration_sec: audioDur,
      });
      await refreshWorkspace();
      pushToast('success', `Generated ${audioKind} clip (${res.license})`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    } finally {
      setBusyAudio(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-[#111723] border border-[#232f46] rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <FolderArchive className="w-4 h-4 text-cyan-400" />
              <h2 className="text-sm font-semibold text-white">Asset Library & License Provenance ({workspace.assets.length})</h2>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Every generated, synthesized, or uploaded asset tracks its exact provider, model, dimensions, and license.
            </p>
          </div>

          <label className="cursor-pointer inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold">
            <Upload className="w-3.5 h-3.5" /> Upload Media
            <input type="file" onChange={handleUpload} className="hidden" />
          </label>
        </div>

        {/* Quick Audio / SFX Synthesizer */}
        <div className="p-3 rounded-lg bg-[#0b1019] border border-[#1f293d] flex flex-wrap items-center gap-2 text-xs">
          <Music className="w-4 h-4 text-pink-400 shrink-0" />
          <span className="font-medium text-slate-300">Generate Audio Clip:</span>
          <select
            value={audioKind}
            onChange={(e) => setAudioKind(e.target.value)}
            className="px-2 py-1 rounded bg-[#111723] border border-[#253249] text-white"
          >
            <option value="sfx">SFX</option>
            <option value="ambience">Ambience</option>
            <option value="music">Background Score</option>
          </select>
          <input
            value={audioPrompt}
            onChange={(e) => setAudioPrompt(e.target.value)}
            className="flex-1 min-w-[180px] px-2.5 py-1 rounded bg-[#111723] border border-[#253249] text-white"
            placeholder="Describe sound..."
          />
          <input
            type="number"
            min={1}
            max={30}
            value={audioDur}
            onChange={(e) => setAudioDur(Number(e.target.value))}
            className="w-16 px-2 py-1 rounded bg-[#111723] border border-[#253249] text-white"
          />
          <button
            disabled={busyAudio}
            onClick={() => void handleGenAudio()}
            className="px-3 py-1 rounded bg-pink-600 hover:bg-pink-500 text-white font-medium disabled:opacity-50"
          >
            {busyAudio ? 'Synthesizing...' : 'Generate WAV'}
          </button>
        </div>

        {/* Filter Chips */}
        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`px-2.5 py-1 rounded-full text-[11px] font-mono border ${
                filter === f
                  ? 'bg-cyan-600 text-white border-cyan-500'
                  : 'bg-[#0b1019] text-slate-400 border-[#222e46] hover:text-white'
              }`}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="bg-[#111723] border border-dashed border-[#27344d] rounded-xl p-10 text-center text-xs text-slate-400">
          No assets match filter "{filter}".
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {filtered.map((a) => (
            <div key={a.id} className="bg-[#111723] border border-[#232f46] rounded-xl overflow-hidden flex flex-col">
              <div className="bg-[#080c12] h-40 flex items-center justify-center border-b border-[#1f293d] overflow-hidden">
                {a.mime_type.startsWith('image/') ? (
                  <img src={resolveMediaUrl(a.url_path)} alt={a.filename} className="w-full h-full object-contain" />
                ) : a.mime_type.startsWith('video/') ? (
                  <video src={resolveMediaUrl(a.url_path)} controls className="w-full h-full object-contain" />
                ) : a.mime_type.startsWith('audio/') ? (
                  <audio src={resolveMediaUrl(a.url_path)} controls className="w-11/12" />
                ) : (
                  <div className="text-xs font-mono text-slate-400">{a.filename}</div>
                )}
              </div>
              <div className="p-3.5 space-y-1.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-[#182235] text-cyan-300 border border-[#283854]">
                    {a.asset_type}
                  </span>
                  <a href={resolveMediaUrl(a.url_path)} download={a.filename} className="text-slate-400 hover:text-white" title="Download">
                    <Download className="w-3.5 h-3.5" />
                  </a>
                </div>
                <div className="font-semibold text-white truncate">{a.filename}</div>
                <div className="text-[11px] text-slate-400">
                  {a.source_provider} · {a.source_model}
                </div>
                <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono text-slate-400 pt-1">
                  <span className="inline-flex items-center gap-1 text-emerald-300">
                    <ShieldCheck className="w-3 h-3" /> {a.license_name}
                  </span>
                  {a.width && a.height && <span>{a.width}x{a.height}</span>}
                  {a.duration_sec && <span>{a.duration_sec.toFixed(1)}s</span>}
                  <span>{(a.size_bytes / 1024).toFixed(1)} KB</span>
                  {a.source_url && (
                    <a href={a.source_url} target="_blank" rel="noreferrer" className="text-cyan-400 inline-flex items-center gap-0.5">
                      src <ExternalLink className="w-2.5 h-2.5" />
                    </a>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
