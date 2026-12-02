"use client";

import Link from "next/link";
import { useState } from "react";
import JobProgress from "@/components/JobProgress";
import { Alert, Button, Card, Field, Input, PageHeader, Select } from "@/components/ui";
import { api, fileUrl } from "@/lib/api";
import { fmtBytes, fmtDuration } from "@/lib/format";
import type { Job } from "@/lib/types";
import { useJobSocket } from "@/lib/useJobSocket";

const QUALITIES = [
  { value: "best", label: "Melhor disponível" },
  { value: "1080p", label: "1080p" },
  { value: "720p", label: "720p" },
  { value: "480p", label: "480p" },
  { value: "audio", label: "Só o áudio (MP3)" },
];

interface DlInfo { title?: string; filename?: string; size?: number; duration?: number }

export default function DownloadPage() {
  const [url, setUrl] = useState("");
  const [quality, setQuality] = useState("best");
  const [job, setJob] = useState<Job | null>(null);
  const [info, setInfo] = useState<DlInfo | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useJobSocket(job?.id ?? null, (ev) => {
    if (!ev.job) return;
    setJob(ev.job);
    if (ev.job.status === "completed") api.summary(ev.job.id).then((s) => setInfo(s as DlInfo)).catch(() => undefined);
  });

  const submit = async () => {
    setBusy(true);
    setError(null);
    setInfo(null);
    try {
      setJob(await api.createFromUrl("download", url.trim(), { quality }));
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  };

  const isAudio = quality === "audio" || /\.(mp3|m4a|opus|ogg|wav)$/i.test(info?.filename || "");
  const src = job ? `${fileUrl(job.id, "download-file")}?inline=true` : "";

  return (
    <div className="space-y-6">
      <PageHeader title="Baixar vídeo" subtitle="YouTube e mais de 1000 sites, via yt-dlp." />
      <Card>
        <div className="grid gap-4 sm:grid-cols-[1fr_200px_auto] sm:items-end">
          <Field label="URL">
            <Input placeholder="https://…" value={url} onChange={(e) => setUrl(e.target.value)} />
          </Field>
          <Field label="Qualidade">
            <Select value={quality} onChange={setQuality} options={QUALITIES} />
          </Field>
          <Button onClick={submit} disabled={busy || !/^https?:\/\/\S+$/i.test(url.trim())}>Baixar</Button>
        </div>
      </Card>
      {!!error && <Alert>{error}</Alert>}
      {!!job && (
        <Card title="Progresso" actions={<Link href={`/jobs/${job.id}`} className="text-sm text-violet-300">Detalhes do job →</Link>}>
          <JobProgress job={job} />
          {job.status === "failed" && <div className="mt-4"><Alert>{job.error}</Alert></div>}
        </Card>
      )}
      {job?.status === "completed" && (
        <Card title={info?.title || "Arquivo baixado"}>
          <div className="space-y-4">
            {isAudio ? <audio controls src={src} className="w-full" /> : <video controls src={src} className="max-h-[70vh] w-full rounded-lg bg-black" />}
            <div className="flex flex-wrap items-center gap-4 text-sm text-zinc-400">
              <span>{info?.filename}</span>
              <span>{fmtBytes(info?.size)}</span>
              <span>{fmtDuration(info?.duration)}</span>
              <a href={fileUrl(job.id, "download-file")} className="ml-auto">
                <Button>Salvar arquivo</Button>
              </a>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
