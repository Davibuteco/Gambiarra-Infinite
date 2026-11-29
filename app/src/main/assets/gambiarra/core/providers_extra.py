"""providers_extra.py - presets de gateways OpenAI-compatible.

Nao substitui providers.py: e consumido por ele. Cada preset tem a mesma
forma de uma entrada de PROVIDERS (nome, titulo, base, precisa, testa, nota),
mais `categoria` para agrupar na tela.

Todos exigem key propria do usuario (precisa="key"), entram como custom e
usam a mesma rotacao/cooldown/cemiterio dos providers custom ja existentes.
"""
from __future__ import annotations

PRESETS = [
    {"nome": "openrouter", "titulo": "OpenRouter",
     "base": "https://openrouter.ai/api/v1", "precisa": "key",
     "testa": "/models", "nota": "agrega centenas de modelos",
     "categoria": "agregador"},
    {"nome": "groq", "titulo": "Groq",
     "base": "https://api.groq.com/openai/v1", "precisa": "key",
     "testa": "/models", "nota": "LPU, muito rapido (llama, mixtral)",
     "categoria": "rapido"},
    {"nome": "mistral", "titulo": "Mistral",
     "base": "https://api.mistral.ai/v1", "precisa": "key",
     "testa": "/models", "nota": "mistral-large, codestral",
     "categoria": "europeu"},
    {"nome": "cerebras", "titulo": "Cerebras",
     "base": "https://api.cerebras.ai/v1", "precisa": "key",
     "testa": "/models", "nota": "inferencia wafer-scale",
     "categoria": "rapido"},
    {"nome": "together", "titulo": "Together",
     "base": "https://api.together.xyz/v1", "precisa": "key",
     "testa": "/models", "nota": "open models hospedados",
     "categoria": "agregador"},
    {"nome": "deepinfra", "titulo": "DeepInfra",
     "base": "https://api.deepinfra.com/v1/openai", "precisa": "key",
     "testa": "/models", "nota": "preco baixo, muitos open models",
     "categoria": "agregador"},
    {"nome": "fireworks", "titulo": "Fireworks",
     "base": "https://api.fireworks.ai/inference/v1", "precisa": "key",
     "testa": "/models", "nota": "serverless open models",
     "categoria": "agregador"},
    {"nome": "hyperbolic", "titulo": "Hyperbolic",
     "base": "https://api.hyperbolic.xyz/v1", "precisa": "key",
     "testa": "/models", "nota": "GPU barata, open models",
     "categoria": "agregador"},
    {"nome": "nebius", "titulo": "Nebius",
     "base": "https://api.studio.nebius.ai/v1", "precisa": "key",
     "testa": "/models", "nota": "llama, qwen, deepseek",
     "categoria": "agregador"},
    {"nome": "novita", "titulo": "Novita",
     "base": "https://api.novita.ai/v3/openai", "precisa": "key",
     "testa": "/models", "nota": "open models + creditos gratis",
     "categoria": "agregador"},
    {"nome": "sambanova", "titulo": "SambaNova",
     "base": "https://api.sambanova.ai/v1", "precisa": "key",
     "testa": "/models", "nota": "RDU, foco em velocidade",
     "categoria": "rapido"},
    {"nome": "deepseek", "titulo": "DeepSeek",
     "base": "https://api.deepseek.com/v1", "precisa": "key",
     "testa": "/models", "nota": "deepseek-chat / coder oficiais",
     "categoria": "oficial"},
]

NOMES = {p["nome"] for p in PRESETS}


def presets():
    """Lista de presets (copia rasa para nao vazar mutacao)."""
    return [dict(p) for p in PRESETS]


def por_nome(nome):
    alvo = (nome or "").strip().lower()
    for p in PRESETS:
        if p["nome"] == alvo:
            return dict(p)
    return None


def como_provider(preset):
    """Converte um preset para o formato de entrada de providers.PROVIDERS."""
    p = dict(preset)
    p.setdefault("custom", True)
    p.setdefault("modelo", "")
    return p
