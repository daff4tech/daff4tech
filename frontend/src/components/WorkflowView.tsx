import React, { useEffect, useState } from 'react';
import {
  Play,
  RotateCcw,
  SkipForward,
  Check,
  X,
  ArrowRight,
  Terminal,
  Sliders,
  Save,
  GitBranch,
  RefreshCw,
} from 'lucide-react';
import { api } from '../lib/api';
import { useStudioStore } from '../store/useStudioStore';
import { StatusBadge } from './StatusBadge';

export const WorkflowView: React.FC = () => {
  const { workspace, providers, selectedStageKey, setSelectedStageKey, refreshWorkspace, pushToast } =
    useStudioStore();

  const [editJson, setEditJson] = useState('');
  const [providerId, setProviderId] = useState('');
  const [modelName, setModelName] = useState('');
  const [systemPrompt, setSystemPrompt] = useState('');
  const [busyStage, setBusyStage] = useState<string | null>(null);

  const stages = workspace?.workflow.stages || [];
  const activeStage = stages.find((s) => s.stage_key === selectedStageKey) || stages[0];

  useEffect(() => {
    if (activeStage) {
      setEditJson(JSON.stringify(activeStage.output || {}, null, 2));
      setProviderId(activeStage.provider_id || '');
      setModelName(activeStage.model_name || '');
      setSystemPrompt(activeStage.system_prompt || '');
    }
  }, [activeStage?.stage_key, activeStage?.finished_at, activeStage?.status]);

  if (!workspace) {
    return <div className="text-sm text-slate-400 p-8 text-center">Select or create a project first.</div>;
  }

  const pid = workspace.project.id;

  const execStageAction = async (label: string, fn: () => Promise<unknown>) => {
    setBusyStage(label);
    try {
      await fn();
      await refreshWorkspace();
      pushToast('success', `${label} completed.`);
    } catch (err) {
      pushToast('error', (err as Error).message);
      await refreshWorkspace();
    } finally {
      setBusyStage(null);
    }
  };

  const handleSaveOutput = async () => {
    if (!activeStage) return;
    try {
      const parsed = JSON.parse(editJson);
      await execStageAction('Saved edited stage output', () => api.editStageOutput(pid, activeStage.stage_key, parsed, 'Manual UI edit'));
    } catch (err) {
      pushToast('error', `Invalid JSON: ${(err as Error).message}`);
    }
  };

  const handleSaveConfig = async () => {
    if (!activeStage) return;
    await execStageAction('Saved agent config', () =>
      api.updateStageConfig(pid, activeStage.stage_key, {
        provider_id: providerId,
        model_name: modelName,
        system_prompt: systemPrompt,
      })
    );
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
      {/* Left: 11-Stage DAG Graph */}
      <div className="xl:col-span-5 bg-[#111723] border border-[#232f46] rounded-xl p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-cyan-400" />
            <h2 className="text-sm font-semibold text-white">11-Agent Dependency Pipeline</h2>
          </div>
          <span className="text-xs font-mono text-slate-400">
            {workspace.workflow.completed_count}/{workspace.workflow.total_stages} Done ({workspace.workflow.progress_pct}%)
          </span>
        </div>

        <div className="space-y-2">
          {stages.map((st, i) => {
            const isSelected = activeStage?.stage_key === st.stage_key;
            return (
              <button
                key={st.stage_key}
                onClick={() => setSelectedStageKey(st.stage_key)}
                className={`w-full text-left p-3 rounded-lg border transition ${
                  isSelected
                    ? 'bg-[#172336] border-cyan-500/70 shadow-md shadow-cyan-950/30'
                    : 'bg-[#0b1019] border-[#1f293d] hover:border-[#324363]'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span className="w-6 h-6 rounded-md bg-[#162032] border border-[#2a3852] text-[11px] font-mono flex items-center justify-center text-cyan-300 shrink-0">
                      {i + 1}
                    </span>
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-white truncate">{st.agent_name}</div>
                      <div className="text-[11px] text-slate-400 truncate">
                        {st.provider_id || 'auto'} {st.model_name ? `· ${st.model_name}` : ''}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {st.duration_ms > 0 && (
                      <span className="text-[10px] font-mono text-slate-500">{(st.duration_ms / 1000).toFixed(1)}s</span>
                    )}
                    <StatusBadge status={st.status} />
                  </div>
                </div>
                {st.dependencies.length > 0 && (
                  <div className="mt-1.5 flex items-center gap-1 text-[10px] text-slate-500 font-mono">
                    <span>Deps:</span>
                    <span>{st.dependencies.join(', ')}</span>
                  </div>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Right: Stage Inspector & Controls */}
      {activeStage && (
        <div className="xl:col-span-7 space-y-4">
          <div className="bg-[#111723] border border-[#232f46] rounded-xl p-5">
            <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-semibold text-white">{activeStage.agent_name}</h3>
                  <StatusBadge status={activeStage.status} />
                </div>
                <p className="text-xs text-slate-400 mt-1">{activeStage.agent_role}</p>
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  disabled={Boolean(busyStage)}
                  onClick={() => void execStageAction(`Run ${activeStage.agent_name}`, () => api.runStage(pid, activeStage.stage_key))}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold disabled:opacity-50"
                >
                  <Play className="w-3.5 h-3.5" /> Run Stage
                </button>
                <button
                  disabled={Boolean(busyStage)}
                  onClick={() => void execStageAction(`Retry ${activeStage.agent_name}`, () => api.retryStage(pid, activeStage.stage_key))}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#1a2233] hover:bg-[#232f45] border border-[#2e3c57] text-slate-200 text-xs"
                >
                  <RotateCcw className="w-3.5 h-3.5" /> Retry
                </button>
                <button
                  disabled={Boolean(busyStage)}
                  onClick={() =>
                    void execStageAction(`Retry from ${activeStage.stage_key}`, () =>
                      api.retryFromStage(pid, activeStage.stage_key, true)
                    )
                  }
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-950/60 hover:bg-amber-900/60 border border-amber-700/60 text-amber-200 text-xs"
                >
                  <RefreshCw className="w-3.5 h-3.5" /> Retry From Here
                </button>
                <button
                  disabled={Boolean(busyStage)}
                  onClick={() => void execStageAction(`Skipped ${activeStage.stage_key}`, () => api.skipStage(pid, activeStage.stage_key))}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#1a2233] hover:bg-[#232f45] border border-[#2e3c57] text-slate-300 text-xs"
                >
                  <SkipForward className="w-3.5 h-3.5" /> Skip
                </button>
              </div>
            </div>

            {activeStage.status === 'Requires Approval' && (
              <div className="mb-4 p-3 rounded-lg bg-violet-950/50 border border-violet-600/60 flex items-center justify-between gap-3">
                <div className="text-xs text-violet-200">
                  This stage is awaiting your creative approval before downstream stages proceed.
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() =>
                      void execStageAction('Approved & Resumed', async () => {
                        await api.approveStage(pid, activeStage.stage_key, 'approved', 'Approved in Studio UI');
                        await api.resumeWorkflow(pid);
                      })
                    }
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold"
                  >
                    <Check className="w-3.5 h-3.5" /> Approve & Continue
                  </button>
                  <button
                    onClick={() =>
                      void execStageAction('Rejected stage', () =>
                        api.approveStage(pid, activeStage.stage_key, 'rejected', 'Needs revision')
                      )
                    }
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-rose-700 hover:bg-rose-600 text-white text-xs font-semibold"
                  >
                    <X className="w-3.5 h-3.5" /> Reject
                  </button>
                </div>
              </div>
            )}

            {activeStage.error_message && (
              <div className="mb-4 p-3 rounded-lg bg-rose-950/60 border border-rose-700 text-xs text-rose-200 font-mono">
                Error: {activeStage.error_message}
              </div>
            )}

            {activeStage.resource_notes && (
              <div className="mb-4 px-3 py-2 rounded-lg bg-[#0b1019] border border-[#212c42] text-xs text-cyan-300 flex items-center gap-2">
                <ArrowRight className="w-3.5 h-3.5 shrink-0" />
                <span>{activeStage.resource_notes}</span>
              </div>
            )}

            {/* Agent Provider & System Prompt Config */}
            <div className="p-3.5 rounded-lg bg-[#0b1019] border border-[#202b40] space-y-3 mb-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
                  <Sliders className="w-3.5 h-3.5 text-cyan-400" /> Agent Model & Prompt Override
                </span>
                <button
                  onClick={() => void handleSaveConfig()}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#182235] hover:bg-[#23324d] text-xs text-cyan-300 border border-[#2b3c5c]"
                >
                  <Save className="w-3 h-3" /> Save Config
                </button>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Assigned Provider Override</label>
                  <select
                    value={providerId}
                    onChange={(e) => setProviderId(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#27344d] text-xs text-white"
                  >
                    <option value="">Auto (Best for Hardware Mode)</option>
                    {providers.map((pr) => (
                      <option key={pr.provider_id} value={pr.provider_id}>
                        [{pr.category}] {pr.display_name} ({pr.tier})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Model Name</label>
                  <input
                    value={modelName}
                    onChange={(e) => setModelName(e.target.value)}
                    placeholder="Auto or specific model ID"
                    className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#27344d] text-xs text-white"
                  />
                </div>
              </div>
              <div>
                <label className="block text-[11px] text-slate-400 mb-1">System Instructions</label>
                <textarea
                  rows={2}
                  value={systemPrompt}
                  onChange={(e) => setSystemPrompt(e.target.value)}
                  className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#27344d] text-xs text-slate-200 font-mono"
                />
              </div>
            </div>

            {/* Editable Stage Output */}
            <div className="space-y-2 mb-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-300">Structured Output JSON (Editable)</span>
                <button
                  onClick={() => void handleSaveOutput()}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-950/70 hover:bg-emerald-900/70 text-emerald-300 border border-emerald-700/60 text-xs"
                >
                  <Save className="w-3 h-3" /> Save & Mark Completed
                </button>
              </div>
              <textarea
                rows={9}
                value={editJson}
                onChange={(e) => setEditJson(e.target.value)}
                className="w-full p-3 rounded-lg bg-[#080c12] border border-[#202b40] text-xs font-mono text-emerald-200 focus:border-cyan-500 focus:outline-none"
              />
            </div>

            {/* Execution Logs */}
            <div>
              <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-300 mb-1.5">
                <Terminal className="w-3.5 h-3.5 text-amber-400" /> Execution Logs
              </div>
              <div className="p-3 rounded-lg bg-[#070a0f] border border-[#1d273a] font-mono text-[11px] text-slate-300 max-h-44 overflow-y-auto space-y-1">
                {activeStage.logs && activeStage.logs.length > 0 ? (
                  activeStage.logs.map((line, idx) => <div key={idx}>{line}</div>)
                ) : (
                  <div className="text-slate-500">No logs recorded yet. Click "Run Stage" or start the pipeline.</div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
