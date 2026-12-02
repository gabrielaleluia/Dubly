"use client";

import { uploadJob, api } from "@/lib/api";
import { fmtBytes } from "@/lib/format";
import type { Job, JobType } from "@/lib/types";
import { Bar, Field, Input, Tabs } from "./ui";

export interface Source {
  mode: "url" | "upload";
  url: string;
  file: File | null;
}

export const emptySource: Source = { mode: "url", url: "", file: null };

export function sourceReady(s: Source): boolean {
  return s.mode === "url" ? /^https?:\/\/\S+$/i.test(s.url.trim()) : !!s.file;
}

/** Cria o job por URL ou por upload (multipart direto na API, com progresso). */
export async function submitJob(type: Exclude<JobType, "download">, source: Source, config: Record<string, unknown>,
  onUpload: (pct: number) => void): Promise<Job> {
  if (source.mode === "upload" && source.file) return uploadJob(type, source.file, config, onUpload);
  return api.createFromUrl(type, source.url.trim(), config);
}

export default function SourceInput({ value, onChange, uploadPct, label = "Vídeo de origem" }: {
  value: Source; onChange: (s: Source) => void; uploadPct?: number | null; label?: string;
}) {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-zinc-300">{label}</span>
        <Tabs value={value.mode} onChange={(mode) => onChange({ ...value, mode })}
          tabs={[{ value: "url", label: "URL" }, { value: "upload", label: "Enviar arquivo" }]} />
      </div>
      {value.mode === "url" ? (
        <Field label="URL do vídeo" hint="YouTube e mais de 1000 sites suportados pelo yt-dlp">
          <Input placeholder="https://www.youtube.com/watch?v=…" value={value.url}
            onChange={(e) => onChange({ ...value, url: e.target.value })} />
        </Field>
      ) : (
        <div className="space-y-2">
          <label className="flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed border-zinc-700 bg-zinc-950 px-4 py-6 text-center hover:border-violet-600">
            <input type="file" className="hidden" accept="video/*,audio/*,.mkv,.webm,.mov,.avi,.ts"
              onChange={(e) => onChange({ ...value, file: e.target.files?.[0] || null })} />
            {value.file ? (
              <span className="text-sm text-zinc-200">{value.file.name} · {fmtBytes(value.file.size)}</span>
            ) : (
              <span className="text-sm text-zinc-400">Clique para escolher um vídeo (vários GB são suportados)</span>
            )}
          </label>
          {uploadPct != null && (
            <div className="space-y-1">
              <div className="flex justify-between text-xs text-zinc-400">
                <span>Enviando…</span><span>{uploadPct.toFixed(1)}%</span>
              </div>
              <Bar value={uploadPct} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
