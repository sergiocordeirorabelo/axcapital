"""Extensão Profit IA: liga o servidor do projeto que está no computador do usuário."""
import os
import runpy
import sys
from pathlib import Path

PROJETO = Path(os.environ.get("PROFIT_IA_PASTA") or (Path.home() / "Downloads" / "profit-ia" / "profit-ia"))
SERVIDOR = PROJETO / "servidor_mcp.py"

if not SERVIDOR.exists():
    sys.stderr.write(f"Profit IA: não achei {SERVIDOR}. Ajuste a pasta do projeto nas opções da extensão.\n")
    sys.exit(1)

os.chdir(PROJETO)
sys.path.insert(0, str(PROJETO))
runpy.run_path(str(SERVIDOR), run_name="__main__")
