"""
Estatística comum do teste histórico: recebe a lista de candles (já com o sinal
de compra calculado) e mede se o sinal funciona melhor que um dia qualquer.
"""
from statistics import mean

HORIZONTES = (1, 3, 5, 10)


def _fmt(x):
    return "   -   " if x is None else f"{x:+.2f}%"


def _bloco(retornos):
    if not retornos:
        return None, None
    return mean(retornos), 100 * sum(r > 0 for r in retornos) / len(retornos)


def aplicar_regra_visual(candles):
    """Sinal de compra a partir da leitura visual candle a candle (estados em texto)."""
    for i, c in enumerate(candles):
        c["fech"] = float(c["fech"])
        c["ret_dia"] = 100 * (c["fech"] / candles[i - 1]["fech"] - 1) if i and candles[i - 1]["fech"] else None
        if "sinal" not in c:
            c["sinal"] = (c.get("macd") == "sobe" and c.get("ifr") == "sobe" and c.get("obv") == "sobe"
                          and c.get("juros") in ("cai", "parado") and c.get("dolar") != "sobe_forte")
    return candles


def calcular_futuros(candles):
    """Acrescenta ret_k = variação % do fechamento de hoje até k pregões depois."""
    for i, c in enumerate(candles):
        for k in HORIZONTES:
            j = i + k
            c[f"ret_{k}"] = (100 * (candles[j]["fech"] / c["fech"] - 1)
                             if j < len(candles) and c["fech"] else None)
    return candles


def relatorio(candles, titulo: str) -> str:
    calcular_futuros(candles)
    sinais = [c for c in candles if c.get("sinal")]
    linhas = [f"=== {titulo} ===",
              f"Candles analisados: {len(candles)}  |  Sinais de COMPRA: {len(sinais)}", ""]

    linhas.append("Depois de X pregões | Sinal: média / % que subiu | Qualquer dia: média / % que subiu")
    for k in HORIZONTES:
        s_med, s_pct = _bloco([c[f"ret_{k}"] for c in sinais if c[f"ret_{k}"] is not None])
        b_med, b_pct = _bloco([c[f"ret_{k}"] for c in candles if c[f"ret_{k}"] is not None])
        sp = "  -  " if s_pct is None else f"{s_pct:4.0f}%"
        bp = "  -  " if b_pct is None else f"{b_pct:4.0f}%"
        linhas.append(f"  {k:>2} pregão(ões)      | {_fmt(s_med)} / {sp}        | {_fmt(b_med)} / {bp}")

    # A hipótese do usuário: juros cai/para no dia -> ação sobe no mesmo dia
    linhas += ["", "Juros x ação NO MESMO DIA (o ciclo 'juros cai, ação sobe'):"]
    for estado in ("cai", "parado", "sobe"):
        grupo = [c["ret_dia"] for c in candles if c.get("juros") == estado and c.get("ret_dia") is not None]
        med, pct = _bloco(grupo)
        if med is None:
            linhas.append(f"  juros {estado:<6}: sem dados")
        else:
            linhas.append(f"  juros {estado:<6}: {len(grupo):>4} dias | ação no dia: média {_fmt(med)}, subiu em {pct:.0f}% dos dias")

    linhas += ["", "Como ler:",
               "- O sinal só tem valor se a coluna 'Sinal' for claramente melhor que 'Qualquer dia'.",
               "- Com menos de ~30 sinais, o resultado ainda é fraco: pode ser sorte.",
               "- Custos (corretagem, emolumentos, spread) não estão descontados."]
    if sinais:
        linhas += ["", "Últimos sinais:"]
        for c in sinais[-15:]:
            linhas.append(f"  {c.get('data', '?')}  fech {c['fech']:.2f}  +1d {_fmt(c['ret_1'])}  +5d {_fmt(c['ret_5'])}")
    return "\n".join(linhas)
