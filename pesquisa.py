"""
Pesquisa da estratégia (passos 2, 3 e 4) com os históricos do Profit.

  python pesquisa.py  -> diario/pesquisa_resumo.md

2) Fora da amostra: a versão travada (técnico + juros caindo + dólar sem subir forte) nos ativos
   que NÃO entraram no primeiro estudo.
3) Saídas: prazo fixo, stop/alvo (pelas máximas e mínimas do dia; se os dois forem tocados no
   mesmo dia, conta o stop) e saída quando o sinal vira. Custo de 0,10% por operação (ida+volta).
4) Macro: intensidade de juros, dólar e S&P; descoberta até 2018, confirmação de 2019 em diante.

Entrada sempre no fechamento do dia do sinal (a rotina roda perto do fechamento).
"""
import bisect
import json
import random
import statistics as st
from collections import defaultdict
from datetime import datetime, date
from pathlib import Path

BASE = Path(__file__).resolve().parent
PASTAS = [BASE / "historico", BASE]
SAIDA = BASE / "diario"
ORIGINAIS = {"IRBR3", "PETR4", "VALE3", "ITUB4", "BBAS3"}
MACRO = {"DI1FUT", "WDOFUT", "ISPFUT"}
CUSTO = 0.10  # % por operação completa
CORTE = date(2019, 1, 1)


def _num(s):
    s = (s or "").strip()
    return float(s.replace(".", "").replace(",", ".")) if s else None


def ler(prefixo, ativo, cols):
    arq = next((p / f"{prefixo}_{ativo}.txt" for p in PASTAS if (p / f"{prefixo}_{ativo}.txt").exists()), None)
    if not arq:
        return {}
    linhas = arq.read_text(encoding="utf-8-sig").splitlines()
    cab = linhas[0].split("\t")
    idx = [cab.index(c) for c in cols]
    out = {}
    for l in linhas[1:]:
        p = l.split("\t")
        if not p[0].strip():
            continue
        vals = [_num(p[i]) if len(p) > i else None for i in idx]
        if all(v is not None for v in vals):
            out[datetime.strptime(p[0].strip(), "%d/%m/%Y").date()] = vals if len(vals) > 1 else vals[0]
    return out


def ema(x, n):
    a, e, o = 2 / (n + 1), None, []
    for v in x:
        e = v if e is None else e + a * (v - e)
        o.append(e)
    return o


def ifr(c, n=9):
    g = l = 0.0
    o = [None] * len(c)
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        up, dn = max(d, 0), max(-d, 0)
        if i <= n:
            g += up / n; l += dn / n
        else:
            g = (g * (n - 1) + up) / n; l = (l * (n - 1) + dn) / n
        if i >= n:
            o[i] = 100 - 100 / (1 + g / l) if l else 100.0
    return o


def var(serie, d0, d1):
    if d0 in serie and d1 in serie and serie[d0]:
        return 100 * (serie[d1] / serie[d0] - 1)
    return None


def carregar(hoje):
    juros = ler("hist", "DI1FUT", ["Fechamento"])
    dolar = ler("hist", "WDOFUT", ["Fechamento"])
    sp = ler("hist", "ISPFUT", ["Fechamento"])
    sp_datas = sorted(sp)
    ativos = sorted({f.stem[5:] for p in PASTAS if p.exists() for f in p.glob("hist_*.txt")} - MACRO)
    dias = []
    for a in ativos:
        px = ler("hist", a, ["Abertura", "Máxima", "Mínima", "Fechamento"])
        obv = ler("obv", a, ["OBV"])
        datas = sorted(d for d in px if d < hoje)
        if len(datas) < 60:
            continue
        o = [px[d][0] for d in datas]; h = [px[d][1] for d in datas]
        lo = [px[d][2] for d in datas]; c = [px[d][3] for d in datas]
        m = [x - y for x, y in zip(ema(c, 12), ema(c, 26))]
        hist = [x - y for x, y in zip(m, ema(m, 9))]
        rs = ifr(c)
        serie = {"ativo": a, "datas": datas, "o": o, "h": h, "l": lo, "c": c, "hist": hist, "dias": []}
        for i in range(35, len(datas)):
            d, d0 = datas[i], datas[i - 1]
            if d not in obv or d0 not in obv or rs[i - 1] is None:
                continue
            vj, vd = var(juros, d0, d), var(dolar, d0, d)
            if vj is None or vd is None:
                continue
            # S&P: último fechamento ANTES do dia (sem olhar o futuro) e o do próprio dia (aproximação)
            vsp_ant = vsp_dia = None
            if sp_datas:
                k = bisect.bisect_left(sp_datas, d)  # sp_datas[:k] são < d
                if k >= 2:
                    vsp_ant = var(sp, sp_datas[k - 2], sp_datas[k - 1])
                if d in sp and k >= 1:
                    vsp_dia = var(sp, sp_datas[k - 1], d)
            j5 = var(juros, datas[i - 5], d) if i >= 5 else None
            tec = hist[i] > hist[i - 1] and rs[i] > rs[i - 1] and c[i] > c[i - 1] and obv[d] > obv[d0]
            serie["dias"].append({"i": i, "data": d, "tec": tec, "vj": vj, "vd": vd, "vsp_ant": vsp_ant,
                                  "vsp_dia": vsp_dia, "j5": j5, "ifr": rs[i]})
        dias.append(serie)
    return dias


def fut(s, i, n):
    return 100 * (s["c"][i + n] / s["c"][i] - 1) if i + n < len(s["c"]) else None


def excesso(regs, base_media, por_mes=True, n_boot=1500):
    """Média do retorno acima da base e IC 95% por bootstrap em blocos de mês."""
    if not regs:
        return None
    m = st.mean(r for _, r in regs) - base_media
    soma, cont = defaultdict(float), defaultdict(int)
    for d, r in regs:
        soma[(d.year, d.month)] += r - base_media
        cont[(d.year, d.month)] += 1
    ks = list(soma)
    S = [soma[k] for k in ks]; C = [cont[k] for k in ks]
    rnd = random.Random(7)
    bs = []
    for _ in range(n_boot):
        idx = rnd.choices(range(len(ks)), k=len(ks))
        bs.append(sum(S[i] for i in idx) / sum(C[i] for i in idx))
    bs.sort()
    p = sum(1 for x in bs if x <= 0) / n_boot
    return len(regs), m, bs[int(0.025 * n_boot)], bs[int(0.975 * n_boot)], p


def linha(nome, res, extra=""):
    if not res:
        return f"| {nome} | 0 | - | - | - |{extra}"
    n, m, lo, hi, p = res
    veredito = "sim" if lo > 0 else ("não" if hi < 0 or p > 0.1 else "fraco")
    return f"| {nome} | {n} | {m:+.2f}% | [{lo:+.2f}%, {hi:+.2f}%] | {veredito} (p={p:.2f}) |{extra}"


def regra_travada(x):
    return x["tec"] and x["vj"] < -0.20 and x["vd"] <= 0.50


def passo2(dados, H=5):
    L = ["\n## 2) Teste fora da amostra (versão travada: técnico + juros < -0,20% + dólar ≤ +0,50%)",
         f"Retorno em {H} pregões acima da base (comprar qualquer dia do mesmo grupo), IC 95%.",
         "| grupo | n | excesso | IC 95% | real? |", "|---|---|---|---|---|"]
    for grupo, filtro in (("ATIVOS NOVOS (nunca vistos)", lambda a: a not in ORIGINAIS),
                          ("Ativos originais", lambda a: a in ORIGINAIS)):
        base, sel = [], []
        for s in dados:
            if not filtro(s["ativo"]):
                continue
            for x in s["dias"]:
                r = fut(s, x["i"], H)
                if r is None:
                    continue
                base.append(r)
                if regra_travada(x):
                    sel.append((x["data"], r))
        L.append(linha(grupo, excesso(sel, st.mean(base))))
    L.append("\nPor ativo novo:")
    L += ["| ativo | n | excesso | IC 95% | real? |", "|---|---|---|---|---|"]
    for s in dados:
        if s["ativo"] in ORIGINAIS:
            continue
        base = [r for x in s["dias"] if (r := fut(s, x["i"], H)) is not None]
        sel = [(x["data"], r) for x in s["dias"] if regra_travada(x) and (r := fut(s, x["i"], H)) is not None]
        L.append(linha(s["ativo"], excesso(sel, st.mean(base)) if base else None))
    return L


def simular_saida(s, i, regra):
    """Devolve (retorno bruto %, dias) para uma entrada no fechamento do dia i."""
    entrada = s["c"][i]
    tipo = regra["tipo"]
    maxd = regra.get("max", 20)
    for k in range(1, maxd + 1):
        j = i + k
        if j >= len(s["c"]):
            return None
        if tipo in ("stop", "stop_alvo"):
            if 100 * (s["l"][j] / entrada - 1) <= -regra["stop"]:
                px = min(s["o"][j], entrada * (1 - regra["stop"] / 100))  # gap abaixo do stop sai na abertura
                return 100 * (px / entrada - 1), k
        if tipo in ("alvo", "stop_alvo"):
            if 100 * (s["h"][j] / entrada - 1) >= regra["alvo"]:
                px = max(s["o"][j], entrada * (1 + regra["alvo"] / 100))
                return 100 * (px / entrada - 1), k
        if tipo == "vira_macd" and s["hist"][j] < s["hist"][j - 1]:
            return 100 * (s["c"][j] / entrada - 1), k
        if tipo == "prazo" and k == regra["dias"]:
            return 100 * (s["c"][j] / entrada - 1), k
    return 100 * (s["c"][i + maxd] / entrada - 1), maxd


REGRAS_SAIDA = (
    [{"nome": f"Prazo fixo {n} pregões", "tipo": "prazo", "dias": n, "max": n} for n in (1, 3, 5, 10, 20)]
    + [{"nome": f"Stop {sp}% (máx 20)", "tipo": "stop", "stop": sp, "max": 20} for sp in (3, 5)]
    + [{"nome": f"Stop {sp}% + alvo {al}% (máx 20)", "tipo": "stop_alvo", "stop": sp, "alvo": al, "max": 20}
       for sp, al in ((2, 4), (3, 6), (5, 10))]
    + [{"nome": "Sai quando o MACD vira (máx 20)", "tipo": "vira_macd", "max": 20}]
)


def passo3(dados):
    L = ["\n## 3) Regras de saída (entradas da versão travada, todos os 12 ativos)",
         f"Custo de {CUSTO:.2f}% por operação já descontado. Excesso = resultado líquido menos o que a base "
         "(comprar qualquer dia e sair do mesmo jeito) faria. Escolha feita até 2018 e conferida de 2019 em diante.",
         "| saída | período | operações | líquido médio | acerto | dias médios | excesso vs base | IC 95% | real? |",
         "|---|---|---|---|---|---|---|---|---|"]
    resumo = []
    for regra in REGRAS_SAIDA:
        for per, cond in (("até 2018", lambda d: d < CORTE), ("2019+", lambda d: d >= CORTE)):
            sel, base = [], []
            for s in dados:
                for x in s["dias"]:
                    if not cond(x["data"]):
                        continue
                    r = simular_saida(s, x["i"], regra)
                    if r is None:
                        continue
                    liq = r[0] - CUSTO
                    base.append(liq)
                    if regra_travada(x):
                        sel.append((x["data"], liq, r[1]))
            if not sel:
                continue
            ex = excesso([(d, v) for d, v, _ in sel], st.mean(base))
            med = st.mean(v for _, v, _ in sel)
            ac = 100 * sum(1 for _, v, _ in sel if v > 0) / len(sel)
            dm = st.mean(k for _, _, k in sel)
            n, m, lo, hi, p = ex
            ver = "sim" if lo > 0 else ("não" if hi < 0 or p > 0.1 else "fraco")
            L.append(f"| {regra['nome']} | {per} | {n} | {med:+.2f}% | {ac:.0f}% | {dm:.1f} | {m:+.2f}% | "
                     f"[{lo:+.2f}%, {hi:+.2f}%] | {ver} (p={p:.2f}) |")
            resumo.append((regra["nome"], per, med, m, lo, dm))
    return L, resumo


def baldes(nome, chave, cortes):
    def f(x):
        v = x.get(chave)
        if v is None:
            return None
        for lim, rot in cortes:
            if v < lim:
                return rot
        return cortes[-1][1]
    return nome, f


def passo4(dados, H=5):
    L = ["\n## 4) Macro: o que realmente importa (retorno em 5 pregões acima da base, todos os dias, 12 ativos)",
         "Cada faixa mostra o excesso na DESCOBERTA (até 2018) e na CONFIRMAÇÃO (2019+). Só vale o que "
         "aparece nos dois períodos com o mesmo sinal."]
    fatores = [
        baldes("Juros (DI1) no dia", "vj", [(-1.0, "a) cai > 1%"), (-0.5, "b) cai 0,5–1%"), (-0.2, "c) cai 0,2–0,5%"),
                                            (0.2, "d) parado ±0,2%"), (0.5, "e) sobe 0,2–0,5%"), (1e9, "f) sobe > 0,5%")]),
        baldes("Dólar (WDO) no dia", "vd", [(-1.0, "a) cai > 1%"), (-0.5, "b) cai 0,5–1%"), (0.0, "c) cai até 0,5%"),
                                            (0.5, "d) sobe até 0,5%"), (1.0, "e) sobe 0,5–1%"), (1e9, "f) sobe > 1%")]),
        baldes("S&P no dia anterior (sem olhar o futuro)", "vsp_ant",
               [(-1.0, "a) caiu > 1%"), (0.0, "b) caiu até 1%"), (1.0, "c) subiu até 1%"), (1e9, "d) subiu > 1%")]),
        baldes("S&P no próprio dia (aprox.: fecha depois da B3)", "vsp_dia",
               [(-1.0, "a) cai > 1%"), (0.0, "b) cai até 1%"), (1.0, "c) sobe até 1%"), (1e9, "d) sobe > 1%")]),
        baldes("Juros nos últimos 5 pregões (tendência)", "j5",
               [(-2.0, "a) caíram > 2%"), (-0.5, "b) caíram 0,5–2%"), (0.5, "c) estáveis"),
                (2.0, "d) subiram 0,5–2%"), (1e9, "e) subiram > 2%")]),
    ]
    for nome, f in fatores:
        L += [f"\n### {nome}", "| faixa | n descoberta | excesso descoberta | n confirmação | excesso confirmação | IC confirmação | consistente? |",
              "|---|---|---|---|---|---|---|"]
        tab = defaultdict(lambda: {"tr": [], "te": []})
        base = {"tr": [], "te": []}
        for s in dados:
            for x in s["dias"]:
                r = fut(s, x["i"], H)
                if r is None:
                    continue
                k = "tr" if x["data"] < CORTE else "te"
                base[k].append(r)
                b = f(x)
                if b:
                    tab[b][k].append((x["data"], r))
        mb = {k: st.mean(v) for k, v in base.items() if v}
        for faixa in sorted(tab):
            tr = excesso(tab[faixa]["tr"], mb["tr"], n_boot=600) if tab[faixa]["tr"] and "tr" in mb else None
            te = excesso(tab[faixa]["te"], mb["te"], n_boot=600) if tab[faixa]["te"] else None
            if not te:
                continue
            cons = ""
            if tr and te:
                if tr[1] > 0 and te[2] > 0:
                    cons = "SIM, positivo"
                elif tr[1] < 0 and te[3] < 0:
                    cons = "SIM, negativo"
                else:
                    cons = "não"
            L.append(f"| {faixa} | {tr[0] if tr else 0} | {tr[1]:+.2f}% |" if tr else f"| {faixa} | 0 | - |")
            L[-1] += f" {te[0]} | {te[1]:+.2f}% | [{te[2]:+.2f}%, {te[3]:+.2f}%] | {cons} |"
    # combinações candidatas, julgadas só na confirmação
    L += ["\n### Combinações (descobertas até 2018, julgadas em 2019+)",
          "| combinação | n 2019+ | excesso 2019+ | IC 95% | real? |", "|---|---|---|---|---|"]
    combos = [
        ("Só macro: juros caindo (< -0,2%) e dólar ≤ +0,5% (sem técnico)", lambda x: x["vj"] < -0.2 and x["vd"] <= 0.5),
        ("Versão travada (técnico + juros caindo + dólar ok)", regra_travada),
        ("Juros caindo forte (< -0,5%) e dólar caindo", lambda x: x["vj"] < -0.5 and x["vd"] < 0),
        ("Técnico + juros caindo forte (< -0,5%) + dólar caindo", lambda x: x["tec"] and x["vj"] < -0.5 and x["vd"] < 0),
        ("Juros caindo + dólar ok + S&P de ontem positivo", lambda x: x["vj"] < -0.2 and x["vd"] <= 0.5 and (x["vsp_ant"] or 0) > 0),
        ("Juros caindo + tendência de 5 dias de queda", lambda x: x["vj"] < -0.2 and (x["j5"] or 0) < -0.5),
    ]
    base_te = [r for s in dados for x in s["dias"] if x["data"] >= CORTE and (r := fut(s, x["i"], H)) is not None]
    mb_te = st.mean(base_te)
    for nome, cond in combos:
        sel = [(x["data"], r) for s in dados for x in s["dias"]
               if x["data"] >= CORTE and cond(x) and (r := fut(s, x["i"], H)) is not None]
        L.append(linha(nome, excesso(sel, mb_te)))
    return L


def main():
    hoje = datetime.now().date()
    dados = carregar(hoje)
    ativos = [s["ativo"] for s in dados]
    L = [f"# Pesquisa da estratégia ({datetime.now():%d/%m/%Y %H:%M})",
         f"Ativos: {', '.join(ativos)} (originais: {', '.join(sorted(ORIGINAIS))}).",
         "Excesso = quanto o sinal rende ACIMA de comprar em qualquer dia. 'real?' = o intervalo de confiança "
         "de 95% fica todo acima de zero. Bootstrap por blocos de mês (dias do mesmo mês contam juntos).",
         "Não é recomendação de investimento: é medição estatística do passado."]
    L += passo2(dados)
    l3, _ = passo3(dados)
    L += l3
    L += passo4(dados)
    L.append("\nLimites: séries contínuas de DI1/WDO/S&P têm saltos nas viradas de vencimento; DI1/WDO fecham "
             "um pouco depois das ações (pequena vantagem de informação no backtest); S&P só desde 2012; "
             "IR de 15% sobre o lucro não descontado.")
    texto = "\n".join(L)
    SAIDA.mkdir(exist_ok=True)
    (SAIDA / "pesquisa_resumo.md").write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
