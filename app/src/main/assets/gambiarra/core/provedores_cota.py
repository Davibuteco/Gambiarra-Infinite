"""provedores_cota.py - catalogo de provedores e como cada um entrega key.

Tres classes, e a diferenca importa:

  1. SEM KEY    - responde sem cadastro nenhum. E o piso do "infinito":
                  quando toda cota acaba, ainda tem resposta.
  2. AUTO       - cadastro por POST puro, sem captcha: o app cria conta e
                  pega key sozinho (NightRouter, e qualquer gateway que
                  voce descreva em dados/provedores_farm.json).
  3. MANUAL     - site com turnstile/hCaptcha/telefone: o app abre a pagina
                  no WebView, o usuario toca uma vez, e a key entra no pool.
                  A rotacao cuida do resto depois disso.

Cada entrada:
    nome, titulo, base, signup, auto, tipo ("sem_key"|"auto"|"manual"),
    cota  -> substrings que significam "acabou a cota"
A lista foi conferida ao vivo em 2026-11-29.
"""
from __future__ import annotations

COTA_PADRAO = (
    "insufficient_quota", "insufficient quota", "quota exceeded",
    "exceeded your current quota", "billing", "out of credits",
    "free usage limit", "payment required", "credit balance",
    "sem_saldo", "no available channel",
)


def _p(nome, titulo, base, signup, tipo="manual", cota=None, modelo=""):
    return {"nome": nome, "titulo": titulo, "base": base.rstrip("/"),
            "signup": signup, "tipo": tipo, "auto": tipo == "auto",
            "cota": list(cota or COTA_PADRAO), "modelo": modelo}


PROVEDORES = [
    # ---- 1. sem key -------------------------------------------------------
    _p("beaver-anon", "BeaverNet anônimo",
       "https://net.beaverai.org/v1", "https://net.beaverai.org/signup",
       tipo="sem_key", modelo="Cgg507/cydonia-24b",
       cota=("rate limit", "too many requests")),
    _p("pollinations", "Pollinations",
       "https://text.pollinations.ai/openai", "https://pollinations.ai",
       tipo="sem_key", modelo="openai-fast"),
    _p("llm7", "LLM7",
       "https://api.llm7.io/v1", "https://dash.llm7.io",
       tipo="sem_key", modelo="codestral-latest"),

    # ---- 2. cadastro por POST puro ---------------------------------------
    _p("nightrouter", "NightRouter",
       "https://api.nightrouter.ai/v1", "https://nightrouter.ai/register",
       tipo="auto",
       cota=("free usage limit", "no available channel", "insufficient")),

    # ---- 3. key manual / WebView -----------------------------------------
    _p("beaver", "BeaverNet (conta)",
       "https://net.beaverai.org/v1", "https://net.beaverai.org/signup",
       tipo="manual"),
    _p("groq", "Groq", "https://api.groq.com/openai/v1",
       "https://console.groq.com/keys"),
    _p("cerebras", "Cerebras", "https://api.cerebras.ai/v1",
       "https://cloud.cerebras.ai/"),
    _p("openrouter", "OpenRouter", "https://openrouter.ai/api/v1",
       "https://openrouter.ai/keys"),
    _p("mistral", "Mistral", "https://api.mistral.ai/v1",
       "https://console.mistral.ai/api-keys/"),
    _p("together", "Together", "https://api.together.xyz/v1",
       "https://api.together.xyz/settings/api-keys"),
    _p("deepinfra", "DeepInfra", "https://api.deepinfra.com/v1/openai",
       "https://deepinfra.com/dash/api_keys"),
    _p("fireworks", "Fireworks", "https://api.fireworks.ai/inference/v1",
       "https://fireworks.ai/account/api-keys"),
    _p("hyperbolic", "Hyperbolic", "https://api.hyperbolic.xyz/v1",
       "https://app.hyperbolic.xyz/settings"),
    _p("nebius", "Nebius", "https://api.studio.nebius.ai/v1",
       "https://studio.nebius.ai/"),
    _p("novita", "Novita", "https://api.novita.ai/v3/openai",
       "https://novita.ai/settings/key-management"),
    _p("sambanova", "SambaNova", "https://api.sambanova.ai/v1",
       "https://cloud.sambanova.ai/apis"),
    _p("deepseek", "DeepSeek", "https://api.deepseek.com/v1",
       "https://platform.deepseek.com/api_keys"),
    _p("gemini", "Google Gemini",
       "https://generativelanguage.googleapis.com/v1beta/openai",
       "https://aistudio.google.com/apikey"),
    _p("huggingface", "HuggingFace", "https://router.huggingface.co/v1",
       "https://huggingface.co/settings/tokens"),
]

MAPA = {p["nome"]: p for p in PROVEDORES}


def por_nome(nome):
    return MAPA.get((nome or "").strip().lower())


def por_tipo(tipo):
    return [p for p in PROVEDORES if p["tipo"] == tipo]


def auto_farmaveis():
    """So os que o app cria conta sozinho, sem navegador."""
    return por_tipo("auto")


def sem_key():
    return por_tipo("sem_key")


def precisa_webview():
    return por_tipo("manual")


def e_cota(texto, status=0, provedor=None):
    """A resposta do upstream significa 'a cota acabou'?"""
    if status == 402:
        return True
    low = (texto or "").lower()
    if any(s in low for s in ("rate limit", "too many requests", "429")):
        return False  # 429 e ritmo, nao saldo: a key volta sozinha
    p = por_nome(provedor) if provedor else None
    assinaturas = p["cota"] if p else COTA_PADRAO
    return any(s in low for s in assinaturas)


def resumo():
    return {"total": len(PROVEDORES),
            "sem_key": len(sem_key()),
            "auto": len(auto_farmaveis()),
            "manual": len(precisa_webview())}
