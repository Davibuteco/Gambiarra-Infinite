"""keyless.py - provedores que respondem SEM chave nenhuma.

Sao a base do "infinito": quando nenhuma key do pool presta, o hub ainda
responde por aqui. Cada entrada foi testada ao vivo (2026-11-29).

    pollinations  https://text.pollinations.ai/openai   (sem auth)
    llm7          https://api.llm7.io/v1                (token literal "unused")
    beaver-anon   https://net.beaverai.org/v1           (sem header, modelos
                                                         marcados allow_anonymous)

API:
    provedores()                 -> lista de dicts
    modelos(provedor)            -> [ids]
    resolver(modelo)             -> (provedor, modelo_upstream)
    chat(mensagens, modelo="")   -> (texto, provedor, modelo)
    testar()                     -> {provedor: (ok, detalhe)}
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
TIMEOUT = 90

PROVEDORES = [
    {
        "nome": "pollinations",
        "titulo": "Pollinations",
        "base": "https://text.pollinations.ai/openai",
        "models": "https://text.pollinations.ai/models",
        # o endpoint /models e uma lista, nao o envelope OpenAI
        "models_kind": "array",
        "auth": None,
        "modelo_padrao": "openai-fast",
        "estilo": "openai",
    },
    {
        "nome": "llm7",
        "titulo": "LLM7",
        "base": "https://api.llm7.io/v1",
        "models": "https://api.llm7.io/v1/models",
        "models_kind": "openai",
        "auth": "unused",  # a string literal; qualquer outra vira 401
        "modelo_padrao": "codestral-latest",
        "estilo": "openai",
    },
    {
        "nome": "beaver-anon",
        "titulo": "BeaverNet (anônimo)",
        "base": "https://net.beaverai.org/v1",
        "models": "https://net.beaverai.org/v1/models",
        "models_kind": "openai",
        "auth": None,
        "modelo_padrao": "",
        "estilo": "openai",
    },
]

MAPA = {p["nome"]: p for p in PROVEDORES}


def _req(url, body=None, token=None, timeout=TIMEOUT):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", UA)
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, "%s: %s" % (type(e).__name__, e)


def provedores():
    return [dict(p) for p in PROVEDORES]


def _parse_models(p, texto):
    try:
        d = json.loads(texto)
    except ValueError:
        return []
    if p["models_kind"] == "array":
        return [m.get("name") or m.get("id") for m in d if isinstance(m, dict)]
    if p["nome"] == "beaver-anon":
        # so os que aceitam chamada sem key
        return [m["id"] for m in d.get("data", []) if m.get("allow_anonymous")]
    saida = []
    for m in d.get("data", []):
        tier = (m.get("tier") or "").lower()
        if tier in ("pro", "premium", "paid"):
            continue
        if m.get("id"):
            saida.append(m["id"])
    return saida


def modelos(provedor):
    p = MAPA.get(provedor or "")
    if not p:
        return []
    st, body = _req(p["models"], token=p["auth"], timeout=25)
    if st != 200:
        return []
    return _parse_models(p, body)


def _todos_modelos():
    """Mapa modelo -> provedor, montado uma vez e cacheado no processo."""
    global _CACHE
    try:
        if _CACHE:
            return _CACHE
    except NameError:
        pass
    mapa = {}
    for p in PROVEDORES:
        for m in modelos(p["nome"]):
            mapa.setdefault(m, p["nome"])
    _CACHE = mapa
    return mapa


_CACHE = None


def resolver(modelo=""):
    """Devolve (provedor, modelo). Sem modelo, usa o primeiro padrao vivo."""
    modelo = (modelo or "").strip()
    if not modelo:
        for p in PROVEDORES:
            if p["modelo_padrao"]:
                return p["nome"], p["modelo_padrao"]
        m = _todos_modelos()
        if m:
            primeiro = next(iter(m))
            return m[primeiro], primeiro
        return "pollinations", "openai-fast"
    # nome do provedor direto: "pollinations" / "llm7" / "beaver-anon"
    if modelo.lower() in MAPA:
        p = MAPA[modelo.lower()]
        return p["nome"], p["modelo_padrao"] or (_todos_modelos() and
                                                 next(iter(_todos_modelos()), ""))
    achado = _todos_modelos().get(modelo)
    if achado:
        return achado, modelo
    # prefixo "provedor/modelo"
    if "/" in modelo:
        cabeca = modelo.split("/", 1)[0].lower()
        if cabeca in MAPA:
            return cabeca, modelo.split("/", 1)[1]
    # desconhecido: tenta pollinations (ele apelida quase tudo)
    return "pollinations", modelo


def _payload(modelo, mensagens, temperatura=0.7, max_tokens=1024):
    return {
        "model": modelo,
        "messages": mensagens,
        "temperature": temperatura,
        "max_tokens": max_tokens,
        "stream": False,
    }


def _texto(p, bruto):
    """Extrai o conteudo de uma resposta OpenAI, tolerando variacoes."""
    try:
        d = json.loads(bruto)
    except ValueError:
        return None
    if isinstance(d, list) and d:
        d = d[0]
    if not isinstance(d, dict):
        return None
    escolhas = d.get("choices") or []
    if not escolhas:
        # pollinations as vezes devolve {"content": ...} cru
        if isinstance(d.get("content"), str):
            return d["content"]
        # beaver anon em erro
        erro = d.get("error")
        if erro:
            return None
        return None
    msg = escolhas[0].get("message") or {}
    if isinstance(msg.get("content"), list):
        return "".join(part.get("text", "") for part in msg["content"]
                       if isinstance(part, dict))
    if isinstance(msg.get("content"), str):
        return msg["content"]
    if isinstance(escolhas[0].get("text"), str):
        return escolhas[0]["text"]
    return None


def chat(mensagens, modelo="", temperatura=0.7, max_tokens=1024, tentativas=None):
    """Pergunta sem key. Devolve (texto, provedor, modelo_usado)."""
    alvo_prov, alvo_mod = resolver(modelo)
    ordem = [alvo_prov] + [p["nome"] for p in PROVEDORES if p["nome"] != alvo_prov]
    if tentativas is not None:
        ordem = ordem[:max(1, int(tentativas))]
    ultimo = "sem provedor"
    for nome in ordem:
        p = MAPA[nome]
        mod = alvo_mod if nome == alvo_prov else p["modelo_padrao"]
        if not mod:
            lista = modelos(nome)
            if not lista:
                ultimo = nome + ": sem modelo anonimo"
                continue
            mod = lista[0]
        st, body = _req(p["base"] + "/chat/completions",
                        _payload(mod, mensagens, temperatura, max_tokens),
                        token=p["auth"])
        if st == 200:
            texto = _texto(p, body)
            if texto:
                return texto, nome, mod
            ultimo = nome + ": resposta sem conteudo"
            continue
        ultimo = "%s: HTTP %s %s" % (nome, st, body[:120])
    return None, "", ultimo


def testar():
    """Checagem rapida de cada provedor (usado pela tela de config)."""
    saida = {}
    msgs = [{"role": "user", "content": "Responda apenas: ok"}]
    for p in PROVEDORES:
        mods = modelos(p["nome"])
        if not mods:
            saida[p["nome"]] = {"ok": False, "detalhe": "sem modelos"}
            continue
        mod = p["modelo_padrao"] or mods[0]
        st, body = _req(p["base"] + "/chat/completions",
                        _payload(mod, msgs, 0, 8), token=p["auth"], timeout=60)
        ok = st == 200 and bool(_texto(p, body))
        saida[p["nome"]] = {"ok": ok, "modelo": mod,
                            "detalhe": "ok" if ok else "HTTP %s %s" % (st, body[:100])}
    return saida


if __name__ == "__main__":
    print(json.dumps(testar(), indent=2, ensure_ascii=False))
    txt, prov, mod = chat([{"role": "user", "content": "diga ola em 3 palavras"}])
    print(prov, mod, "->", (txt or "")[:120])
