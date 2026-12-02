"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import JobTable from "@/components/JobTable";
import { Card, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { STATUS_LABEL, TYPE_LABEL } from "@/lib/format";
import type { Job, JobStatus, JobType } from "@/lib/types";

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick}
      className={`rounded-full border px-3 py-1 text-xs ${active ? "border-violet-500 bg-violet-950/60 text-violet-200" : "border-zinc-700 text-zinc-400 hover:text-zinc-200"}`}>
      {children}
    </button>
  );
}

export default function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [type, setType] = useState<JobType | "all">("all");
  const [status, setStatus] = useState<JobStatus | "all">("all");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => api.jobs().then((d) => { setJobs(d.jobs); setError(null); }).catch((e: Error) => setError(e.message)), []);

  useEffect(() => {
    load();
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [load]);

  const typeCounts = useMemo(() => {
    const c: Record<string, number> = {};
    jobs.forEach((j) => { c[j.type] = (c[j.type] || 0) + 1; });
    return c;
  }, [jobs]);
  const byType = type === "all" ? jobs : jobs.filter((j) => j.type === type);
  const statusCounts = useMemo(() => {
    const c: Record<string, number> = {};
    byType.forEach((j) => { c[j.status] = (c[j.status] || 0) + 1; });
    return c;
  }, [byType]);
  const shown = status === "all" ? byType : byType.filter((j) => j.status === status);

  return (
    <div className="space-y-6">
      <PageHeader title="Jobs" subtitle="Um job por vez na GPU; os demais aguardam na fila (reordene com ▲ ▼)." />
      <Card>
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <Chip active={type === "all"} onClick={() => setType("all")}>Todos ({jobs.length})</Chip>
            {(Object.keys(TYPE_LABEL) as JobType[]).map((t) => (
              <Chip key={t} active={type === t} onClick={() => setType(t)}>{TYPE_LABEL[t]} ({typeCounts[t] || 0})</Chip>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <Chip active={status === "all"} onClick={() => setStatus("all")}>Qualquer status ({byType.length})</Chip>
            {(Object.keys(STATUS_LABEL) as JobStatus[]).map((s) => (
              <Chip key={s} active={status === s} onClick={() => setStatus(s)}>{STATUS_LABEL[s]} ({statusCounts[s] || 0})</Chip>
            ))}
          </div>
        </div>
      </Card>
      {!!error && <div className="text-sm text-red-300">{error}</div>}
      <Card>
        <JobTable jobs={shown} onChange={load} />
      </Card>
    </div>
  );
}
