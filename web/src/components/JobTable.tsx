"use client";

import Link from "next/link";
import { api } from "@/lib/api";
import { fmtDate, fmtDuration, jobTitle, STATUS_COLOR, STATUS_LABEL, TYPE_LABEL } from "@/lib/format";
import type { Job } from "@/lib/types";
import { Badge, Bar } from "./ui";

export function InlineProgress({ job }: { job: Job }) {
  const p = job.progress;
  if (job.status === "queued") {
    return <span className="text-xs text-zinc-400">Posição {job.queue_position ?? "—"} na fila</span>;
  }
  if (!p || job.status !== "running") {
    if (job.status === "failed" && job.error) {
      return <span className="line-clamp-1 text-xs text-red-300" title={job.error}>{job.error}</span>;
    }
    return <span className="text-xs text-zinc-500">{p?.elapsed ? `Duração ${fmtDuration(p.elapsed)}` : "—"}</span>;
  }
  return (
    <div className="min-w-[180px] space-y-1">
      <div className="flex justify-between text-xs text-zinc-400">
        <span className="truncate">{p.step_num}/{p.total_steps} · {p.current_step_name || "Iniciando"}</span>
        <span>{p.percent.toFixed(0)}%</span>
      </div>
      <Bar value={p.percent} />
      <div className="text-xs text-zinc-500">
        {p.eta_seconds != null ? `ETA ${fmtDuration(p.eta_seconds)}` : "ETA calculando…"}
      </div>
    </div>
  );
}

export default function JobTable({ jobs, compact = false, onChange }: {
  jobs: Job[]; compact?: boolean; onChange?: () => void;
}) {
  if (!jobs.length) {
    return <div className="py-8 text-center text-sm text-zinc-500">Nenhum job ainda.</div>;
  }

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
    } catch (e) {
      alert((e as Error).message);
    }
    onChange?.();
  };

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-xs uppercase text-zinc-500">
          <tr className="border-b border-zinc-800">
            <th className="py-2 pr-3">Job</th>
            <th className="py-2 pr-3">Tipo</th>
            <th className="py-2 pr-3">Status</th>
            <th className="py-2 pr-3">Progresso</th>
            {!compact && <th className="py-2 pr-3">Criado</th>}
            {!compact && <th className="py-2 text-right">Ações</th>}
          </tr>
        </thead>
        <tbody>
          {jobs.map((j) => (
            <tr key={j.id} className="border-b border-zinc-900 align-middle hover:bg-zinc-900/50">
              <td className="max-w-[320px] py-3 pr-3">
                <Link href={`/jobs/${j.id}`} className="block truncate font-medium text-zinc-100 hover:text-violet-300"
                  title={jobTitle(j)}>
                  {jobTitle(j)}
                </Link>
                <span className="text-xs text-zinc-500">{j.id}</span>
              </td>
              <td className="py-3 pr-3">
                <div className="flex items-center gap-1.5">
                  <span className="text-zinc-300">{TYPE_LABEL[j.type]}</span>
                  <Badge className={j.device === "gpu" ? "bg-emerald-950 text-emerald-300" : "bg-zinc-800 text-zinc-400"}>
                    {j.device.toUpperCase()}
                  </Badge>
                </div>
              </td>
              <td className="py-3 pr-3"><Badge className={STATUS_COLOR[j.status]}>{STATUS_LABEL[j.status]}</Badge></td>
              <td className="py-3 pr-3"><InlineProgress job={j} /></td>
              {!compact && <td className="py-3 pr-3 text-xs text-zinc-400">{fmtDate(j.created_at)}</td>}
              {!compact && (
                <td className="py-3 text-right">
                  <div className="flex justify-end gap-1">
                    {j.status === "queued" && (
                      <>
                        <button title="Subir na fila" className="rounded px-2 py-1 text-zinc-400 hover:bg-zinc-800"
                          onClick={() => act(() => api.move(j.id, { direction: "up" }))}>▲</button>
                        <button title="Descer na fila" className="rounded px-2 py-1 text-zinc-400 hover:bg-zinc-800"
                          onClick={() => act(() => api.move(j.id, { direction: "down" }))}>▼</button>
                      </>
                    )}
                    {(j.status === "queued" || j.status === "running") && (
                      <button className="rounded px-2 py-1 text-amber-300 hover:bg-zinc-800"
                        onClick={() => act(() => api.cancel(j.id))}>Cancelar</button>
                    )}
                    {(j.status === "failed" || j.status === "cancelled") && (
                      <button className="rounded px-2 py-1 text-sky-300 hover:bg-zinc-800"
                        onClick={() => act(() => api.retry(j.id))}>Re-tentar</button>
                    )}
                    <button className="rounded px-2 py-1 text-red-400 hover:bg-zinc-800"
                      onClick={() => confirm("Excluir este job e todos os arquivos?") && act(() => api.remove(j.id))}>
                      Excluir
                    </button>
                  </div>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
