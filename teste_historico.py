"""
Teste histórico: a sua checklist teria funcionado no passado?

Dois modos:

1) TELA (do jeito humano): a IA volta no histórico do Profit, janela por janela,
   lê candle a candle os painéis diários (ativo, indicadores, juros, dólar) e
   depois o sistema mede o que aconteceu após cada sinal. Resultado APROXIMADO.
     python teste_historico.py tela --ativo IRBR3 --janelas 5

2) CSV (exato): se você tiver o histórico diário em planilha (ativo, DI1, dólar),
   o sistema calcula MACD(26,12,9), IFR(9) e OBV igual ao Profit e mede tudo.
     python teste_historico.py csv --ativo irbr3.csv --juros di1.csv --dolar wdo.csv

Relatório sai na tela e em diario/teste_historico_*.txt
"""
import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

from estatistica import aplicar_regra_visual, relatorio

BASE = Path(__file__).resolve().parent
CFG = json.loads((BASE / "config.exemplo.json").read_text(encoding="utf-8"))
if (BASE / "config.json").exists():
    CFG.update(json.loads((BASE / "config.json").read_text(encoding="utf-8")))
LIM_JUROS = float(CFG.get("limite_juros_parado", 0.20))
LIM_DOLAR = float(CFG.get("limite_dolar_sobe", 0.50))


def salvar(texto: str, ativo: str) -> Path:
    pasta = BASE / "diario"
    pasta.mkdir(exist_ok=True)
    arq = pasta / f"teste_historico_{ativo}_{datetime.now():%Y%m%d_%H%M}.txt"
    arq.write_text(texto, encoding="utf-8")
    return arq


# =====================================================================
# MODO CSV
# =====================================================================
def _num(s: str):
    s = (s or "").strip().replace("R$", "").replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _data(s: str):
    s = s.strip().split(" ")[0]
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def ler_csv(caminho: str) -> dict:
    """Lê CSV com colunas de data, fechamento e (opcional) volume. Aceita ; ou , e vírgula decimal."""
    texto = Path(caminho).read_text(encoding="utf-8-sig", errors="ignore")
    sep = ";" if texto.count(";") >= texto.count(",") else ","
    linhas = list(csv.reader(texto.splitlines(), delimiter=sep))
    cab = [c.strip().lower() for c in linhas[0]]

    def col(*nomes):
        for i, c in enumerate(cab):
            if any(n in c for n in nomes):
                return i
        return None

    i_d = col("data", "date")
    i_f = col("fech", "close", "último", "ultimo")
    i_v = col("volume", "vol", "quant", "negócios", "negocios")
    if i_d is None or i_f is None:
        raise SystemExit(f"{caminho}: preciso das colunas Data e Fechamento. Cabeçalho lido: {cab}")
    dados = {}
    for l in linhas[1:]:
        if len(l) <= max(i_d, i_f):
            continue
        d, f = _data(l[i_d]), _num(l[i_f])
        if d and f:
            dados[d] = {"fech": f, "vol": _num(l[i_v]) if i_v is not None and i_v < len(l) else None}
    return dict(sorted(dados.items()))


def _ema(vals, n):
    a, out, e = 2 / (n + 1), [], None
    for v in vals:
        e = v if e is None else a * v + (1 - a) * e
        out.append(e)
    return out


def _ifr(fech, n=9):
    out, ganho, perda = [None], None, None
    for i in range(1, len(fech)):
        d = fech[i] - fech[i - 1]
        g, p = max(d, 0), max(-d, 0)
        if ganho is None:
            ganho, perda = g, p
        else:
            ganho = (ganho * (n - 1) + g) / n
            perda = (perda * (n - 1) + p) / n
        out.append(100.0 if perda == 0 else 100 - 100 / (1 + ganho / perda))
    return out


def _var(serie: dict, d_ant, d):
    if d_ant in serie and d in serie and serie[d_ant]["fech"]:
        return 100 * (serie[d]["fech"] / serie[d_ant]["fech"] - 1)
    return None


def modo_csv(args):
    ativo = ler_csv(args.ativo)
    juros = ler_csv(args.juros) if args.juros else {}
    dolar = ler_csv(args.dolar) if args.dolar else {}
    datas = list(ativo)
    fech = [ativo[d]["fech"] for d in datas]
    vols = [ativo[d]["vol"] for d in datas]
    tem_vol = all(v is not None for v in vols)

    macd = [a - b for a, b in zip(_ema(fech, 12), _ema(fech, 26))]
    hist = [m - s for m, s in zip(macd, _ema(macd, 9))]
    ifr = _ifr(fech, 9)
    obv = [0.0]
    for i in range(1, len(fech)):
        v = vols[i] if tem_vol else 0
        obv.append(obv[-1] + (v if fech[i] > fech[i - 1] else -v if fech[i] < fech[i - 1] else 0))

    candles = []
    for i in range(35, len(datas)):  # aquecimento dos indicadores
        d, d0 = datas[i], datas[i - 1]
        vj, vd = _var(juros, d0, d), _var(dolar, d0, d)
        estado_j = None if vj is None else ("sobe" if vj > LIM_JUROS else "cai" if vj < -LIM_JUROS else "parado")
        ok = [
            hist[i] > hist[i - 1],
            ifr[i] > ifr[i - 1] and fech[i] > fech[i - 1],
            (obv[i] > obv[i - 1]) if tem_vol else True,
            (estado_j in ("cai", "parado")) if juros else True,
            (vd is None or vd <= LIM_DOLAR) if dolar else True,
        ]
        candles.append({"data": d.strftime("%d/%m/%Y"), "fech": fech[i],
                        "ret_dia": 100 * (fech[i] / fech[i - 1] - 1),
                        "juros": estado_j, "sinal": all(ok)})

    avisos = []
    if not tem_vol:
        avisos.append("AVISO: CSV do ativo sem volume: OBV ignorado.")
    if not juros:
        avisos.append("AVISO: sem CSV de juros: condição de juros ignorada.")
    if not dolar:
        avisos.append("AVISO: sem CSV de dólar: condição de dólar ignorada.")
    nome = Path(args.ativo).stem.upper()
    texto = "\n".join(avisos + [""]) + relatorio(candles, f"Teste histórico EXATO (CSV) - {nome}")
    print(texto)
    print(f"\nSalvo em {salvar(texto, nome)}")


# =====================================================================
# MODO TELA (leitura visual, aproximada)
# =====================================================================
PROMPT_TELA = """Você recebe prints de painéis DIÁRIOS do Profit, na mesma data final:
ativo (candles), indicadores do ativo (MACD histograma, OBV, IFR), juros DI1 e dólar.
Para CADA candle do ativo que você conseguir alinhar com segurança entre os painéis,
do mais antigo para o mais recente, devolva SOMENTE uma lista JSON:
[{"data": "dd/mm/aaaa ou null", "fech": 63.35,
  "macd": "sobe|desce|igual|ilegivel", "ifr": "sobe|desce|igual|ilegivel",
  "obv": "sobe|desce|igual|ilegivel", "juros": "sobe|cai|parado|ilegivel",
  "dolar": "sobe_forte|sobe|parado|cai|ilegivel"}]
- Compare sempre com o candle anterior do mesmo painel.
- Deduza as datas pelas marcações do eixo (dias e mês). Se não tiver certeza, use null.
- "fech" é o fechamento aproximado lido pela escala de preço.
- Juros "parado" = candle pequeno, sem movimento relevante no dia.
- Se não conseguir alinhar um candle entre os painéis, OMITA o candle. Não chute."""

PAINEIS_TELA = ["diario_preco", "diario_indicadores", "juros_di1", "dolar_wdo"]


def modo_tela(args):
    import base64
    import io

    from chave import exigir_chave
    exigir_chave()

    import anthropic

    import profit_core as core

    pf = core.Profit()
    cliente = anthropic.Anthropic()
    pf.trocar_ativo(args.ativo)
    lidos = {}
    sem_data = []
    for jan in range(args.janelas):
        print(f"Janela {jan + 1}/{args.janelas}: lendo painéis...")
        conteudo = []
        for nome in PAINEIS_TELA:
            if nome not in pf.cfg.get("paineis", {}):
                raise SystemExit(f"Painel '{nome}' não calibrado. Rode calibrar.py.")
            img = pf.capturar_painel(nome)
            core.salvar_captura(img, f"HIST_{args.ativo}_j{jan + 1}", nome)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            conteudo += [{"type": "text", "text": f"Painel: {nome}"},
                         {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                      "data": base64.standard_b64encode(buf.getvalue()).decode()}}]
        conteudo.append({"type": "text", "text": f"Ativo {args.ativo}. Responda só com a lista JSON."})
        resp = cliente.messages.create(model=pf.cfg["modelo"], max_tokens=8000, system=PROMPT_TELA,
                                       messages=[{"role": "user", "content": conteudo}])
        txt = "".join(b.text for b in resp.content if b.type == "text")
        try:
            lista = json.loads(txt[txt.find("["): txt.rfind("]") + 1])
        except Exception:
            print("   IA não devolveu uma lista válida nesta janela; pulando.")
            lista = []
        for c in lista:
            if not isinstance(c, dict) or not c.get("fech"):
                continue
            if c.get("data"):
                lidos[c["data"]] = c  # janelas sobrepostas: a data evita duplicar
            elif jan == 0:
                sem_data.append(c)
        print(f"   {len(lista)} candles lidos.")
        for nome in PAINEIS_TELA:  # volta no tempo em todos os painéis
            pf.rolar_historico(nome, candles=args.passo, para_tras=True)

    # devolve os gráficos para o presente
    for nome in PAINEIS_TELA:
        pf.rolar_historico(nome, candles=args.passo * args.janelas + 20, para_tras=False)

    def chave(d):
        try:
            return datetime.strptime(d, "%d/%m/%Y")
        except Exception:
            return datetime.min

    candles = aplicar_regra_visual([lidos[d] for d in sorted(lidos, key=chave)] or sem_data)
    (BASE / "diario").mkdir(exist_ok=True)
    bruto = BASE / "diario" / f"historico_lido_{args.ativo}_{datetime.now():%Y%m%d_%H%M}.json"
    bruto.write_text(json.dumps(candles, ensure_ascii=False, indent=1), encoding="utf-8")
    texto = ("AVISO: leitura VISUAL. Preços e datas são aproximados; use como triagem.\n\n"
             + relatorio(candles, f"Teste histórico VISUAL - {args.ativo}"))
    print(texto)
    print(f"\nSalvo em {salvar(texto, args.ativo)}\nLeitura candle a candle em {bruto}")


def main():
    ap = argparse.ArgumentParser(description="Teste histórico da checklist")
    sub = ap.add_subparsers(dest="modo", required=True)
    t = sub.add_parser("tela", help="IA volta no histórico do Profit e lê os gráficos")
    t.add_argument("--ativo", required=True)
    t.add_argument("--janelas", type=int, default=5, help="quantas telas para trás")
    t.add_argument("--passo", type=int, default=int(CFG.get("candles_por_janela", 40)),
                   help="candles arrastados por janela")
    c = sub.add_parser("csv", help="teste exato com planilhas")
    c.add_argument("--ativo", required=True, help="CSV diário do ativo (Data, Fechamento, Volume)")
    c.add_argument("--juros", help="CSV diário do DI1 (Data, Fechamento)")
    c.add_argument("--dolar", help="CSV diário do dólar (Data, Fechamento)")
    a = ap.parse_args()
    modo_tela(a) if a.modo == "tela" else modo_csv(a)


if __name__ == "__main__":
    main()
