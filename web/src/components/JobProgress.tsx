"use client";

import { fmtDuration } from "@/lib/format";
import type { Job } from "@/lib/types";
import { Bar } from "./ui";

const ICON = { done: "✓", skipped: "↷", running: "●", pending: "○", failed: "✕", cancelled: "■" } as const;
const COLOR = {
  done: "text-emerald-400", skipped: "text-zinc-500", running: "text-sky-400 animate-pulse", pending: "text-zinc-600",
  failed: "text-red-400", cancelled: "text-amber-400",
} as const;

export default function JobProgress({ job }: { job: Job }) {
  const p = job.progress;
  if (!p) return null;
  const running = job.status === "running";
  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        <div className="flex flex-wrap justify-between gap-2 text-sm">
          <span className="text-zinc-300">
            {job.status === "queued" ? `Na fila (posição ${job.queue_position ?? "—"})`
              : running ? `Etapa ${p.step_num}/${p.total_steps}: ${p.current_step_name}` : `${p.percent.toFixed(0)}% concluído`}
          </span>
          <span className="text-zinc-400">
            {p.percent.toFixed(1)}%
            {running && ` · ETA ${p.eta_seconds != null ? fmtDuration(p.eta_seconds) : "calculando"}`}
            {p.elapsed != null && ` · decorrido ${fmtDuration(p.elapsed)}`}
          </span>
        </div>
        <Bar value={p.percent} className="h-3" />
        {running && !!p.tool && (
          <div className="text-xs text-zinc-500">
            {p.tool.tool}
            {p.tool.percent != null && ` ${p.tool.percent.toFixed(1)}%`}
            {!!p.tool.size && ` de ${p.tool.size}`}
            {!!p.tool.eta && ` · ETA ${p.tool.eta}`}
            {!!p.tool.detail && ` · ${p.tool.detail}`}
            {p.tool.time != null && ` · ${fmtDuration(p.tool.time)} processados`}
          </div>
        )}
      </div>
      <ol className="grid gap-1.5 sm:grid-cols-2">
        {p.steps.map((s, i) => (
          <li key={s.id} className="flex items-center gap-2 text-sm">
            <span className={`w-4 text-center ${COLOR[s.status]}`}>{ICON[s.status]}</span>
            <span className={s.status === "pending" ? "text-zinc-500" : "text-zinc-200"}>{i + 1}. {s.name}</span>
            <span className="ml-auto text-xs text-zinc-500">
              {s.status === "done" && s.seconds != null ? fmtDuration(s.seconds)
                : s.status === "running" && running ? fmtDuration(p.step_elapsed) : s.status === "skipped" ? "pulada" : ""}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
