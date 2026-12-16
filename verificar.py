"""Teste de conexão: encontra o Profit, tira prints e confere a calibração.
   python verificar.py           -> teste completo com prints
   python verificar.py --rapido  -> só status, em JSON (usado pelo app)"""
import json
import sys

import profit_core as core


def rapido():
    out = {"profit": None, "erro": None, "paineis": []}
    try:
        pf = core.Profit()
        out["paineis"] = list(pf.cfg.get("paineis", {}))
        out["profit"] = pf.janela().title
    except Exception as e:
        out["erro"] = str(e)
    print(json.dumps(out, ensure_ascii=False))


def completo():
    pf = core.Profit()
    try:
        j = pf.janela()
    except Exception as e:
        print(f"PROBLEMA: {e}")
        return
    print(f"OK: Profit encontrado: '{j.title}' ({j.width}x{j.height})")
    arq = core.salvar_captura(pf.capturar_tela(), "TESTE", "tela_inteira")
    print(f"OK: print da tela salvo em {arq}")
    paineis = pf.cfg.get("paineis", {})
    if not paineis:
        print("ATENÇÃO: nenhum painel calibrado ainda. Clique em Calibrar.")
        return
    ruins = []
    for nome in paineis:
        try:
            a = core.salvar_captura(pf.capturar_painel(nome), "TESTE", nome)
            print(f"OK: {nome} -> {a.name}")
        except Exception as e:
            ruins.append(nome)
            print(f"PROBLEMA: {nome} -> {e}")
    print("Prints salvos na pasta diario\\capturas.")
    if ruins:
        print("Recalibre: " + ", ".join(ruins))


if __name__ == "__main__":
    rapido() if "--rapido" in sys.argv else completo()
