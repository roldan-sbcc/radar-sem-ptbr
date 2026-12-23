#!/usr/bin/env python3
"""Consulta, na página pública de cada jogo no Gamalytic, se o Brasil está entre os 3 países com mais jogadores.

Usa só o que o site mostra a qualquer visitante sem login (o top 3). Volume baixo: cada jogo é
consultado de novo a cada 14 dias, com pausa entre consultas, e a rotina para se o site recusar.
Grava site/paises.json: {id: {"br": percentual, 0 se fora do top 3 ou null se não há dado, "em": data}}.
"""
import json, os, sys, time, urllib.error, urllib.request
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARQ = RAIZ / "site/paises.json"
VALIDADE, PAUSA = 14, 2
LIMITE = int(os.environ.get("LIMITE", "300"))


def main():
    jogos = [str(j["id"]) for j in json.loads((RAIZ / "site/dados.json").read_text(encoding="utf-8"))["lancados"]]
    antes = json.loads(ARQ.read_text()) if ARQ.exists() else {}
    dados = {i: antes[i] for i in jogos if i in antes}
    velho = (date.today() - timedelta(days=VALIDADE)).isoformat()
    fila = sorted((i for i in jogos if i not in dados or dados[i]["em"] <= velho), key=lambda i: dados.get(i, {}).get("em", ""))
    falhas = 0
    for i in fila[:LIMITE]:
        try:
            req = urllib.request.Request(f"https://gamalytic.com/api/game-details/{i}", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                paises = json.load(r)["data"].get("countryData")
            dados[i] = {"br": round(paises.get("br", 0), 1) if paises else None, "em": date.today().isoformat()}
            falhas = 0
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, AttributeError) as e:
            falhas += 1
            print(f"{i}: {e}", file=sys.stderr)
            if getattr(e, "code", 0) in (401, 403, 429) or falhas >= 5:
                print("O site recusou ou falhou seguidas vezes; paro por hoje.")
                break
        time.sleep(PAUSA)
    ARQ.write_text(json.dumps(dados, separators=(",", ":")))
    top = sum(bool(d["br"]) for d in dados.values())
    print(f"{len(dados)} de {len(jogos)} jogos com consulta; Brasil no top 3 em {top}.")


main()
