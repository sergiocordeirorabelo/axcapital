"""
Registra o conector do Profit no app Claude para desktop (Windows).
Mantém os outros conectores que já existirem e guarda um backup (.bak).
"""
import json
import os
import shutil
import sys
from pathlib import Path

SERVIDOR = str(Path(__file__).resolve().parent / "servidor_mcp.py")
ENTRADA = {"command": sys.executable, "args": [SERVIDOR]}


def alvos():
    lista = []
    appdata, local = os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")
    if appdata:
        lista.append(Path(appdata) / "Claude" / "claude_desktop_config.json")
    if local:  # versão instalada pela Microsoft Store
        for p in (Path(local) / "Packages").glob("Claude_*"):
            lista.append(p / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json")
    existentes = [a for a in lista if a.parent.exists()]
    return existentes or lista[:1]


def main():
    destinos = alvos()
    if not destinos:
        print("Não encontrei a pasta do app Claude. Instale o app Claude para desktop e rode de novo.")
        sys.exit(1)
    for arq in destinos:
        arq.parent.mkdir(parents=True, exist_ok=True)
        cfg = {}
        if arq.exists():
            shutil.copy(arq, arq.with_name(arq.name + ".bak"))
            try:
                cfg = json.loads(arq.read_text(encoding="utf-8") or "{}")
            except json.JSONDecodeError:
                print(f"Aviso: {arq} estava ilegível; backup salvo, criando um novo.")
                cfg = {}
        cfg.setdefault("mcpServers", {})["profit"] = ENTRADA
        arq.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"OK: conector 'profit' registrado em {arq}")


if __name__ == "__main__":
    main()
