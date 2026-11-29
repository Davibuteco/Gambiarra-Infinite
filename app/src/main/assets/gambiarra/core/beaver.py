"""beaver.py - cliente do BeaverNet (net.beaverai.org).

O BeaverNet e um pool comunitario de GPUs atras de uma API compativel com
OpenAI. Tem duas portas:

  * anonima    - /v1/chat/completions sem header, so nos modelos marcados
                 allow_anonymous. Zero cadastro. Limites por provedor e
                 globais (3/min, 30/h, 100/dia por provedor).
  * com key    - chave ``bn-...`` criada no cadastro. Cota maior por conta.

Cadastro: POST /v1/users  {name, captcha_token, form_token, source, terms,
pow_token}. Dois desafios:
  * captcha - turnstile (Cloudflare) -> so resolve com navegador de verdade
  * pow     - protocolo "hashwx" (wasm proprio) -> nao da para reimplementar
              em Python; quem resolve e a propria pagina /signup-pow-frame.html

Por isso o cadastro automatico no Android roda num WebView carregando a
pagina oficial de cadastro: o JS do site resolve o hashwx e devolve a key,
que o app captura do localStorage (``beaver-net.apiKey``). Tudo que este
modulo expoe serve para o app checar cota, criar/rotacionar key adicional
e usar a porta anonima sem cadastro nenhum.

API:
    info()                  -> dict do /v1/users/captcha
    signup_form()           -> token do formulario (30 min)
    cadastrar(nome, captcha_token, pow_token, form_token) -> api_key
    nova_key(token)         -> api_key nova (invalida a anterior)
    verificar(key)          -> (ok, nome_ou_erro)
    cota(key)               -> dict do /v1/users/me/daily-cap
    modelos_anonimos()      -> [ids]
    chat_anonimo(...)        -> (texto, modelo)
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

BASE = "https://net.beaverai.org"
API = BASE + "/v1"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
TIMEOUT = 30
TERMOS_VERSAO = "2026-11-20"


def _req(path, method="GET", body=None, token=None, timeout=TIMEOUT, full=False):
    url = path if path.startswith("http") else BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", UA)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            texto = r.read().decode("utf-8", "replace")
            return (r.status, texto) if full else (r.status, _json(texto))
    except urllib.error.HTTPError as e:
        texto = e.read().decode("utf-8", "replace")
        return (e.code, texto) if full else (e.code, _json(texto))
    except Exception as e:
        msg = "%s: %s" % (type(e).__name__, e)
        return (0, msg) if full else (0, {"error": msg})


def _json(texto):
    try:
        return json.loads(texto)
    except ValueError:
        return {"raw": texto[:400]}


# ------------------------------------------------------------------ publico
def info():
    """Provedor de captcha, site key, exigencia de pow e idioma."""
    st, d = _req(API + "/users/captcha")
    if st != 200:
        return {"error": d}
    d.setdefault("pow", {})
    d["signup_url"] = BASE + "/signup"
    return d


def signup_form():
    """Token do formulario (obrigatorio no cadastro). Vale 30 min."""
    st, d = _req(API + "/users/signup-form")
    if st != 200:
        return ""
    return d.get("token", "")


def cadastrar(nome, captcha_token="", pow_token="", form_token="", lang="en"):
    """Cria conta. Devolve (api_key, erro).

    captcha_token vem do widget turnstile; pow_token da pagina de pow.
    Sem os dois o servidor responde pow_missing / captcha_invalid.
    """
    if not form_token:
        form_token = signup_form()
    if not form_token:
        return "", "sem form_token (signup-form fora do ar)"
    corpo = {
        "name": nome,
        "form_token": form_token,
        "source": "app",
        "terms": {"version": TERMOS_VERSAO, "lang": lang},
    }
    if captcha_token:
        corpo["captcha_token"] = captcha_token
    if pow_token:
        corpo["pow_token"] = pow_token
    st, d = _req(API + "/users", "POST", corpo, timeout=45)
    if st in (200, 201):
        key = d.get("api_key") or ""
        if key:
            return key, ""
        return "", "resposta sem api_key: %s" % json.dumps(d)[:200]
    erro = ""
    if isinstance(d, dict):
        e = d.get("error")
        if isinstance(e, dict):
            erro = e.get("message") or e.get("code") or ""
        elif isinstance(e, str):
            erro = e
        erro = erro or d.get("code") or json.dumps(d)[:200]
    return "", "HTTP %s %s" % (st, erro)


def nova_key(token):
    """Cria uma key nova e invalida a anterior. Devolve (key, erro)."""
    st, d = _req(API + "/users/me/key", "POST", {}, token=token)
    if st in (200, 201):
        return d.get("api_key") or d.get("key") or "", ""
    return "", "HTTP %s %s" % (st, json.dumps(d)[:160])


def verificar(key):
    """Confere se a key presta. Devolve (ok, nome|erro)."""
    if not key:
        return False, "vazia"
    st, d = _req(API + "/users/me", token=key)
    if st == 200:
        return True, d.get("name") or ""
    if st == 401:
        return False, "key invalida"
    if isinstance(d, dict) and (d.get("code") == "account_closed"):
        return False, "conta fechada"
    return False, "HTTP %s" % st


def cota(key):
    st, d = _req(API + "/users/me/daily-cap", token=key)
    if st != 200:
        return {"erro": "HTTP %s" % st}
    return d


# ------------------------------------------------------------------ anonimo
def modelos_anonimos():
    st, texto = _req(API + "/models", full=True)
    if st != 200:
        return []
    d = _json(texto)
    return [m["id"] for m in d.get("data", []) if m.get("allow_anonymous")]


def limites_anonimos():
    st, d = _req(API + "/anonymous")
    if st != 200:
        return {}
    return d


def chat_anonimo(mensagens, modelo="", max_tokens=512, temperatura=0.7):
    """Chamada sem key. Devolve (texto, modelo_usado)."""
    modelo = modelo or (modelos_anonimos() or [""])[0]
    if not modelo:
        return None, ""
    corpo = {"model": modelo, "messages": mensagens,
             "max_tokens": min(int(max_tokens), 512),
             "temperature": temperatura}
    st, texto = _req(API + "/chat/completions", "POST", corpo, timeout=120,
                     full=True)
    if st != 200:
        return None, "%s: %s" % (st, str(texto)[:120])
    d = _json(texto)
    escolhas = d.get("choices") or []
    if escolhas:
        msg = escolhas[0].get("message") or {}
        if isinstance(msg.get("content"), str):
            return msg["content"], modelo
    return None, "sem conteudo"


# ---------------------------------------------------- ponte para o WebView
def link_cadastro(nome=""):
    """URL que o WebView abre para o usuario criar conta e gerar a key."""
    return BASE + "/signup"


def chave_localstorage():
    """Nome da chave onde o site guarda a API key (usado pelo WebView)."""
    return "beaver-net.apiKey"


if __name__ == "__main__":
    print(json.dumps(info(), indent=2, ensure_ascii=False))
    print("anonimos:", modelos_anonimos()[:3])
    print("limites:", json.dumps(limites_anonimos(), indent=1, ensure_ascii=False)[:300])
    t0 = time.time()
    txt, mod = chat_anonimo([{"role": "user", "content": "ola em 2 palavras"}])
    print("chat anonimo (%s, %.1fs): %s" % (mod, time.time() - t0, (txt or "")[:80]))
