"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { fmtBytes } from "@/lib/format";
import type { OllamaStatus } from "@/lib/types";
import { Alert, Bar, Button, Input } from "./ui";

type SortKey = "name" | "size";

export default function OllamaControl({ model, onModel }: { model: string; onModel: (m: string) => void }) {
  const [st, setSt] = useState<OllamaStatus | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [sort, setSort] = useState<SortKey>("name");
  const [pullName, setPullName] = useState("");

  const load = useCallback(() => api.ollamaStatus().then(setSt).catch((e: Error) => setMsg(e.message)), []);

  useEffect(() => {
    load();
  }, [load]);

  const pulling = !!st && Object.values(st.pulls).some((p) => p.percent < 100 && !p.status.startsWith("erro"));
  useEffect(() => {
    const t = setInterval(load, pulling ? 2000 : 10000);
    return () => clearInterval(t);
  }, [load, pulling]);

  const models = useMemo(() => {
    const list = [...(st?.models || [])];
    list.sort((a, b) => (sort === "name" ? a.name.localeCompare(b.name) : a.size - b.size));
    return list;
  }, [st, sort]);

  const run = async (fn: () => Promise<{ message?: string } | unknown>) => {
    setMsg(null);
    try {
      const r = (await fn()) as { message?: string };
      if (r?.message) setMsg(r.message);
    } catch (e) {
      setMsg((e as Error).message);
    }
    setTimeout(load, 1500);
  };

  if (!st) return <div className="text-sm text-zinc-500">Verificando o Ollama…</div>;

  return (
    <div className="space-y-3 rounded-lg border border-zinc-800 bg-zinc-950 p-4">
      <div className="flex flex-wrap items-center gap-3">
        <span className={`h-2.5 w-2.5 rounded-full ${st.running ? "bg-emerald-500" : "bg-red-500"}`} />
        <span className="text-sm text-zinc-200">Ollama {st.running ? "online" : "offline"}</span>
        <span className="text-xs text-zinc-500">{st.host}</span>
        <div className="ml-auto flex gap-2">
          {st.can_control && !st.running && <Button variant="secondary" onClick={() => run(api.ollamaStart)}>Ligar</Button>}
          {st.can_control && st.running && <Button variant="secondary" onClick={() => run(api.ollamaStop)}>Desligar</Button>}
          <Button variant="ghost" onClick={load}>Atualizar</Button>
        </div>
      </div>
      {!!st.hint && !st.running && <Alert kind="warn">{st.hint}</Alert>}
      {!st.running && <Alert kind="info">Sem Ollama, a tradução usa automaticamente o M2M100 (offline).</Alert>}
      {!!msg && <Alert kind="info">{msg}</Alert>}

      {st.running && (
        <>
          <div className="flex items-center justify-between">
            <span className="text-xs uppercase text-zinc-500">Modelos instalados</span>
            <button type="button" className="text-xs text-violet-300" onClick={() => setSort(sort === "name" ? "size" : "name")}>
              Ordenar por {sort === "name" ? "tamanho" : "nome"}
            </button>
          </div>
          <div className="max-h-48 space-y-1 overflow-y-auto">
            {models.length === 0 && <div className="text-sm text-zinc-500">Nenhum modelo. Baixe um abaixo (ex.: qwen2.5:14b).</div>}
            {models.map((m) => (
              <label key={m.name} className={`flex cursor-pointer items-center gap-3 rounded-md px-2 py-1.5 text-sm ${model === m.name ? "bg-violet-950/60" : "hover:bg-zinc-900"}`}>
                <input type="radio" name="ollama-model" className="accent-violet-500" checked={model === m.name} onChange={() => onModel(m.name)} />
                <span className="flex-1 text-zinc-200">{m.name}</span>
                <span className="text-xs text-zinc-500">{m.parameter_size || ""} · {fmtBytes(m.size)}</span>
                {st.loaded.includes(m.name) && (
                  <button type="button" className="text-xs text-amber-300" onClick={() => run(() => api.ollamaUnload(m.name))}>
                    descarregar
                  </button>
                )}
              </label>
            ))}
          </div>
          <div className="flex gap-2">
            <Input placeholder="Baixar modelo (ex.: qwen2.5:14b)" value={pullName} onChange={(e) => setPullName(e.target.value)} />
            <Button variant="secondary" disabled={!pullName.trim()} onClick={() => run(() => api.ollamaPull(pullName.trim()))}>Baixar</Button>
          </div>
          {Object.entries(st.pulls).map(([name, p]) => (
            <div key={name} className="space-y-1">
              <div className="flex justify-between text-xs text-zinc-400"><span>{name}: {p.status}</span><span>{p.percent}%</span></div>
              <Bar value={p.percent} />
            </div>
          ))}
        </>
      )}
    </div>
  );
}
