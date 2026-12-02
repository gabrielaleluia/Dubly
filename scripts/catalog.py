"""Catalogo unico de idiomas, vozes, modelos e presets.

Usado pelos scripts e pela API (model_manager), para que a interface e o
pipeline nunca divirjam.
"""
from __future__ import annotations

LANGUAGES = {
    "pt": "Português", "en": "Inglês", "es": "Espanhol", "fr": "Francês", "de": "Alemão",
    "it": "Italiano", "ja": "Japonês", "zh": "Chinês", "ko": "Coreano", "ru": "Russo",
    "ar": "Árabe", "hi": "Hindi",
}

# caracteres por segundo de fala natural, por idioma
CPS = {"pt": 14, "en": 12, "es": 13, "fr": 13, "it": 13, "de": 12, "ru": 12, "hi": 12,
       "ar": 11, "ko": 9, "ja": 8, "zh": 6}

WHISPER_MODELS = ["tiny", "small", "medium", "large", "large-v3", "large-v3-turbo"]
# Padrao: tdt-0.6b-v2 (ingles, com pontuacao e maiusculas; menor e mais rapido que os 1.1b).
PARAKEET_DEFAULT = "parakeet-tdt-0.6b-v2"
PARAKEET_MODELS = [PARAKEET_DEFAULT, "parakeet-tdt-1.1b", "parakeet-ctc-1.1b", "parakeet-rnnt-1.1b"]

# Vozes Edge TTS (neural). Lista ampliada: varias vozes por idioma para multi-falante.
EDGE_VOICES: dict[str, list[dict]] = {
    "pt": [
        {"id": "pt-BR-AntonioNeural", "name": "Antonio (BR)", "gender": "M"},
        {"id": "pt-BR-FranciscaNeural", "name": "Francisca (BR)", "gender": "F"},
        {"id": "pt-BR-ThalitaMultilingualNeural", "name": "Thalita (BR)", "gender": "F"},
        {"id": "pt-PT-DuarteNeural", "name": "Duarte (PT)", "gender": "M"},
        {"id": "pt-PT-RaquelNeural", "name": "Raquel (PT)", "gender": "F"},
    ],
    "en": [
        {"id": "en-US-GuyNeural", "name": "Guy (US)", "gender": "M"},
        {"id": "en-US-JennyNeural", "name": "Jenny (US)", "gender": "F"},
        {"id": "en-US-AriaNeural", "name": "Aria (US)", "gender": "F"},
        {"id": "en-US-ChristopherNeural", "name": "Christopher (US)", "gender": "M"},
        {"id": "en-US-EricNeural", "name": "Eric (US)", "gender": "M"},
        {"id": "en-US-MichelleNeural", "name": "Michelle (US)", "gender": "F"},
        {"id": "en-GB-RyanNeural", "name": "Ryan (UK)", "gender": "M"},
        {"id": "en-GB-SoniaNeural", "name": "Sonia (UK)", "gender": "F"},
    ],
    "es": [
        {"id": "es-ES-AlvaroNeural", "name": "Alvaro (ES)", "gender": "M"},
        {"id": "es-ES-ElviraNeural", "name": "Elvira (ES)", "gender": "F"},
        {"id": "es-MX-JorgeNeural", "name": "Jorge (MX)", "gender": "M"},
        {"id": "es-MX-DaliaNeural", "name": "Dalia (MX)", "gender": "F"},
        {"id": "es-AR-TomasNeural", "name": "Tomas (AR)", "gender": "M"},
        {"id": "es-AR-ElenaNeural", "name": "Elena (AR)", "gender": "F"},
    ],
    "fr": [
        {"id": "fr-FR-HenriNeural", "name": "Henri", "gender": "M"},
        {"id": "fr-FR-DeniseNeural", "name": "Denise", "gender": "F"},
        {"id": "fr-FR-EloiseNeural", "name": "Eloise", "gender": "F"},
        {"id": "fr-CA-AntoineNeural", "name": "Antoine (CA)", "gender": "M"},
    ],
    "de": [
        {"id": "de-DE-ConradNeural", "name": "Conrad", "gender": "M"},
        {"id": "de-DE-KatjaNeural", "name": "Katja", "gender": "F"},
        {"id": "de-DE-KillianNeural", "name": "Killian", "gender": "M"},
        {"id": "de-DE-AmalaNeural", "name": "Amala", "gender": "F"},
    ],
    "it": [
        {"id": "it-IT-DiegoNeural", "name": "Diego", "gender": "M"},
        {"id": "it-IT-ElsaNeural", "name": "Elsa", "gender": "F"},
        {"id": "it-IT-IsabellaNeural", "name": "Isabella", "gender": "F"},
    ],
    "ja": [
        {"id": "ja-JP-KeitaNeural", "name": "Keita", "gender": "M"},
        {"id": "ja-JP-NanamiNeural", "name": "Nanami", "gender": "F"},
    ],
    "zh": [
        {"id": "zh-CN-YunxiNeural", "name": "Yunxi", "gender": "M"},
        {"id": "zh-CN-XiaoxiaoNeural", "name": "Xiaoxiao", "gender": "F"},
        {"id": "zh-CN-YunjianNeural", "name": "Yunjian", "gender": "M"},
        {"id": "zh-CN-XiaoyiNeural", "name": "Xiaoyi", "gender": "F"},
    ],
    "ko": [
        {"id": "ko-KR-InJoonNeural", "name": "InJoon", "gender": "M"},
        {"id": "ko-KR-SunHiNeural", "name": "SunHi", "gender": "F"},
    ],
    "ru": [
        {"id": "ru-RU-DmitryNeural", "name": "Dmitry", "gender": "M"},
        {"id": "ru-RU-SvetlanaNeural", "name": "Svetlana", "gender": "F"},
    ],
    "ar": [
        {"id": "ar-SA-HamedNeural", "name": "Hamed", "gender": "M"},
        {"id": "ar-SA-ZariyahNeural", "name": "Zariyah", "gender": "F"},
        {"id": "ar-EG-ShakirNeural", "name": "Shakir (EG)", "gender": "M"},
    ],
    "hi": [
        {"id": "hi-IN-MadhurNeural", "name": "Madhur", "gender": "M"},
        {"id": "hi-IN-SwaraNeural", "name": "Swara", "gender": "F"},
    ],
}

BARK_LANGS = {"en", "de", "es", "fr", "hi", "it", "ja", "ko", "pt", "ru", "zh"}
XTTS_LANGS = {"en": "en", "es": "es", "fr": "fr", "de": "de", "it": "it", "pt": "pt", "ru": "ru",
              "ar": "ar", "zh": "zh-cn", "ja": "ja", "ko": "ko", "hi": "hi"}
PIPER_VOICES = {
    "pt": "pt_BR-faber-medium", "en": "en_US-lessac-medium", "es": "es_ES-davefx-medium",
    "fr": "fr_FR-siwis-medium", "de": "de_DE-thorsten-medium", "it": "it_IT-riccardo-x_low",
    "ru": "ru_RU-irina-medium", "zh": "zh_CN-huayan-medium", "ar": "ar_JO-kareem-medium",
    "hi": "hi_IN-pratham-medium",
}


def bark_voices(lang: str) -> list[dict]:
    if lang not in BARK_LANGS:
        return []
    return [{"id": f"v2/{lang}_speaker_{i}", "name": f"Falante {i}"} for i in range(10)]


TTS_ENGINES = [
    {"id": "edge", "name": "Edge TTS", "online": True, "gpu": False,
     "desc": "Vozes neurais da Microsoft. Rápido e natural, mas exige internet."},
    {"id": "bark", "name": "Bark", "online": False, "gpu": True,
     "desc": "Expressivo e offline, roda na GPU. Mais lento."},
    {"id": "xtts", "name": "XTTS (Coqui)", "online": False, "gpu": True,
     "desc": "Clona a voz original a partir de 10 s de amostra. Offline, GPU."},
    {"id": "piper", "name": "Piper", "online": False, "gpu": False,
     "desc": "Leve, roda na CPU e offline. Boa qualidade para narração."},
]
ASR_ENGINES = [
    {"id": "whisper", "name": "Whisper", "desc": "Multilíngue, com detecção automática de idioma."},
    {"id": "parakeet", "name": "NVIDIA Parakeet", "desc": "Muito rápido e preciso, somente inglês."},
]
TRANSLATORS = [
    {"id": "m2m100", "name": "M2M100", "desc": "Offline e rápido. 418M ou 1.2B (>= 6 GB de VRAM)."},
    {"id": "ollama", "name": "Ollama (LLM local)", "desc": "Mais natural, usa o contexto. Requer Ollama."},
]
SYNC_MODES = [
    {"id": "smart", "name": "Inteligente", "desc": "Curto: completa com silêncio. Longo: comprime até o limite e corta o resto."},
    {"id": "fit", "name": "Ajustar", "desc": "Comprime ou estica cada trecho para caber exatamente."},
    {"id": "pad", "name": "Preencher", "desc": "Só completa com silêncio; não comprime."},
    {"id": "extend", "name": "Estender vídeo", "desc": "Voz natural; o vídeo congela quadros para esperar a fala."},
    {"id": "none", "name": "Nenhum", "desc": "Não sincroniza."},
]

CONTENT_TYPES = [
    {"id": "palestra", "name": "Palestra / talking head",
     "desc": "Uma pessoa falando para a camera. Prioriza a sincronia labial aproximada.",
     "presets": {"sync": "smart", "maxstretch": 1.3, "tolerance": 0.1}},
    {"id": "curso", "name": "Curso / aula",
     "desc": "Conteúdo didático: nenhuma palavra é cortada, mesmo que a fala fique mais rapida.",
     "presets": {"sync": "smart", "maxstretch": 2.0, "no_truncate": True}},
    {"id": "podcast", "name": "Podcast",
     "desc": "Conversa longa; o ritmo se ajusta ao trecho original.",
     "presets": {"sync": "fit", "maxstretch": 1.5, "no_truncate": True}},
    {"id": "apresentacao", "name": "Apresentação",
     "desc": "Slides e demonstrações com tempo apertado.",
     "presets": {"sync": "smart", "maxstretch": 1.15, "tolerance": 0.05}},
    {"id": "narracao", "name": "Narração / demo",
     "desc": "Voz em off sobre a tela: o vídeo espera a fala terminar.",
     "presets": {"sync": "extend", "maxstretch": 2.0, "no_truncate": True}},
    {"id": "shorts", "name": "Shorts / Reels",
     "desc": "Vídeos curtos e rápidos, sincronia rígida.",
     "presets": {"sync": "smart", "maxstretch": 1.1, "tolerance": 0.03}},
    {"id": "filme", "name": "Filme / série",
     "desc": "Vários personagens: diarização e uma voz por falante.",
     "presets": {"sync": "smart", "maxstretch": 1.2, "tolerance": 0.05, "diarize": True}},
]
CONTENT_TYPE_BY_ID = {c["id"]: c for c in CONTENT_TYPES}

QUALITY_PRESETS = {
    "rapido": {"whisper_model": "medium", "translator": "m2m100", "tts": "edge"},
    "balanceado": {"whisper_model": "large-v3"},
    "maximo": {"whisper_model": "large-v3", "translator": "ollama", "large_m2m": True, "diarize": True},
}

LLM_PROVIDERS = [
    {"id": "ollama", "name": "Ollama (local)", "default_model": "qwen2.5:7b", "base_url": None, "needs_key": False},
    {"id": "openai", "name": "OpenAI", "default_model": "gpt-4o-mini", "base_url": "https://api.openai.com/v1", "needs_key": True},
    {"id": "groq", "name": "Groq", "default_model": "llama-3.3-70b-versatile", "base_url": "https://api.groq.com/openai/v1", "needs_key": True},
    {"id": "deepseek", "name": "DeepSeek", "default_model": "deepseek-chat", "base_url": "https://api.deepseek.com/v1", "needs_key": True},
    {"id": "together", "name": "Together", "default_model": "meta-llama/Llama-3.3-70B-Instruct-Turbo", "base_url": "https://api.together.xyz/v1", "needs_key": True},
    {"id": "openrouter", "name": "OpenRouter", "default_model": "openai/gpt-4o-mini", "base_url": "https://openrouter.ai/api/v1", "needs_key": True},
    {"id": "custom", "name": "URL personalizada (compatível com OpenAI)", "default_model": "", "base_url": "", "needs_key": False},
    {"id": "anthropic", "name": "Anthropic (Claude)", "default_model": "claude-opus-5-5", "base_url": None, "needs_key": True},
]
LLM_PROVIDER_BY_ID = {p["id"]: p for p in LLM_PROVIDERS}
