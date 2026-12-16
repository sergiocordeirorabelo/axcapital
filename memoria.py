"""
Memória do agente: cada sinal vira um registro; depois de 1, 5 e 10 pregões o agente
confere o preço e anota se acertou. Daí saem as estatísticas e as lições.

Arquivos (todos dentro de diario/, que o atualizador nunca apaga):
  diario/sinais.jsonl    -> um sinal por linha, com as conferências
  diario/memoria.md      -> lições aprendidas (o agente lê antes de analisar)
  diario/propostas.md    -> sugestões de mudança na regra (só você aprova)
"""
import json
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
DIARIO = BASE / "diario"
SINAIS = DIARIO / "sinais.jsonl"
MEMORIA = DIARIO / "memoria.md"
PROPOSTAS = DIARIO / "propostas.md"
HISTORICO = DIARIO / "historico_resumo.md"
PESQUISA = DIARIO / "pesquisa_resumo.md"
DESCOBERTA = DIARIO / "descoberta_relatorio.md"
HORIZONTES = (1, 5, 10)  # pregões depois do sinal
AMOSTRA_MINIMA = 20


def _num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("R$", "").replace(" ", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _ler():
    if not SINAIS.exists():
        return []
    return [json.loads(l) for l in SINAIS.read_text(encoding="utf-8").splitlines() if l.strip()]


def _gravar(lista):
    DIARIO.mkdir(exist_ok=True)
    SINAIS.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in lista) + "\n", encoding="utf-8")


def _pregoes_depois(d0: date, n: int) -> date:
    """Soma n dias úteis (seg-sex). Feriados não são descontados: aí o agente confere no dia seguinte."""
    d = d0
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def registrar_sinal(ativo, resultado, preco, itens, motivo, contexto=None, confianca="", origem="claude"):
    preco_n = _num(preco)
    s = {
        "id": uuid.uuid4().hex[:8],
        "quando": datetime.now().isoformat(timespec="seconds"),
        "data": date.today().isoformat(),
        "ativo": ativo.upper().strip(),
        "resultado": resultado.upper().strip(),
        "preco": preco_n,
        "itens": itens or {},
        "contexto": contexto or {},
        "motivo": motivo,
        "confianca": confianca,
        "origem": origem,
        "conferencias": {},
    }
    lista = _ler()
    # Mesmo ativo no mesmo dia: a leitura mais nova substitui (vale o candle do dia).
    lista = [x for x in lista if not (x["ativo"] == s["ativo"] and x["data"] == s["data"])]
    lista.append(s)
    _gravar(lista)
    return s


def pendentes(hoje: date | None = None):
    hoje = hoje or date.today()
    saida = []
    for s in _ler():
        if s.get("preco") is None:
            continue
        d0 = date.fromisoformat(s["data"])
        for h in HORIZONTES:
            if str(h) not in s["conferencias"] and _pregoes_depois(d0, h) <= hoje:
                saida.append({"id": s["id"], "ativo": s["ativo"], "data_sinal": s["data"],
                              "resultado": s["resultado"], "preco_sinal": s["preco"], "horizonte": h})
    return saida


def registrar_conferencia(sinal_id, horizonte, preco_agora):
    p1 = _num(preco_agora)
    if p1 is None:
        return "Preço inválido."
    lista = _ler()
    for s in lista:
        if s["id"] == sinal_id:
            p0 = s["preco"]
            variacao = 100 * (p1 / p0 - 1)
            lado = {"COMPRA_LIBERADA": 1, "VENDA_LIBERADA": -1}.get(s["resultado"], 0)
            s["conferencias"][str(int(horizonte))] = {
                "data": date.today().isoformat(), "preco": p1,
                "variacao": round(variacao, 2),
                "retorno_sinal": round(variacao * lado, 2) if lado else None,
                "acertou": (variacao * lado > 0) if lado else None,
            }
            _gravar(lista)
            txt = f"{s['ativo']} {s['resultado']} de {s['data']}: {p0} -> {p1} em {horizonte} pregão(ões) = {variacao:+.2f}%"
            if lado:
                txt += " ACERTO" if variacao * lado > 0 else " ERRO"
            return txt
    return f"Sinal {sinal_id} não encontrado."


def _linha(nome, regs):
    n = len(regs)
    if not n:
        return None
    ac = sum(1 for r in regs if r["acertou"])
    med = sum(r["retorno_sinal"] for r in regs) / n
    aviso = "" if n >= AMOSTRA_MINIMA else "  (amostra pequena, não conclua nada ainda)"
    return f"- {nome}: {n} sinais, acerto {100 * ac / n:.0f}%, retorno médio {med:+.2f}%{aviso}"


def estatisticas():
    lista = _ler()
    if not lista:
        return "Ainda não há sinais registrados."
    partes = [f"Sinais registrados: {len(lista)} | ativos: {', '.join(sorted({s['ativo'] for s in lista}))}"]
    for h in HORIZONTES:
        k = str(h)
        conf = [(s, s["conferencias"][k]) for s in lista if k in s["conferencias"]]
        if not conf:
            continue
        partes.append(f"\n## Depois de {h} pregão(ões) ({len(conf)} conferidos)")
        grupos = defaultdict(list)
        for s, c in conf:
            if c["acertou"] is None:
                continue
            grupos[f"Tipo {s['resultado']}"].append(c)
            grupos[f"Ativo {s['ativo']} ({s['resultado']})"].append(c)
            for item, v in (s.get("itens") or {}).items():
                est = v.get("estado") if isinstance(v, dict) else v
                if est:
                    grupos[f"{s['resultado']} com {item}={est}"].append(c)
            conf_ = s.get("confianca")
            if conf_:
                grupos[f"{s['resultado']} confiança {conf_}"].append(c)
        for nome in sorted(grupos):
            l = _linha(nome, grupos[nome])
            if l:
                partes.append(l)
        bloq = [c for s, c in conf if s["resultado"] in ("BLOQUEADO", "INCERTO")]
        if bloq:
            med = sum(c["variacao"] for c in bloq) / len(bloq)
            subiu = sum(1 for c in bloq if c["variacao"] > 0)
            partes.append(f"- Bloqueados/incertos: {len(bloq)}; o preço subiu em {subiu} "
                          f"({100 * subiu / len(bloq):.0f}%), variação média {med:+.2f}% "
                          "(mede se o filtro está barrando boas entradas)")
    return "\n".join(partes)


def ler_memoria():
    licoes = MEMORIA.read_text(encoding="utf-8") if MEMORIA.exists() else "(nenhuma lição ainda)"
    props = PROPOSTAS.read_text(encoding="utf-8") if PROPOSTAS.exists() else "(nenhuma proposta)"
    hist = HISTORICO.read_text(encoding="utf-8") if HISTORICO.exists() else "(rode aprender_com_historico)"
    return (f"# LIÇÕES APRENDIDAS\n{licoes}\n\n# PROPOSTAS DE AJUSTE (aguardando o Sérgio)\n{props}\n\n"
            f"# O QUE O HISTÓRICO MOSTRA (backtest da regra)\n{hist}\n\n"
            f"# PESQUISA (fora da amostra, saídas, macro)\n"
            f"{PESQUISA.read_text(encoding='utf-8') if PESQUISA.exists() else '(rode pesquisar_estrategia)'}\n\n"
            f"# MOTOR DE DESCOBERTA (última rodada)\n"
            f"{chr(10).join(DESCOBERTA.read_text(encoding='utf-8').splitlines()[:30]) if DESCOBERTA.exists() else '(rode descobrir_edge)'}\n\n"
            f"# ESTATÍSTICA ATUAL\n{estatisticas()}\n\n# PENDENTES DE CONFERIR HOJE\n"
            + (json.dumps(pendentes(), ensure_ascii=False, indent=1) if pendentes() else "nenhum"))


def anotar_licao(texto, evidencia):
    DIARIO.mkdir(exist_ok=True)
    with open(MEMORIA, "a", encoding="utf-8") as f:
        f.write(f"- [{date.today().isoformat()}] {texto.strip()} (evidência: {evidencia.strip()})\n")
    return "Lição anotada."


def propor_ajuste(regra_atual, proposta, evidencia):
    DIARIO.mkdir(exist_ok=True)
    with open(PROPOSTAS, "a", encoding="utf-8") as f:
        f.write(f"\n## {date.today().isoformat()}\n- Hoje: {regra_atual}\n- Proposta: {proposta}\n"
                f"- Evidência: {evidencia}\n- Status: AGUARDANDO APROVAÇÃO\n")
    return "Proposta registrada. A regra só muda se o Sérgio aprovar e editar regras.md."
