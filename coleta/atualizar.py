#!/usr/bin/env python3
"""Atualização diária: roda a coleta e grava os dados do site.

FORCAR=1 ignora a trava que evita duas coletas seguidas.
"""
import json, os, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS, HIST = RAIZ / "site/dados.json", RAIZ / "historico.json"


def gravar(arq, obj):
    arq.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main():
    hist = json.loads(HIST.read_text(encoding="utf-8")) if HIST.exists() else {}
    if hist.get("ultima") and os.environ.get("FORCAR") != "1" and DADOS.exists():
        horas = (datetime.now(timezone.utc) - datetime.fromisoformat(hist["ultima"].replace("Z", "+00:00"))).total_seconds() / 3600
        if horas < 10:
            print(f"Já atualizado há {horas:.1f} h; nada a fazer.")
            return
    empresas = [l.strip() for l in (RAIZ / "exclusoes.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
    with tempfile.TemporaryDirectory() as t:
        t = Path(os.environ.get("PASTA_TESTE") or t)
        gravar(t / "exclusoes.json", {"empresas": empresas})
        if hist:
            gravar(t / "historico.json", hist)
        subprocess.run([sys.executable, str(RAIZ / "coleta/coletar.py"), str(t)], check=True,
                       env=os.environ | {"ORCAMENTO": os.environ.get("ORCAMENTO", "2400")})
        ler = lambda n: json.loads((t / "saida" / n).read_text(encoding="utf-8"))
        novo_hist = ler("historico.json")
        # Jogos vistos na primeira coleta são o ponto de partida e nunca aparecem como novos.
        novo_hist["base"] = hist.get("base") or hist.get("ultima") or novo_hist["ultima"]
        pacote = {"lancados": ler("lancados.json")["jogos"], "nao": ler("nao_lancados.json")["jogos"],
                  "em": novo_hist["ultima"], "descartados": ler("status.json")["descartados"], "base": novo_hist["base"], "empresas": empresas}
    gravar(DADOS, pacote)
    gravar(HIST, novo_hist)


main()
