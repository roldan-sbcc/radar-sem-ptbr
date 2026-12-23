#!/usr/bin/env python3
"""Guarda o endereço das capas dos jogos que o botão "Carregar mais 50" pode trazer.

O Gamalytic não informa a capa, e o endereço dela na Steam tem um código que não dá para adivinhar.
Esta rotina consulta as mesmas listas que o app consulta e pede as capas à Steam em lotes.
Grava site/capas.json: {id: final do endereço, depois de .../apps/ID/}.
"""
import json, sys, time, urllib.parse, urllib.request
from pathlib import Path

ARQ = Path(__file__).resolve().parent.parent / "site/capas.json"
PAGINAS, LOTE = 2, 100


def le(url, **q):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def lista(situacao, ordem, pagina, **q):
    x = le("https://api.gamalytic.com/steam-games/list", limit=1000, page=pagina, release_status=situacao, sort=ordem,
           sort_mode="desc", fields="steamId,publisherClass", **q)
    return [g["steamId"] for g in x["result"] if g.get("publisherClass") != "AAA"]


def main():
    ids, desde = {}, int((time.time() - 183 * 86400) * 1000)
    for p in range(PAGINAS):
        ids.update(dict.fromkeys(lista("released", "copiesSold", p, first_release_date_min=desde)))
        time.sleep(3)
        ids.update(dict.fromkeys(lista("unreleased", "wishlists", p)))
        time.sleep(3)
    ids = list(ids)
    antes = json.loads(ARQ.read_text()) if ARQ.exists() else {}
    capas = {str(i): antes[str(i)] for i in ids if str(i) in antes}
    achadas = 0
    for n in range(0, len(ids), LOTE):
        pedido = {"ids": [{"appid": i} for i in ids[n:n + LOTE]], "context": {"language": "english", "country_code": "US"},
                  "data_request": {"include_assets": True}}
        try:
            itens = le("https://api.steampowered.com/IStoreBrowseService/GetItems/v1/", input_json=json.dumps(pedido, separators=(",", ":")))
        except (OSError, ValueError) as e:
            print(f"Lote {n}: {e}", file=sys.stderr)
            time.sleep(10)
            continue
        for j in itens.get("response", {}).get("store_items", []):
            a = j.get("assets") or {}
            nome = a.get("small_capsule") or a.get("header")
            caminho = a.get("asset_url_format", "").replace("${FILENAME}", nome or "")
            inicio = f"steam/apps/{j.get('appid')}/"
            if nome and caminho.startswith(inicio):
                capas[str(j["appid"])] = caminho[len(inicio):]
                achadas += 1
        time.sleep(1)
    ARQ.write_text(json.dumps(capas, separators=(",", ":")))
    print(f"{len(ids)} jogos; {achadas} capas recebidas agora; {len(capas)} guardadas.")
    if not achadas:
        sys.exit("Nenhuma capa recebida.")


main()
