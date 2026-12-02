"""Cliente minimo de LLM: Ollama, APIs compativeis com OpenAI e Anthropic."""
from __future__ import annotations

import json
import os
import re

import httpx

from catalog import LLM_PROVIDER_BY_ID
from common import OLLAMA_HOST, log


class LLMError(RuntimeError):
    pass


def chat(prompt: str, provider: str = "ollama", model: str | None = None, api_key: str | None = None,
         base_url: str | None = None, system: str | None = None, temperature: float = 0.3,
         json_mode: bool = False, timeout: float = 600.0) -> str:
    info = LLM_PROVIDER_BY_ID.get(provider)
    if not info:
        raise LLMError(f"provedor de LLM desconhecido: {provider}")
    model = model or info["default_model"]
    if provider == "ollama":
        return _ollama(prompt, model, system, temperature, json_mode, timeout)
    if provider == "anthropic":
        return _anthropic(prompt, model, system, api_key)
    url = (base_url or info["base_url"] or "").rstrip("/")
    if not url:
        raise LLMError("informe --llm-base-url para o provedor personalizado")
    key = api_key or os.environ.get(f"{provider.upper()}_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
    return _openai_compatible(prompt, model, system, temperature, json_mode, url, key, timeout)


def _ollama(prompt, model, system, temperature, json_mode, timeout) -> str:
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"model": model, "messages": msgs, "stream": False, "options": {"temperature": temperature},
            "keep_alive": "10m"}
    if json_mode:
        body["format"] = "json"
    try:
        r = httpx.post(f"{OLLAMA_HOST}/api/chat", json=body, timeout=timeout)
    except httpx.HTTPError as e:
        raise LLMError(f"Ollama indisponivel em {OLLAMA_HOST}: {e}") from e
    if r.status_code == 404 and "not found" in r.text:
        raise LLMError(f"O modelo '{model}' nao esta instalado no Ollama. Instale com: ollama pull {model} "
                       f"(ou escolha outro modelo instalado)")
    if r.status_code >= 400:
        raise LLMError(f"erro {r.status_code} do Ollama: {r.text[:300]}")
    return r.json().get("message", {}).get("content", "")


def _openai_compatible(prompt, model, system, temperature, json_mode, url, key, timeout) -> str:
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"model": model, "messages": msgs, "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    r = httpx.post(f"{url}/chat/completions", json=body, headers=headers, timeout=timeout)
    if r.status_code >= 400:
        raise LLMError(f"erro {r.status_code} do provedor: {r.text[:300]}")
    return r.json()["choices"][0]["message"]["content"]


def _anthropic(prompt, model, system, api_key) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    kwargs = {"system": system} if system else {}
    try:
        resp = client.beta.messages.create(
            model=model,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
            **kwargs,
        )
    except anthropic.APIStatusError as e:
        raise LLMError(f"erro {e.status_code} da Anthropic: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMError(f"sem conexao com a Anthropic: {e}") from e
    if resp.stop_reason == "refusal":
        raise LLMError("a Anthropic recusou o pedido")
    return "".join(b.text for b in resp.content if b.type == "text")


def extract_json(text: str):
    """Extrai o primeiro objeto/lista JSON de uma resposta de LLM."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    if fence:
        text = fence.group(1)
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except ValueError:
                continue
    raise LLMError("a resposta do LLM nao contem JSON valido")


def ollama_alive(timeout: float = 3.0) -> bool:
    try:
        return httpx.get(f"{OLLAMA_HOST}/api/tags", timeout=timeout).status_code == 200
    except httpx.HTTPError:
        return False


def ollama_warmup(model: str) -> None:
    try:
        httpx.post(f"{OLLAMA_HOST}/api/generate", json={"model": model, "prompt": "", "keep_alive": "10m"},
                   timeout=300)
        log(f"Ollama: modelo {model} carregado")
    except httpx.HTTPError as e:
        log(f"Aviso: nao foi possivel pre-aquecer o Ollama: {e}")


def ollama_unload(model: str) -> None:
    """Descarrega o modelo do Ollama e devolve a VRAM (sem isso ele fica carregado por minutos)."""
    try:
        httpx.post(f"{OLLAMA_HOST}/api/generate", json={"model": model, "keep_alive": 0}, timeout=30)
        log(f"Ollama: modelo {model} descarregado (VRAM liberada)")
    except httpx.HTTPError as e:
        log(f"Aviso: nao foi possivel descarregar o modelo do Ollama: {e}")
