"""Qualidade de traducao: protecao de termos, glossario, correcoes e ajuste de tamanho."""
from __future__ import annotations

import re

from catalog import CPS

# Termos que nunca devem ser traduzidos (nomes de produtos, siglas, jargao).
PROTECTED_TERMS = [
    "API", "APIs", "SDK", "CLI", "GPU", "CPU", "RAM", "VRAM", "CUDA", "Docker", "Kubernetes", "GitHub",
    "Git", "Python", "JavaScript", "TypeScript", "React", "Next.js", "Node.js", "Linux", "Windows",
    "macOS", "AWS", "Azure", "Google Cloud", "OpenAI", "ChatGPT", "Claude", "Anthropic", "LLM", "LLMs",
    "Ollama", "YouTube", "Excel", "PowerPoint", "VS Code", "Visual Studio", "framework", "frontend",
    "backend", "deploy", "pull request", "commit", "machine learning", "deep learning", "prompt",
    "prompts", "token", "tokens", "dashboard", "plugin", "plugins", "SQL", "JSON", "HTML", "CSS", "URL",
    "pipeline", "pipelines", "streaming", "cache", "kernel", "driver", "drivers", "chatbot", "app", "apps",
]

# Correcoes de traducao literal (en -> pt), aplicadas no texto traduzido.
LITERAL_FIXES_PT = {
    r"\bdo escândalo\b": "do zero",
    r"\bdo arranhão\b": "do zero",
    r"\bescândalo\b": "do zero",
    r"\bduplação\b": "dublagem",
    r"\bpedaço de bolo\b": "moleza",
    r"\bquebrar uma perna\b": "boa sorte",
    r"\bno final do dia\b": "no fim das contas",
    r"\bfazer sentido de\b": "entender",
    r"\bfora da caixa\b": "pronto para uso",
    r"\brealizar\b(?= que)": "perceber",
    r"\bpuxar pedido\b": "pull request",
    r"\bsolicitação de pull\b": "pull request",
    r"\bimplantar\b": "fazer deploy",
}

# Glossario tecnico PT<->EN (forca a traducao preferida).
GLOSSARY_EN_PT = {
    "machine learning": "machine learning", "dataset": "conjunto de dados", "feature": "funcionalidade",
    "bug": "bug", "debug": "depurar", "build": "build", "release": "versão", "branch": "branch",
    "merge": "merge", "repository": "repositório", "server": "servidor", "database": "banco de dados",
    "script": "script", "library": "biblioteca", "workflow": "fluxo de trabalho", "settings": "configurações",
}

FILLERS = {
    "pt": ["basicamente", "tipo", "né", "então", "na verdade", "meio que", "assim", "realmente", "literalmente"],
    "en": ["basically", "like", "you know", "actually", "literally", "really", "kind of", "sort of", "so"],
    "es": ["básicamente", "o sea", "pues", "realmente", "literalmente"],
}


def protect_terms(text: str) -> tuple[str, dict[str, str]]:
    """Troca termos protegidos por placeholders que o tradutor preserva."""
    mapping: dict[str, str] = {}
    out = text
    for i, term in enumerate(sorted(PROTECTED_TERMS, key=len, reverse=True)):
        pat = re.compile(rf"(?<![\w.]){re.escape(term)}(?![\w])", re.I)
        if pat.search(out):
            key = f"ZXQ{i}QXZ"
            found = pat.search(out).group(0)
            mapping[key] = found
            out = pat.sub(key, out)
    return out, mapping


def restore_terms(text: str, mapping: dict[str, str]) -> str:
    for key, term in mapping.items():
        text = re.sub(re.escape(key), term, text, flags=re.I)
    return text


def apply_fixes(text: str, tgt: str) -> str:
    if tgt == "pt":
        for pat, rep in LITERAL_FIXES_PT.items():
            text = re.sub(pat, rep, text, flags=re.I)
    text = re.sub(r"([.!?…])(?=[A-ZÀ-ÖØ-Þ])", r"\1 ", text)  # "todos.Hoje" -> "todos. Hoje" (mantem "Node.js")
    return re.sub(r"\s{2,}", " ", text).strip()


def remove_fillers(text: str, lang: str) -> str:
    for f in FILLERS.get(lang, []):
        text = re.sub(rf"(?<!\w){re.escape(f)}(?!\w),?\s*", "", text, flags=re.I)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text[:1].upper() + text[1:] if text else text


def max_chars(duration: float, lang: str, factor: float = 1.1) -> int:
    return max(8, int(duration * CPS.get(lang, 12) * factor))


def fit_to_duration(text: str, duration: float, lang: str, no_truncate: bool = False) -> str:
    """Reduz o texto para caber na duracao: tira enchimento e, se permitido, corta em palavra."""
    limit = max_chars(duration, lang, 1.25)
    if len(text) <= limit:
        return text
    text = remove_fillers(text, lang)
    if len(text) <= limit or no_truncate:
        return text
    cut = text[:limit]
    # prefere cortar em pontuacao, senao em espaco
    m = max(cut.rfind(","), cut.rfind(";"), cut.rfind("."))
    if m > limit * 0.6:
        return cut[:m].rstrip(" ,;") + "."
    sp = cut.rfind(" ")
    return (cut[:sp] if sp > limit * 0.5 else cut).rstrip(" ,;") + "."


def clean_llm_translation(raw: str, original: str) -> str:
    """Limpa a resposta do LLM: remove raciocinio, rotulos, aspas e explicacoes."""
    t = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S | re.I)
    t = re.sub(r"```.*?```", "", t, flags=re.S) if t.count("```") >= 2 and len(t) > 200 else t.replace("```", "")
    lines = [ln.strip() for ln in t.strip().splitlines() if ln.strip()]
    if not lines:
        return ""
    t = lines[0]
    t = re.sub(r"^(tradu[çc][ãa]o|translation|traducci[óo]n|resposta|answer|texto)\s*[:\-–]\s*", "", t, flags=re.I)
    t = re.sub(r"\s*\((note|nota|obs)[^)]*\)\s*$", "", t, flags=re.I)
    t = t.strip().strip('"“”«»\'').strip()
    if len(t) > max(40, len(original) * 3):
        t = t[: len(original) * 3]
    return t
