"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import JobProgress from "@/components/JobProgress";
import { Alert, Badge, Button, Card } from "@/components/ui";
import { api, fileUrl } from "@/lib/api";
import { fmtDate, fmtDuration, jobTitle, STATUS_COLOR, STATUS_LABEL, TYPE_LABEL } from "@/lib/format";
import type { ClipMeta, JobDetail } from "@/lib/types";
import { useJobSocket } from "@/lib/useJobSocket";

function DownloadLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-2 text-sm text-zinc-100 hover:bg-zinc-700">
      ⬇ {children}
    </a>
  );
}

function Logs({ id, live }: { id: string; live: boolean }) {
  const [lines, setLines] = useState<string[]>([]);
  const [follow, setFollow] = useState(true);
  const box = useRef<HTMLPreElement>(null);

  useEffect(() => {
    let alive = true;
    const load = () => api.logs(id, 600).then((d) => alive && setLines(d.lines)).catch(() => undefined);
    load();
    const t = live ? setInterval(load, 2000) : undefined;
    return () => { alive = false; if (t) clearInterval(t); };
  }, [id, live]);

  useEffect(() => {
    if (follow && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [lines, follow]);

  return (
    <Card title="Logs" actions={
      <label className="flex items-center gap-2 text-xs text-zinc-400">
        <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} className="accent-violet-500" /> seguir
      </label>
    }>
      <pre ref={box} className="max-h-96 overflow-auto rounded-lg bg-black/60 p-3 font-mono text-xs leading-relaxed text-zinc-300">
        {lines.length ? lines.map((l, i) => (
          <div key={i} className={/error|traceback|exception/i.test(l) ? "text-red-400" : l.startsWith("[STEP") ? "text-violet-300" : l.startsWith("Aviso") ? "text-amber-300" : ""}>{l}</div>
        )) : "Sem logs ainda."}
      </pre>
    </Card>
  );
}

function Clips({ id }: { id: string }) {
  const [clips, setClips] = useState<ClipMeta[]>([]);
  const [sel, setSel] = useState(0);
  useEffect(() => {
    api.clips(id).then((d) => setClips(d.clips)).catch(() => undefined);
  }, [id]);
  if (!clips.length) return null;
  const c = clips[sel];
  return (
    <Card title={`Clipes (${clips.length})`} actions={<DownloadLink href={fileUrl(id, "clips/zip")}>ZIP com todos</DownloadLink>}>
      <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
        <div className="space-y-3">
          <video key={c.file} controls src={fileUrl(id, `clips/${encodeURIComponent(c.file)}`)} className="max-h-[60vh] w-full rounded-lg bg-black" />
          <div>
            <div className="font-semibold text-zinc-100">{c.title}</div>
            <div className="text-xs text-zinc-400">{c.start_ts} – {c.end_ts} · {fmtDuration(c.duration)}</div>
            {!!c.description && <p className="mt-2 text-sm text-zinc-300">{c.description}</p>}
          </div>
          <DownloadLink href={fileUrl(id, `clips/${encodeURIComponent(c.file)}`)}>Baixar este clipe</DownloadLink>
        </div>
        <ol className="max-h-[60vh] space-y-1 overflow-y-auto">
          {clips.map((cl, i) => (
            <li key={cl.file}>
              <button type="button" onClick={() => setSel(i)}
                className={`w-full rounded-lg px-3 py-2 text-left text-sm ${i === sel ? "bg-violet-950/60 text-violet-100" : "text-zinc-300 hover:bg-zinc-800"}`}>
                <div className="font-medium">{i + 1}. {cl.title}</div>
                <div className="text-xs text-zinc-500">{cl.start_ts} – {cl.end_ts}</div>
              </button>
            </li>
          ))}
        </ol>
      </div>
    </Card>
  );
}

function Metrics({ id }: { id: string }) {
  const [m, setM] = useState<Record<string, unknown> | null>(null);
  useEffect(() => { api.metrics(id).then(setM).catch(() => undefined); }, [id]);
  if (!m) return null;
  const items: [string, string][] = [
    ["Segmentos", String(m.segments)],
    ["Dentro de 5%", `${m.within_5pct}%`],
    ["Dentro de 10%", `${m.within_10pct}%`],
    ["Dentro de 20%", `${m.within_20pct}%`],
    ["Compressão do texto", String(m.avg_text_compression)],
    ["Extensão do vídeo", `${m.total_extension_s}s`],
  ];
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
      {items.map(([k, v]) => (
        <div key={k} className="rounded-lg bg-zinc-950 p-3">
          <div className="text-xs text-zinc-500">{k}</div>
          <div className="text-lg font-semibold text-zinc-100">{v}</div>
        </div>
      ))}
    </div>
  );
}

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const load = useCallback(() => api.job(id).then((j) => { setJob(j); setError(null); }).catch((e: Error) => setError(e.message)), [id]);

  useEffect(() => { load(); }, [load]);

  useJobSocket(id, (ev) => {
    if (!ev.job) return;
    setJob((prev) => (prev ? { ...prev, ...ev.job } : prev));
    if (ev.event === "finished" || ev.event === "cancelled") load();
  });

  const act = async (fn: () => Promise<unknown>, after?: () => void) => {
    setActionMsg(null);
    try {
      await fn();
      after ? after() : load();
    } catch (e) {
      setActionMsg((e as Error).message);
    }
  };

  if (error && !job) return <Alert>{error}</Alert>;
  if (!job) return <div className="text-sm text-zinc-500">Carregando…</div>;

  const live = job.status === "running" || job.status === "queued";
  const done = job.status === "completed";
  const s = (job.summary || {}) as Record<string, unknown>;
  const f = job.files || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <Link href="/jobs" className="text-xs text-zinc-500 hover:text-zinc-300">← Jobs</Link>
          <h1 className="mt-1 truncate text-2xl font-bold text-zinc-100">{String(s.title || jobTitle(job))}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-zinc-400">
            <Badge className={STATUS_COLOR[job.status]}>{STATUS_LABEL[job.status]}</Badge>
            <span>{TYPE_LABEL[job.type]}</span>
            <Badge className={job.device === "gpu" ? "bg-emerald-950 text-emerald-300" : "bg-zinc-800 text-zinc-400"}>{job.device.toUpperCase()}</Badge>
            <span>criado {fmtDate(job.created_at)}</span>
            {job.attempts > 1 && <span>· tentativa {job.attempts}</span>}
            {!!job.recovered && <span>· recuperado após reinício</span>}
          </div>
        </div>
        <div className="flex gap-2">
          {live && <Button variant="secondary" onClick={() => act(() => api.cancel(job.id))}>Cancelar</Button>}
          {(job.status === "failed" || job.status === "cancelled") && (
            <Button onClick={() => act(() => api.retry(job.id))}>Re-tentar</Button>
          )}
          <Button variant="danger" onClick={() => confirm("Excluir este job e todos os arquivos?") &&
            act(() => api.remove(job.id), () => router.push("/jobs"))}>Excluir</Button>
        </div>
      </div>

      {!!actionMsg && <Alert>{actionMsg}</Alert>}
      {job.status === "failed" && !!job.error && (
        <Alert>
          <div className="font-semibold">Erro</div>
          <div className="mt-1 break-words font-mono text-xs">{job.error}</div>
          <div className="mt-2 text-xs">“Re-tentar” continua da etapa interrompida usando o checkpoint.</div>
        </Alert>
      )}

      <Card title="Progresso"><JobProgress job={job} /></Card>

      {done && job.type === "dub" && (
        <Card title="Vídeo dublado">
          <div className="space-y-4">
            {f.video ? (
              <video controls src={`${fileUrl(job.id, "download")}?inline=true`} className="max-h-[70vh] w-full rounded-lg bg-black" />
            ) : f.audio ? <audio controls src={`${fileUrl(job.id, "download")}?inline=true`} className="w-full" /> : null}
            {!!s.preview && <p className="text-sm text-zinc-400"><span className="text-zinc-500">Resumo: </span>{String(s.preview)}</p>}
            <div className="flex flex-wrap gap-2">
              <DownloadLink href={fileUrl(job.id, "download")}>Vídeo dublado</DownloadLink>
              {!!f.subtitles_orig && <DownloadLink href={`${fileUrl(job.id, "subtitles")}?lang=orig`}>Legenda original</DownloadLink>}
              {!!f.subtitles_trad && <DownloadLink href={`${fileUrl(job.id, "subtitles")}?lang=trad`}>Legenda traduzida</DownloadLink>}
              {!!f.metrics && <DownloadLink href={fileUrl(job.id, "report/quality_metrics.json")}>Métricas</DownloadLink>}
              {!!f.metrics && <DownloadLink href={fileUrl(job.id, "report/segments.csv")}>Segmentos (CSV)</DownloadLink>}
              {!!f.metrics && <DownloadLink href={fileUrl(job.id, "report/logs.json")}>logs.json</DownloadLink>}
            </div>
            {!!f.metrics && <Metrics id={job.id} />}
          </div>
        </Card>
      )}

      {done && job.type === "transcribe" && (
        <Card title="Transcrição">
          <div className="space-y-3">
            <div className="text-sm text-zinc-400">
              Idioma: {String(s.language || "—")} · {String(s.num_segments ?? "—")} segmentos · {String(s.num_words ?? "—")} palavras · {fmtDuration(s.duration as number)}
            </div>
            {!!s.preview && <p className="rounded-lg bg-zinc-950 p-3 text-sm text-zinc-300">{String(s.preview)}…</p>}
            <div className="flex flex-wrap gap-2">
              <DownloadLink href={`${fileUrl(job.id, "transcript")}?format=srt`}>SRT</DownloadLink>
              <DownloadLink href={`${fileUrl(job.id, "transcript")}?format=txt`}>TXT</DownloadLink>
              <DownloadLink href={`${fileUrl(job.id, "transcript")}?format=json`}>JSON</DownloadLink>
            </div>
          </div>
        </Card>
      )}

      {done && job.type === "cut" && <Clips id={job.id} />}

      {done && job.type === "download" && (
        <Card title="Arquivo baixado">
          <div className="space-y-3">
            {/\.(mp3|m4a|opus|ogg|wav)$/i.test(String(s.filename || "")) ? (
              <audio controls src={`${fileUrl(job.id, "download-file")}?inline=true`} className="w-full" />
            ) : (
              <video controls src={`${fileUrl(job.id, "download-file")}?inline=true`} className="max-h-[70vh] w-full rounded-lg bg-black" />
            )}
            <DownloadLink href={fileUrl(job.id, "download-file")}>Salvar {String(s.filename || "arquivo")}</DownloadLink>
          </div>
        </Card>
      )}

      <Logs id={job.id} live={live} />
    </div>
  );
}
