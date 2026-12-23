#!/usr/bin/env python3
"""Atualização diária: decifra o histórico, coleta e grava os dados cifrados com a senha.

A senha vem da variável SENHA. Nada é gravado sem cifra dentro do repositório.
FORCAR=1 ignora a trava que evita duas coletas seguidas.
"""
import base64, json, os, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

RAIZ = Path(__file__).resolve().parent.parent
DADOS, HIST = RAIZ / "site/dados.json", RAIZ / "historico.json"
ITER = 600_000
b64, un64 = lambda b: base64.b64encode(b).decode(), base64.b64decode


def chave(senha, salt):
    return PBKDF2HMAC(hashes.SHA256(), 32, salt, ITER).derive(senha.encode())


def cifrar(k, salt, obj):
    iv = os.urandom(12)
    txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    return json.dumps({"v": 1, "iter": ITER, "salt": b64(salt), "iv": b64(iv), "dados": b64(AESGCM(k).encrypt(iv, txt, None))})


def decifrar(k, env):
    return json.loads(AESGCM(k).decrypt(un64(env["iv"]), un64(env["dados"]), None))


def main():
    senha = os.environ.get("SENHA", "").strip()
    if len(senha) < 16:
        sys.exit("Cadastre o segredo SENHA com pelo menos 16 caracteres.")
    env = json.loads(HIST.read_text()) if HIST.exists() else None
    salt = un64(env["salt"]) if env else os.urandom(16)
    k = chave(senha, salt)
    hist = {}
    if env:
        try:
            hist = decifrar(k, env)
        except InvalidTag:
            sys.exit("A SENHA mudou e não abre o histórico. Volte à senha anterior ou apague historico.json para recomeçar.")
    if hist.get("ultima") and os.environ.get("FORCAR") != "1" and DADOS.exists():
        horas = (datetime.now(timezone.utc) - datetime.fromisoformat(hist["ultima"].replace("Z", "+00:00"))).total_seconds() / 3600
        if horas < 10:
            print(f"Já atualizado há {horas:.1f} h; nada a fazer.")
            return
    empresas = [l.strip() for l in (RAIZ / "exclusoes.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
    with tempfile.TemporaryDirectory() as t:
        t = Path(os.environ.get("PASTA_TESTE") or t)
        (t / "exclusoes.json").write_text(json.dumps({"empresas": empresas}))
        if hist:
            (t / "historico.json").write_text(json.dumps(hist))
        subprocess.run([sys.executable, str(RAIZ / "coleta/coletar.py"), str(t)], check=True,
                       env=os.environ | {"ORCAMENTO": os.environ.get("ORCAMENTO", "2400")})
        ler = lambda n: json.loads((t / "saida" / n).read_text())
        novo_hist, status = ler("historico.json"), ler("status.json")
        novo_hist["base"] = hist.get("base") or hist.get("ultima") or novo_hist["ultima"]
        pacote = {"lancados": ler("lancados.json")["jogos"], "nao": ler("nao_lancados.json")["jogos"],
                  "em": status["em"], "base": novo_hist["base"], "empresas": empresas}
    DADOS.write_text(cifrar(k, salt, pacote))
    HIST.write_text(cifrar(k, salt, novo_hist))


main()
