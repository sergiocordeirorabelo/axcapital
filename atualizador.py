"""
Atualização automática do Profit IA, como num app moderno.

O app consulta o arquivo versao.json publicado no GitHub. Se houver versão
nova, baixa, guarda um backup da versão atual e troca os arquivos.
NUNCA mexe na sua calibração (config.json), nas suas regras (regras.md),
na chave de API nem no diário.

   python atualizador.py              -> só verifica
   python atualizador.py --aplicar    -> baixa e instala
   python atualizador.py --voltar     -> volta para a versão anterior (backup)
"""
import hashlib
import io
import json
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
PROTEGIDOS = {"config.json", "chave_api.txt", "regras.md", "diario", ".backup", "__pycache__"}


def info_local() -> dict:
    arq = BASE / "versao.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {"versao": "0.0.0"}


def _fonte():
    f = info_local().get("fonte", {})
    return f.get("repo", "sergiocordeirorabelo/axcapital"), f.get("ramo", "profit-ia")


def _tupla(v: str):
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return (0,)


def _baixar(url: str, timeout=20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "ProfitIA-Atualizador", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def verificar():
    """Devolve o versao.json remoto se for mais novo; senão None."""
    repo, ramo = _fonte()
    remoto = json.loads(_baixar(f"https://raw.githubusercontent.com/{repo}/{ramo}/versao.json?t={int(time.time())}",
                                timeout=8))
    return remoto if _tupla(remoto.get("versao")) > _tupla(info_local().get("versao")) else None


def _hash(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def aplicar() -> str:
    repo, ramo = _fonte()
    atual = info_local().get("versao", "0.0.0")
    print(f"Baixando a versão nova de {repo} ({ramo})...")
    dados = _baixar(f"https://codeload.github.com/{repo}/zip/refs/heads/{ramo}", timeout=60)
    z = zipfile.ZipFile(io.BytesIO(dados))
    raiz = next((n.rsplit("ProfitIA.pyw", 1)[0] for n in z.namelist() if n.endswith("ProfitIA.pyw")), None)
    if raiz is None:
        raise RuntimeError("O pacote baixado não parece ser do Profit IA.")

    req_antes = _hash(BASE / "requirements.txt")
    backup = BASE / ".backup" / atual
    if backup.exists():
        shutil.rmtree(backup)
    backup.mkdir(parents=True)
    for item in BASE.iterdir():
        if item.name not in PROTEGIDOS and item.is_file():
            shutil.copy2(item, backup / item.name)
    print(f"Backup da versão {atual} guardado.")

    trocados = 0
    for nome in z.namelist():
        if not nome.startswith(raiz) or nome.endswith("/"):
            continue
        rel = nome[len(raiz):]
        if not rel or rel.split("/")[0] in PROTEGIDOS:
            continue
        destino = BASE / rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(z.read(nome))
        trocados += 1
    nova = info_local().get("versao", "?")
    print(f"{trocados} arquivos atualizados.")

    if _hash(BASE / "requirements.txt") != req_antes:
        print("Instalando componentes novos...")
        py = Path(sys.executable).with_name("python.exe")
        py = str(py) if py.exists() else sys.executable
        subprocess.run([py, "-m", "pip", "install", "-q", "-r", str(BASE / "requirements.txt")], check=False)
    print(f"Pronto: Profit IA atualizado de {atual} para {nova}.")
    return nova


def voltar():
    pasta = BASE / ".backup"
    versoes = sorted(pasta.iterdir(), key=lambda p: p.stat().st_mtime) if pasta.exists() else []
    if not versoes:
        print("Não há versão anterior guardada.")
        return
    ultima = versoes[-1]
    for arq in ultima.iterdir():
        shutil.copy2(arq, BASE / arq.name)
    print(f"Voltou para a versão {ultima.name}.")


if __name__ == "__main__":
    if "--aplicar" in sys.argv:
        aplicar()
    elif "--voltar" in sys.argv:
        voltar()
    else:
        r = verificar()
        print(json.dumps(r, ensure_ascii=False) if r else "Você já está na versão mais recente.")
