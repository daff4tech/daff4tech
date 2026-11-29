export type StudioTab =
  | 'dashboard'
  | 'workflow'
  | 'story'
  | 'characters'
  | 'storyboard'
  | 'timeline'
  | 'assets'
  | 'render'
  | 'providers';

export type HardwareMode = 'local_low_resource' | 'local_gpu' | 'hybrid';

export type StageStatus =
  | 'Pending'
  | 'Ready'
  | 'Running'
  | 'Waiting'
  | 'Completed'
  | 'Failed'
  | 'Skipped'
  | 'Requires Approval';

export interface ProjectSummary {
  id: string;
  title: string;
  description: string;
  user_idea: string;
  animation_style: string;
  target_audience: string;
  mood: string;
  language: string;
  target_duration_sec: number;
  aspect_ratio: string;
  resolution: string;
  fps: number;
  hardware_mode: HardwareMode;
  status: string;
  current_stage: string | null;
  require_stage_approvals: number;
  created_at: string;
  updated_at: string;
  scene_count?: number;
  asset_count?: number;
  completed_stages?: number;
  failed_stages?: number;
  total_stages?: number;
  latest_render?: {
    id: string;
    status: string;
    progress_pct: number;
    output_asset_id: string | null;
    finished_at: string | null;
  } | null;
}

export interface Story {
  id: string;
  project_id: string;
  version: number;
  title: string;
  logline: string;
  synopsis: string;
  theme: string;
  conflict: string;
  act_structure: Record<string, string>;
  outline: Array<{ beat?: string; summary?: string }>;
  full_narration: string;
  approved: number;
  created_at: string;
  updated_at: string;
}

export interface Character {
  id: string;
  project_id: string;
  name: string;
  role: string;
  age_desc: string;
  appearance: string;
  clothing: string;
  color_palette: string[];
  facial_features: string;
  proportions: string;
  personality: string;
  voice_profile: {
    provider?: string;
    voice_id?: string;
    language?: string;
    pitch?: number;
    speed?: number;
    tone?: string;
  };
  reference_prompt: string;
  reference_asset_id: string | null;
  locked: number;
  approved: number;
  created_at: string;
  updated_at: string;
}

export interface Scene {
  id: string;
  project_id: string;
  order_index: number;
  scene_code: string;
  title: string;
  location: string;
  time_of_day: string;
  characters_present: string[];
  narration: string;
  dialogue: Array<{ speaker: string; text: string }>;
  emotional_tone: string;
  visual_description: string;
  duration_sec: number;
  transition: string;
  audio_requirements: Record<string, string>;
  status: string;
  approved: number;
}

export interface Shot {
  id: string;
  scene_id: string;
  project_id: string;
  order_index: number;
  shot_code: string;
  camera_angle: string;
  camera_movement: string;
  composition: string;
  subject: string;
  action: string;
  environment: string;
  duration_sec: number;
  image_prompt: string;
  animation_prompt: string;
  motion_preset: string;
  storyboard_asset_id: string | null;
  visual_asset_id: string | null;
  bg_layer_asset_id: string | null;
  fg_layer_asset_id: string | null;
  animation_asset_id: string | null;
  status: string;
  approved: number;
}

export interface Asset {
  id: string;
  project_id: string;
  scene_id: string | null;
  shot_id: string | null;
  character_id: string | null;
  asset_type: string;
  filename: string;
  file_path: string;
  url_path: string;
  mime_type: string;
  size_bytes: number;
  duration_sec: number | null;
  width: number | null;
  height: number | null;
  source_provider: string;
  source_model: string;
  prompt: string;
  license_name: string;
  source_url: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface AgentRun {
  id: string;
  project_id: string;
  stage_key: string;
  stage_order: number;
  agent_name: string;
  agent_role: string;
  status: StageStatus;
  dependencies: string[];
  provider_id: string;
  model_name: string;
  system_prompt: string;
  params: Record<string, unknown>;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  logs: string[];
  error_message: string;
  retry_count: number;
  tokens_used: number;
  duration_ms: number;
  resource_notes: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface WorkflowState {
  project_id: string;
  workflow_status: string;
  active_stage: string | null;
  progress_pct: number;
  completed_count: number;
  failed_count: number;
  running_count: number;
  total_stages: number;
  stages: AgentRun[];
}

export interface VideoTrack {
  id: string;
  project_id: string;
  scene_id: string;
  shot_id: string | null;
  asset_id: string | null;
  order_index: number;
  start_sec: number;
  duration_sec: number;
  trim_start_sec: number;
  transition: string;
  muted: number;
  visible: number;
}

export interface AudioTrack {
  id: string;
  project_id: string;
  scene_id: string | null;
  track_type: 'narration' | 'dialogue' | 'sfx' | 'music' | 'ambience';
  label: string;
  asset_id: string | null;
  order_index: number;
  start_sec: number;
  duration_sec: number;
  trim_start_sec: number;
  volume: number;
  muted: number;
  visible: number;
}

export interface SubtitleTrack {
  id: string;
  project_id: string;
  scene_id: string | null;
  order_index: number;
  start_sec: number;
  end_sec: number;
  speaker: string;
  text: string;
  visible: number;
}

export interface RenderJob {
  id: string;
  project_id: string;
  preset_name: string;
  aspect_ratio: string;
  resolution: string;
  fps: number;
  burn_subtitles: number;
  status: string;
  progress_pct: number;
  current_step: string;
  output_asset_id: string | null;
  srt_asset_id: string | null;
  ffmpeg_command: string;
  error_message: string;
  created_at: string;
  finished_at: string | null;
}

export interface GenerationHistoryEntry {
  id: string;
  project_id: string;
  stage_key: string;
  agent_id: string;
  provider_id: string;
  model_name: string;
  prompt: string;
  output_asset_id: string | null;
  duration_ms: number;
  status: string;
  error_message: string;
  created_at: string;
}

export interface ProjectWorkspace {
  project: ProjectSummary;
  story: Story | null;
  characters: Character[];
  scenes: Scene[];
  shots: Shot[];
  assets: Asset[];
  workflow: WorkflowState;
  timeline: {
    video_tracks: VideoTrack[];
    audio_tracks: AudioTrack[];
    subtitle_tracks: SubtitleTrack[];
  };
  render_jobs: RenderJob[];
  generation_history: GenerationHistoryEntry[];
  approvals: Array<{
    id: string;
    target_type: string;
    target_id: string;
    decision: string;
    comment: string;
    created_at: string;
  }>;
}

export interface ProviderConfig {
  provider_id: string;
  category: 'text' | 'image' | 'video' | 'speech' | 'audio' | 'subtitle';
  display_name: string;
  tier: string | number;
  tier_label?: string;
  enabled: boolean | number;
  is_local: boolean | number;
  requires_api_key: boolean | number;
  base_url: string;
  selected_model: string;
  models: string[];
  license_summary: string;
  free_limit_note: string;
  last_test_status: string;
  last_test_message: string;
  has_api_key: boolean;
  api_key_masked: string;
  has_extra_secret: boolean;
  config: Record<string, unknown>;
}

export interface HardwareProfile {
  os: string;
  arch: string;
  cpu_cores: number;
  total_ram_gb: number;
  available_ram_gb: number;
  disk_free_gb: number;
  gpu_detected: boolean;
  gpu_name: string | null;
  vram_total_gb: number;
  ffmpeg_available: boolean;
  ffmpeg_path: string | null;
  ffprobe_available: boolean;
  blender_available: boolean;
  espeak_ng_available: boolean;
  kokoro_weights_ready: boolean;
  recommended_mode: HardwareMode;
  modes: Record<string, { label: string; description: string; max_concurrent_jobs: number; recommended: boolean }>;
}

export interface QCReport {
  score: number;
  passed: boolean;
  checks: Array<{
    name: string;
    passed: boolean;
    severity: 'warning' | 'error';
    detail: string;
  }>;
  asset_counts: Record<string, number>;
  summary: string;
}
