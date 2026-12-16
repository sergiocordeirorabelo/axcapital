"""
Aprender com o passado: aplica a checklist a cada dia do histórico exportado do Profit
("Copiar estudos para o Excel" salvo como hist_ATIVO.txt e obv_ATIVO.txt) e mede o que
aconteceu 1, 5 e 10 pregões depois.

MACD (26,12,9) e IFR (9, Wilder) são calculados do fechamento: conferido contra o Profit
(VALE3 em 16/12/2026: MACD -0,03 e IFR 28,53 iguais aos do Profit). OBV vem do próprio Profit.

  python aprender_historico.py            -> usa todos os hist_*.txt da pasta
Saída: diario/historico_resumo.md (o agente lê pelo ler_memoria) e diario/sinais_historicos.jsonl
"""
import json
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
PASTAS = [BASE / "historico", BASE]
SAIDA = BASE / "diario"
HORIZONTES = (1, 5, 10)
MACRO = {"DI1FUT", "WDOFUT"}


def _cfg():
    c = {}
    for nome in ("config.exemplo.json", "config.json"):
        f = BASE / nome
        if f.exists():
            c.update(json.loads(f.read_text(encoding="utf-8")))
    return c


CFG = _cfg()
LIM_JUROS = float(CFG.get("limite_juros_parado", 0.20))
LIM_DOLAR = float(CFG.get("limite_dolar_sobe", 0.50))


def _num(s):
    s = (s or "").strip()
    if not s:
        return None
    return float(s.replace(".", "").replace(",", "."))


def ler(arq, coluna):
    """{data: valor} de um txt do Profit (tab, vírgula decimal, mais novo primeiro)."""
    linhas = arq.read_text(encoding="utf-8-sig").splitlines()
    cab = linhas[0].split("\t")
    i = cab.index(coluna)
    out = {}
    for l in linhas[1:]:
        p = l.split("\t")
        if len(p) > i and p[0].strip():
            v = _num(p[i])
            if v is not None:
                out[datetime.strptime(p[0].strip(), "%d/%m/%Y").date()] = v
    return out


def achar(prefixo, ativo):
    for p in PASTAS:
        f = p / f"{prefixo}_{ativo}.txt"
        if f.exists():
            return f
    return None


def ema(x, n):
    a, e, o = 2 / (n + 1), None, []
    for v in x:
        e = v if e is None else e + a * (v - e)
        o.append(e)
    return o


def ifr_wilder(c, n=9):
    g = l = 0.0
    o = [None] * len(c)
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        up, dn = max(d, 0), max(-d, 0)
        if i <= n:
            g += up / n
            l += dn / n
        else:
            g = (g * (n - 1) + up) / n
            l = (l * (n - 1) + dn) / n
        if i >= n:
            o[i] = 100 - 100 / (1 + g / l) if l else 100.0
    return o


def var_pct(serie, datas, i):
    d0, d1 = datas[i - 1], datas[i]
    if d0 in serie and d1 in serie and serie[d0]:
        return 100 * (serie[d1] / serie[d0] - 1)
    return None


def sinais_do_ativo(ativo, juros, dolar, hoje):
    fech = ler(achar("hist", ativo), "Fechamento")
    obv_arq = achar("obv", ativo)
    obv = ler(obv_arq, "OBV") if obv_arq else {}
    datas = sorted(d for d in fech if d < hoje)  # o candle de hoje ainda está aberto
    c = [fech[d] for d in datas]
    m = [a - b for a, b in zip(ema(c, 12), ema(c, 26))]
    hist = [a - b for a, b in zip(m, ema(m, 9))]
    ifr = ifr_wilder(c)
    out = []
    for i in range(35, len(datas) - 1):
        d, d0 = datas[i], datas[i - 1]
        if d not in obv or d0 not in obv or ifr[i - 1] is None:
            continue
        vj, vd = var_pct(juros, datas, i), var_pct(dolar, datas, i)
        if vj is None or vd is None:
            continue
        preco_sobe = c[i] > c[i - 1]
        it = {
            "macd": "subindo" if hist[i] > hist[i - 1] else "caindo" if hist[i] < hist[i - 1] else "lateral",
            "ifr": "subindo" if ifr[i] > ifr[i - 1] and preco_sobe else
                   "caindo" if ifr[i] < ifr[i - 1] and not preco_sobe else "divergente",
            "obv": "subindo" if obv[d] > obv[d0] else "caindo" if obv[d] < obv[d0] else "lateral",
            "juros": "subindo" if vj > LIM_JUROS else "caindo" if vj < -LIM_JUROS else "parado",
            "dolar": "sobe_forte" if vd > LIM_DOLAR else "cai_forte" if vd < -LIM_DOLAR else "normal",
        }
        tec_compra = it["macd"] == "subindo" and it["ifr"] == "subindo" and it["obv"] == "subindo"
        tec_venda = it["macd"] == "caindo" and it["ifr"] == "caindo" and it["obv"] == "caindo"
        if tec_compra and it["juros"] != "subindo" and it["dolar"] != "sobe_forte":
            res = "COMPRA_LIBERADA"
        elif tec_venda and it["juros"] != "caindo" and it["dolar"] != "cai_forte":
            res = "VENDA_LIBERADA"
        else:
            res = "BLOQUEADO"
        fut = {}
        for h in HORIZONTES:
            if i + h < len(datas):
                fut[h] = 100 * (c[i + h] / c[i] - 1)
        out.append({"ativo": ativo, "data": d.isoformat(), "preco": c[i], "itens": it,
                    "tec_compra": tec_compra, "tec_venda": tec_venda, "resultado": res,
                    "ifr_nivel": round(ifr[i], 1), "var_juros": round(vj, 3), "var_dolar": round(vd, 3),
                    "futuro": {str(k): round(v, 3) for k, v in fut.items()}})
    return out


def bloco(regs, h, lado):
    v = [r["futuro"][str(h)] * lado for r in regs if str(h) in r["futuro"]]
    if not v:
        return None
    ac = sum(1 for x in v if x > 0)
    return len(v), 100 * ac / len(v), sum(v) / len(v)


def tabela(titulo, grupos, base_por_h):
    linhas = [f"\n### {titulo}", "| grupo | n | acerto 1d | méd 1d | acerto 5d | méd 5d | acerto 10d | méd 10d |",
              "|---|---|---|---|---|---|---|---|"]
    for nome, regs, lado in grupos:
        cel = []
        n = 0
        for h in HORIZONTES:
            b = bloco(regs, h, lado)
            if b:
                n = max(n, b[0])
                cel += [f"{b[1]:.0f}%", f"{b[2]:+.2f}%"]
            else:
                cel += ["-", "-"]
        if n:
            linhas.append(f"| {nome} | {n} | " + " | ".join(cel) + " |")
    return linhas


def main():
    hoje = datetime.now().date()
    juros = ler(achar("hist", "DI1FUT"), "Fechamento")
    dolar = ler(achar("hist", "WDOFUT"), "Fechamento")
    ativos = sorted({f.stem[5:] for p in PASTAS if p.exists() for f in p.glob("hist_*.txt")} - MACRO)
    todos = []
    for a in ativos:
        todos += sinais_do_ativo(a, juros, dolar, hoje)
    SAIDA.mkdir(exist_ok=True)
    with open(SAIDA / "sinais_historicos.jsonl", "w", encoding="utf-8") as f:
        for r in todos:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    compra = [r for r in todos if r["resultado"] == "COMPRA_LIBERADA"]
    venda = [r for r in todos if r["resultado"] == "VENDA_LIBERADA"]
    tec_c = [r for r in todos if r["tec_compra"]]
    corte = "2019-01-01"
    L = [f"# Aprendizado com o histórico (gerado em {datetime.now():%d/%m/%Y %H:%M})",
         f"Ativos: {', '.join(ativos)} | dias avaliados: {len(todos)} | período: "
         f"{min(r['data'] for r in todos)} a {max(r['data'] for r in todos)}",
         f"Limites usados: juros parado ±{LIM_JUROS}% | dólar sobe forte > +{LIM_DOLAR}%",
         "Acerto = preço andou a favor do sinal. 'Todos os dias' é a base de comparação: "
         "o sinal só tem valor se for MELHOR que a base."]
    L += tabela("Visão geral", [
        ("Todos os dias (comprar sempre)", todos, 1),
        ("COMPRA liberada (regra completa)", compra, 1),
        ("Só técnico de compra (MACD+IFR+OBV), sem filtro macro", tec_c, 1),
        ("VENDA liberada (regra provisória)", venda, -1),
    ], None)
    L += tabela("COMPRA: o filtro de juros ajuda?", [
        ("técnico OK + juros caindo", [r for r in tec_c if r["itens"]["juros"] == "caindo"], 1),
        ("técnico OK + juros parado", [r for r in tec_c if r["itens"]["juros"] == "parado"], 1),
        ("técnico OK + juros subindo (hoje BLOQUEIA)", [r for r in tec_c if r["itens"]["juros"] == "subindo"], 1),
    ], None)
    L += tabela("COMPRA: o filtro de dólar ajuda?", [
        ("técnico OK + dólar normal", [r for r in tec_c if r["itens"]["dolar"] == "normal"], 1),
        ("técnico OK + dólar caindo forte", [r for r in tec_c if r["itens"]["dolar"] == "cai_forte"], 1),
        ("técnico OK + dólar subindo forte (hoje BLOQUEIA)", [r for r in tec_c if r["itens"]["dolar"] == "sobe_forte"], 1),
    ], None)
    L += tabela("COMPRA: IFR no momento do sinal", [
        ("COMPRA com IFR < 30", [r for r in compra if r["ifr_nivel"] < 30], 1),
        ("COMPRA com IFR 30-50", [r for r in compra if 30 <= r["ifr_nivel"] < 50], 1),
        ("COMPRA com IFR 50-70", [r for r in compra if 50 <= r["ifr_nivel"] < 70], 1),
        ("COMPRA com IFR >= 70", [r for r in compra if r["ifr_nivel"] >= 70], 1),
    ], None)
    L += tabela("COMPRA por ativo", [(f"{a}", [r for r in compra if r["ativo"] == a], 1) for a in ativos]
                + [(f"{a} (base: todos os dias)", [r for r in todos if r["ativo"] == a], 1) for a in ativos], None)
    L += tabela(f"Robustez: antes x depois de {corte[:4]}", [
        (f"COMPRA até {corte[:4]}", [r for r in compra if r["data"] < corte], 1),
        (f"Base até {corte[:4]}", [r for r in todos if r["data"] < corte], 1),
        (f"COMPRA desde {corte[:4]}", [r for r in compra if r["data"] >= corte], 1),
        (f"Base desde {corte[:4]}", [r for r in todos if r["data"] >= corte], 1),
        (f"VENDA até {corte[:4]}", [r for r in venda if r["data"] < corte], -1),
        (f"VENDA desde {corte[:4]}", [r for r in venda if r["data"] >= corte], -1),
    ], None)
    L.append("\nObs.: DI1FUT e WDOFUT são séries contínuas; nas viradas de vencimento a variação do dia "
             "pode distorcer alguns poucos sinais. Custos e impostos não estão descontados.")
    texto = "\n".join(L)
    (SAIDA / "historico_resumo.md").write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    sys.exit(main())
