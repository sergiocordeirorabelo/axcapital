"""
EXPLORADOR AUTÔNOMO: fuça sozinho até encontrar vantagem (edge) que sobreviva a dados nunca vistos.

Como ele pensa
- Características: ~40 medidas calculadas de cada ativo-dia (retornos de 1 a 60 dias, distância de
  médias, IFR 2/9/14, MACD, OBV, volatilidade, posição do fechamento no candle, gaps, juros em
  pontos-base, dólar e S&P em vários prazos, calendário).
- Peças: "característica acima/abaixo/entre faixas" com cortes nos decis calculados SÓ no período
  de descoberta (sem espiar o futuro).
- Busca: sorteia combinações de 1 a 3 peças + lado (compra/venda) + saída (3, 5, 10, 20 pregões),
  depois MUTA as melhores (muda a faixa, troca a característica, põe/tira peça). Aprende quais
  características rendem e passa a sortear mais essas.
- Juiz com régua cumulativa (quanto mais procura, mais exige):
    1) descoberta jun/2005-2016 (ativos de estudo): t >= 3, positiva em >= 60% dos anos e dos ativos;
    2) validação 2017-2020: t >= z(0,05 / total de candidatas JÁ validadas na vida do explorador);
    3) cofre 2021-hoje (todos os ativos): t >= z(0,05 / total de aberturas do cofre na vida);
    4) ativos nunca usados (WEGE3, LREN3, SUZB3, 2005-2020): positiva com t >= 1,65.
  Execução realista: decide com o fechamento, compra na ABERTURA do dia seguinte, custo 0,10%.
  Achou no cofre -> grava em diario/explorador_achados.md e para (não opera nada).
- Pede dados: diario/explorador_pedidos.json lista ativos que ele quer estudar (a rotina noturna
  exporta do Profit com profit_core.salvar_clipboard).

Uso (pelo conector: executar_acao modulo='explorador'):
  iniciar(minutos=30)  -> roda em segundo plano, sem travar o Claude
  status()             -> progresso, melhores quase-achados, pedidos de dados
  parar()              -> para na próxima volta
  python explorador.py --minutos 30   (direto no computador)
"""
import bisect
import json
import math
import os
import random
import subprocess
import sys
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
PASTAS = [BASE / "historico", BASE]
DIARIO = BASE / "diario"
ESTADO = DIARIO / "explorador_estado.json"
PROGRESSO = DIARIO / "explorador_progresso.json"
ACHADOS = DIARIO / "explorador_achados.md"
PEDIDOS = DIARIO / "explorador_pedidos.json"
PARAR = DIARIO / "explorador_parar"
LOG = DIARIO / "explorador_log.jsonl"
MACRO = {"DI1FUT", "WDOFUT", "ISPFUT"}
ATIVOS_COFRE = {"WEGE3", "LREN3", "SUZB3"}
INICIO, FIM_DESC, FIM_VAL = date(2005, 6, 1), date(2016, 12, 31), date(2020, 12, 31)
CUSTO = 0.10
JUIZ = 2  # versão das regras do juiz (1 tinha o defeito do cofre com dados dos anos 90)
SAIDAS = (3, 5, 10, 20)
MIN_OPS = 150
UNIVERSO = ["PETR4", "VALE3", "ITUB4", "BBAS3", "IRBR3", "BBDC4", "ITSA4", "ABEV3", "WEGE3", "SUZB3",
            "GGBR4", "LREN3", "B3SA3", "PETR3", "BBDC3", "RENT3", "EQTL3", "CMIG4", "CSNA3", "USIM5",
            "EMBR3", "RADL3", "JBSS3", "BRFS3", "CPLE6", "SBSP3", "TIMS3", "VIVT3", "HYPE3", "MULT3",
            "CYRE3", "MRVE3", "GOAU4", "BRAP4", "KLBN11", "CSAN3", "TAEE11", "ENGI11", "SANB11", "BPAC11"]


# ============================================================== dados e características
def _num(s):
    s = (s or "").strip()
    return float(s.replace(".", "").replace(",", ".")) if s else None


def ler(prefixo, ativo, cols):
    arq = next((p / f"{prefixo}_{ativo}.txt" for p in PASTAS if (p / f"{prefixo}_{ativo}.txt").exists()), None)
    if not arq:
        return {}
    linhas = arq.read_text(encoding="utf-8-sig").splitlines()
    cab = linhas[0].split("\t")
    if any(c not in cab for c in cols):
        return {}
    idx = [cab.index(c) for c in cols]
    out = {}
    for l in linhas[1:]:
        p = l.split("\t")
        if not p[0].strip():
            continue
        v = [_num(p[i]) if len(p) > i else None for i in idx]
        if all(x is not None for x in v):
            out[datetime.strptime(p[0].strip(), "%d/%m/%Y").date()] = v if len(v) > 1 else v[0]
    return out


def ativos_disponiveis():
    return sorted({f.stem[5:] for p in PASTAS if p.exists() for f in p.glob("hist_*.txt")} - MACRO)


def _ema(x, n):
    a, e, o = 2 / (n + 1), None, []
    for v in x:
        e = v if e is None else e + a * (v - e)
        o.append(e)
    return o


def _sma(x, n):
    o, s = [None] * len(x), 0.0
    for i, v in enumerate(x):
        s += v
        if i >= n:
            s -= x[i - n]
        if i >= n - 1:
            o[i] = s / n
    return o


def _ifr(c, n):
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


def _pct(a, b):
    return 100 * (a / b - 1) if b else None


def carregar(hoje=None):
    hoje = hoje or date.today()
    di = ler("hist", "DI1FUT", ["Fechamento"])
    wdo = ler("hist", "WDOFUT", ["Fechamento"])
    sp = ler("hist", "ISPFUT", ["Fechamento"])
    spd = sorted(sp)
    di_d = sorted(di)
    nomes = None
    linhas, X = [], []
    for a in ativos_disponiveis():
        px = ler("hist", a, ["Abertura", "Máxima", "Mínima", "Fechamento"])
        ob = ler("obv", a, ["OBV", "Média Móvel P [34]"])
        ds = sorted(d for d in px if d < hoje)
        if len(ds) < 300 or not ob:
            continue
        o = [px[d][0] for d in ds]; h = [px[d][1] for d in ds]
        lo = [px[d][2] for d in ds]; c = [px[d][3] for d in ds]
        m = [x - y for x, y in zip(_ema(c, 12), _ema(c, 26))]
        hist = [x - y for x, y in zip(m, _ema(m, 9))]
        r2, r9, r14 = _ifr(c, 2), _ifr(c, 9), _ifr(c, 14)
        mm = {n: (_ema(c, n) if n in (9,) else _sma(c, n)) for n in (5, 9, 21, 50, 100, 200)}
        s20 = _sma(c, 20)
        for i in range(205, len(ds)):
            d = ds[i]
            if d < INICIO:
                continue
            if d not in ob or ds[i - 1] not in ob or ds[i - 5] not in ob or ds[i - 20] not in ob:
                continue
            # execução realista: decide à noite, compra na ABERTURA do dia seguinte, vende no fechamento de D+k
            fut = {k: _pct(c[i + k], o[i + 1]) - CUSTO for k in SAIDAS if i + k < len(c)}
            if len(fut) < len(SAIDAS):
                continue
            ret = {k: _pct(c[i], c[i - k]) for k in (1, 2, 3, 5, 10, 20, 60)}
            dp = (sum((x - s20[i]) ** 2 for x in c[i - 19:i + 1]) / 20) ** 0.5
            vol20 = (sum((_pct(c[j], c[j - 1])) ** 2 for j in range(i - 19, i + 1)) / 20) ** 0.5
            vol60 = (sum((_pct(c[j], c[j - 1])) ** 2 for j in range(i - 59, i + 1)) / 60) ** 0.5
            amp = h[i] - lo[i]
            f = {
                **{f"Retorno {k}d (%)": ret[k] for k in ret},
                **{f"Distância da média {n} (%)": _pct(c[i], mm[n][i]) for n in mm},
                "MME9 vs MMA21 (%)": _pct(mm[9][i], mm[21][i]),
                "MMA50 vs MMA200 (%)": _pct(mm[50][i], mm[200][i]),
                "MACD histograma": hist[i] / c[i] * 100,
                "MACD histograma, variação no dia": (hist[i] - hist[i - 1]) / c[i] * 100,
                "IFR 2": r2[i], "IFR 9": r9[i], "IFR 14": r14[i],
                "IFR 9, variação no dia": r9[i] - r9[i - 1],
                "OBV variação 1d (rel.)": (ob[d][0] - ob[ds[i - 1]][0]) / (abs(ob[ds[i - 20]][0]) + 1),
                "OBV variação 5d (rel.)": (ob[d][0] - ob[ds[i - 5]][0]) / (abs(ob[ds[i - 20]][0]) + 1),
                "OBV vs média 34 (rel.)": (ob[d][0] - ob[d][1]) / (abs(ob[d][1]) + 1),
                "Bollinger %b (20)": (c[i] - (s20[i] - 2 * dp)) / (4 * dp) if dp else None,
                "Volatilidade 20d (%)": vol20,
                "Volatilidade 20d / 60d": vol20 / vol60 if vol60 else None,
                "Amplitude do dia (%)": amp / c[i] * 100,
                "Fechamento na faixa do dia (0=mín, 1=máx)": (c[i] - lo[i]) / amp if amp else None,
                "Gap de abertura (%)": _pct(o[i], c[i - 1]),
                "Distância da máxima de 20d (%)": _pct(c[i], max(h[i - 19:i + 1])),
                "Distância da mínima de 20d (%)": _pct(c[i], min(lo[i - 19:i + 1])),
                "Distância da máxima de 60d (%)": _pct(c[i], max(h[i - 59:i + 1])),
                "Dia da semana (0=seg)": d.weekday(),
                "Dia do mês": d.day,
                "Mês": d.month,
            }
            for k in (1, 5, 20):
                d0 = ds[i - k]
                f[f"Juros DI {k}d (pontos-base)"] = (di[d] - di[d0]) * 100 if d in di and d0 in di else None
                f[f"Dólar {k}d (%)"] = _pct(wdo[d], wdo[d0]) if d in wdo and d0 in wdo else None
            q = bisect.bisect_left(di_d, d)
            if q >= 20 and d in di:
                f["Juros DI vs média 20d (pontos-base)"] = (di[d] - sum(di[x] for x in di_d[q - 20:q]) / 20) * 100
            q = bisect.bisect_left(spd, d)  # só fechamentos ANTERIORES ao dia (sem espiar)
            for k in (1, 5, 20):
                f[f"S&P até ontem {k}d (%)"] = _pct(sp[spd[q - 1]], sp[spd[q - 1 - k]]) if q - 1 - k >= 0 else None
            if nomes is None:
                nomes = list(f)
            if d > FIM_VAL:
                per = "cofre"            # 2021 em diante, todos os ativos
            elif a in ATIVOS_COFRE:
                per = "novos"            # ativos nunca usados, 2005-2020
            else:
                per = "desc" if d <= FIM_DESC else "val"
            linhas.append({"a": a, "d": d, "mes": (d.year, d.month), "ano": d.year, "per": per, "fut": fut})
            X.append([f.get(n) for n in nomes])
    return linhas, X, nomes


# ============================================================== estatística
def _p(t):
    return 0.5 * math.erfc(t / math.sqrt(2))


def _z(alfa):
    lo, hi = 0.0, 12.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if _p(mid) > alfa:
            lo = mid
        else:
            hi = mid
    return hi


def avaliar(ids, linhas, per, base, k, lado):
    n = len(ids)
    if n < 30:
        return None
    soma, cont, anos, ativos = defaultdict(float), defaultdict(int), defaultdict(float), defaultdict(float)
    tot = 0.0
    b = base[(per, k)]
    for r in ids:
        L = linhas[r]
        x = lado * (L["fut"][k] - b)
        soma[L["mes"]] += x; cont[L["mes"]] += 1; anos[L["ano"]] += x; ativos[L["a"]] += x; tot += x
    G = len(soma)
    if G < 12:
        return None
    m = tot / n
    var = sum((soma[g] - cont[g] * m) ** 2 for g in soma) / n ** 2 * G / (G - 1)
    t = m / math.sqrt(var) if var > 0 else 0.0
    return {"n": n, "exc": m, "t": t,
            "anos_pos": sum(1 for v in anos.values() if v > 0) / len(anos),
            "ativos_pos": sum(1 for v in ativos.values() if v > 0) / len(ativos)}


# ============================================================== o explorador
class Explorador:
    def __init__(self, embaralhar=False, semente=None):
        self.rnd = random.Random(semente)
        self.linhas, self.X, self.nomes = carregar()
        if embaralhar:  # sanidade: quebra a ligação sinal -> futuro
            por = defaultdict(list)
            for i, L in enumerate(self.linhas):
                por[L["a"]].append(i)
            futs = [L["fut"] for L in self.linhas]
            for idx in por.values():
                desl = self.rnd.randint(250, max(251, len(idx) - 250))
                for j, i in enumerate(idx):
                    self.linhas[i] = dict(self.linhas[i], fut=futs[idx[(j + desl) % len(idx)]])
        self.periodo = defaultdict(set)
        for i, L in enumerate(self.linhas):
            self.periodo[L["per"]].add(i)
        self.base = {(p, k): sum(self.linhas[i]["fut"][k] for i in ids) / len(ids)
                     for p, ids in self.periodo.items() for k in SAIDAS}
        # decis de cada característica, só com o período de descoberta
        self.cortes = []
        desc = sorted(self.periodo["desc"])
        for j in range(len(self.nomes)):
            vals = sorted(self.X[i][j] for i in desc if self.X[i][j] is not None)
            if len(vals) < 500:
                self.cortes.append(None)
                continue
            qs = sorted({vals[int(len(vals) * q / 10)] for q in range(1, 10)})
            self.cortes.append(qs)
        self.cache = {}
        self.estado = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() and not embaralhar else {}
        if self.estado.get("juiz") != JUIZ:  # regras do juiz mudaram: começa a contagem do zero
            self.estado = {"juiz": JUIZ}
        self.estado.setdefault("testes", 0)
        self.estado.setdefault("validadas", 0)
        self.estado.setdefault("cofre", 0)
        self.estado.setdefault("aptidao", {})
        self.estado.setdefault("quase", [])
        self.estado.setdefault("achados", [])
        self.vistos = set()

    # peça = (característica j, faixa lo..hi em índices de decil: 0..len(cortes))
    def _ids(self, peca, per):
        chave = (peca, per)
        if chave in self.cache:
            return self.cache[chave]
        j, a, b = peca
        cs = self.cortes[j]
        lo = -math.inf if a == 0 else cs[a - 1]
        hi = math.inf if b >= len(cs) else cs[b]
        s = frozenset(i for i in self.periodo[per] if self.X[i][j] is not None and lo <= self.X[i][j] < hi)
        if len(self.cache) > 3000:
            self.cache.clear()
        self.cache[chave] = s
        return s

    def _peca_aleatoria(self):
        aptos = [j for j, c in enumerate(self.cortes) if c]
        pesos = [max(0.15, 1 + self.estado["aptidao"].get(self.nomes[j], 0.0)) for j in aptos]
        j = self.rnd.choices(aptos, weights=pesos)[0]
        nb = len(self.cortes[j]) + 1
        larg = min(self.rnd.choice((1, 2, 3, 5)), nb - 1)
        a = self.rnd.randint(0, max(0, nb - larg))
        if self.rnd.random() < 0.3:  # extremos (cauda) são as hipóteses mais clássicas
            a = 0 if self.rnd.random() < 0.5 else max(0, nb - larg)
        return (j, a, min(nb, a + larg))

    def _mutar(self, combo):
        combo = list(combo)
        acao = self.rnd.random()
        if acao < 0.4:  # mexe na faixa de uma peça
            i = self.rnd.randrange(len(combo))
            j, a, b = combo[i]
            nb = len(self.cortes[j]) + 1
            d = self.rnd.choice((-1, 1))
            if self.rnd.random() < 0.5:
                a, b = max(0, a + d), min(nb, b + d)
            else:
                b = max(a + 1, min(nb, b + d))
            if a < b:
                combo[i] = (j, a, b)
        elif acao < 0.7 and len(combo) < 3:
            combo.append(self._peca_aleatoria())
        elif acao < 0.85 and len(combo) > 1:
            combo.pop(self.rnd.randrange(len(combo)))
        else:
            combo[self.rnd.randrange(len(combo))] = self._peca_aleatoria()
        js = [p[0] for p in combo]
        if len(set(js)) < len(js) or any(a == 0 and b >= len(self.cortes[j]) + 1 for j, a, b in combo):
            return None  # peça repetida ou peça que não restringe nada
        return tuple(sorted(combo))

    def _descricao(self, combo, k, lado):
        partes = []
        for j, a, b in combo:
            cs = self.cortes[j]
            lo = None if a == 0 else cs[a - 1]
            hi = None if b >= len(cs) else cs[b]
            fmt = lambda v: f"{v:.2f}".replace(".", ",")
            if lo is None and hi is None:
                continue
            if lo is None:
                partes.append(f"{self.nomes[j]} < {fmt(hi)}")
            elif hi is None:
                partes.append(f"{self.nomes[j]} ≥ {fmt(lo)}")
            else:
                partes.append(f"{self.nomes[j]} entre {fmt(lo)} e {fmt(hi)}")
        return f"{'COMPRA' if lado == 1 else 'VENDA'} quando " + " E ".join(partes) + f"; sai em {k} pregões"

    def _testar(self, combo):
        ids = None
        for p in combo:
            s = self._ids(p, "desc")
            ids = s if ids is None else ids & s
            if len(ids) < MIN_OPS:
                return []
        out = []
        for k in SAIDAS:
            for lado in (1, -1):
                chave = (combo, k, lado)
                if chave in self.vistos:
                    continue
                self.vistos.add(chave)
                self.estado["testes"] += 1
                r = avaliar(ids, self.linhas, "desc", self.base, k, lado)
                if r:
                    out.append((combo, k, lado, r))
        return out

    def _julgar(self, combo, k, lado, r, abrir_cofre=True):
        """Devolve 'achado', 'validada', 'quase' ou None."""
        if not (r["t"] >= 3.0 and r["exc"] > 0 and r["anos_pos"] >= 0.6 and r["ativos_pos"] >= 0.6):
            return None
        self.estado["validadas"] += 1
        zv = _z(0.05 / self.estado["validadas"])
        ids_v = frozenset.intersection(*[self._ids(p, "val") for p in combo])
        rv = avaliar(ids_v, self.linhas, "val", self.base, k, lado)
        desc = self._descricao(combo, k, lado)
        if not rv or rv["exc"] <= 0 or rv["t"] < zv:
            if rv and rv["exc"] > 0 and rv["t"] >= 1.5:
                self._quase(desc, r, rv, None, zv)
            return None
        if not abrir_cofre:
            return "validada"
        self.estado["cofre"] += 1
        zc = _z(0.05 / self.estado["cofre"])
        ids_c = frozenset.intersection(*[self._ids(p, "cofre") for p in combo])
        rc = avaliar(ids_c, self.linhas, "cofre", self.base, k, lado)
        ids_n = frozenset.intersection(*[self._ids(p, "novos") for p in combo])
        rn = avaliar(ids_n, self.linhas, "novos", self.base, k, lado)
        # aprovado só se funcionar no período recente (2021+) E nos ativos nunca vistos (2005-2020)
        aprovado = bool(rc and rc["exc"] > 0 and rc["t"] >= zc and rn and rn["exc"] > 0 and rn["t"] >= 1.65)
        rc = dict(rc, novos=rn) if rc else rc
        DIARIO.mkdir(exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"quando": datetime.now().isoformat(timespec="seconds"), "candidata": desc,
                                "desc": r, "val": rv, "cofre": rc, "regua_cofre": zc, "aprovada": aprovado},
                               ensure_ascii=False) + "\n")
        if aprovado:
            self.estado["achados"].append({"quando": datetime.now().isoformat(timespec="seconds"), "regra": desc,
                                           "desc": r, "val": rv, "cofre": rc})
            return "achado"
        self._quase(desc, r, rv, rc, zv)
        return "validada"

    def _quase(self, desc, r, rv, rc, zv):
        q = {"regra": desc, "desc": round(r["exc"], 2), "t_desc": round(r["t"], 1),
             "val": round(rv["exc"], 2), "t_val": round(rv["t"], 1), "regua_val": round(zv, 2),
             "cofre": round(rc["exc"], 2) if rc else None, "t_cofre": round(rc["t"], 1) if rc else None}
        self.estado["quase"] = sorted([x for x in self.estado["quase"] if x["regra"] != desc] + [q],
                                      key=lambda x: -x["t_val"])[:15]

    def rodar(self, minutos=10, abrir_cofre=True, salvar=True):
        t0 = time.time()
        pop = []  # (pontuação, combo)
        achou = None
        voltas = 0
        self.passaram_validacao = 0
        while time.time() - t0 < minutos * 60:
            if PARAR.exists() and salvar:
                PARAR.unlink(missing_ok=True)
                break
            voltas += 1
            if pop and self.rnd.random() < 0.7:
                combo = self._mutar(self.rnd.choice(pop[:40])[1])
            else:
                combo = tuple(sorted(self._peca_aleatoria() for _ in range(self.rnd.choice((1, 2, 2, 3)))))
                if len({p[0] for p in combo}) < len(combo):
                    combo = None
            if not combo:
                continue
            res_combo = self._testar(combo)
            if res_combo:  # aprende com o MELHOR lado/saída da combinação (senão compra e venda se anulam)
                melhor = max(r["t"] for _, _, _, r in res_combo)
                for p in combo:
                    nome = self.nomes[p[0]]
                    a = self.estado["aptidao"].get(nome, 0.0)
                    self.estado["aptidao"][nome] = round(0.98 * a + 0.02 * max(-1, min(1, (melhor - 1.5) / 2)), 4)
            for c, k, lado, r in res_combo:
                pop.append((r["t"], c))
                res = self._julgar(c, k, lado, r, abrir_cofre)
                if res in ("validada", "achado"):
                    self.passaram_validacao += 1
                if res == "achado":
                    achou = self._descricao(c, k, lado)
                    break
            if achou:
                break
            if voltas % 300 == 0:
                pop = sorted(set(pop), key=lambda x: -x[0])[:200]
                if salvar:
                    self._salvar(t0, voltas, rodando=True)
        if salvar:
            self._salvar(t0, voltas, rodando=False, achou=achou)
        return achou

    def _salvar(self, t0, voltas, rodando, achou=None):
        DIARIO.mkdir(exist_ok=True)
        ESTADO.write_text(json.dumps(self.estado, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        PROGRESSO.write_text(json.dumps({
            "rodando": rodando, "atualizado": datetime.now().isoformat(timespec="seconds"),
            "minutos_nesta_sessao": round((time.time() - t0) / 60, 1), "voltas": voltas,
            "testes_na_vida": self.estado["testes"], "candidatas_validadas_na_vida": self.estado["validadas"],
            "aberturas_do_cofre_na_vida": self.estado["cofre"],
            "regua_validacao_agora": round(_z(0.05 / max(1, self.estado["validadas"])), 2),
            "regua_cofre_agora": round(_z(0.05 / max(1, self.estado["cofre"] + 1)), 2),
            "ativos_estudados": sorted({L["a"] for L in self.linhas}), "achou": achou,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        if self.estado["achados"]:
            L = ["# Achados do explorador (passaram no cofre) — acompanhar no papel antes de qualquer uso"]
            for a in self.estado["achados"]:
                L.append(f"- {a['quando']}: {a['regra']} | descoberta {a['desc']['exc']:+.2f}% (t={a['desc']['t']:.1f}) | "
                         f"validação {a['val']['exc']:+.2f}% (t={a['val']['t']:.1f}) | cofre {a['cofre']['exc']:+.2f}% "
                         f"(n={a['cofre']['n']}, t={a['cofre']['t']:.1f})")
            ACHADOS.write_text("\n".join(L), encoding="utf-8")
        tem = set(ativos_disponiveis())
        PEDIDOS.write_text(json.dumps({"exportar": [a for a in UNIVERSO if a not in tem][:5],
                                       "motivo": "mais ativos = mais dados nunca vistos para testar"},
                                      ensure_ascii=False, indent=1), encoding="utf-8")


# ============================================================== controle (pelo conector)
def iniciar(minutos: int = 30) -> str:
    """Começa a explorar em segundo plano por N minutos (não trava o Claude)."""
    p = _ler_progresso()
    if p.get("rodando") and (time.time() - _ts(p.get("atualizado"))) < 300:
        return "Já está explorando. Use status()."
    PARAR.unlink(missing_ok=True)
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    exe = str(pyw if pyw.exists() else py)
    flags = 0x08000000 if os.name == "nt" else 0  # sem janela
    subprocess.Popen([exe, str(Path(__file__).resolve()), "--minutos", str(int(minutos))],
                     cwd=str(BASE), creationflags=flags, close_fds=True)
    return f"Explorador iniciado por {minutos} min em segundo plano. Use status() para acompanhar."


def parar() -> str:
    """Pede para o explorador parar na próxima volta."""
    DIARIO.mkdir(exist_ok=True)
    PARAR.write_text("parar", encoding="utf-8")
    return "Pedido de parada enviado."


def status() -> str:
    """Progresso, réguas atuais, quase-achados, achados e ativos que ele quer estudar."""
    p = _ler_progresso()
    est = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {}
    L = ["# Explorador autônomo", json.dumps(p, ensure_ascii=False, indent=1) if p else "(nunca rodou)"]
    if est.get("achados"):
        L.append("\n## ACHADOS (passaram no cofre)")
        L += [f"- {a['regra']}" for a in est["achados"]]
    if est.get("quase"):
        L.append("\n## Quase (melhores na validação, ainda abaixo da régua)")
        L += [f"- {q['regra']} | desc {q['desc']:+.2f}% t={q['t_desc']} | val {q['val']:+.2f}% t={q['t_val']} "
              f"(régua {q['regua_val']})" + (f" | cofre {q['cofre']:+.2f}% t={q['t_cofre']}" if q.get('cofre') is not None else "")
              for q in est["quase"][:8]]
    apt = sorted(est.get("aptidao", {}).items(), key=lambda x: -x[1])
    if apt:
        L.append("\n## O que ele aprendeu (características mais promissoras)")
        L.append("; ".join(f"{n} ({v:+.2f})" for n, v in apt[:10]))
    if PEDIDOS.exists():
        L.append("\n## Ele quer estudar (exportar do Profit): " + ", ".join(json.loads(PEDIDOS.read_text(encoding="utf-8"))["exportar"]))
    return "\n".join(L)


def sanidade(minutos: float = 2) -> str:
    """Roda a mesma busca com o futuro embaralhado: quantas 'validadas' o acaso produz (deveria ser ~0)."""
    e = Explorador(embaralhar=True, semente=7)
    e.rodar(minutos, abrir_cofre=False, salvar=False)
    return (f"Sanidade ({minutos} min, futuro embaralhado): {e.estado['testes']} testes, "
            f"{e.estado['validadas']} passaram a descoberta, {e.passaram_validacao} passaram a validação "
            f"(deveria ser 0) e {len(e.estado['quase'])} chegaram perto.")


def _ler_progresso():
    try:
        return json.loads(PROGRESSO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _ts(iso):
    try:
        return datetime.fromisoformat(iso).timestamp()
    except Exception:
        return 0


if __name__ == "__main__":
    mins = int(sys.argv[sys.argv.index("--minutos") + 1]) if "--minutos" in sys.argv else 30
    e = Explorador()
    e._salvar(time.time(), 0, rodando=True)
    achou = e.rodar(mins)
    print(achou or "Nada passou no cofre nesta sessão.")
