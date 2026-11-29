import React, { useState } from 'react';
import { Cpu, PlugZap, KeyRound, CheckCircle2, XCircle, Download, Save } from 'lucide-react';
import { api } from '../lib/api';
import { useStudioStore } from '../store/useStudioStore';
import type { HardwareMode, ProviderConfig } from '../types/studio';
import { TierBadge } from './StatusBadge';

export const ProvidersHardwareView: React.FC = () => {
  const { hardware, providers, workspace, refreshProvidersAndHardware, refreshWorkspace, pushToast } = useStudioStore();
  const [catFilter, setCatFilter] = useState<string>('all');
  const [dlBusy, setDlBusy] = useState(false);

  const cats = ['all', 'text', 'image', 'video', 'speech', 'audio', 'subtitle'];
  const list = catFilter === 'all' ? providers : providers.filter((p) => p.category === catFilter);

  const switchHardwareMode = async (mode: HardwareMode) => {
    if (!workspace) return;
    try {
      await api.updateProject(workspace.project.id, { hardware_mode: mode });
      await refreshWorkspace();
      pushToast('success', `Active project switched to ${mode}`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  const installKokoro = async () => {
    setDlBusy(true);
    try {
      await api.downloadKokoro();
      await refreshProvidersAndHardware();
      pushToast('success', 'Kokoro-82M ONNX weights downloaded & verified.');
    } catch (err) {
      pushToast('error', (err as Error).message);
    } finally {
      setDlBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Hardware & Mode Selector */}
      {hardware && (
        <div className="bg-[#111723] border border-[#232f46] rounded-xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-cyan-400" />
              <h2 className="text-sm font-semibold text-white">Hardware Capabilities & Execution Modes</h2>
            </div>

            <button
              disabled={dlBusy || hardware.kokoro_weights_ready}
              onClick={() => void installKokoro()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#182235] hover:bg-[#23324d] border border-[#2c3c5c] text-xs text-cyan-300 disabled:opacity-50"
            >
              <Download className="w-3.5 h-3.5" />
              {hardware.kokoro_weights_ready
                ? 'Kokoro-82M ONNX Installed'
                : dlBusy
                ? 'Downloading Kokoro-82M...'
                : 'Install Kokoro-82M ONNX (~115 MB)'}
            </button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2.5 text-xs">
            <StatBox label="CPU Cores" value={`${hardware.cpu_cores} vCPU`} />
            <StatBox label="RAM Free / Total" value={`${hardware.available_ram_gb} / ${hardware.total_ram_gb} GB`} />
            <StatBox label="Disk Free" value={`${hardware.disk_free_gb} GB`} />
            <StatBox label="GPU" value={hardware.gpu_detected ? `${hardware.gpu_name} (${hardware.vram_total_gb} GB)` : 'None'} />
            <StatBox label="FFmpeg" value={hardware.ffmpeg_available ? 'Ready' : 'Missing'} ok={hardware.ffmpeg_available} />
            <StatBox label="Offline TTS" value={hardware.espeak_ng_available ? 'eSpeak NG Ready' : 'Missing'} ok={hardware.espeak_ng_available} />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {Object.entries(hardware.modes).map(([modeKey, info]) => {
              const isSelected = workspace?.project.hardware_mode === modeKey;
              return (
                <button
                  key={modeKey}
                  disabled={!workspace}
                  onClick={() => void switchHardwareMode(modeKey as HardwareMode)}
                  className={`text-left p-3.5 rounded-lg border transition ${
                    isSelected
                      ? 'bg-[#172336] border-cyan-500 text-white'
                      : 'bg-[#0b1019] border-[#212c42] hover:border-[#344666] text-slate-300'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-xs">{info.label}</span>
                    {info.recommended && (
                      <span className="px-1.5 py-0.5 rounded bg-emerald-950/70 text-emerald-300 text-[10px] border border-emerald-700/50">
                        Recommended
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">{info.description}</p>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Provider Registry */}
      <div className="bg-[#111723] border border-[#232f46] rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-white">Zero-Cost-First AI & Media Provider Registry ({providers.length})</h2>
            <p className="text-xs text-slate-400 mt-0.5">
              API keys are stored locally in server-side `.secrets.json` and masked before reaching the browser.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {cats.map((c) => (
              <button
                key={c}
                onClick={() => setCatFilter(c)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-mono border ${
                  catFilter === c
                    ? 'bg-cyan-600 text-white border-cyan-500'
                    : 'bg-[#0b1019] text-slate-400 border-[#212c42] hover:text-white'
                }`}
              >
                {c}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {list.map((p) => (
            <ProviderCard
              key={p.provider_id}
              provider={p}
              onUpdated={refreshProvidersAndHardware}
              pushToast={pushToast}
            />
          ))}
        </div>
      </div>
    </div>
  );
};

const StatBox: React.FC<{ label: string; value: string; ok?: boolean }> = ({ label, value, ok }) => (
  <div className="p-2.5 rounded-lg bg-[#0b1019] border border-[#1f293d]">
    <div className="text-[10px] uppercase tracking-wider text-slate-400">{label}</div>
    <div className={`font-mono text-xs mt-0.5 truncate ${ok === true ? 'text-emerald-300' : ok === false ? 'text-rose-400' : 'text-white'}`}>
      {value}
    </div>
  </div>
);

const ProviderCard: React.FC<{
  provider: ProviderConfig;
  onUpdated: () => Promise<void>;
  pushToast: (k: 'info' | 'success' | 'error', msg: string) => void;
}> = ({ provider, onUpdated, pushToast }) => {
  const [enabled, setEnabled] = useState(Boolean(provider.enabled));
  const [baseUrl, setBaseUrl] = useState(provider.base_url || '');
  const [model, setModel] = useState(provider.selected_model || '');
  const [apiKey, setApiKey] = useState('');
  const [extraSecret, setExtraSecret] = useState('');
  const [testing, setTesting] = useState(false);

  const save = async () => {
    try {
      await api.updateProvider(provider.provider_id, {
        enabled,
        base_url: baseUrl,
        selected_model: model,
        api_key: apiKey || undefined,
        extra_secret: extraSecret || undefined,
      });
      setApiKey('');
      setExtraSecret('');
      await onUpdated();
      pushToast('success', `Saved settings for ${provider.display_name}`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    }
  };

  const testConn = async () => {
    setTesting(true);
    try {
      const res = await api.testProvider(provider.provider_id);
      await onUpdated();
      pushToast(res.ok ? 'success' : 'error', `${provider.display_name}: ${res.message}`);
    } catch (err) {
      pushToast('error', (err as Error).message);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="p-4 rounded-xl bg-[#0b1019] border border-[#222f47] space-y-3 text-xs">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-semibold text-sm text-white">{provider.display_name}</span>
            <span className="px-1.5 py-0.5 rounded bg-[#182235] font-mono text-[10px] text-slate-300">{provider.category}</span>
            <TierBadge tier={provider.tier} />
          </div>
          <div className="text-[11px] text-slate-400 mt-1">{provider.free_limit_note}</div>
          <div className="text-[10px] font-mono text-emerald-300/90 mt-0.5">License: {provider.license_summary}</div>
        </div>

        <label className="flex items-center gap-1.5 cursor-pointer shrink-0">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} className="rounded text-cyan-500" />
          <span className="text-[11px] text-slate-300">Enabled</span>
        </label>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {(provider.base_url || Boolean(provider.is_local)) && (
          <div>
            <label className="text-[10px] text-slate-400">Endpoint / Base URL</label>
            <input
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5 font-mono"
            />
          </div>
        )}
        <div>
          <label className="text-[10px] text-slate-400">Model</label>
          {provider.models.length > 1 ? (
            <select
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5"
            >
              {provider.models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          ) : (
            <input
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5 font-mono"
            />
          )}
        </div>
      </div>

      {Boolean(provider.requires_api_key) && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          <div>
            <label className="text-[10px] text-slate-400 flex items-center gap-1">
              <KeyRound className="w-3 h-3 text-amber-400" />
              API Key {provider.has_api_key ? `(${provider.api_key_masked})` : '(not set)'}
            </label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={provider.has_api_key ? 'Enter new key to replace...' : 'Paste free-tier API key...'}
              className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5 font-mono"
            />
          </div>
          {provider.provider_id.startsWith('cloudflare') && (
            <div>
              <label className="text-[10px] text-slate-400">
                Cloudflare Account ID {provider.has_extra_secret ? '(saved)' : '(required)'}
              </label>
              <input
                type="password"
                value={extraSecret}
                onChange={(e) => setExtraSecret(e.target.value)}
                placeholder="Cloudflare Account ID..."
                className="w-full px-2.5 py-1.5 rounded bg-[#111723] border border-[#253249] text-slate-200 mt-0.5 font-mono"
              />
            </div>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-[#1c2538]">
        <div className="flex items-center gap-1.5 text-[11px]">
          {provider.last_test_status === 'ok' ? (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
          ) : provider.last_test_status !== 'untested' ? (
            <XCircle className="w-3.5 h-3.5 text-amber-400 shrink-0" />
          ) : null}
          <span className="text-slate-400 truncate max-w-[260px]">
            {provider.last_test_message || `Status: ${provider.last_test_status}`}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            disabled={testing}
            onClick={() => void testConn()}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#182235] hover:bg-[#23324d] border border-[#2b3c5c] text-cyan-300"
          >
            <PlugZap className="w-3 h-3" /> {testing ? 'Testing...' : 'Test'}
          </button>
          <button
            onClick={() => void save()}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-700 hover:bg-emerald-600 text-white font-medium"
          >
            <Save className="w-3 h-3" /> Save
          </button>
        </div>
      </div>
    </div>
  );
};
