"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import SourceInput, { emptySource, Source, sourceReady, submitJob } from "@/components/SourceInput";
import { Alert, Button, Card, Field, Input, PageHeader, Select, Tabs, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import type { Options } from "@/lib/types";

const TS_RE = /^\s*(\d{1,2}:)?\d{1,2}:\d{2}(\.\d+)?\s*-\s*(\d{1,2}:)?\d{1,2}:\d{2}(\.\d+)?\s*$/;

export default function CutPage() {
  const router = useRouter();
  const [opts, setOpts] = useState<Options | null>(null);
  const [source, setSource] = useState<Source>(emptySource);
  const [mode, setMode] = useState<"manual" | "viral">("manual");
  const [timestamps, setTimestamps] = useState("00:10-00:45, 01:20-02:05");
  const [numClips, setNumClips] = useState(5);
  const [minDur, setMinDur] = useState(30);
  const [maxDur, setMaxDur] = useState(120);
  const [provider, setProvider] = useState("ollama");
  const [model, setModel] = useState("qwen2.5:7b");
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.options().then(setOpts).catch((e: Error) => setError(e.message));
  }, []);

  const prov = opts?.llm_providers.find((p) => p.id === provider);
  useEffect(() => {
    if (prov) {
      setModel(prov.default_model);
      setBaseUrl(prov.base_url || "");
    }
  }, [prov]);

  const tsValid = timestamps.split(/[,;\n]+/).filter((s) => s.trim()).every((s) => TS_RE.test(s));
  const ready = sourceReady(source) && (mode === "manual" ? tsValid : !!model.trim());

  const submit = async () => {
    setBusy(true);
    setError(null);
    const config: Record<string, unknown> = mode === "manual"
      ? { mode, timestamps }
      : {
          mode, num_clips: numClips, min_duration: minDur, max_duration: maxDur, llm_provider: provider,
          llm_model: model, llm_api_key: apiKey || undefined, llm_base_url: provider === "custom" ? baseUrl : undefined,
        };
    try {
      const job = await submitJob("cut", source, config, setUploadPct);
      router.push(`/jobs/${job.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
      setUploadPct(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Cortar clipes" subtitle="Corte manual por timestamps ou deixe a IA escolher os trechos mais virais." />
      <Card title="Origem">
        <SourceInput value={source} onChange={setSource} uploadPct={uploadPct} />
      </Card>
      <Card title="Modo" actions={
        <Tabs value={mode} onChange={setMode} tabs={[{ value: "manual", label: "Manual" }, { value: "viral", label: "Viral com IA" }]} />
      }>
        {mode === "manual" ? (
          <Field label="Trechos" hint="Formato MM:SS-MM:SS (ou HH:MM:SS), separados por vírgula ou linha.">
            <Textarea rows={4} value={timestamps} onChange={(e) => setTimestamps(e.target.value)} />
            {!tsValid && <span className="text-xs text-red-300">Formato inválido em algum trecho.</span>}
          </Field>
        ) : (
          <div className="space-y-4">
            <p className="text-sm text-zinc-400">
              Etapas: download → extração → transcrição → análise viral por LLM → cortes → ZIP.
            </p>
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Número de clipes">
                <Input type="number" min={1} max={20} value={numClips} onChange={(e) => setNumClips(Number(e.target.value))} />
              </Field>
              <Field label="Duração mínima (s)">
                <Input type="number" min={5} value={minDur} onChange={(e) => setMinDur(Number(e.target.value))} />
              </Field>
              <Field label="Duração máxima (s)">
                <Input type="number" min={minDur} value={maxDur} onChange={(e) => setMaxDur(Number(e.target.value))} />
              </Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Provedor de LLM">
                <Select value={provider} onChange={setProvider}
                  options={(opts?.llm_providers || []).map((p) => ({ value: p.id, label: p.name }))} />
              </Field>
              <Field label="Modelo">
                <Input value={model} onChange={(e) => setModel(e.target.value)} />
              </Field>
              {provider !== "ollama" && (
                <Field label="Chave de API" hint="Fica só na memória da API durante o job; não é gravada em disco. Vazio usa a variável de ambiente do servidor.">
                  <Input type="password" autoComplete="off" value={apiKey} onChange={(e) => setApiKey(e.target.value)} />
                </Field>
              )}
              {provider === "custom" && (
                <Field label="URL base (compatível com OpenAI)">
                  <Input placeholder="http://host.docker.internal:1234/v1" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
                </Field>
              )}
            </div>
          </div>
        )}
      </Card>
      {!!error && <Alert>{error}</Alert>}
      <div className="flex justify-end">
        <Button onClick={submit} disabled={busy || !ready} className="px-8 py-3 text-base">
          {busy ? (uploadPct != null ? `Enviando ${uploadPct.toFixed(0)}%…` : "Criando job…") : "Cortar"}
        </Button>
      </div>
    </div>
  );
}
