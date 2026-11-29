import React, { useMemo, useState } from 'react';
import { SlidersHorizontal, Eye, EyeOff, Volume2, VolumeX, Download, Film, Music, Mic, MessageSquare, Sparkles } from 'lucide-react';
import { api, resolveMediaUrl } from '../lib/api';
import { useStudioStore } from '../store/useStudioStore';
import type { AudioTrack, SubtitleTrack, VideoTrack } from '../types/studio';

export const TimelineView: React.FC = () => {
  const { workspace, refreshWorkspace, pushToast } = useStudioStore();
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewAudioUrl, setPreviewAudioUrl] = useState<string | null>(null);
  const [previewLabel, setPreviewLabel] = useState<string>('');

  if (!workspace) {
    return <div className="text-sm text-slate-400 p-8 text-center">Select a project first.</div>;
  }

  const pid = workspace.project.id;
  const assetsById = Object.fromEntries(workspace.assets.map((a) => [a.id, a]));
  const scenesById = Object.fromEntries(workspace.scenes.map((s) => [s.id, s]));

  const latestRender = workspace.assets.find((a) => a.asset_type === 'render');
  const activeVideoSrc = previewUrl || latestRender?.url_path || workspace.assets.find((a) => a.asset_type === 'video')?.url_path || null;
  const latestSrt = workspace.assets.find((a) => a.asset_type === 'subtitle');

  const vTracks = workspace.timeline.video_tracks || [];
  const aTracks = workspace.timeline.audio_tracks || [];
  const sTracks = workspace.timeline.subtitle_tracks || [];

  const totalSec = useMemo(() => {
    const vEnd = vTracks.reduce((acc, t) => Math.max(acc, t.start_sec + t.duration_sec), 0);
    const aEnd = aTracks.reduce((acc, t) => Math.max(acc, t.start_sec + t.duration_sec), 0);
    return Math.max(10, vEnd, aEnd);
  }, [vTracks, aTracks]);

  const narrationTracks = aTracks.filter((a) => a.track_type === 'narration');
  const dialogueTracks = aTracks.filter((a) => a.track_type === 'dialogue');
  const sfxTracks = aTracks.filter((a) => a.track_type === 'sfx' || a.track_type === 'ambience');
  const musicTracks = aTracks.filter((a) => a.track_type === 'music');

  const toggleVideoVisible = async (vt: VideoTrack) => {
    await api.updateVideoTrack(pid, vt.id, { visible: !vt.visible });
    await refreshWorkspace();
  };

  const toggleAudioMute = async (at: AudioTrack) => {
    await api.updateAudioTrack(pid, at.id, { muted: !at.muted });
    await refreshWorkspace();
  };

  const updateAudioVol = async (at: AudioTrack, vol: number) => {
    await api.updateAudioTrack(pid, at.id, { volume: vol });
    await refreshWorkspace();
  };

  const updateSubtitleText = async (st: SubtitleTrack, text: string) => {
    try {
      await api.updateSubtitleTrack(pid, st.id, { text });
      await refreshWorkspace();
      pushToast('success', 'Subtitle cue saved.');
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  const pxPerSec = 42;
  const timelineWidth = Math.max(760, Math.ceil(totalSec * pxPerSec));

  return (
    <div className="space-y-5">
      {/* Monitor & Preview Player */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="xl:col-span-7 bg-[#111723] border border-[#232f46] rounded-xl overflow-hidden">
          <div className="px-4 py-2.5 border-b border-[#1f293d] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Film className="w-4 h-4 text-cyan-400" />
              <span className="text-xs font-semibold text-white">
                Program Monitor {previewLabel ? `· ${previewLabel}` : latestRender ? '· Master Final Render' : ''}
              </span>
            </div>
            <span className="text-[11px] font-mono text-slate-400">Total Timeline: {totalSec.toFixed(1)}s</span>
          </div>

          <div className="bg-black aspect-video flex items-center justify-center">
            {activeVideoSrc ? (
              <video key={activeVideoSrc} src={resolveMediaUrl(activeVideoSrc)} controls className="w-full h-full object-contain" />
            ) : (
              <div className="text-xs text-slate-500">Run Animation / Editor stages to preview video clips here.</div>
            )}
          </div>

          {previewAudioUrl && (
            <div className="px-4 py-2 bg-[#0d1420] border-t border-[#1f293d] flex items-center justify-between gap-3">
              <span className="text-[11px] text-cyan-300 font-mono">Audio Clip Audition</span>
              <audio key={previewAudioUrl} src={resolveMediaUrl(previewAudioUrl)} controls autoPlay className="h-8" />
            </div>
          )}
        </div>

        {/* Subtitle Cue Inspector */}
        <div className="xl:col-span-5 bg-[#111723] border border-[#232f46] rounded-xl p-4 flex flex-col max-h-[420px]">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-emerald-400" />
              <h3 className="text-xs font-semibold text-white">Subtitle Cues ({sTracks.length})</h3>
            </div>
            {latestSrt && (
              <a
                href={resolveMediaUrl(latestSrt.url_path)}
                download={latestSrt.filename}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#182235] hover:bg-[#23324d] border border-[#2b3c5c] text-[11px] text-cyan-300"
              >
                <Download className="w-3 h-3" /> Export .SRT
              </a>
            )}
          </div>

          <div className="space-y-2 overflow-y-auto pr-1 flex-1">
            {sTracks.length === 0 ? (
              <div className="text-xs text-slate-500 py-8 text-center">No subtitle cues generated yet.</div>
            ) : (
              sTracks.map((st) => (
                <SubtitleCueRow key={st.id} cue={st} onSave={(text) => void updateSubtitleText(st, text)} />
              ))
            )}
          </div>
        </div>
      </div>

      {/* Multi-Track NLE Timeline */}
      <div className="bg-[#111723] border border-[#232f46] rounded-xl p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="w-4 h-4 text-cyan-400" />
            <h3 className="text-sm font-semibold text-white">Multi-Track Studio Timeline</h3>
          </div>
          <span className="text-[11px] text-slate-400">Click any clip to preview video or solo audio</span>
        </div>

        <div className="overflow-x-auto pb-2">
          <div style={{ minWidth: `${timelineWidth + 160}px` }} className="space-y-2">
            {/* Time Ruler */}
            <div className="flex">
              <div className="w-40 shrink-0 text-[10px] font-mono text-slate-500 px-2 py-1">TIMECODE</div>
              <div className="flex-1 relative h-6 bg-[#0b1019] border border-[#1f293d] rounded">
                {Array.from({ length: Math.ceil(totalSec) + 1 }).map((_, sec) =>
                  sec % 2 === 0 ? (
                    <div
                      key={sec}
                      style={{ left: `${sec * pxPerSec}px` }}
                      className="absolute top-0 bottom-0 border-l border-[#2a3852] pl-1 text-[10px] font-mono text-slate-400"
                    >
                      {sec}s
                    </div>
                  ) : null
                )}
              </div>
            </div>

            {/* Video Track V1 */}
            <TimelineRow label="V1 · Video" icon={<Film className="w-3.5 h-3.5 text-cyan-400" />}>
              {vTracks.map((vt) => {
                const ast = vt.asset_id ? assetsById[vt.asset_id] : undefined;
                const sc = scenesById[vt.scene_id];
                return (
                  <div
                    key={vt.id}
                    style={{ left: `${vt.start_sec * pxPerSec}px`, width: `${Math.max(48, vt.duration_sec * pxPerSec - 2)}px` }}
                    className={`absolute top-1 bottom-1 rounded px-2 py-1 border flex items-center justify-between gap-1 cursor-pointer transition ${
                      vt.visible
                        ? 'bg-cyan-950/75 border-cyan-500/60 hover:bg-cyan-900/75 text-cyan-100'
                        : 'bg-slate-900/60 border-slate-700 text-slate-500'
                    }`}
                    onClick={() => {
                      if (ast) {
                        setPreviewUrl(ast.url_path);
                        setPreviewLabel(sc ? `${sc.scene_code} · ${sc.title}` : ast.filename);
                      }
                    }}
                  >
                    <span className="text-[11px] font-medium truncate">
                      {sc?.scene_code || 'Clip'} ({vt.duration_sec.toFixed(1)}s)
                    </span>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        void toggleVideoVisible(vt);
                      }}
                      className="p-0.5 hover:text-white"
                      title={vt.visible ? 'Hide clip' : 'Show clip'}
                    >
                      {vt.visible ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
                    </button>
                  </div>
                );
              })}
            </TimelineRow>

            {/* Narration Track A1 */}
            <AudioLane
              label="A1 · Narration"
              icon={<Mic className="w-3.5 h-3.5 text-emerald-400" />}
              colorClass="bg-emerald-950/75 border-emerald-500/60 text-emerald-100"
              tracks={narrationTracks}
              assetsById={assetsById}
              pxPerSec={pxPerSec}
              onPlay={(url) => setPreviewAudioUrl(`${url}?t=${Date.now()}`)}
              onToggleMute={(at) => void toggleAudioMute(at)}
              onVolumeChange={(at, v) => void updateAudioVol(at, v)}
            />

            {/* Dialogue Track A2 */}
            <AudioLane
              label="A2 · Dialogue"
              icon={<MessageSquare className="w-3.5 h-3.5 text-amber-400" />}
              colorClass="bg-amber-950/75 border-amber-500/60 text-amber-100"
              tracks={dialogueTracks}
              assetsById={assetsById}
              pxPerSec={pxPerSec}
              onPlay={(url) => setPreviewAudioUrl(`${url}?t=${Date.now()}`)}
              onToggleMute={(at) => void toggleAudioMute(at)}
              onVolumeChange={(at, v) => void updateAudioVol(at, v)}
            />

            {/* SFX Track A3 */}
            <AudioLane
              label="A3 · SFX & Amb"
              icon={<Sparkles className="w-3.5 h-3.5 text-violet-400" />}
              colorClass="bg-violet-950/75 border-violet-500/60 text-violet-100"
              tracks={sfxTracks}
              assetsById={assetsById}
              pxPerSec={pxPerSec}
              onPlay={(url) => setPreviewAudioUrl(`${url}?t=${Date.now()}`)}
              onToggleMute={(at) => void toggleAudioMute(at)}
              onVolumeChange={(at, v) => void updateAudioVol(at, v)}
            />

            {/* Music Track A4 */}
            <AudioLane
              label="A4 · Music"
              icon={<Music className="w-3.5 h-3.5 text-pink-400" />}
              colorClass="bg-pink-950/75 border-pink-500/60 text-pink-100"
              tracks={musicTracks}
              assetsById={assetsById}
              pxPerSec={pxPerSec}
              onPlay={(url) => setPreviewAudioUrl(`${url}?t=${Date.now()}`)}
              onToggleMute={(at) => void toggleAudioMute(at)}
              onVolumeChange={(at, v) => void updateAudioVol(at, v)}
            />

            {/* Subtitles Track S1 */}
            <TimelineRow label="S1 · Subtitles" icon={<MessageSquare className="w-3.5 h-3.5 text-sky-400" />}>
              {sTracks.map((st) => (
                <div
                  key={st.id}
                  style={{
                    left: `${st.start_sec * pxPerSec}px`,
                    width: `${Math.max(40, (st.end_sec - st.start_sec) * pxPerSec - 2)}px`,
                  }}
                  className="absolute top-1 bottom-1 rounded px-2 py-1 bg-sky-950/60 border border-sky-600/50 text-[10px] text-sky-100 truncate flex items-center"
                >
                  {st.text}
                </div>
              ))}
            </TimelineRow>
          </div>
        </div>
      </div>
    </div>
  );
};

const TimelineRow: React.FC<{ label: string; icon: React.ReactNode; children: React.ReactNode }> = ({
  label,
  icon,
  children,
}) => (
  <div className="flex">
    <div className="w-40 shrink-0 px-2.5 py-2 bg-[#0d131f] border border-[#1f293d] rounded-l flex items-center gap-1.5 text-xs font-medium text-slate-300">
      {icon}
      <span className="truncate">{label}</span>
    </div>
    <div className="flex-1 relative h-11 bg-[#080c13] border border-l-0 border-[#1f293d] rounded-r">{children}</div>
  </div>
);

const AudioLane: React.FC<{
  label: string;
  icon: React.ReactNode;
  colorClass: string;
  tracks: AudioTrack[];
  assetsById: Record<string, { url_path: string }>;
  pxPerSec: number;
  onPlay: (url: string) => void;
  onToggleMute: (t: AudioTrack) => void;
  onVolumeChange: (t: AudioTrack, v: number) => void;
}> = ({ label, icon, colorClass, tracks, assetsById, pxPerSec, onPlay, onToggleMute, onVolumeChange }) => (
  <TimelineRow label={label} icon={icon}>
    {tracks.map((at) => {
      const ast = at.asset_id ? assetsById[at.asset_id] : undefined;
      return (
        <div
          key={at.id}
          style={{ left: `${at.start_sec * pxPerSec}px`, width: `${Math.max(56, at.duration_sec * pxPerSec - 2)}px` }}
          onClick={() => {
            if (ast) onPlay(ast.url_path);
          }}
          className={`absolute top-1 bottom-1 rounded px-2 py-1 border flex items-center justify-between gap-1 cursor-pointer ${
            at.muted ? 'bg-slate-900/70 border-slate-700 text-slate-500' : colorClass
          }`}
        >
          <span className="text-[10px] truncate">{at.label}</span>
          <div className="flex items-center gap-1 shrink-0" onClick={(e) => e.stopPropagation()}>
            <input
              type="range"
              min="0"
              max="1.5"
              step="0.1"
              value={at.volume}
              onChange={(e) => onVolumeChange(at, Number(e.target.value))}
              className="w-10 accent-cyan-400"
              title={`Volume: ${Math.round(at.volume * 100)}%`}
            />
            <button onClick={() => onToggleMute(at)} title={at.muted ? 'Unmute' : 'Mute'}>
              {at.muted ? <VolumeX className="w-3 h-3 text-rose-400" /> : <Volume2 className="w-3 h-3" />}
            </button>
          </div>
        </div>
      );
    })}
  </TimelineRow>
);

const SubtitleCueRow: React.FC<{ cue: SubtitleTrack; onSave: (text: string) => void }> = ({ cue, onSave }) => {
  const [text, setText] = useState(cue.text);
  return (
    <div className="p-2 rounded-lg bg-[#0b1019] border border-[#202b40] space-y-1 text-xs">
      <div className="flex items-center justify-between text-[10px] font-mono text-slate-400">
        <span>
          {cue.start_sec.toFixed(1)}s → {cue.end_sec.toFixed(1)}s
        </span>
        <span className="text-cyan-300">{cue.speaker}</span>
      </div>
      <div className="flex gap-1.5">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          className="flex-1 px-2 py-1 rounded bg-[#111723] border border-[#26334a] text-slate-100 text-xs"
        />
        <button
          onClick={() => onSave(text)}
          className="px-2 py-1 rounded bg-[#182235] hover:bg-cyan-600 text-slate-200 text-[11px]"
        >
          Save
        </button>
      </div>
    </div>
  );
};
