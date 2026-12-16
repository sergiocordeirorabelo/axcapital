"""Chave de API (só para os modos automáticos: scanner, teste pela tela e conferência).
A chave fica no arquivo chave_api.txt desta pasta (salvo pelo app, em Configurações)."""
import os
import sys
from pathlib import Path

ARQ = Path(__file__).resolve().parent / "chave_api.txt"

MSG = """
------------------------------------------------------------------
Esta função roda SOZINHA e por isso precisa de uma chave de API
(cobrada à parte da assinatura do Claude).

Sem chave, faça o mesmo pelo app Claude para desktop, com o conector:
  "Usa o conector do Profit: lê minhas regras e analisa IRBR3."

Para ligar: abra o app Profit IA -> Configurações -> Chave de API.
------------------------------------------------------------------
"""


def carregar_chave() -> str:
    if not os.environ.get("ANTHROPIC_API_KEY") and ARQ.exists():
        k = ARQ.read_text(encoding="utf-8").strip()
        if k:
            os.environ["ANTHROPIC_API_KEY"] = k
    return os.environ.get("ANTHROPIC_API_KEY", "")


def salvar_chave(k: str) -> None:
    ARQ.write_text(k.strip(), encoding="utf-8")
    os.environ["ANTHROPIC_API_KEY"] = k.strip()


def exigir_chave():
    if not carregar_chave():
        print(MSG)
        sys.exit(1)
