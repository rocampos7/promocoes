"""Coleta, no seu computador, as lojas marcadas "local" no sites.txt e envia ao GitHub.

Algumas lojas (hoje, a Patagonia) mostram uma página de "manutenção" para acessos vindos
de servidores de nuvem, como o GitHub. Daqui, elas são visitadas pela sua própria conexão,
uma vez por dia, como você faria no navegador. Nada é disfarçado: se a loja mostrar um
desafio anti-robô, a coleta fica como "bloqueado" e é só isso.

    python coletar_no_computador.py

Passos: baixa as novidades do GitHub, coleta, grava data/AAAA-MM-DD.json (juntando com o
que o GitHub já coletou no dia) e envia. O GitHub republica o site em seguida.
Um registro de cada execução fica em coleta-local.log.
"""
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
LOG = HERE / "coleta-local.log"


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def sh(*cmd, check=True):
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    if out:
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(out + "\n")
    if check and r.returncode:
        raise SystemExit(f"falhou: {' '.join(cmd)}\n{out}")
    return r


def main():
    os.chdir(HERE)
    log("início")
    sh("git", "pull", "--rebase", "--autostash", "origin", "main")
    code = sh(sys.executable, "run.py", "--local", check=False).returncode
    log(f"coleta terminou (código {code}: 0 = ok, 2 = com aviso, 1 = nada funcionou)")
    sh("git", "add", "data/")
    if sh("git", "diff", "--cached", "--quiet", check=False).returncode:
        today = dt.datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
        sh("git", "commit", "-m", f"Promoções de {today} (coleta no computador)")
        sh("git", "pull", "--rebase", "-X", "theirs", "origin", "main")
        sh("git", "push", "origin", "HEAD:main")
        log("enviado ao GitHub; o site é republicado em 1–2 minutos")
    else:
        log("nada novo para enviar")
    return code


if __name__ == "__main__":
    sys.exit(main())
