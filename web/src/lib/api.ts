import type { ClipMeta, Job, JobDetail, JobType, OllamaStatus, Options, SystemStatus } from "./types";

// O navegador fala direto com a API: uploads grandes nao passam pelo Next.js.
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(`API inacessível em ${API_URL}`, 0);
  }
  if (!res.ok) {
    let msg = `Erro ${res.status}`;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* corpo nao-JSON */
    }
    throw new ApiError(msg, res.status);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<{ status: string; version: string; execution_mode: string }>("/api/health"),
  system: () => request<SystemStatus>("/api/system/status"),
  options: () => request<Options>("/api/models/options"),
  jobs: () => request<{ jobs: Job[]; queue: string[]; running: string | null }>("/api/jobs"),
  job: (id: string) => request<JobDetail>(`/api/jobs/${id}`),
  logs: (id: string, tail = 400) => request<{ lines: string[]; total: number }>(`/api/jobs/${id}/logs?tail=${tail}`),
  summary: (id: string) => request<Record<string, unknown>>(`/api/jobs/${id}/video-summary`),
  metrics: (id: string) => request<Record<string, unknown>>(`/api/jobs/${id}/metrics`),
  clips: (id: string) => request<{ source_title?: string; clips: ClipMeta[] }>(`/api/jobs/${id}/clips`),
  retry: (id: string) => request<Job>(`/api/jobs/${id}/retry`, { method: "POST" }),
  cancel: (id: string) => request<Job>(`/api/jobs/${id}`, { method: "DELETE" }),
  remove: (id: string) => request<{ ok: boolean }>(`/api/jobs/${id}?delete=true`, { method: "DELETE" }),
  move: (id: string, body: { position?: number; direction?: "up" | "down" }) =>
    request<{ queue: string[] }>(`/api/jobs/${id}/move`, { method: "POST", body: JSON.stringify(body) }),
  createFromUrl: (type: JobType, url: string, config: Record<string, unknown>) =>
    request<Job>(CREATE_PATH[type], { method: "POST", body: JSON.stringify({ url, config }) }),
  ollamaStatus: () => request<OllamaStatus>("/api/ollama/status"),
  ollamaStart: () => request<{ message: string }>("/api/ollama/start", { method: "POST" }),
  ollamaStop: () => request<{ message: string }>("/api/ollama/stop", { method: "POST" }),
  ollamaPull: (model: string) => request<{ ok: boolean }>("/api/ollama/pull", { method: "POST", body: JSON.stringify({ model }) }),
  ollamaUnload: (model: string) =>
    request<{ ok: boolean }>("/api/models/ollama/unload", { method: "POST", body: JSON.stringify({ model }) }),
};

const CREATE_PATH: Record<JobType, string> = {
  dub: "/api/jobs",
  transcribe: "/api/jobs/transcribe",
  cut: "/api/jobs/cut",
  download: "/api/jobs/download",
};

const UPLOAD_PATH: Record<Exclude<JobType, "download">, string> = {
  dub: "/api/jobs/upload",
  transcribe: "/api/jobs/transcribe/upload",
  cut: "/api/jobs/cut/upload",
};

/** Upload multipart direto para a API, com progresso (XHR). */
export function uploadJob(
  type: Exclude<JobType, "download">,
  file: File,
  config: Record<string, unknown>,
  onProgress: (pct: number) => void,
): Promise<Job> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);
    form.append("config_json", JSON.stringify(config));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}${UPLOAD_PATH[type]}`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 1000) / 10);
    };
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* ignorado */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as Job);
      else {
        const detail = (body as { detail?: unknown } | null)?.detail;
        reject(new ApiError(typeof detail === "string" ? detail : `Erro ${xhr.status} no upload`, xhr.status));
      }
    };
    xhr.onerror = () => reject(new ApiError(`Falha de rede no upload para ${API_URL}`, 0));
    xhr.send(form);
  });
}

export const fileUrl = (id: string, path: string) => `${API_URL}/api/jobs/${id}/${path}`;

export function wsUrl(id: string): string {
  return `${API_URL.replace(/^http/, "ws")}/ws/jobs/${id}`;
}
