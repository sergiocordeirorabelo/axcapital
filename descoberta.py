"""
Motor de descoberta autônoma de vantagem (edge).

O EXPLORADOR é livre: combina peças (indicadores, macro, calendário), lados (compra/venda) e
prazos de saída, primeiro todas as combinações de 1 e 2 peças, depois evolui combinações de 3
peças a partir das melhores, aprendendo quais peças costumam funcionar (estado salvo entre rodadas).

O JUIZ é rígido, com três travas:
  1) DESCOBERTA (2005-2016, ativos de estudo): precisa passar no controle de falsas descobertas
     (Benjamini-Hochberg, 10%) contando TODAS as combinações testadas, ser positiva na maioria dos
     anos e dos ativos e ter operações suficientes.
  2) VALIDAÇÃO (2017-2020): mesmo sinal, com régua corrigida (Bonferroni) pelo número de finalistas.
  3) COFRE (2021-2026 + 3 ativos nunca usados): aberto uma vez por candidata; cada abertura fica
     registrada para sempre em diario/cofre_log.jsonl e a régua sobe a cada abertura.
Sanidade: a mesma busca roda com retornos embaralhados; se passar coisa no embaralhado, o juiz
está frouxo e o relatório avisa.

Nada aqui opera: aprovadas no cofre viram PROPOSTAS para acompanhar no papel.
  python descoberta.py [orcamento_evolucao]
"""
import bisect
import json
import math
import random
import sys
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
PASTAS = [BASE / "historico", BASE]
DIARIO = BASE / "diario"
ESTADO = DIARIO / "descoberta_estado.json"
COFRE_LOG = DIARIO / "cofre_log.jsonl"
RELATORIO = DIARIO / "descoberta_relatorio.md"
MACRO = {"DI1FUT", "WDOFUT", "ISPFUT"}
ATIVOS_COFRE = {"WEGE3", "LREN3", "SUZB3"}   # nunca entram em descoberta/validação
FIM_DESC, FIM_VAL = date(2016, 12, 31), date(2020, 12, 31)
CUSTO = 0.10
SAIDAS = (5, 10, 20)
MIN_OPS = 150
FDR_Q = 0.10


# ----------------------------------------------------------------------------- dados
def _num(s):
    s = (s or "").strip()
    return float(s.replace(".", "").replace(",", ".")) if s else None


def ler(prefixo, ativo, cols):
    arq = next((p / f"{prefixo}_{ativo}.txt" for p in PASTAS if (p / f"{prefixo}_{ativo}.txt").exists()), None)
    if not arq:
        return {}
    linhas = arq.read_text(encoding="utf-8-sig").splitlines()
    cab = linhas[0].split("\t")
    idx = [cab.index(c) for c in cols if c in cab]
    if len(idx) != len(cols):
        return {}
    out = {}
    for l in linhas[1:]:
        p = l.split("\t")
        if not p[0].strip():
            continue
        v = [_num(p[i]) if len(p) > i else None for i in idx]
        if all(x is not None for x in v):
            out[datetime.strptime(p[0].strip(), "%d/%m/%Y").date()] = v if len(v) > 1 else v[0]
    return out


def ema(x, n):
    a, e, o = 2 / (n + 1), None, []
    for v in x:
        e = v if e is None else e + a * (v - e)
        o.append(e)
    return o


def sma(x, n):
    o, s = [None] * len(x), 0.0
    for i, v in enumerate(x):
        s += v
        if i >= n:
            s -= x[i - n]
        if i >= n - 1:
            o[i] = s / n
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


def montar(hoje):
    """Linhas (ativo-dia) com características e retornos futuros líquidos; peças como conjuntos de linhas."""
    di = ler("hist", "DI1FUT", ["Fechamento"])
    wdo = ler("hist", "WDOFUT", ["Fechamento"])
    sp = ler("hist", "ISPFUT", ["Fechamento"])
    spd = sorted(sp)
    ativos = sorted({f.stem[5:] for p in PASTAS if p.exists() for f in p.glob("hist_*.txt")} - MACRO)
    linhas = []          # dicts leves
    pecas = defaultdict(set)
    familia = {}

    def peca(nome, fam, cond, rid):
        familia[nome] = fam
        if cond:
            pecas[nome].add(rid)

    for a in ativos:
        px = ler("hist", a, ["Abertura", "Máxima", "Mínima", "Fechamento"])
        ob = ler("obv", a, ["OBV", "Média Móvel P [34]"])
        ds = sorted(d for d in px if d < hoje)
        if len(ds) < 260 or not ob:
            continue
        o = [px[d][0] for d in ds]; c = [px[d][3] for d in ds]
        m = [x - y for x, y in zip(ema(c, 12), ema(c, 26))]
        hist = [x - y for x, y in zip(m, ema(m, 9))]
        rs = ifr(c)
        e9, s21, s200, s20 = ema(c, 9), sma(c, 21), sma(c, 200), sma(c, 20)
        for i in range(205, len(ds) - 1):
            d, d0, d5 = ds[i], ds[i - 1], ds[i - 5]
            if d not in ob or d0 not in ob or d not in di or d0 not in di or d not in wdo or d0 not in wdo:
                continue
            fut = {h: 100 * (c[i + h] / c[i] - 1) - CUSTO for h in SAIDAS if i + h < len(c)}
            if len(fut) < len(SAIDAS):
                continue
            per = "desc" if d <= FIM_DESC else "val" if d <= FIM_VAL else "cofre"
            if a in ATIVOS_COFRE:
                per = "cofre"
            rid = len(linhas)
            linhas.append({"a": a, "d": d, "mes": (d.year, d.month), "ano": d.year, "per": per, "f": fut})
            # preço / técnico
            j = sum(1 for x in rs[i - 1:i] if x is None)
            peca("MACD histograma subindo", "macd_dir", hist[i] > hist[i - 1], rid)
            peca("MACD histograma caindo", "macd_dir", hist[i] < hist[i - 1], rid)
            peca("MACD histograma positivo", "macd_sin", hist[i] > 0, rid)
            peca("MACD histograma negativo", "macd_sin", hist[i] < 0, rid)
            peca("MACD virou para cima hoje", "macd_vir", hist[i] > 0 >= hist[i - 1], rid)
            peca("MACD virou para baixo hoje", "macd_vir", hist[i] < 0 <= hist[i - 1], rid)
            if j == 0:
                for lo, hi, nome in ((0, 30, "IFR abaixo de 30"), (30, 50, "IFR 30-50"), (50, 70, "IFR 50-70"), (70, 101, "IFR acima de 70")):
                    peca(nome, "ifr_niv", lo <= rs[i] < hi, rid)
                peca("IFR subindo", "ifr_dir", rs[i] > rs[i - 1], rid)
                peca("IFR caindo", "ifr_dir", rs[i] < rs[i - 1], rid)
            peca("OBV subindo", "obv_dir", ob[d][0] > ob[d0][0], rid)
            peca("OBV caindo", "obv_dir", ob[d][0] < ob[d0][0], rid)
            peca("OBV acima da média 34", "obv_niv", ob[d][0] > ob[d][1], rid)
            peca("OBV abaixo da média 34", "obv_niv", ob[d][0] < ob[d][1], rid)
            peca("Preço acima da MME9", "mm9", c[i] > e9[i], rid)
            peca("Preço abaixo da MME9", "mm9", c[i] < e9[i], rid)
            peca("Preço acima da MMA21", "mm21", c[i] > s21[i], rid)
            peca("Preço abaixo da MMA21", "mm21", c[i] < s21[i], rid)
            peca("Preço acima da MMA200", "mm200", c[i] > s200[i], rid)
            peca("Preço abaixo da MMA200", "mm200", c[i] < s200[i], rid)
            peca("MME9 acima da MMA21", "cruz", e9[i] > s21[i], rid)
            peca("MME9 abaixo da MMA21", "cruz", e9[i] < s21[i], rid)
            dp = (sum((x - s20[i]) ** 2 for x in c[i - 19:i + 1]) / 20) ** 0.5
            peca("Fechou abaixo da Bollinger inferior", "boll", c[i] < s20[i] - 2 * dp, rid)
            peca("Fechou acima da Bollinger superior", "boll", c[i] > s20[i] + 2 * dp, rid)
            peca("Máxima de 20 dias no fechamento", "rompe", c[i] >= max(c[i - 20:i]), rid)
            peca("Mínima de 20 dias no fechamento", "rompe", c[i] <= min(c[i - 20:i]), rid)
            r1, r5 = 100 * (c[i] / c[i - 1] - 1), 100 * (c[i] / c[i - 5] - 1)
            peca("Subiu mais de 2% no dia", "r1", r1 > 2, rid)
            peca("Caiu mais de 2% no dia", "r1", r1 < -2, rid)
            peca("Subiu mais de 5% em 5 dias", "r5", r5 > 5, rid)
            peca("Caiu mais de 5% em 5 dias", "r5", r5 < -5, rid)
            g = 100 * (o[i] / c[i - 1] - 1)
            peca("Abriu com gap de alta >1%", "gap", g > 1, rid)
            peca("Abriu com gap de baixa >1%", "gap", g < -1, rid)
            # macro (juros em pontos-base)
            bp = (di[d] - di[d0]) * 100
            for cond, nome in ((bp < -10, "Juros caem >10bp"), (-10 <= bp < -3, "Juros caem 3-10bp"),
                               (-3 <= bp <= 3, "Juros parados (±3bp)"), (3 < bp <= 10, "Juros sobem 3-10bp"),
                               (bp > 10, "Juros sobem >10bp")):
                peca(nome, "di1", cond, rid)
            if d5 in di:
                b5 = (di[d] - di[d5]) * 100
                peca("Juros caíram >20bp em 5 dias", "di5", b5 < -20, rid)
                peca("Juros subiram >20bp em 5 dias", "di5", b5 > 20, rid)
            vw = 100 * (wdo[d] / wdo[d0] - 1)
            for cond, nome in ((vw < -1, "Dólar cai >1%"), (-1 <= vw < -0.5, "Dólar cai 0,5-1%"),
                               (-0.5 <= vw <= 0.5, "Dólar estável (±0,5%)"), (0.5 < vw <= 1, "Dólar sobe 0,5-1%"),
                               (vw > 1, "Dólar sobe >1%")):
                peca(nome, "wdo1", cond, rid)
            if d5 in wdo:
                w5 = 100 * (wdo[d] / wdo[d5] - 1)
                peca("Dólar caiu >2% em 5 dias", "wdo5", w5 < -2, rid)
                peca("Dólar subiu >2% em 5 dias", "wdo5", w5 > 2, rid)
            k = bisect.bisect_left(spd, d)
            if k >= 6:
                v1 = 100 * (sp[spd[k - 1]] / sp[spd[k - 2]] - 1)
                v5 = 100 * (sp[spd[k - 1]] / sp[spd[k - 6]] - 1)
                for cond, nome in ((v1 < -1, "S&P caiu >1% ontem"), (-1 <= v1 < 0, "S&P caiu até 1% ontem"),
                                   (0 <= v1 <= 1, "S&P subiu até 1% ontem"), (v1 > 1, "S&P subiu >1% ontem")):
                    peca(nome, "sp1", cond, rid)
                peca("S&P caiu >3% em 5 dias", "sp5", v5 < -3, rid)
                peca("S&P subiu >3% em 5 dias", "sp5", v5 > 3, rid)
            # calendário
            peca(["Segunda", "Terça", "Quarta", "Quinta", "Sexta"][d.weekday()] + "-feira", "dia_sem", True, rid)
            ult = i + 3 >= len(ds) or ds[i + 3].month != d.month
            pri = ds[i - 3].month != d.month
            peca("Últimos 3 pregões do mês", "mes", ult, rid)
            peca("Primeiros 3 pregões do mês", "mes", pri, rid)
    return linhas, {k: frozenset(v) for k, v in pecas.items()}, familia


# ----------------------------------------------------------------------------- estatística
def p_normal(t):
    return 0.5 * math.erfc(t / math.sqrt(2))


def avaliar_todos(ids, linhas, per, base):
    """Uma passada: devolve {(h, lado): estatísticas} para todas as saídas e os dois lados."""
    n = len(ids)
    if n < 30:
        return {}
    acc = {h: (defaultdict(float), defaultdict(int), defaultdict(float), defaultdict(float), [0.0]) for h in SAIDAS}
    for r in ids:
        L = linhas[r]
        mes, ano, a, f = L["mes"], L["ano"], L["a"], L["f"]
        for h in SAIDAS:
            soma, cont, anos, ativos, tot = acc[h]
            x = f[h] - base[(per, h)]
            soma[mes] += x; cont[mes] += 1; anos[ano] += x; ativos[a] += x; tot[0] += x
    out = {}
    for h in SAIDAS:
        soma, cont, anos, ativos, tot = acc[h]
        G = len(soma)
        if G < 12:
            continue
        m = tot[0] / n
        var = sum((soma[g] - cont[g] * m) ** 2 for g in soma) / n ** 2 * G / (G - 1)
        t = m / math.sqrt(var) if var > 0 else 0.0
        for lado in (1, -1):
            out[(h, lado)] = {"n": n, "exc": lado * m, "t": lado * t, "p": p_normal(lado * t),
                              "anos_pos": sum(1 for v in anos.values() if lado * v > 0) / len(anos),
                              "ativos_pos": sum(1 for v in ativos.values() if lado * v > 0) / len(ativos)}
    return out


def avaliar(ids, linhas, h, lado, per, base):
    return avaliar_todos(ids, linhas, per, base).get((h, lado))


def bh(pvals, q):
    """Benjamini-Hochberg: devolve o maior p aceito."""
    ps = sorted(pvals)
    m = len(ps)
    lim = 0.0
    for k, p in enumerate(ps, 1):
        if p <= q * k / m:
            lim = p
    return lim


# ----------------------------------------------------------------------------- busca
def rodar(orcamento=4000, semente=None, embaralhar=False, linhas=None, pecas=None, familia=None, estado=None):
    rnd = random.Random(semente if semente is not None else int(time.time()))
    if embaralhar:  # quebra a ligação entre sinal e futuro, mantendo a distribuição
        por_ativo = defaultdict(list)
        for i, L in enumerate(linhas):
            por_ativo[L["a"]].append(i)
        novas = [dict(L) for L in linhas]
        for a, idx in por_ativo.items():
            desl = rnd.randint(250, max(251, len(idx) - 250))
            for k, i in enumerate(idx):
                novas[i]["f"] = linhas[idx[(k + desl) % len(idx)]]["f"]
        linhas = novas
    periodo = defaultdict(set)
    for i, L in enumerate(linhas):
        periodo[L["per"]].add(i)
    periodo = {k: frozenset(v) for k, v in periodo.items()}
    base = {(per, h): sum(linhas[i]["f"][h] for i in ids) / len(ids) for per, ids in periodo.items() for h in SAIDAS}
    pd = {k: v & periodo["desc"] for k, v in pecas.items()}
    nomes = [k for k, v in pd.items() if len(v) >= MIN_OPS]
    fit = (estado or {}).get("aptidao", {})
    testados = {}

    def testar(combo):
        chave = " + ".join(sorted(combo))
        if chave in testados:
            return
        fams = [familia[c] for c in combo]
        if len(set(fams)) < len(fams):
            return
        ids = pd[combo[0]]
        for c in combo[1:]:
            ids = ids & pd[c]
            if len(ids) < MIN_OPS:
                return
        if len(ids) < MIN_OPS:
            return
        for (h, lado), r in avaliar_todos(ids, linhas, "desc", base).items():
            testados[(chave, h, lado)] = (combo, r)

    for a in nomes:
        testar((a,))
    for i, a in enumerate(nomes):
        for b in nomes[i + 1:]:
            testar((a, b))
    # evolução: parte das melhores e acrescenta peças, preferindo as de maior aptidão aprendida
    pesos = [max(0.2, 1 + fit.get(n, 0.0)) for n in nomes]
    top = []
    for it in range(orcamento):
        if it % 200 == 0:
            top = sorted(testados.values(), key=lambda v: -v[1]["t"])[:300]
        if not top:
            break
        combo, _r = rnd.choice(top)
        if len(combo) >= 3:
            tira = rnd.choice(combo)
            combo = tuple(c for c in combo if c != tira)
        nova = rnd.choices(nomes, weights=pesos)[0]
        if nova not in combo:
            testar(tuple(combo) + (nova,))
    return linhas, periodo, base, testados


def julgar(linhas, periodo, base, testados, pecas, registrar_cofre=True):
    todos = list(testados.items())
    lim = bh([r["p"] for _, (_, r) in todos], FDR_Q)
    passa1 = [(k, c, r) for k, (c, r) in todos
              if r["p"] <= lim and r["exc"] > 0 and r["anos_pos"] >= 0.6 and r["ativos_pos"] >= 0.6]
    passa1.sort(key=lambda x: -x[2]["t"])
    # tira quase-duplicatas
    finalistas, vistos, usadas = [], [], []
    for k, c, r in passa1:
        ids = frozenset.intersection(*[pecas[x] for x in c])
        if any(len(ids & v) / max(1, len(ids | v)) > 0.5 for v in vistos):
            continue
        # diversidade de temas: no máximo 1 peça em comum com qualquer finalista já escolhida
        if any(len(set(c) & u) > 1 or (len(c) == 1 and set(c) <= u) for u in usadas):
            continue
        vistos.append(ids)
        usadas.append(set(c))
        finalistas.append((k, c, r, ids))
        if len(finalistas) >= 30:
            break
    res_val, passa2 = [], []
    z2 = _z(1 - 0.05 / max(1, len(finalistas)))
    for k, c, r, ids in finalistas:
        chave, h, lado = k
        rv = avaliar(ids & periodo.get("val", frozenset()), linhas, h, lado, "val", base)
        ok = bool(rv and rv["exc"] > 0 and rv["t"] >= z2)
        res_val.append((k, r, rv, ok))
        if ok:
            passa2.append((k, c, r, rv, ids))
    res_cofre = []
    if passa2:
        aberturas = _aberturas() + len(passa2)
        zc = _z(1 - 0.05 / aberturas)
        for k, c, r, rv, ids in passa2[:10]:
            chave, h, lado = k
            rc = avaliar(ids & periodo.get("cofre", frozenset()), linhas, h, lado, "cofre", base)
            ok = bool(rc and rc["exc"] > 0 and rc["t"] >= zc)
            res_cofre.append((k, r, rv, rc, ok, zc))
            if registrar_cofre:
                DIARIO.mkdir(exist_ok=True)
                with open(COFRE_LOG, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"quando": datetime.now().isoformat(timespec="seconds"), "candidata": chave,
                                        "saida": h, "lado": "compra" if lado == 1 else "venda",
                                        "cofre": rc, "aprovada": ok}, ensure_ascii=False, default=str) + "\n")
    return lim, passa1, finalistas, res_val, res_cofre, z2


def _z(p):
    lo, hi = 0.0, 10.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if 1 - p_normal(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _aberturas():
    if not COFRE_LOG.exists():
        return 0
    return sum(1 for l in COFRE_LOG.read_text(encoding="utf-8").splitlines() if l.strip())


def _fmt(k):
    chave, h, lado = k
    return f"{'COMPRA' if lado == 1 else 'VENDA'} quando [{chave}], sai em {h} pregões"


def main(orcamento=4000):
    t0 = time.time()
    hoje = datetime.now().date()
    estado = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {"rodadas": 0, "aptidao": {}, "testes_total": 0}
    linhas, pecas, familia = montar(hoje)
    _, periodo, base, testados = rodar(orcamento, None, False, linhas, pecas, familia, estado)
    lim, passa1, finalistas, res_val, res_cofre, z2 = julgar(linhas, periodo, base, testados, pecas)
    # sanidade: mesma busca com futuro embaralhado (sem abrir cofre)
    l2, per2, base2, test2 = rodar(orcamento // 4, 123, True, linhas, pecas, familia, estado)
    lim_e, passa1_e, fin_e, val_e, _, _ = julgar(l2, per2, base2, test2, pecas, registrar_cofre=False)
    falsos_val = sum(1 for x in val_e if x[3])

    # aprendizado: aptidão média (t na descoberta) de cada peça, acumulada entre rodadas
    melhor = {}
    for (chave, h, lado), (combo, r) in testados.items():  # melhor lado/saída de cada combinação
        if chave not in melhor or r["t"] > melhor[chave][1]:
            melhor[chave] = (combo, r["t"])
    soma, cont = defaultdict(float), defaultdict(int)
    for combo, t in melhor.values():
        for p in combo:
            soma[p] += max(-3.0, min(3.0, t)) / 3
            cont[p] += 1
    apt = estado.get("aptidao", {})
    for p in soma:
        novo = soma[p] / cont[p]
        apt[p] = round(0.7 * apt.get(p, novo) + 0.3 * novo, 4)
    estado.update({"rodadas": estado.get("rodadas", 0) + 1, "aptidao": apt,
                   "testes_total": estado.get("testes_total", 0) + len(testados),
                   "ultima": datetime.now().isoformat(timespec="seconds")})
    DIARIO.mkdir(exist_ok=True)
    ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")

    nd = len(periodo.get("desc", ())); nv = len(periodo.get("val", ())); nc = len(periodo.get("cofre", ()))
    aprovadas = [x for x in res_cofre if x[4]]
    L = [f"# Motor de descoberta — rodada {estado['rodadas']} ({datetime.now():%d/%m/%Y %H:%M}, {time.time() - t0:.0f}s)",
         f"Linhas ativo-dia: descoberta {nd} | validação {nv} | cofre {nc}. Peças disponíveis: {len(pecas)}. "
         f"Ativos do cofre (nunca usados para descobrir): {', '.join(sorted(ATIVOS_COFRE))}.",
         f"Combinações testadas nesta rodada: {len(testados)} (acumulado: {estado['testes_total']}). "
         f"Aberturas do cofre até hoje: {_aberturas()}.",
         "",
         "## Resultado",
         f"- Trava 1 (descoberta, falsas descobertas ≤{int(FDR_Q * 100)}%, consistência em anos e ativos): **{len(passa1)}** combinações; "
         f"{len(finalistas)} finalistas diferentes entre si.",
         f"- Trava 2 (validação 2017-2020, t ≥ {z2:.2f}): **{sum(1 for x in res_val if x[3])}**.",
         f"- Trava 3 (cofre): **{len(aprovadas)} aprovada(s)** de {len(res_cofre)} testada(s).",
         f"- Sanidade (futuro embaralhado): {len(passa1_e)} passariam a trava 1 e {falsos_val} a trava 2. "
         + ("OK: o juiz não se deixa enganar por acaso." if falsos_val == 0 else "ATENÇÃO: o juiz deixou passar acaso; desconfie."),
         ]
    if aprovadas:
        L.append("\n## APROVADAS NO COFRE (candidatas para acompanhar no papel; não operar ainda)")
        for k, r, rv, rc, ok, zc in aprovadas:
            L.append(f"- {_fmt(k)} | descoberta {r['exc']:+.2f}% (n={r['n']}) | validação {rv['exc']:+.2f}% (n={rv['n']}) | "
                     f"cofre {rc['exc']:+.2f}% (n={rc['n']}, t={rc['t']:.2f} ≥ {zc:.2f})")
    if res_cofre:
        L.append("\n## Abriram o cofre")
        for k, r, rv, rc, ok, zc in res_cofre:
            L.append(f"- {'APROVADA' if ok else 'reprovada'}: {_fmt(k)} | cofre "
                     + (f"{rc['exc']:+.2f}% por operação (n={rc['n']}, t={rc['t']:.2f}; precisava {zc:.2f})" if rc else "sem dados"))
    L.append("\n## Finalistas da descoberta e o que aconteceu na validação")
    L.append("| candidata | descoberta | validação | passou? |")
    L.append("|---|---|---|---|")
    for k, r, rv, ok in res_val[:20]:
        L.append(f"| {_fmt(k)} | {r['exc']:+.2f}% (n={r['n']}, t={r['t']:.1f}) | "
                 + (f"{rv['exc']:+.2f}% (n={rv['n']}, t={rv['t']:.1f})" if rv else "sem dados") + f" | {'sim' if ok else 'não'} |")
    melhores = sorted(apt.items(), key=lambda x: -x[1])
    L.append("\n## O que o motor aprendeu sobre as peças (aptidão acumulada; usada para guiar a próxima rodada)")
    L.append("Mais promissoras: " + "; ".join(f"{n} ({v:+.2f})" for n, v in melhores[:8]))
    L.append("Menos promissoras: " + "; ".join(f"{n} ({v:+.2f})" for n, v in melhores[-6:]))
    L.append("\nRetornos líquidos de 0,10% por operação; excesso = acima de comprar (ou vender) qualquer dia no mesmo período. "
             "Não é recomendação de investimento.")
    texto = "\n".join(L)
    RELATORIO.write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4000)
