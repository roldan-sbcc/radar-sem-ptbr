#!/usr/bin/env python3
"""Coleta jogos da Steam, com e sem PT-BR (Gamalytic grátis + reconferência na Steam).

Uso: python3 coletar.py PASTA
  Lê, se existirem:  PASTA/exclusoes.json  {"empresas": [...]}
                     PASTA/historico.json  {"vistos": {appid: iso}, "ultima": iso}
  Grava em PASTA/saida: lancados.json, nao_lancados.json, historico.json, status.json
  Sai com 3 se o tempo acabou antes do fim: rode o mesmo comando de novo, ele continua.
"""
import json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ALVO = 250            # jogos com PT-BR e jogos sem PT-BR, em cada lista
TETO_CANDIDATOS = 600 # máximo de candidatos de cada tipo, por lista
ORCAMENTO = int(os.environ.get("ORCAMENTO", "540"))  # segundos por execução
PAUSA = 1.55          # a Steam limita a cerca de 200 consultas a cada 5 minutos
INICIO = time.time()
DESCARTADOS = []       # ids que o Gamalytic lista, mas a Steam mostra que não cabem na lista


def baixar(url, tentativas=4):
    for n in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            if n == tentativas - 1:
                raise RuntimeError(f"falha ao consultar {url.split('?')[0]}: {e}")
            time.sleep(35 if getattr(e, "code", 0) in (403, 429) else 4 * (n + 1))


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower() or (s or "").lower()
    return " " + re.sub(r"[^\w]+", " ", s).strip() + " "


def excluida(empresas, termos):
    nomes = [norm(e) for e in empresas]
    return any(t in n for t in termos for n in nomes)


def candidatos(status, ordem, extra, termos):
    achados = {True: [], False: []}  # tem PT-BR segundo o Gamalytic?
    for pagina in range(4):
        q = {"limit": 1000, "page": pagina, "release_status": status, "sort": ordem, "sort_mode": "desc",
             "fields": "steamId,name,copiesSold,languages,publisherClass,publishers,developers,"
                       "firstReleaseDate,price,reviewScore,genres,earlyAccess"} | extra
        res = baixar("https://api.gamalytic.com/steam-games/list?" + urllib.parse.urlencode(q))["result"]
        for i, g in enumerate(res):
            g["posicao"] = pagina * 1000 + i + 1
            if g.get("publisherClass") == "AAA":
                continue
            if excluida((g.get("publishers") or []) + (g.get("developers") or []), termos):
                continue
            achados["Portuguese - Brazil" in (g.get("languages") or [])].append(g)
        if min(map(len, achados.values())) >= TETO_CANDIDATOS or len(res) < 1000:
            break
    return [l[:TETO_CANDIDATOS] for l in achados.values()]


def steam(appid, cache_dir):
    arq = cache_dir / f"{appid}.json"
    if arq.exists() and time.time() - arq.stat().st_mtime < 6 * 3600:
        return json.loads(arq.read_text())
    if time.time() - INICIO > ORCAMENTO:
        print("Tempo esgotado; rode de novo para continuar.")
        sys.exit(3)
    d = (baixar(f"https://store.steampowered.com/api/appdetails?appids={appid}&l=english&cc=us") or {}).get(str(appid)) or {}
    time.sleep(PAUSA)
    x = d.get("data") or {}
    bruto = re.sub(r"<br>.*", "", x.get("supported_languages") or "", flags=re.S)
    info = {
        "ok": bool(d.get("success")), "tipo": x.get("type"), "nome": x.get("name"),
        "idiomas": [i.strip() for i in re.sub(r"<[^>]+>|\*", "", bruto).split(",") if i.strip()],
        "editora": x.get("publishers") or [], "dev": x.get("developers") or [],
        "em_breve": (x.get("release_date") or {}).get("coming_soon"),
        "data": (x.get("release_date") or {}).get("date") or "",
        "email": (x.get("support_info") or {}).get("email") or "",
        "site": x.get("website") or "",
        "capa": x.get("capsule_image") or x.get("header_image") or "",
        "adulto": bool({3, 4} & set((x.get("content_descriptors") or {}).get("ids") or [])),
    }
    arq.write_text(json.dumps(info))
    return info


def montar(grupos, lancado, cache_dir, termos):
    """Junta os grupos com e sem PT-BR; no fim, corta cada um em ALVO pela ordem do ranking."""
    linhas, sem_resposta = [], 0
    for lista in grupos:
        achadas, falhas = conferir(lista, lancado, cache_dir, termos)
        linhas += achadas
        sem_resposta += falhas
    linhas.sort(key=lambda l: -(l["copias"] or 0) if lancado else l["posicao"])
    conta, saida = {True: 0, False: 0}, []
    for l in linhas:
        conta[l["ptbr"]] += 1
        if conta[l["ptbr"]] <= ALVO:
            saida.append(l)
    return saida, sem_resposta


def conferir(lista, lancado, cache_dir, termos):
    linhas, sem_resposta = [], 0
    for g in lista:
        if len(linhas) >= ALVO:
            break
        s = steam(g["steamId"], cache_dir)
        if not s["ok"]:
            sem_resposta += 1
            DESCARTADOS.append(g["steamId"])
            continue
        # A Steam manda: idioma, tipo e situação de lançamento vêm dela.
        if s["tipo"] != "game" or not s["idiomas"] or bool(s["em_breve"]) == lancado:
            DESCARTADOS.append(g["steamId"])
            continue
        if excluida(s["editora"] + s["dev"], termos):
            continue
        l = {"id": g["steamId"], "nome": s["nome"] or g["name"], "editora": s["editora"] or g.get("publishers") or [],
             "dev": s["dev"], "porte": g.get("publisherClass") or "", "generos": g.get("genres") or [],
             "idiomas": s["idiomas"], "email": s["email"], "site": s["site"], "capa": s["capa"], "adulto": s["adulto"],
             "ptbr": "Portuguese - Brazil" in s["idiomas"]}
        if lancado:
            ms = g.get("firstReleaseDate")
            l |= {"copias": g.get("copiesSold"), "preco": g.get("price"), "nota": g.get("reviewScore"),
                  "ea": bool(g.get("earlyAccess")),
                  "data": datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d") if ms else ""}
        else:
            l |= {"posicao": g["posicao"], "data": s["data"]}
        linhas.append(l)
    return linhas, sem_resposta


def ler(p, padrao):
    return json.loads(p.read_text()) if p.exists() else padrao


def main():
    pasta = Path(sys.argv[1])
    saida, cache = pasta / "saida", pasta / "cache"
    saida.mkdir(parents=True, exist_ok=True)
    cache.mkdir(exist_ok=True)
    termos = [t for t in map(norm, ler(pasta / "exclusoes.json", {}).get("empresas", [])) if t.strip()]
    hist = ler(pasta / "historico.json", {})
    vistos, primeira = dict(hist.get("vistos", {})), not hist.get("ultima")
    agora = datetime.now(timezone.utc)
    iso = agora.strftime("%Y-%m-%dT%H:%M:%SZ")
    corte = int((agora - timedelta(days=183)).timestamp() * 1000)

    lanc, f1 = montar(candidatos("released", "copiesSold", {"first_release_date_min": corte}, termos), True, cache, termos)
    nao, f2 = montar(candidatos("unreleased", "wishlists", {}, termos), False, cache, termos)
    if len(lanc) < 20 or len(nao) < 20:
        sys.exit(f"Resultado pequeno demais ({len(lanc)} e {len(nao)} jogos, {f1 + f2} sem resposta da Steam); nada gravado.")

    novos = 0
    for l in lanc + nao:
        k = str(l["id"])
        l["novo"] = not primeira and k not in vistos
        novos += l["novo"]
        l["desde"] = vistos.setdefault(k, iso)
    def gravar(nome, obj):
        (saida / nome).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
    gravar("lancados.json", {"jogos": lanc, "em": iso})
    gravar("nao_lancados.json", {"jogos": nao, "em": iso})
    gravar("historico.json", {"vistos": vistos, "ultima": iso})
    gravar("status.json", {"estado": "ok", "em": iso, "anterior": hist.get("ultima") or "", "novos": novos,
                           "lancados": len(lanc), "naoLancados": len(nao), "semResposta": f1 + f2, "descartados": DESCARTADOS})
    print(f"OK: {len(lanc)} lançados, {len(nao)} não lançados, {novos} novos, {f1 + f2} sem resposta da Steam.")


main()
