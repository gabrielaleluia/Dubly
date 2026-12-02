import type { JobStatus, JobType } from "./types";

export const STATUS_LABEL: Record<JobStatus, string> = {
  queued: "Na fila",
  running: "Executando",
  completed: "Concluído",
  failed: "Falhou",
  cancelled: "Cancelado",
};

export const STATUS_COLOR: Record<JobStatus, string> = {
  queued: "bg-zinc-700 text-zinc-200",
  running: "bg-sky-900/70 text-sky-200",
  completed: "bg-emerald-900/70 text-emerald-200",
  failed: "bg-red-900/70 text-red-200",
  cancelled: "bg-amber-900/60 text-amber-200",
};

export const TYPE_LABEL: Record<JobType, string> = {
  dub: "Dublagem",
  transcribe: "Transcrição",
  cut: "Cortes",
  download: "Download",
};

export function fmtDuration(secs: number | null | undefined): string {
  if (secs == null || !isFinite(secs)) return "—";
  const s = Math.max(0, Math.round(secs));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h) return `${h}h ${String(m).padStart(2, "0")}m`;
  if (m) return `${m}m ${String(r).padStart(2, "0")}s`;
  return `${r}s`;
}

export function fmtBytes(n: number | null | undefined): string {
  if (!n) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let v = n;
  while (v >= 1024 && i < u.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v.toFixed(v >= 10 || i === 0 ? 0 : 1)} ${u[i]}`;
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export function jobTitle(j: { title: string | null; filename: string | null; input: string | null; id: string }): string {
  return j.title || j.filename || j.input || j.id;
}
