"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import SourceInput, { emptySource, Source, sourceReady, submitJob } from "@/components/SourceInput";
import { Alert, Button, Card, Checkbox, Field, PageHeader, Select } from "@/components/ui";
import { api } from "@/lib/api";
import type { Options } from "@/lib/types";

export default function TranscribePage() {
  const router = useRouter();
  const [opts, setOpts] = useState<Options | null>(null);
  const [source, setSource] = useState<Source>(emptySource);
  const [asr, setAsr] = useState("whisper");
  const [model, setModel] = useState("large-v3");
  const [lang, setLang] = useState("auto");
  const [diarize, setDiarize] = useState(false);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.options().then(setOpts).catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    setModel(asr === "whisper" ? "large-v3" : opts?.parakeet_models[0] || "parakeet-tdt-0.6b-v2");
    if (asr === "parakeet") setLang("en");
  }, [asr]);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const job = await submitJob("transcribe", source, { asr, model, lang, diarize }, setUploadPct);
      router.push(`/jobs/${job.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
      setUploadPct(null);
    }
  };

  const models = asr === "whisper" ? opts?.whisper_models || [] : opts?.parakeet_models || [];

  return (
    <div className="space-y-6">
      <PageHeader title="Transcrever" subtitle="Gera legendas SRT, texto corrido e JSON com timestamps." />
      <Card title="Origem">
        <SourceInput value={source} onChange={setSource} uploadPct={uploadPct} />
      </Card>
      <Card title="Transcrição">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Motor">
            <Select value={asr} onChange={setAsr} options={(opts?.asr_engines || []).map((e) => ({
              value: e.id, label: `${e.name}${e.available === false ? " (indisponível)" : ""}`, disabled: e.available === false,
            }))} />
          </Field>
          <Field label="Modelo">
            <Select value={model} onChange={setModel} options={models.map((m) => ({ value: m, label: m }))} />
          </Field>
          <Field label="Idioma" hint={asr === "parakeet" ? "Parakeet: somente inglês" : undefined}>
            <Select value={lang} onChange={setLang} disabled={asr === "parakeet"}
              options={[{ value: "auto", label: "Detectar automaticamente" },
                ...(opts?.languages || []).map((l) => ({ value: l.code, label: l.name }))]} />
          </Field>
        </div>
        <div className="mt-4">
          <Checkbox checked={diarize} onChange={setDiarize} disabled={opts?.features.diarization === false}
            label="Identificar falantes (diarização)" hint="Marca [SPEAKER_00], [SPEAKER_01]… no texto. Requer HF_TOKEN." />
        </div>
      </Card>
      {!!error && <Alert>{error}</Alert>}
      <div className="flex justify-end">
        <Button onClick={submit} disabled={busy || !sourceReady(source)} className="px-8 py-3 text-base">
          {busy ? (uploadPct != null ? `Enviando ${uploadPct.toFixed(0)}%…` : "Criando job…") : "Transcrever"}
        </Button>
      </div>
    </div>
  );
}
