"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { SystemStatus as Status } from "@/lib/types";
import { Bar } from "./ui";

function Tile({ title, value, sub, pct, ok }: { title: string; value: string; sub?: string; pct?: number; ok?: boolean }) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wide text-zinc-500">{title}</span>
        {ok !== undefined && <span className={`h-2.5 w-2.5 rounded-full ${ok ? "bg-emerald-500" : "bg-red-500"}`} />}
      </div>
      <div className="mt-2 truncate text-lg font-semibold text-zinc-100" title={value}>{value}</div>
      {!!sub && <div className="mt-0.5 text-xs text-zinc-400">{sub}</div>}
      {pct !== undefined && <Bar value={pct} className="mt-3" />}
    </div>
  );
}

export default function SystemStatus() {
  const [s, setS] = useState<Status | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () =>
      api.system().then((d) => { if (alive) { setS(d); setErr(null); } }).catch((e: Error) => alive && setErr(e.message));
    load();
    const t = setInterval(load, 5000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  if (err && !s) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Tile title="API" value="Offline" sub={err} ok={false} />
      </div>
    );
  }
  if (!s) return <div className="text-sm text-zinc-500">Carregando estado do sistema…</div>;

  const g = s.gpu;
  const vramPct = g.memory_total_mb ? ((g.memory_used_mb || 0) / g.memory_total_mb) * 100 : 0;
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
      <Tile title="GPU" ok={g.available}
        value={g.available ? g.name || "GPU NVIDIA" : "Não detectada"}
        sub={g.available ? `${g.temperature ?? "—"} °C · uso ${g.utilization ?? 0}% · VRAM ${((g.memory_used_mb || 0) / 1024).toFixed(1)}/${((g.memory_total_mb || 0) / 1024).toFixed(1)} GB` : "Os jobs vão rodar na CPU"}
        pct={g.available ? vramPct : undefined} />
      <Tile title="CPU" value={s.cpu.available ? `${s.cpu.usage}%` : "—"} sub={s.cpu.cores ? `${s.cpu.cores} núcleos` : undefined}
        pct={s.cpu.usage} />
      <Tile title="RAM" value={s.ram.available ? `${s.ram.used_gb}/${s.ram.total_gb} GB` : "—"} pct={s.ram.percent} />
      <Tile title="Disco" value={s.disk.available ? `${s.disk.free_gb} GB livres` : "—"}
        sub={s.disk.available ? `${s.disk.used_gb}/${s.disk.total_gb} GB usados` : undefined} pct={s.disk.percent} />
      <Tile title="Ollama" ok={s.ollama.running} value={s.ollama.running ? `Online · ${s.ollama.models} modelos` : "Offline"}
        sub={s.ollama.running ? s.ollama.host : s.ollama.in_container ? "Inicie o Ollama no Windows" : "Opcional"} />
      <Tile title="API" ok value={`Online · v${s.api.version}`}
        sub={s.queue.running ? `1 executando · ${s.queue.queued} na fila` : `${s.queue.queued} na fila`} />
    </div>
  );
}
