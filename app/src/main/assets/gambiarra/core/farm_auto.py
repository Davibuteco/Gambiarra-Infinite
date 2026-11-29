"""farm_auto.py - cadastro automatico de key, por adapter.

Quem entra automatico:
    nightrouter  -> farmer.py (register/login/create_key), funciona hoje
    <config>     -> qualquer gateway descrito em dados/provedores_farm.json

Quem NAO entra automatico e por que (checado ao vivo):
    beaver       -> turnstile + proof-of-work "hashwx" (wasm proprio).
                    O app resolve via WebView (BeaverActivity): o JS do site
                    faz o pow, e a key sai do localStorage. Depois que a key
                    existe, BeaverAdapter.trocar() cria novas keys sem captcha.
    groq/cerebras/openrouter/... -> site com login social ou captcha.
                    Abre o link, cola a key, a rotacao roda.

Formato de provedores_farm.json:
{
  "meugateway": {
    "registro_url": "https://x/api/register",
    "login_url": "https://x/api/login",
    "key_url": "https://x/api/keys",
    "payload_registro": {"username": "{user}", "email": "{email}", "password": "{pass}"},
    "payload_login": {"username": "{user}", "password": "{pass}"},
    "payload_key": {"name": "gambiarra"},
    "key_campo": "key",
    "token_campo": "token"
  }
}
"""
from __future__ import annotations

import json
import os
import secrets
import string
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(HERE), "dados")
CONF = os.path.join(DATA_DIR, "provedores_farm.json")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
ALNUM = string.ascii_lowercase + string.digits


def _user():
    return "gmb" + "".join(secrets.choice(ALNUM) for _ in range(10))


def _pass():
    return "G" + "".join(secrets.choice(string.ascii_letters + string.digits)
                         for _ in range(13)) + "9"


def _email(user):
    dominios = ("bwingmedia.com", "mailinator.com", "tempmail.plus")
    return "%s@%s" % (user + "".join(secrets.choice(ALNUM) for _ in range(4)),
                      secrets.choice(dominios))


def _post(url, payload, headers=None, timeout=25):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", UA)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, "%s: %s" % (type(e).__name__, e)


def _json(texto):
    try:
        return json.loads(texto)
    except ValueError:
        return None


class Adapter:
    nome = "?"
    tipo = "auto"

    def farmar(self):
        """Devolve (registro, erro). registro = {provedor, key, ...}"""
        raise NotImplementedError

    def trocar(self, key_atual):
        """Opcional: cria uma key nova a partir de uma key valida."""
        return "", "este provedor nao troca key"


class NightRouterAdapter(Adapter):
    """Reaproveita farmer.py: cadastro + login + key, com retry de rede."""

    nome = "nightrouter"

    def farmar(self):
        try:
            import farmer
        except Exception as e:
            return None, "farmer indisponivel: %s" % type(e).__name__
        rec, err = farmer.harvest_one(1, retries=3)
        if rec:
            return {"provedor": "nightrouter", "key": rec["key"],
                    "user": rec.get("user", ""), "email": rec.get("email", ""),
                    "at": rec.get("at") or time.strftime("%Y-%m-%d %H:%M:%S")}, ""
        return None, err or "falhou"


class BeaverAdapter(Adapter):
    """BeaverNet: cadastro precisa de navegador; troca de key e via API."""

    nome = "beaver"

    def farmar(self):
        return None, ("beaver exige turnstile + pow no cadastro: abra o "
                      "BeaverNet no app (botao Cadastrar) e a key entra sozinha")

    def trocar(self, key_atual):
        try:
            import beaver
        except Exception as e:
            return "", "beaver.py ausente: %s" % type(e).__name__
        ok, detalhe = beaver.verificar(key_atual)
        if not ok:
            return "", "key atual invalida (%s)" % detalhe
        nova, err = beaver.nova_key(key_atual)
        if not nova:
            return "", err
        return nova, ""


class ConfigAdapter(Adapter):
    """Adapter generico dirigido por provedores_farm.json."""

    def __init__(self, nome, conf):
        self.nome = nome
        self.conf = conf

    def _fill(self, tpl, vals):
        saida = {}
        for k, v in (tpl or {}).items():
            saida[k] = v.format(**vals) if isinstance(v, str) else v
        return saida

    def farmar(self):
        c = self.conf
        u = _user()
        vals = {"user": u, "pass": _pass(), "email": _email(u)}
        st, body = _post(c["registro_url"],
                         self._fill(c.get("payload_registro", {}), vals))
        if st not in (200, 201, 204):
            return None, "registro: HTTP %s %s" % (st, body[:120])
        token = ""
        d = _json(body) or {}
        campo_tok = c.get("token_campo", "token")
        token = (d.get(campo_tok) or d.get("access_token") or
                 (d.get("data") or {}).get(campo_tok) or "")
        if c.get("login_url"):
            st, body = _post(c["login_url"],
                             self._fill(c.get("payload_login", {}), vals))
            if st not in (200, 201):
                return None, "login: HTTP %s %s" % (st, body[:120])
            d = _json(body) or {}
            token = (d.get(campo_tok) or d.get("access_token") or
                     (d.get("data") or {}).get(campo_tok) or token)
        headers = {"Authorization": "Bearer " + token} if token else {}
        st, body = _post(c["key_url"],
                         self._fill(c.get("payload_key", {}), vals), headers)
        if st not in (200, 201):
            return None, "key: HTTP %s %s" % (st, body[:120])
        d = _json(body)
        if d is None:
            return None, "key: resposta nao-JSON"
        campo = c.get("key_campo", "key")
        key = d.get(campo) or ""
        if not key and isinstance(d.get("data"), dict):
            key = d["data"].get(campo) or ""
        if not key and isinstance(d.get("data"), str):
            key = d["data"]
        if not key:
            return None, "key ausente na resposta"
        key = str(key)
        if not key.startswith("sk-") and self.nome == "nightrouter":
            key = "sk-" + key
        return {"provedor": self.nome, "key": key, "user": vals["user"],
                "email": vals["email"],
                "at": time.strftime("%Y-%m-%d %H:%M:%S")}, ""


def _configs():
    try:
        with open(CONF, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


_REGISTRO = {
    "nightrouter": NightRouterAdapter,
    "beaver": BeaverAdapter,
}


def adapter_para(provedor):
    prov = (provedor or "").strip().lower()
    if prov in _REGISTRO:
        return _REGISTRO[prov]()
    cfg = _configs().get(prov)
    if cfg and cfg.get("registro_url") and cfg.get("key_url"):
        return ConfigAdapter(prov, cfg)
    return None


def auto_disponiveis():
    """Provedores com adapter real (sem navegador)."""
    nomes = ["nightrouter"]
    for nome, cfg in _configs().items():
        if cfg.get("registro_url") and cfg.get("key_url"):
            nomes.append(nome)
    return nomes


def farmar(provedor):
    ad = adapter_para(provedor)
    if ad is None:
        return None, ("sem adapter para '%s' — cadastro manual; abra o link, "
                      "cole a key, e a rotacao cuida do resto" % provedor)
    return ad.farmar()


def trocar_key(provedor, key_atual):
    """Cria uma key nova usando a atual (quando o provedor permite)."""
    ad = adapter_para(provedor)
    if ad is None:
        return "", "sem adapter"
    return ad.trocar(key_atual)


def farmar_lote(provedor, quantos=1, salvar=True):
    bons, erros = [], []
    for _ in range(max(1, int(quantos))):
        rec, err = farmar(provedor)
        if rec:
            bons.append(rec)
            if salvar:
                salvar_key(rec["provedor"], rec["key"], rec.get("user", ""),
                           rec.get("email", ""))
        else:
            erros.append(err)
        if err and "sem adapter" in err:
            break
    return bons, erros


def salvar_key(provedor, key, user="", email=""):
    """Guarda a key no keys.json do app (formato do KeyStore)."""
    try:
        import farmer
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, "keys.json")
        store = farmer.KeyStore(path)
        store.add({"user": user or provedor, "pass": "", "email": email,
                   "name": "gambiarraapi", "key": key, "group": "",
                   "attempt": 1, "proxy": provedor,
                   "at": time.strftime("%Y-%m-%d %H:%M:%S")})
        return True
    except Exception:
        return False


if __name__ == "__main__":
    print("auto:", auto_disponiveis())
    print("configs:", list(_configs()))
