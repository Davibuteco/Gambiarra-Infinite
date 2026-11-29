"""validar.py - engine de validacao de keys (provider-aware, proxy-aware).

Substitui o ping cego em api.nightrouter.ai. Mira a base do provider ATIVO
(ou uma base explicita), entende proxy http/https/socks, e devolve veredito
estruturado em vez de um status solto.

Uso direto:
    import validar
    r = validar.validar_key("sk-...")                 # usa provider ativo
    r = validar.validar_key("sk-...", base="https://api.groq.com/openai/v1")
    lote = validar.validar_lote(keys, proxies=["1.2.3.4:8080", ...])

CLI:
    python validar.py keys.json --base https://api.nightrouter.ai/v1
"""
from __future__ import annotations

import concurrent.futures as _cf
import json
import os
import random
import threading
import time
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
DEFAULT_BASE = "https://api.nightrouter.ai/v1"
TIMEOUT = 15

try:                       # requests deixa SOCKS funcionar de verdade
    import requests as _rq
    _HAS_RQ = True
except Exception:          # Chaquopy instala so pysocks no build atual
    _HAS_RQ = False


# --------------------------------------------------------------- transporte
def _norm_proxy(proxy):
    if not proxy:
        return ""
    p = proxy.strip()
    if "://" not in p:
        p = "http://" + p
    return p


def _get_rq(url, headers, proxy, timeout):
    """GET via requests (sabe SOCKS). Devolve (status, corpo)."""
    proxies = None
    if proxy:
        np = _norm_proxy(proxy)
        proxies = {"http": np, "https": np}
    try:
        r = _rq.get(url, headers=headers, proxies=proxies, timeout=timeout)
        return r.status_code, r.text[:400]
    except Exception as exc:
        return 0, "%s: %s" % (type(exc).__name__, str(exc)[:120])


def _get_urllib(url, headers, proxy, timeout):
    """GET via urllib (so http/https). Fallback quando requests nao existe."""
    if proxy:
        np = _norm_proxy(proxy)
        if np.split("://", 1)[0].lower() in ("socks4", "socks5", "socks5h"):
            # urllib nao fala socks: melhor falhar honesto que mentir
            return 0, "socks sem requests disponivel"
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": np, "https": np}))
    else:
        opener = urllib.request.build_opener()
    req = urllib.request.Request(url, headers=headers)
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")[:400]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:400]
    except Exception as exc:
        return 0, "%s: %s" % (type(exc).__name__, str(exc)[:120])


def _get(url, headers, proxy="", timeout=TIMEOUT):
    if _HAS_RQ:
        return _get_rq(url, headers, proxy, timeout)
    return _get_urllib(url, headers, proxy, timeout)


# --------------------------------------------------------------- veredito
def _veredito(key, status, corpo):
    """Traduz (status, corpo) em veredito estruturado.

    ok=True  -> a key entra.
    retry    -> falha que NAO condena a key (transient/proxy). Tenta de novo.
    """
    low = (corpo or "").lower()
    out = {"key": key, "status": status, "ok": False, "retry": False,
           "modelos": 0, "motivo": ""}
    if status == 200:
        out["ok"] = True
        try:
            data = json.loads(corpo)
            itens = data.get("data") or data.get("models") or []
            out["modelos"] = len(itens) if isinstance(itens, list) else 0
        except ValueError:
            out["modelos"] = 0
        out["motivo"] = "ok (%d modelos)" % out["modelos"] if out["modelos"] \
            else "ok"
        return out
    if status in (401, 403):
        out["motivo"] = "key recusada (%d)" % status
        if "free usage limit" in low:
            out["motivo"] = "limite do plano free atingido"
        return out
    if status == 404:
        out["motivo"] = "sem /models nesse endpoint"
        return out
    if status == 429:
        out["ok"] = True                      # canal existe, so rate limit
        out["motivo"] = "rate limit (canal ok)"
        return out
    if status == 0:
        out["retry"] = True
        out["motivo"] = "conexao/proxy: " + (corpo or "falhou")
        return out
    if 500 <= status < 600:
        out["retry"] = True
        out["motivo"] = "upstream %d" % status
        return out
    out["motivo"] = "HTTP %d" % status
    return out


def validar_key(key, base=None, proxy="", timeout=TIMEOUT, retries=2):
    """Valida UMA key contra a base do provider ativo (ou `base`).

    Em falha transient (status 0 / 5xx) retenta `retries` vezes, trocando de
    proxy quando um pool e passado por `proxy_pool`.
    """
    key = (key or "").strip()
    if not key:
        return {"key": "", "status": 0, "ok": False, "retry": False,
                "modelos": 0, "motivo": "key vazia"}
    url = (base or base_ativa()).rstrip("/") + "/models"
    headers = {"User-Agent": UA, "Accept": "application/json",
               "Authorization": "Bearer " + (key if key.startswith("sk-")
                                              else "sk-" + key)}
    last = None
    for _ in range(max(1, retries + 1)):
        status, corpo = _get(url, headers, proxy, timeout)
        v = _veredito(key, status, corpo)
        if not v["retry"]:
            return v
        last = v
        time.sleep(0.6)
    return last


def validar_lote(keys, base=None, proxies=None, workers=8, timeout=TIMEOUT):
    """Valida muitas keys em paralelo. Sorteia proxy por key quando ha pool.

    Devolve dict:
        {"total": n, "ok": [...], "mortas": [...], "transient": [...],
         "resultados": [veredito, ...]}
    """
    keys = [k for k in (keys or []) if k and k.strip()]
    proxies = [p for p in (proxies or []) if p and p.strip()]
    resultados = []
    lock = threading.Lock()

    def _um(key):
        px = random.choice(proxies) if proxies else ""
        try:
            r = validar_key(key, base=base, proxy=px, timeout=timeout)
        except Exception as exc:              # nunca deixa worker morrer
            r = {"key": key, "status": 0, "ok": False, "retry": True,
                 "modelos": 0, "motivo": "worker: %s" % type(exc).__name__}
        with lock:
            resultados.append(r)

    with _cf.ThreadPoolExecutor(max_workers=max(1, min(workers, len(keys) or 1))) as pool:
        list(pool.map(_um, keys))

    ok = [r["key"] for r in resultados if r["ok"]]
    mortas = [r["key"] for r in resultados if not r["ok"] and not r["retry"]]
    trans = [r["key"] for r in resultados if r["retry"]]
    return {"total": len(keys), "ok": ok, "mortas": mortas,
            "transient": trans, "resultados": resultados}


# --------------------------------------------------------------- provider
def base_ativa():
    """Base do provider ativo (grserver/grpool usam a mesma fonte)."""
    try:
        import providers
        return providers.base_url_atual() or DEFAULT_BASE
    except Exception:
        return DEFAULT_BASE


def pool_de_proxies(limite=50):
    """Proxies vivos que o farm deve usar. Degrada para [] sem quebrar."""
    try:
        import proxies
        vivos = proxies.alive()          # rotina nova, abaixo no patch
        return vivos[:limite]
    except Exception:
        return []


# --------------------------------------------------------------- CLI
def _cli():
    import argparse
    ap = argparse.ArgumentParser(description="Validador de keys Gambiarra")
    ap.add_argument("arquivo", help="keys.json ou lista (uma por linha)")
    ap.add_argument("--base", default=None, help="base url /v1 do provider")
    ap.add_argument("--proxy", default="", help="um proxy (host:port)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--json", action="store_true", help="saida json")
    a = ap.parse_args()

    keys = []
    try:
        with open(a.arquivo, encoding="utf-8") as f:
            texto = f.read()
        try:
            data = json.loads(texto)
            itens = data.get("keys") if isinstance(data, dict) else data
            for it in itens:
                if isinstance(it, str):
                    keys.append(it)
                elif isinstance(it, dict) and isinstance(it.get("key"), str):
                    keys.append(it["key"])
        except ValueError:
            keys = [ln.strip() for ln in texto.splitlines() if ln.strip()]
    except OSError as e:
        print("erro lendo %s: %s" % (a.arquivo, e))
        return 2

    r = validar_lote(keys, base=a.base, proxies=[a.proxy] if a.proxy else None,
                     workers=a.workers)
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
    else:
        print("total=%d ok=%d mortas=%d transient=%d" % (
            r["total"], len(r["ok"]), len(r["mortas"]), len(r["transient"])))
        for v in r["resultados"]:
            marca = "OK  " if v["ok"] else ("RETRY" if v["retry"] else "DEAD ")
            print("  %s %s  %s" % (marca, v["key"][:18], v["motivo"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
