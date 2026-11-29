import React, { useState } from 'react';
import { Clapperboard, Download, ShieldCheck, CheckCircle2, AlertTriangle, Play, Terminal } from 'lucide-react';
import { api, resolveMediaUrl } from '../lib/api';
import { useStudioStore } from '../store/useStudioStore';

export const RenderQCView: React.FC = () => {
  const { workspace, qcReport, setQcReport, refreshWorkspace, pushToast } = useStudioStore();
  const [aspectRatio, setAspectRatio] = useState(workspace?.project.aspect_ratio || '16:9');
  const [resolution, setResolution] = useState(workspace?.project.resolution || '720p');
  const [fps, setFps] = useState(workspace?.project.fps || 24);
  const [burnSubtitles, setBurnSubtitles] = useState(true);
  const [voiceVol, setVoiceVol] = useState(1.0);
  const [sfxVol, setSfxVol] = useState(0.7);
  const [musicVol, setMusicVol] = useState(0.35);
  const [rendering, setRendering] = useState(false);
  const [qcBusy, setQcBusy] = useState(false);

  if (!workspace) {
    return <div className="text-sm text-slate-400 p-8 text-center">Select a project first.</div>;
  }

  const pid = workspace.project.id;
  const assetsById = Object.fromEntries(workspace.assets.map((a) => [a.id, a]));
  const latestJob = workspace.render_jobs[0];
  const latestRenderAsset = latestJob?.output_asset_id
    ? assetsById[latestJob.output_asset_id]
    : workspace.assets.find((a) => a.asset_type === 'render');
  const latestSrtAsset = latestJob?.srt_asset_id
    ? assetsById[latestJob.srt_asset_id]
    : workspace.assets.find((a) => a.asset_type === 'subtitle');

  const startRender = async () => {
    setRendering(true);
    try {
      await api.triggerRender(pid, {
        preset_name: `${resolution}_${aspectRatio.replace(':', 'x')}`,
        aspect_ratio: aspectRatio,
        resolution,
        fps,
        burn_subtitles: burnSubtitles,
        voice_volume: voiceVol,
        sfx_volume: sfxVol,
        music_volume: musicVol,
      });
      await refreshWorkspace();
      pushToast('info', 'FFmpeg render started in background.');
    } catch (err) {
      pushToast('error', (err as Error).message);
    } finally {
      setRendering(false);
    }
  };

  const runQC = async () => {
    setQcBusy(true);
    try {
      const res = await api.runQC(pid);
      setQcReport(res.qc_report);
      await refreshWorkspace();
      pushToast(res.qc_report.passed ? 'success' : 'info', res.qc_report.summary);
    } catch (err) {
      pushToast('error', (err as Error).message);
    } finally {
      setQcBusy(false);
    }
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
      {/* Left: Render Export Configuration & Player */}
      <div className="xl:col-span-7 space-y-5">
        <div className="bg-[#111723] border border-[#232f46] rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Clapperboard className="w-4 h-4 text-cyan-400" />
              <h2 className="text-sm font-semibold text-white">Final FFmpeg Render & Export</h2>
            </div>
            <button
              disabled={rendering}
              onClick={() => void startRender()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white text-xs font-semibold disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5 fill-current" /> Render Final MP4
            </button>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
            <div>
              <label className="text-slate-400 block mb-1">Aspect Ratio</label>
              <select
                value={aspectRatio}
                onChange={(e) => setAspectRatio(e.target.value)}
                className="w-full px-2.5 py-2 rounded bg-[#0b1019] border border-[#253249] text-white"
              >
                <option value="16:9">16:9 Landscape</option>
                <option value="9:16">9:16 Vertical</option>
                <option value="1:1">1:1 Square</option>
              </select>
            </div>
            <div>
              <label className="text-slate-400 block mb-1">Resolution</label>
              <select
                value={resolution}
                onChange={(e) => setResolution(e.target.value)}
                className="w-full px-2.5 py-2 rounded bg-[#0b1019] border border-[#253249] text-white"
              >
                <option value="480p">480p Fast</option>
                <option value="720p">720p HD</option>
                <option value="1080p">1080p Full HD</option>
              </select>
            </div>
            <div>
              <label className="text-slate-400 block mb-1">Frame Rate</label>
              <select
                value={fps}
                onChange={(e) => setFps(Number(e.target.value))}
                className="w-full px-2.5 py-2 rounded bg-[#0b1019] border border-[#253249] text-white"
              >
                <option value={24}>24 FPS</option>
                <option value={30}>30 FPS</option>
              </select>
            </div>
            <label className="flex items-center gap-2 px-3 py-2 rounded bg-[#0b1019] border border-[#253249] cursor-pointer self-end">
              <input
                type="checkbox"
                checked={burnSubtitles}
                onChange={(e) => setBurnSubtitles(e.target.checked)}
                className="rounded border-slate-600 text-cyan-500"
              />
              <span className="text-slate-200">Burn Subtitles</span>
            </label>
          </div>

          {/* Audio Mix Sliders */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 p-3 rounded-lg bg-[#0b1019] border border-[#1f293d] text-xs">
            <div>
              <div className="flex justify-between text-slate-300 mb-1">
                <span>Voice / Dialogue</span>
                <span className="font-mono">{Math.round(voiceVol * 100)}%</span>
              </div>
              <input type="range" min="0" max="1.5" step="0.05" value={voiceVol} onChange={(e) => setVoiceVol(Number(e.target.value))} className="w-full accent-cyan-400" />
            </div>
            <div>
              <div className="flex justify-between text-slate-300 mb-1">
                <span>SFX & Ambience</span>
                <span className="font-mono">{Math.round(sfxVol * 100)}%</span>
              </div>
              <input type="range" min="0" max="1.5" step="0.05" value={sfxVol} onChange={(e) => setSfxVol(Number(e.target.value))} className="w-full accent-violet-400" />
            </div>
            <div>
              <div className="flex justify-between text-slate-300 mb-1">
                <span>Music Score</span>
                <span className="font-mono">{Math.round(musicVol * 100)}%</span>
              </div>
              <input type="range" min="0" max="1.5" step="0.05" value={musicVol} onChange={(e) => setMusicVol(Number(e.target.value))} className="w-full accent-pink-400" />
            </div>
          </div>

          {latestJob && (
            <div className="p-3 rounded-lg bg-[#0b1019] border border-[#1f293d] space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-white">
                  Latest Job ({latestJob.preset_name}) — <span className="text-cyan-300">{latestJob.status}</span>
                </span>
                <span className="font-mono text-slate-300">{Math.round(latestJob.progress_pct)}%</span>
              </div>
              <div className="w-full h-2 rounded-full bg-[#172133] overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-cyan-500 to-emerald-400 transition-all"
                  style={{ width: `${Math.min(100, latestJob.progress_pct)}%` }}
                />
              </div>
              <div className="text-[11px] text-slate-400">{latestJob.current_step}</div>
              {latestJob.error_message && <div className="text-rose-400 font-mono">{latestJob.error_message}</div>}
            </div>
          )}
        </div>

        {/* Theater Player */}
        <div className="bg-[#111723] border border-[#232f46] rounded-xl overflow-hidden">
          <div className="px-4 py-2.5 border-b border-[#1f293d] flex items-center justify-between">
            <span className="text-xs font-semibold text-white">Final Master Preview</span>
            <div className="flex items-center gap-2">
              {latestSrtAsset && (
                <a
                  href={resolveMediaUrl(latestSrtAsset.url_path)}
                  download={latestSrtAsset.filename}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#182235] hover:bg-[#23324d] text-slate-200 text-xs"
                >
                  <Download className="w-3 h-3" /> .SRT
                </a>
              )}
              {latestRenderAsset && (
                <a
                  href={resolveMediaUrl(latestRenderAsset.url_path)}
                  download={latestRenderAsset.filename}
                  className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold"
                >
                  <Download className="w-3.5 h-3.5" /> Download MP4
                </a>
              )}
            </div>
          </div>

          <div className="bg-black aspect-video flex items-center justify-center">
            {latestRenderAsset ? (
              <video key={latestRenderAsset.id} src={resolveMediaUrl(latestRenderAsset.url_path)} controls className="w-full h-full object-contain" />
            ) : (
              <div className="text-xs text-slate-500">No rendered MP4 yet. Run pipeline or click "Render Final MP4".</div>
            )}
          </div>

          {latestJob?.ffmpeg_command && (
            <div className="p-3 bg-[#080c12] border-t border-[#1f293d] text-[10px] font-mono text-slate-400 flex items-start gap-2">
              <Terminal className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
              <div className="break-all">{latestJob.ffmpeg_command}</div>
            </div>
          )}
        </div>
      </div>

      {/* Right: Quality Control Agent Audit */}
      <div className="xl:col-span-5 bg-[#111723] border border-[#232f46] rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-white">Quality Control Agent Audit</h2>
          </div>
          <button
            disabled={qcBusy}
            onClick={() => void runQC()}
            className="px-3 py-1.5 rounded bg-[#182235] hover:bg-[#24324d] border border-[#2c3c5c] text-xs font-medium text-cyan-300 disabled:opacity-50"
          >
            {qcBusy ? 'Auditing...' : 'Run QC Audit'}
          </button>
        </div>

        {qcReport ? (
          <div className="space-y-4">
            <div
              className={`p-4 rounded-lg border flex items-center justify-between ${
                qcReport.passed
                  ? 'bg-emerald-950/50 border-emerald-700/60 text-emerald-200'
                  : 'bg-amber-950/50 border-amber-700/60 text-amber-200'
              }`}
            >
              <div>
                <div className="text-xs uppercase tracking-wider font-semibold">
                  {qcReport.passed ? 'QC Passed' : 'QC Attention Needed'}
                </div>
                <div className="text-xs mt-0.5 opacity-90">{qcReport.summary}</div>
              </div>
              <div className="text-2xl font-mono font-bold">{qcReport.score}</div>
            </div>

            <div className="space-y-2">
              {qcReport.checks.map((chk, idx) => (
                <div key={idx} className="p-3 rounded-lg bg-[#0b1019] border border-[#1f293d] flex items-start gap-2.5 text-xs">
                  {chk.passed ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                  )}
                  <div>
                    <div className="font-medium text-white">{chk.name}</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">{chk.detail}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="text-center py-12 text-xs text-slate-400 border border-dashed border-[#27344d] rounded-lg">
            Click "Run QC Audit" to verify story completeness, character Bible, media durations, audio sync, and final MP4 integrity.
          </div>
        )}
      </div>
    </div>
  );
};
