export type JobType = "dub" | "transcribe" | "cut" | "download";
export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export interface StepInfo {
  id: string;
  name: string;
  status: "done" | "skipped" | "running" | "pending" | "failed" | "cancelled";
  seconds?: number | null;
}

export interface ToolProgress {
  tool: string;
  percent?: number;
  size?: string | null;
  eta?: string | null;
  detail?: string;
  time?: number;
}

export interface Progress {
  current_step: string | null;
  current_step_name: string;
  step_num: number;
  total_steps: number;
  percent: number;
  step_percent: number | null;
  stage_times: Record<string, number>;
  skipped: string[];
  tool: ToolProgress | null;
  steps: StepInfo[];
  eta_seconds: number | null;
  step_elapsed: number;
  elapsed?: number;
}

export interface Job {
  id: string;
  type: JobType;
  status: JobStatus;
  config: Record<string, unknown>;
  input: string | null;
  source: "url" | "upload";
  filename: string | null;
  title: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  device: "gpu" | "cpu";
  attempts: number;
  queue_position: number | null;
  recovered?: boolean;
  progress?: Progress;
}

export interface JobDetail extends Job {
  summary: Record<string, unknown> | null;
  files: Record<string, boolean>;
}

export interface Voice {
  id: string;
  name: string;
  gender?: string;
}

export interface Engine {
  id: string;
  name: string;
  desc: string;
  available?: boolean;
  online?: boolean;
  gpu?: boolean;
}

export interface ContentType {
  id: string;
  name: string;
  desc: string;
  presets: {
    sync?: string;
    maxstretch?: number;
    tolerance?: number;
    no_truncate?: boolean;
    diarize?: boolean;
  };
}

export interface LlmProvider {
  id: string;
  name: string;
  default_model: string;
  base_url: string | null;
  needs_key: boolean;
}

export interface OllamaModel {
  name: string;
  size: number;
  parameter_size?: string | null;
  modified_at?: string | null;
}

export interface Options {
  languages: { code: string; name: string }[];
  asr_engines: Engine[];
  whisper_models: string[];
  parakeet_models: string[];
  translators: Engine[];
  tts_engines: Engine[];
  edge_voices: Record<string, Voice[]>;
  bark_voices: Record<string, Voice[]>;
  piper_voices: Record<string, string>;
  xtts_languages: string[];
  sync_modes: { id: string; name: string; desc: string }[];
  content_types: ContentType[];
  llm_providers: LlmProvider[];
  download_qualities: string[];
  features: Record<string, boolean>;
  ollama_models: OllamaModel[];
}

export interface OllamaStatus {
  running: boolean;
  host: string;
  models: OllamaModel[];
  loaded: string[];
  in_container: boolean;
  can_control: boolean;
  hint: string | null;
  pulls: Record<string, { status: string; percent: number }>;
}

export interface SystemStatus {
  gpu: {
    available: boolean;
    name?: string;
    temperature?: number | null;
    utilization?: number | null;
    memory_used_mb?: number | null;
    memory_total_mb?: number | null;
    power_w?: number | null;
    driver?: string;
  };
  cpu: { available: boolean; usage?: number; cores?: number };
  ram: { available: boolean; total_gb?: number; used_gb?: number; percent?: number };
  disk: { available: boolean; total_gb?: number; used_gb?: number; free_gb?: number; percent?: number };
  ollama: { running: boolean; host: string; in_container: boolean; can_control: boolean; hint: string | null; models: number };
  api: { status: string; version: string };
  queue: { running: string | null; queued: number };
}

export interface ClipMeta {
  file: string;
  title: string;
  description: string;
  start: number;
  end: number;
  start_ts: string;
  end_ts: string;
  duration: number;
}
