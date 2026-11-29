"""rotacao_infinita.py - motor de rotacao de keys com failover de provedor.

Objetivo: fingir que o pool e "infinito". Quando a cota de uma key acaba,
ela sai da fila; a proxima (do mesmo provedor) entra. Quando TODAS as keys
de um provedor acabam, o motor pula para o proximo provedor com key viva.
Keys mortas voltam sozinhas depois de um TTL (a cota costuma renovar).

Estado em dados/rotacao_cota.json:
    {"dead": {"<provedor>": {"<key>": {"quando": ts, "motivo": "..."}}}}
"""
from __future__ import annotations

import json
import os
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(HERE), "dados")
ARQ = os.path.join(DATA_DIR, "rotacao_cota.json")
TTL_PADRAO = 15 * 60      # 15 min: tempo tipico de renovar cota gratis

_lock = threading.Lock()


def _ler():
    try:
        with open(ARQ, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {"dead": {}}
    except (OSError, ValueError):
        return {"dead": {}}


def _gravar(d):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = ARQ + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, ensure_ascii=False)
        os.replace(tmp, ARQ)
    except OSError:
        pass


class Rotacao:
    def __init__(self, entradas, ttl=TTL_PADRAO):
        """entradas: [{"provedor": str, "key": str}, ...]"""
        self.entradas = [e for e in entradas if e.get("key")]
        self.ttl = ttl
        self._cursor = 0           # posicao na fila circular
        self._ultimo_provedor = None
        with _lock:
            self.dead = _ler().get("dead", {})

    # ------------------------------------------------------------- estado
    def _morta(self, prov, key):
        info = (self.dead.get(prov) or {}).get(key)
        if not info:
            return False
        ts = float(info.get("quando", 0))
        if time.time() - ts > self.ttl:
            # TTL vencido: revive na leitura
            try:
                del self.dead[prov][key]
            except KeyError:
                pass
            return False
        return True

    def _persistir(self):
        _gravar({"dead": self.dead})

    # -------------------------------------------------------------- acoes
    def marcar_morta(self, prov, key, motivo="cota"):
        with _lock:
            self.dead.setdefault(prov, {})[key] = {
                "quando": time.time(), "motivo": (motivo or "")[:120]}
            self._persistir()

    def marcar_viva(self, prov, key):
        with _lock:
            self.dead.get(prov, {}).pop(key, None)
            self._persistir()

    def reviver_todas(self):
        with _lock:
            self.dead = {}
            self._persistir()

    # ------------------------------------------------------------- escolha
    def vivos(self, provedor=None):
        saida = []
        for e in self.entradas:
            if provedor and e["provedor"] != provedor:
                continue
            if not self._morta(e["provedor"], e["key"]):
                saida.append(e)
        return saida

    def proxima(self, provedor=None, skip=()):
        """Proxima key viva. Se `provedor` dado, tenta ele primeiro; se nao
        sobrar nada nele, faz failover para os outros provedores.

        Devolve {"provedor","key"} ou None."""
        skip = set(skip)
        fila = self.entradas or []
        if not fila:
            return None
        n = len(fila)
        # 1) tenta dentro do provedor pedido, comecando do cursor
        candidatos = []
        if provedor:
            candidatos += [e for e in fila if e["provedor"] == provedor]
        # 2) depois todos (failover), sem repetir o pedido
        candidatos += [e for e in fila if e["provedor"] != provedor]
        # ordena a partir do cursor para distribuir o uso
        if n:
            base = self._cursor % n
            def rank(e):
                try:
                    return (fila.index(e) - base) % n
                except ValueError:
                    return n
            candidatos.sort(key=rank)
        for e in candidatos:
            if e["key"] in skip:
                continue
            if self._morta(e["provedor"], e["key"]):
                continue
            try:
                self._cursor = fila.index(e) + 1
            except ValueError:
                self._cursor += 1
            self._ultimo_provedor = e["provedor"]
            return dict(e)
        return None

    def ciclo(self, provedor=None, maximo=None):
        """Itera keys vivas ate esgotar (ou `maximo`). Nao marca nada; so lê."""
        vistos = set()
        for _ in range(maximo or len(self.entradas)):
            e = self.proxima(provedor=provedor, skip=vistos)
            if not e:
                break
            vistos.add(e["key"])
            yield e

    # -------------------------------------------------------------- resumo
    def resumo(self):
        por_prov = {}
        for e in self.entradas:
            p = e["provedor"]
            por_prov.setdefault(p, {"total": 0, "vivas": 0, "mortas": 0})
            por_prov[p]["total"] += 1
            if self._morta(p, e["key"]):
                por_prov[p]["mortas"] += 1
            else:
                por_prov[p]["vivas"] += 1
        return {"total": len(self.entradas),
                "vivas": sum(v["vivas"] for v in por_prov.values()),
                "por_provedor": por_prov}


# ---------------------------------------------------------------- fabrica
def construir_de_keyring():
    """Monta a rotacao a partir das keys que o app ja tem (keys.json +
    custom providers). Devolve None se nao houver key nenhuma."""
    entradas = []
    try:
        import keyring
        base, farm = keyring.reload(force=True)
        for k in base:
            entradas.append({"provedor": "base", "key": k})
        for k in farm:
            entradas.append({"provedor": "nightrouter", "key": k})
    except Exception:
        pass
    try:
        import providers
        nome = providers.nome_atual()
        if nome.startswith("custom:"):
            import keyring
            for k in keyring.reload(force=True)[0]:
                entradas.append({"provedor": nome, "key": k})
    except Exception:
        pass
    if not entradas:
        return None
    return Rotacao(entradas)


if __name__ == "__main__":
    r = construir_de_keyring()
    print(json.dumps(r.resumo() if r else {"total": 0}, indent=2))
