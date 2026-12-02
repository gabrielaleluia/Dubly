"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import OllamaControl from "@/components/OllamaControl";
import SourceInput, { emptySource, Source, sourceReady, submitJob } from "@/components/SourceInput";
import { Alert, Button, Card, Checkbox, Field, Input, PageHeader, Select } from "@/components/ui";
import { api } from "@/lib/api";
import type { ContentType, Options, Voice } from "@/lib/types";

const QUALITIES = [
  { value: "rapido", label: "Rápido (Whisper medium, M2M100, Edge)" },
  { value: "balanceado", label: "Balanceado (Whisper large-v3)" },
  { value: "maximo", label: "Máximo (large-v3, Ollama, M2M100 1.2B, diarização)" },
];

export default function NewDubPage() {
  const router = useRouter();
  const [opts, setOpts] = useState<Options | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [source, setSource] = useState<Source>(emptySource);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [src, setSrc] = useState("auto");
  const [tgt, setTgt] = useState("pt");
  const [tipo, setTipo] = useState("palestra");
  const [moreInfo, setMoreInfo] = useState<string | null>(null);
  const [qualidade, setQualidade] = useState("balanceado");
  const [asr, setAsr] = useState("whisper");
  const [whisperModel, setWhisperModel] = useState("large-v3");
  const [parakeetModel, setParakeetModel] = useState("parakeet-tdt-0.6b-v2");
  const [translator, setTranslator] = useState("m2m100");
  const [largeM2m, setLargeM2m] = useState(false);
  const [ollamaModel, setOllamaModel] = useState("qwen2.5:14b");
  const [tts, setTts] = useState("edge");
  const [voz, setVoz] = useState("");
  const [clonar, setClonar] = useState(false);
  const [sync, setSync] = useState("smart");
  const [maxstretch, setMaxstretch] = useState(1.3);
  const [tolerance, setTolerance] = useState(0.1);
  const [maxdur, setMaxdur] = useState(10);
  const [noTruncate, setNoTruncate] = useState(false);
  const [diarize, setDiarize] = useState(false);
  const [merge, setMerge] = useState(true);
  const [fundo, setFundo] = useState(false);
  const [fundoVol, setFundoVol] = useState(0.8);
  const [seed, setSeed] = useState(42);
  const [speakerCount, setSpeakerCount] = useState(2);
  const [speakerVoices, setSpeakerVoices] = useState<Record<string, string>>({});

  useEffect(() => {
    api.options().then(setOpts).catch((e: Error) => setLoadErr(e.message));
  }, []);

  const applyPreset = (ct: ContentType) => {
    setTipo(ct.id);
    const p = ct.presets;
    setSync(p.sync ?? "smart");
    setMaxstretch(p.maxstretch ?? 1.3);
    setTolerance(p.tolerance ?? 0.1);
    setNoTruncate(!!p.no_truncate);
    setDiarize(!!p.diarize);
  };

  useEffect(() => {
    if (opts) {
      const ct = opts.content_types.find((c) => c.id === "palestra");
      if (ct) applyPreset(ct);
    }
  }, [opts]);

  const applyQuality = (q: string) => {
    setQualidade(q);
    if (q === "rapido") { setWhisperModel("medium"); setTranslator("m2m100"); setTts("edge"); setLargeM2m(false); }
    if (q === "balanceado") { setWhisperModel("large-v3"); }
    if (q === "maximo") {
      setWhisperModel("large-v3"); setTranslator("ollama"); setLargeM2m(true);
      if (opts?.features.diarization !== false) setDiarize(true);
    }
  };

  const voices: Voice[] = useMemo(() => {
    if (!opts) return [];
    if (tts === "edge") return opts.edge_voices[tgt] || [];
    if (tts === "bark") return opts.bark_voices[tgt] || [];
    if (tts === "piper") return opts.piper_voices[tgt] ? [{ id: opts.piper_voices[tgt], name: opts.piper_voices[tgt] }] : [];
    return [];
  }, [opts, tts, tgt]);

  useEffect(() => {
    setVoz(voices[0]?.id || "");
    setSpeakerVoices({});
  }, [voices]);

  useEffect(() => {
    if (clonar) setTts("xtts");
  }, [clonar]);

  const ttsInfo = opts?.tts_engines.find((e) => e.id === tts);
  const compression = Math.round((1 - 1 / maxstretch) * 100);
  const tgtSupported = tts !== "xtts" || !opts || opts.xtts_languages.includes(tgt);

  const submit = async () => {
    setError(null);
    setBusy(true);
    const config: Record<string, unknown> = {
      src, tgt, tipo, qualidade, asr,
      whisper_model: asr === "whisper" ? whisperModel : undefined,
      parakeet_model: asr === "parakeet" ? parakeetModel : undefined,
      translator, large_m2m: largeM2m, ollama_model: translator === "ollama" ? ollamaModel : undefined,
      tts, voz: voz || undefined, clonar_voz: clonar,
      vozes_falantes: diarize && Object.keys(speakerVoices).length ? speakerVoices : undefined,
      sync, maxstretch, tolerance, maxdur, no_truncate: noTruncate, diarize,
      merge_sentences: merge, manter_fundo: fundo, fundo_volume: fundo ? fundoVol : undefined, seed,
    };
    try {
      const job = await submitJob("dub", source, config, setUploadPct);
      router.push(`/jobs/${job.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
      setUploadPct(null);
    }
  };

  if (loadErr) return <Alert>Não foi possível carregar as opções da API: {loadErr}</Alert>;
  if (!opts) return <div className="text-sm text-zinc-500">Carregando opções…</div>;

  const langOpts = opts.languages.map((l) => ({ value: l.code, label: `${l.name} (${l.code})` }));
  const f = opts.features;

  return (
    <div className="space-y-6">
      <PageHeader title="Dublar vídeo" subtitle="Download → áudio → transcrição → tradução → voz → sincronização → vídeo dublado" />

      <Card title="1. Origem">
        <SourceInput value={source} onChange={setSource} uploadPct={uploadPct} />
      </Card>

      <Card title="2. Idiomas e tipo de conteúdo">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Idioma de origem">
            <Select value={src} onChange={setSrc} options={[{ value: "auto", label: "Detectar automaticamente" }, ...langOpts]} />
          </Field>
          <Field label="Idioma de destino">
            <Select value={tgt} onChange={setTgt} options={langOpts} />
          </Field>
          <Field label="Qualidade">
            <Select value={qualidade} onChange={applyQuality} options={QUALITIES} />
          </Field>
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {opts.content_types.map((ct) => (
            <div key={ct.id} role="button" tabIndex={0} onClick={() => applyPreset(ct)}
              onKeyDown={(e) => e.key === "Enter" && applyPreset(ct)}
              className={`cursor-pointer rounded-lg border p-3 text-left transition ${tipo === ct.id ? "border-violet-500 bg-violet-950/40" : "border-zinc-800 bg-zinc-950 hover:border-zinc-600"}`}>
              <div className="text-sm font-medium text-zinc-100">{ct.name}</div>
              <div className="mt-1 text-xs text-zinc-400">
                {ct.presets.sync} · máx {ct.presets.maxstretch}x
                {ct.presets.tolerance != null && ` · tol ${ct.presets.tolerance}`}
                {!!ct.presets.no_truncate && " · sem truncar"}
                {!!ct.presets.diarize && " · multi-falante"}
              </div>
              <button type="button" className="mt-1 text-xs text-violet-300"
                onClick={(e) => { e.stopPropagation(); setMoreInfo(moreInfo === ct.id ? null : ct.id); }}>
                {moreInfo === ct.id ? "Fechar" : "Saiba mais"}
              </button>
              {moreInfo === ct.id && <p className="mt-1 text-xs text-zinc-300">{ct.desc}</p>}
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="3. Transcrição (ASR)">
          <div className="space-y-4">
            <Field label="Motor">
              <Select value={asr} onChange={setAsr} options={opts.asr_engines.map((e) => ({
                value: e.id, label: `${e.name}${e.available === false ? " (indisponível)" : ""}`, disabled: e.available === false,
              }))} />
            </Field>
            {asr === "whisper" ? (
              <Field label="Modelo Whisper" hint="large-v3 é o mais preciso; large-v3-turbo é bem mais rápido.">
                <Select value={whisperModel} onChange={setWhisperModel} options={opts.whisper_models.map((m) => ({ value: m, label: m }))} />
              </Field>
            ) : (
              <>
                <Field label="Modelo Parakeet">
                  <Select value={parakeetModel} onChange={setParakeetModel} options={opts.parakeet_models.map((m) => ({ value: m, label: m }))} />
                </Field>
                <Alert kind="warn">O Parakeet transcreve somente inglês.</Alert>
              </>
            )}
          </div>
        </Card>

        <Card title="4. Tradução">
          <div className="space-y-4">
            <Field label="Tradutor">
              <Select value={translator} onChange={setTranslator} options={opts.translators.map((e) => ({ value: e.id, label: e.name }))} />
            </Field>
            <Checkbox checked={largeM2m} onChange={setLargeM2m} label="Usar M2M100 1.2B"
              hint="Mais qualidade; exige 6 GB ou mais de VRAM. Também é o fallback quando o Ollama falha." />
            {translator === "ollama" && <OllamaControl model={ollamaModel} onModel={setOllamaModel} />}
          </div>
        </Card>
      </div>

      <Card title="5. Voz (TTS)">
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="space-y-4">
            <Field label="Motor de voz" hint={ttsInfo?.desc}>
              <Select value={tts} onChange={setTts} disabled={clonar} options={opts.tts_engines.map((e) => ({
                value: e.id,
                label: `${e.name}${e.online ? " · online" : " · offline"}${e.available === false ? " (indisponível)" : ""}`,
                disabled: e.available === false,
              }))} />
            </Field>
            {tts === "edge" && (
              <Alert kind="warn">O Edge TTS exige internet. Sem conexão, use <b>Piper</b> (CPU) ou <b>Bark</b> (GPU), que funcionam offline.</Alert>
            )}
            {!tgtSupported && <Alert>O XTTS não suporta o idioma de destino escolhido.</Alert>}
            {voices.length > 0 && (
              <Field label="Voz padrão">
                <Select value={voz} onChange={setVoz} options={voices.map((v) => ({ value: v.id, label: `${v.name}${v.gender ? ` (${v.gender})` : ""}` }))} />
              </Field>
            )}
            <Checkbox checked={clonar} onChange={setClonar} disabled={f.xtts === false}
              label="Clonar a voz original (XTTS)"
              hint={f.xtts === false ? "XTTS não está instalado nesta imagem." : "Usa 10 segundos do áudio original como amostra."} />
          </div>
          <div className="space-y-3">
            <Checkbox checked={diarize} onChange={setDiarize} disabled={f.diarization === false}
              label="Vários falantes (diarização)"
              hint={f.diarization === false ? "pyannote.audio não está instalado." : "Identifica quem fala e dá uma voz diferente a cada pessoa (requer HF_TOKEN)."} />
            {diarize && voices.length > 1 && (
              <div className="space-y-2 rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                <div className="flex items-center justify-between text-xs text-zinc-400">
                  <span>Voz de cada falante (opcional)</span>
                  <span>
                    <button type="button" className="px-1" onClick={() => setSpeakerCount(Math.max(1, speakerCount - 1))}>−</button>
                    {speakerCount}
                    <button type="button" className="px-1" onClick={() => setSpeakerCount(Math.min(8, speakerCount + 1))}>+</button>
                  </span>
                </div>
                {Array.from({ length: speakerCount }, (_, i) => `SPEAKER_${String(i).padStart(2, "0")}`).map((spk) => (
                  <div key={spk} className="grid grid-cols-[110px_1fr] items-center gap-2">
                    <span className="text-xs text-zinc-300">Falante {Number(spk.slice(-2)) + 1}</span>
                    <Select value={speakerVoices[spk] || ""}
                      onChange={(v) => setSpeakerVoices((s) => { const n = { ...s }; if (v) n[spk] = v; else delete n[spk]; return n; })}
                      options={[{ value: "", label: "Automática" }, ...voices.map((v) => ({ value: v.id, label: v.name }))]} />
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </Card>

      <Card title="6. Opções avançadas">
        <div className="grid gap-5 lg:grid-cols-3">
          <Field label="Modo de sincronização" hint={opts.sync_modes.find((m) => m.id === sync)?.desc}>
            <Select value={sync} onChange={setSync} options={opts.sync_modes.map((m) => ({ value: m.id, label: m.name }))} />
          </Field>
          <Field label={`Compressão máxima: ${maxstretch.toFixed(2)}x`} hint={`A fala pode ficar até ${compression}% mais rápida que o natural.`}>
            <input type="range" min={1} max={3} step={0.05} value={maxstretch} onChange={(e) => setMaxstretch(Number(e.target.value))} className="w-full" />
          </Field>
          <Field label={`Tolerância: ${Math.round(tolerance * 100)}%`} hint="Diferença de duração aceita sem ajustar.">
            <input type="range" min={0} max={0.3} step={0.01} value={tolerance} onChange={(e) => setTolerance(Number(e.target.value))} className="w-full" />
          </Field>
          <Field label="Duração máxima por segmento (s)">
            <Input type="number" min={2} max={60} value={maxdur} onChange={(e) => setMaxdur(Number(e.target.value))} />
          </Field>
          <Field label="Seed">
            <Input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} />
          </Field>
          <div className="space-y-3">
            <Checkbox checked={merge} onChange={setMerge} label="Frases completas" hint="Junta trechos cortados no meio da frase antes de traduzir." />
            <Checkbox checked={noTruncate} onChange={setNoTruncate} label="Nunca cortar palavras" hint="A sincronização acelera a fala em vez de truncar." />
            <Checkbox checked={fundo} onChange={setFundo} disabled={f.demucs === false}
              label="Manter música e ambiente" hint={f.demucs === false ? "Demucs não instalado." : "Separa a voz original (Demucs) e mixa o fundo sob a dublagem."} />
            {fundo && (
              <Field label={`Volume do fundo: ${Math.round(fundoVol * 100)}%`}>
                <input type="range" min={0.1} max={1.5} step={0.05} value={fundoVol} onChange={(e) => setFundoVol(Number(e.target.value))} className="w-full" />
              </Field>
            )}
          </div>
        </div>
      </Card>

      {!!error && <Alert>{error}</Alert>}
      <div className="flex justify-end">
        <Button onClick={submit} disabled={busy || !sourceReady(source) || !tgtSupported} className="px-8 py-3 text-base">
          {busy ? (uploadPct != null ? `Enviando ${uploadPct.toFixed(0)}%…` : "Criando job…") : "Iniciar dublagem"}
        </Button>
      </div>
    </div>
  );
}
