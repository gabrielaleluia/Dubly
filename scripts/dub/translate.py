"""Traducao de segmentos: M2M100 (offline) ou Ollama (LLM local com contexto)."""
from __future__ import annotations

from catalog import LANGUAGES
from common import free_gpu, log, vram_gb
from dub.textfix import (GLOSSARY_EN_PT, apply_fixes, clean_llm_translation, fit_to_duration,
                         max_chars, protect_terms, restore_terms)
from llm import LLMError, chat, ollama_alive, ollama_unload, ollama_warmup

M2M_LANG = {"zh": "zh", "pt": "pt", "en": "en", "es": "es", "fr": "fr", "de": "de", "it": "it",
            "ja": "ja", "ko": "ko", "ru": "ru", "ar": "ar", "hi": "hi"}


def translate_segments(segments: list[dict], src: str, tgt: str, engine: str = "m2m100",
                       large_m2m: bool = False, ollama_model: str = "qwen2.5:14b",
                       no_truncate: bool = False) -> list[dict]:
    """Adiciona 'text_trad' a cada segmento."""
    if src == tgt:
        log("Origem e destino iguais: traducao ignorada")
        return [dict(s, text_trad=s["text"]) for s in segments]

    protected = [protect_terms(s["text"]) for s in segments]
    texts = [p[0] for p in protected]

    if engine == "ollama":
        if ollama_alive():
            try:
                out = _ollama(segments, texts, src, tgt, ollama_model)
            finally:
                ollama_unload(ollama_model)  # libera a VRAM para o TTS e os proximos jobs
        else:
            log("Aviso: Ollama indisponivel; usando M2M100")
            out = [None] * len(texts)
    else:
        out = [None] * len(texts)

    pending = [i for i, t in enumerate(out) if not t]
    if pending:
        tr = _m2m100([texts[i] for i in pending], src, tgt, large_m2m)
        for i, t in zip(pending, tr):
            out[i] = t

    result = []
    for seg, (_, mapping), t in zip(segments, protected, out):
        t = apply_fixes(restore_terms(t or "", mapping), tgt)
        t = fit_to_duration(t, seg["end"] - seg["start"], tgt, no_truncate)
        result.append(dict(seg, text_trad=t))
    return result


# --------------------------------------------------------------------------- #
def _allow_nvidia_torch_load() -> None:
    """O torch da imagem NVIDIA se chama 2.6.0a0 e ja traz a correcao do torch.load, mas o
    transformers o trata como < 2.6 e recusa carregar checkpoints .bin. Libera so esse caso."""
    import torch

    if not torch.__version__.startswith("2.6.0a0"):
        return
    import transformers.modeling_utils as mu
    import transformers.utils.import_utils as iu

    noop = lambda *a, **k: None  # noqa: E731
    iu.check_torch_load_is_safe = noop
    if hasattr(mu, "check_torch_load_is_safe"):
        mu.check_torch_load_is_safe = noop


def _m2m100(texts: list[str], src: str, tgt: str, large: bool) -> list[str]:
    import torch
    from transformers import M2M100ForConditionalGeneration, M2M100Tokenizer

    _allow_nvidia_torch_load()

    use_large = large and vram_gb() >= 6
    name = "facebook/m2m100_1.2B" if use_large else "facebook/m2m100_418M"
    device = "cuda" if torch.cuda.is_available() else "cpu"
    log(f"M2M100: {name} em {device}")
    tok = M2M100Tokenizer.from_pretrained(name)
    # Nao usar safetensors: o arquivo convertido do hub perde o peso compartilhado
    # (model.shared.weight fica em "meta"). O .bin carrega completo.
    model = M2M100ForConditionalGeneration.from_pretrained(name, use_safetensors=False)
    if device == "cuda":
        model = model.half()
    model = model.to(device).eval()
    tok.src_lang = M2M_LANG.get(src, "en")
    bos = tok.get_lang_id(M2M_LANG.get(tgt, "pt"))
    out: list[str] = []
    batch = 16 if device == "cuda" else 4
    for i in range(0, len(texts), batch):
        chunk = texts[i:i + batch]
        enc = tok(chunk, return_tensors="pt", padding=True, truncation=True, max_length=512).to(device)
        with torch.inference_mode():
            gen = model.generate(**enc, forced_bos_token_id=bos, num_beams=4, max_new_tokens=400)
        out += tok.batch_decode(gen, skip_special_tokens=True)
        log(f"[translate] {min(100, int((i + len(chunk)) / len(texts) * 100))}%")
    del model
    free_gpu()
    return out


# --------------------------------------------------------------------------- #
PROMPT = """Voce e um tradutor profissional de dublagem.
Traduza a FALA ATUAL de {src} para {tgt}.
Regras:
- Responda SOMENTE com a traducao da fala atual, em uma linha, sem aspas e sem explicacoes.
- Seja conciso e natural para ser falado: no maximo {limit} caracteres.
- Mantenha em ingles termos tecnicos e nomes de produtos. Preserve tokens como ZXQ0QXZ exatamente.
{glossary}
Contexto (falas anteriores, apenas para referencia):
{context}

FALA ATUAL: {text}"""


def _ollama(segments, texts, src, tgt, model) -> list[str | None]:
    ollama_warmup(model)
    glossary = ""
    if src == "en" and tgt == "pt":
        glossary = "- Glossario: " + "; ".join(f"{k} = {v}" for k, v in GLOSSARY_EN_PT.items())
    out: list[str | None] = [None] * len(texts)
    fails = 0
    for i, (seg, text) in enumerate(zip(segments, texts)):
        ctx_items = [f"- {segments[j]['text']} => {out[j] or ''}" for j in range(max(0, i - 3), i)]
        prompt = PROMPT.format(
            src=LANGUAGES.get(src, src), tgt=LANGUAGES.get(tgt, tgt),
            limit=max_chars(seg["end"] - seg["start"], tgt, 1.1),
            glossary=glossary, context="\n".join(ctx_items) or "(nenhuma)", text=text)
        try:
            t = clean_llm_translation(chat(prompt, "ollama", model, temperature=0.3, timeout=180), text)
            if not t:
                raise LLMError("resposta vazia")
            out[i] = t
            fails = 0
        except LLMError as e:
            fails += 1
            log(f"Aviso: Ollama falhou no segmento {i}: {e}")
            if fails >= 5:
                log("Aviso: 5 falhas seguidas no Ollama; usando M2M100 para o restante")
                break
        if i % 5 == 0:
            log(f"[translate] {int((i + 1) / len(texts) * 100)}%")
    return out
