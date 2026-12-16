"""
Conferência (o "aprender" ao vivo): pega os sinais que o scanner deu, abre cada
ativo no Profit, lê o preço de agora e mostra se o sinal acertou ou errou.

Uso: python conferir.py            (sinais dos últimos 30 dias)
     python conferir.py --dias 10
"""
import argparse
import base64
import io
import json
import re
from datetime import datetime, timedelta

import anthropic

import profit_core as core
from chave import exigir_chave

PROMPT = ("Leia no cabeçalho do gráfico o valor de fechamento atual (campo 'Fch'). "
          "Responda só com o número, com ponto decimal. Ex.: 63.35. Se não conseguir ler, responda NADA.")


def _num(v):
    if v is None:
        return None
    try:
        return float(str(v).replace(".", "").replace(",", ".")) if "," in str(v) else float(v)
    except ValueError:
        return None


def ler_preco(pf, cliente, ativo):
    pf.trocar_ativo(ativo)
    img = pf.capturar_painel("diario_preco")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    r = cliente.messages.create(
        model=pf.cfg["modelo"], max_tokens=50,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.standard_b64encode(buf.getvalue()).decode()}},
            {"type": "text", "text": PROMPT}]}])
    m = re.search(r"\d+(\.\d+)?", "".join(b.text for b in r.content if b.type == "text"))
    return float(m.group()) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=30)
    a = ap.parse_args()
    exigir_chave()
    limite = datetime.now() - timedelta(days=a.dias)
    sinais = [l for l in core.ler_diario(100000)
              if l.get("resultado") in ("COMPRA_LIBERADA", "VENDA_LIBERADA")
              and datetime.fromisoformat(l["quando"]) >= limite]
    if not sinais:
        print("Nenhum sinal no período.")
        return
    pf, cliente = core.Profit(), anthropic.Anthropic()
    precos = {}
    for ativo in sorted({s["ativo"] for s in sinais}):
        precos[ativo] = ler_preco(pf, cliente, ativo)
        print(f"{ativo}: preço agora {precos[ativo]}")

    linhas, acertos, total = [], 0, 0
    for s in sinais:
        p0, p1 = _num(s.get("preco_atual")), precos.get(s["ativo"])
        if not p0 or not p1:
            linhas.append(f"{s['quando'][:16]} {s['ativo']:<7} {s['resultado']:<16} sem preço para conferir")
            continue
        ret = 100 * (p1 / p0 - 1) * (1 if s["resultado"] == "COMPRA_LIBERADA" else -1)
        total += 1
        acertos += ret > 0
        linhas.append(f"{s['quando'][:16]} {s['ativo']:<7} {s['resultado']:<16} "
                      f"{p0:.2f} -> {p1:.2f}  resultado {ret:+.2f}% {'ACERTO' if ret > 0 else 'ERRO'}")
    resumo = f"\nSinais conferidos: {total} | acertos: {acertos}" + (
        f" ({100 * acertos / total:.0f}%)" if total else "")
    texto = "\n".join(linhas) + resumo
    print("\n" + texto)
    arq = core.DIARIO_DIR / f"conferencia_{datetime.now():%Y%m%d_%H%M}.txt"
    arq.write_text(texto, encoding="utf-8")
    core.registrar({"origem": "conferir", "resumo": resumo.strip()})
    print(f"\nSalvo em {arq}")


if __name__ == "__main__":
    main()
