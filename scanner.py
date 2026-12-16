"""
Modo autônomo ("super máquina"): percorre a lista de ativos no Profit, lê os
painéis como um humano, aplica a checklist com a IA, grava tudo no diário e
avisa no Telegram quando uma operação fica liberada.

Uso:
  python scanner.py                     -> uma rodada com a lista do config.json
  python scanner.py --ativos PETR4,VALE3
  python scanner.py --loop 15           -> repete a cada 15 min, dentro do horário do pregão

Precisa da variável de ambiente ANTHROPIC_API_KEY.
NÃO envia ordens: só analisa e avisa.
"""
import argparse
import base64
import io
import json
import time
from datetime import datetime

import anthropic
import requests

import profit_core as core
from chave import exigir_chave


def _b64(img) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.standard_b64encode(buf.getvalue()).decode()


def analisar(cliente, modelo: str, ativo: str, imagens: dict) -> dict:
    conteudo = []
    for nome, img in imagens.items():
        conteudo.append({"type": "text", "text": f"Painel: {nome}"})
        conteudo.append({"type": "image",
                         "source": {"type": "base64", "media_type": "image/png", "data": _b64(img)}})
    conteudo.append({"type": "text",
                     "text": f"Ativo: {ativo}. Data de hoje: {datetime.now():%d/%m/%Y}. "
                             "Aplique a checklist e responda SOMENTE com o JSON pedido."})
    resp = cliente.messages.create(
        model=modelo, max_tokens=2000, system=core.ler_regras(),
        messages=[{"role": "user", "content": conteudo}],
    )
    texto = "".join(b.text for b in resp.content if b.type == "text")
    ini, fim = texto.find("{"), texto.rfind("}")
    if ini < 0 or fim < 0:
        return {"ativo": ativo, "resultado": "INCERTO", "motivo": "IA não devolveu JSON", "bruto": texto}
    try:
        return json.loads(texto[ini:fim + 1])
    except json.JSONDecodeError:
        return {"ativo": ativo, "resultado": "INCERTO", "motivo": "JSON inválido", "bruto": texto}


def avisar(cfg: dict, msg: str):
    tok, chat = cfg.get("telegram_token"), cfg.get("telegram_chat_id")
    if not tok or not chat:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                      data={"chat_id": chat, "text": msg}, timeout=10)
    except Exception as e:
        print(f"   (falha ao avisar no Telegram: {e})")


def no_horario(cfg: dict) -> bool:
    agora = datetime.now().strftime("%H:%M")
    return datetime.now().weekday() < 5 and cfg["horario_inicio"] <= agora <= cfg["horario_fim"]


def rodada(pf: core.Profit, cliente, ativos: list) -> list:
    cfg = pf.cfg
    resultados = []
    for ativo in ativos:
        print(f"\n>> {ativo}")
        try:
            pf.trocar_ativo(ativo)
            imagens = {}
            for nome in cfg["paineis_para_analise"]:
                if nome in cfg.get("paineis", {}):
                    img = pf.capturar_painel(nome)
                    imagens[nome] = img
                    core.salvar_captura(img, ativo, nome)
            if not imagens:
                raise RuntimeError("Nenhum painel calibrado. Rode calibrar.py.")
            r = analisar(cliente, cfg["modelo"], ativo, imagens)
        except Exception as e:
            r = {"ativo": ativo, "resultado": "ERRO", "motivo": str(e)}
        core.registrar({**r, "ativo": ativo, "origem": "scanner"})
        print(f"   {r.get('resultado')}: {r.get('motivo')}")
        if r.get("resultado") in ("COMPRA_LIBERADA", "VENDA_LIBERADA"):
            avisar(cfg, f"{ativo}: {r['resultado']} ({r.get('confianca', '?')})\n{r.get('motivo', '')}")
        resultados.append(r)
    return resultados


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ativos", help="lista separada por vírgula (padrão: config.json)")
    ap.add_argument("--loop", type=int, default=0, help="repetir a cada N minutos no horário do pregão")
    args = ap.parse_args()
    exigir_chave()

    pf = core.Profit()
    cliente = anthropic.Anthropic()
    ativos = args.ativos.split(",") if args.ativos else pf.cfg["lista_ativos"]

    if not args.loop:
        rodada(pf, cliente, ativos)
        return
    print(f"Modo contínuo: a cada {args.loop} min entre {pf.cfg['horario_inicio']} e {pf.cfg['horario_fim']}.")
    print("Para parar: Ctrl+C, ou leve o mouse ao canto superior esquerdo da tela.")
    while True:
        pf.recarregar()
        if no_horario(pf.cfg):
            res = rodada(pf, cliente, ativos)
            lib = [r["ativo"] for r in res if r.get("resultado") in ("COMPRA_LIBERADA", "VENDA_LIBERADA")]
            print(f"\nRodada {datetime.now():%H:%M} concluída. Liberados: {', '.join(lib) or 'nenhum'}")
        else:
            print(f"{datetime.now():%H:%M} fora do horário, aguardando...")
        time.sleep(args.loop * 60)


if __name__ == "__main__":
    main()
