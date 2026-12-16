"""
Diagnóstico + correção do conector Profit no app Claude (Windows, inclusive versão Microsoft Store).

  py -3 diagnostico_conector.py            -> só diagnostica
  py -3 diagnostico_conector.py --corrigir -> registra o conector em todos os lugares certos e diagnostica

O resultado fica em diagnostico_conector.txt (nesta pasta). Chaves e segredos de outros conectores
nunca são gravados no relatório.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

PASTA = Path(__file__).resolve().parent
SERVIDOR = PASTA / "servidor_mcp.py"
RELATORIO = PASTA / "diagnostico_conector.txt"
linhas = []


def log(txt=""):
    print(txt)
    linhas.append(str(txt))


def pastas_claude():
    """Todas as pastas onde o app Claude pode ler a configuração."""
    res = []
    appdata, local = os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")
    if appdata:
        res.append(("normal", Path(appdata) / "Claude"))
    if local:
        for p in sorted((Path(local) / "Packages").glob("Claude_*")):
            res.append((f"Store ({p.name})", p / "LocalCache" / "Roaming" / "Claude"))
    return res


def python_bom():
    """Python de verdade (não o atalho da Store), com o pacote mcp instalado."""
    candidatos = []
    local = os.environ.get("LOCALAPPDATA", "")
    for v in ("313", "312", "311", "310", "314"):
        candidatos.append(Path(local) / "Programs" / "Python" / f"Python{v}" / "python.exe")
    candidatos.append(Path(sys.executable).with_name("python.exe"))
    for c in candidatos:
        if c.exists() and "WindowsApps" not in str(c) and tem_mcp(c):
            return c
    return None


def tem_mcp(py):
    try:
        r = subprocess.run([str(py), "-c", "import mcp, pyautogui, mss; print('ok')"],
                           capture_output=True, text=True, timeout=60)
        return r.returncode == 0 and "ok" in r.stdout
    except Exception:
        return False


def corrigir():
    log("== CORREÇÃO ==")
    py = python_bom()
    if not py:
        log("PROBLEMA: não achei um Python com os componentes instalados. Rode INSTALAR.bat antes.")
        return
    entrada = {"command": str(py), "args": [str(SERVIDOR)]}
    for tipo, pasta in pastas_claude():
        if tipo.startswith("Store") and not pasta.parent.parent.exists():
            continue
        pasta.mkdir(parents=True, exist_ok=True)
        arq = pasta / "claude_desktop_config.json"
        cfg = {}
        if arq.exists():
            shutil.copy(arq, arq.with_name(f"claude_desktop_config.json.bak-{datetime.now():%Y%m%d%H%M%S}"))
            try:
                cfg = json.loads(arq.read_text(encoding="utf-8-sig") or "{}")
            except json.JSONDecodeError as e:
                log(f"Aviso: {arq} estava com JSON quebrado ({e}); backup salvo, recriando.")
                cfg = {}
        cfg.setdefault("mcpServers", {})["profit"] = entrada
        arq.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        log(f"OK: conector 'profit' gravado em [{tipo}] {arq}")
    log()


def ler_config(arq):
    try:
        return json.loads(arq.read_text(encoding="utf-8-sig") or "{}"), None
    except Exception as e:
        return None, str(e)


def testar_servidor(cmd, args):
    """Sobe o servidor como o Claude faz e pede a lista de ferramentas."""
    try:
        p = subprocess.Popen([cmd] + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=str(PASTA))
    except Exception as e:
        return f"NÃO ABRIU: {e}"
    saida, erros = [], []
    threading.Thread(target=lambda: [saida.append(l) for l in p.stdout], daemon=True).start()
    threading.Thread(target=lambda: [erros.append(l) for l in p.stderr], daemon=True).start()

    def enviar(o):
        p.stdin.write(json.dumps(o) + "\n")
        p.stdin.flush()

    try:
        enviar({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "diagnostico", "version": "1"}}})
        fim = time.time() + 25
        while time.time() < fim and not any('"id":1' in l.replace(" ", "") for l in saida):
            time.sleep(0.2)
        if not saida:
            p.kill()
            return "NÃO RESPONDEU em 25 s. Erro do servidor:\n" + "".join(erros[-25:])
        enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})
        enviar({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        fim = time.time() + 15
        while time.time() < fim and not any('"id":2' in l.replace(" ", "") for l in saida):
            time.sleep(0.2)
        for l in saida:
            if '"id":2' in l.replace(" ", ""):
                nomes = [t["name"] for t in json.loads(l)["result"]["tools"]]
                return f"OK: respondeu com {len(nomes)} ferramentas ({', '.join(nomes[:6])}...)"
        return "Iniciou mas não listou ferramentas. Erro:\n" + "".join(erros[-25:])
    except Exception as e:
        return f"FALHOU: {e}\n" + "".join(erros[-25:])
    finally:
        try:
            p.kill()
        except Exception:
            pass


def diagnosticar():
    log("== DIAGNÓSTICO ==")
    log(f"Data: {datetime.now():%d/%m/%Y %H:%M:%S}")
    log(f"Pasta do projeto: {PASTA}")
    log(f"servidor_mcp.py existe: {SERVIDOR.exists()}")
    log()
    testado = set()
    for tipo, pasta in pastas_claude():
        arq = pasta / "claude_desktop_config.json"
        log(f"-- [{tipo}] {arq}")
        log(f"   pasta existe: {pasta.exists()} | arquivo existe: {arq.exists()}")
        if arq.exists():
            cfg, erro = ler_config(arq)
            if erro:
                log(f"   PROBLEMA: JSON inválido -> {erro}")
            else:
                servs = (cfg or {}).get("mcpServers", {})
                log(f"   conectores registrados: {', '.join(servs) or '(nenhum)'}")
                prof = servs.get("profit")
                if prof:
                    cmd, args = prof.get("command", ""), prof.get("args", [])
                    log(f"   profit.command: {cmd}  (existe: {Path(cmd).exists()})")
                    log(f"   profit.args: {args}")
                    if "WindowsApps" in cmd:
                        log("   ATENÇÃO: command aponta para o atalho da Store do Python; troque por python.exe real.")
                    chave = (cmd, tuple(args))
                    if chave not in testado:
                        testado.add(chave)
                        log("   Teste do servidor: " + testar_servidor(cmd, list(args)))
                else:
                    log("   PROBLEMA: 'profit' NÃO está registrado aqui.")
        logs = pasta / "logs"
        for nome in ("mcp-server-profit.log", "mcp.log"):
            f = logs / nome
            if f.exists():
                txt = f.read_text(encoding="utf-8", errors="replace").splitlines()
                rel = [l for l in txt if nome != "mcp.log" or "profit" in l.lower()][-20:]
                log(f"   Últimas linhas de {nome}:")
                for l in rel:
                    log("     " + l[:300])
        log()
    log("Fim. Depois de corrigir: feche o Claude POR COMPLETO (ícone perto do relógio > Sair) e abra de novo.")


if __name__ == "__main__":
    try:
        if "--corrigir" in sys.argv:
            corrigir()
        diagnosticar()
    except Exception as e:
        log(f"ERRO inesperado: {e!r}")
    RELATORIO.write_text("\n".join(linhas), encoding="utf-8")
    print(f"\nRelatório salvo em {RELATORIO}")
