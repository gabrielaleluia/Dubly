"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import JobTable from "@/components/JobTable";
import SystemStatus from "@/components/SystemStatus";
import { Card, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import type { Job } from "@/lib/types";

const ACTIONS = [
  { href: "/new", icon: "🎙️", title: "Dublar vídeo", desc: "Transcreve, traduz e gera a voz em outro idioma (10 etapas)." },
  { href: "/transcribe", icon: "📝", title: "Transcrever", desc: "Legendas SRT, texto e JSON com detecção automática de idioma." },
  { href: "/cut", icon: "✂️", title: "Cortar clipes", desc: "Por timestamps ou com IA escolhendo os trechos mais virais." },
  { href: "/download", icon: "⬇️", title: "Baixar vídeo", desc: "YouTube e +1000 sites, em várias qualidades ou só o áudio." },
];

export default function Dashboard() {
  const [jobs, setJobs] = useState<Job[]>([]);

  useEffect(() => {
    let alive = true;
    const load = () => api.jobs().then((d) => alive && setJobs(d.jobs)).catch(() => undefined);
    load();
    const t = setInterval(load, 4000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  return (
    <div className="space-y-8">
      <PageHeader title="Dashboard" subtitle="Pipeline local de vídeo com IA rodando na sua GPU NVIDIA." />
      <SystemStatus />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {ACTIONS.map((a) => (
          <Link key={a.href} href={a.href}
            className="group rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 transition hover:border-violet-600 hover:bg-zinc-900">
            <div className="text-2xl">{a.icon}</div>
            <div className="mt-3 font-semibold text-zinc-100 group-hover:text-violet-300">{a.title}</div>
            <p className="mt-1 text-sm text-zinc-400">{a.desc}</p>
          </Link>
        ))}
      </div>
      <Card title="Jobs recentes" actions={<Link href="/jobs" className="text-sm text-violet-300">Ver todos →</Link>}>
        <JobTable jobs={jobs.slice(0, 8)} compact />
      </Card>
    </div>
  );
}
