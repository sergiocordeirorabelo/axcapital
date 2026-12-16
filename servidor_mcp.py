"""
Conector MCP do Profit: pluga no app Claude para desktop.
A IA ganha "botões" para ver a tela, ler cada painel, trocar de ativo,
voltar no histórico e explorar o Profit com mouse e teclado.

NÃO existe ferramenta de enviar ordem. A IA analisa; quem opera é você.
"""
import io
import json

from mcp.server.fastmcp import FastMCP, Image

import contextlib
import importlib
import inspect
import sys
from pathlib import Path

import memoria as mem
import profit_core as core

mcp = FastMCP("profit")
pf = core.Profit()

# ------------------------------------------------------------------ atualização sem reiniciar
# Toda ferramenta chama _atualizar(): se algum .py do projeto mudou desde a última chamada,
# o módulo é recarregado na hora. Só ferramentas NOVAS (botões) exigem reiniciar o Claude;
# para isso existe executar_acao, que roda qualquer função dos módulos do projeto.
_PASTA = Path(__file__).resolve().parent
_PROTEGIDOS = {"servidor_mcp", "atualizador", "configurar_claude", "criar_atalho", "ProfitIA", "chave"}
_mtimes = {}


def _modulos_do_projeto():
    return sorted(f.stem for f in _PASTA.glob("*.py") if f.stem not in _PROTEGIDOS)


def _atualizar():
    global core, mem, pf
    mudou = False
    for nome in _modulos_do_projeto():
        arq = _PASTA / f"{nome}.py"
        try:
            mt = arq.stat().st_mtime
        except OSError:
            continue
        if nome in sys.modules and _mtimes.get(nome) not in (None, mt):
            importlib.reload(sys.modules[nome])
            mudou = True
        _mtimes[nome] = mt
    if mudou:
        core = sys.modules["profit_core"]
        mem = sys.modules["memoria"]
        pf = core.Profit()


_atualizar()


def _img(pil):
    buf = io.BytesIO()
    pil.save(buf, format="PNG")
    return Image(data=buf.getvalue(), format="png")


@mcp.tool()
def listar_paineis() -> str:
    """Lista os painéis calibrados da tela do Profit (preço diário, indicadores, juros, dólar, S&P...)."""
    _atualizar()
    pf.recarregar()
    p = pf.cfg.get("paineis", {})
    if not p:
        return "Nenhum painel calibrado. Rode calibrar.py no computador."
    return "Painéis: " + ", ".join(p.keys())


@mcp.tool()
def ver_tela():
    """Print da janela inteira do Profit. Use as coordenadas desta imagem em clicar() e rolar_mouse()."""
    _atualizar()
    return _img(pf.capturar_tela())


@mcp.tool()
def ver_painel(nome: str):
    """Print nítido de UM painel (ex.: 'diario_indicadores', 'juros_di1'). Melhor para ler valores."""
    _atualizar()
    pf.recarregar()
    return _img(pf.capturar_painel(nome))


@mcp.tool()
def ver_paineis(nomes: list[str]):
    """Print de vários painéis de uma vez, cada um com o nome antes da imagem."""
    _atualizar()
    pf.recarregar()
    saida = []
    for n in nomes:
        saida.append(f"Painel: {n}")
        saida.append(_img(pf.capturar_painel(n)))
    return saida


@mcp.tool()
def trocar_ativo(ticker: str) -> str:
    """Troca o ativo no gráfico principal digitando o código (ex.: 'PETR4'), como um humano."""
    _atualizar()
    pf.recarregar()
    pf.trocar_ativo(ticker)
    return f"Ativo trocado para {ticker.upper()}. Confira com ver_tela() ou ver_painel()."


@mcp.tool()
def rolar_historico(painel: str, candles: int = 20, para_tras: bool = True) -> str:
    """Arrasta o gráfico de um painel para ver o passado (para_tras=True) ou voltar ao presente."""
    _atualizar()
    pf.recarregar()
    pf.rolar_historico(painel, candles, para_tras)
    return f"Painel {painel} arrastado ~{candles} candles {'para trás' if para_tras else 'para frente'}."


@mcp.tool()
def clicar(x: int, y: int, botao: str = "left", duplo: bool = False):
    """Clica num ponto da ÚLTIMA imagem de ver_tela(). Devolve um novo print depois do clique."""
    _atualizar()
    pf.clicar(x, y, botao, duplo)
    return _img(pf.capturar_tela())


@mcp.tool()
def rolar_mouse(x: int, y: int, quantidade: int):
    """Gira a rodinha do mouse num ponto da última imagem de ver_tela() (positivo = cima). Devolve novo print."""
    _atualizar()
    pf.rolar_mouse(x, y, quantidade)
    return _img(pf.capturar_tela())


@mcp.tool()
def tecla(combinacao: str):
    """Aperta uma tecla ou atalho no Profit (ex.: 'enter', 'esc', 'ctrl+a'). Devolve novo print."""
    _atualizar()
    pf.recarregar()
    pf.tecla(combinacao)
    return _img(pf.capturar_tela())


@mcp.tool()
def digitar(texto: str) -> str:
    """Digita um texto na janela do Profit (onde estiver o foco)."""
    _atualizar()
    pf.digitar(texto)
    return "Digitado."


@mcp.tool()
def ler_regras() -> str:
    """Devolve a checklist de operação do usuário. Leia antes de qualquer análise."""
    _atualizar()
    return core.ler_regras()


@mcp.tool()
def registrar_leitura(ativo: str, resultado: str, motivo: str, detalhes: str = "") -> str:
    """Grava a leitura no diário (memória do sistema). resultado: COMPRA_LIBERADA, VENDA_LIBERADA, BLOQUEADO ou INCERTO."""
    _atualizar()
    arq = core.registrar({"ativo": ativo.upper(), "resultado": resultado, "motivo": motivo,
                          "detalhes": detalhes, "origem": "claude_desktop"})
    return f"Registrado em {arq}"


@mcp.tool()
def ver_diario(ultimas: int = 20) -> str:
    """Mostra as últimas leituras gravadas, para comparar com o que aconteceu depois."""
    _atualizar()
    itens = core.ler_diario(ultimas)
    return json.dumps(itens, ensure_ascii=False, indent=1) if itens else "Diário vazio."


_ultima_deteccao = {"caixas": []}


@mcp.tool()
def detectar_paineis():
    """CALIBRAÇÃO AUTOMÁTICA, passo 1: tira um print do Profit, detecta as janelas sozinho e devolve
    a imagem com cada janela NUMERADA. Leia o título de cada janela (ex.: 'IRBR3 1D', 'MACD Histograma',
    'DI1FUT', 'WDOFUT', 'ISPFUT') e depois chame salvar_calibracao com o número de cada painel."""
    _atualizar()
    from PIL import ImageDraw, ImageFont
    import deteccao
    img, _ = pf.capturar_janela_bruta()
    caixas = deteccao.detectar_paineis(img)
    _ultima_deteccao["caixas"] = caixas
    marcada = img.copy()
    d = ImageDraw.Draw(marcada)
    try:
        fonte = ImageFont.truetype("arialbd.ttf", 46)
    except Exception:
        try:
            fonte = ImageFont.load_default(size=46)
        except TypeError:
            fonte = ImageFont.load_default()
    for n, c in enumerate(caixas, start=1):
        d.rectangle([c["x"] + 2, c["y"] + 2, c["x"] + c["w"] - 2, c["y"] + c["h"] - 2], outline=(255, 0, 80), width=5)
        cx, cy = c["x"] + c["w"] // 2, c["y"] + c["h"] // 2
        d.ellipse([cx - 36, cy - 36, cx + 36, cy + 36], fill=(255, 0, 80))
        d.text((cx, cy), str(n), fill="white", font=fonte, anchor="mm")
    lista = "\n".join(f"{n}: x={c['x']} y={c['y']} {c['w']}x{c['h']}" for n, c in enumerate(caixas, start=1))
    img_r, _ = pf._reduzir(marcada)
    return [f"{len(caixas)} janelas detectadas:\n{lista}\n\nNomes possíveis: diario_preco, diario_indicadores, "
            "semanal_preco, semanal_indicadores, mensal_preco, mensal_indicadores, juros_di1, dolar_wdo, sp500, "
            "lista_ativos. Indicadores = janela com MACD/OBV/IFR do mesmo tempo gráfico.", _img(img_r)]


@mcp.tool()
def salvar_calibracao(mapa: dict[str, int]) -> str:
    """CALIBRAÇÃO AUTOMÁTICA, passo 2: grava a calibração. mapa = {"diario_preco": 2, "juros_di1": 7, ...}
    usando os números de detectar_paineis. Painéis que não existem na tela podem ficar de fora."""
    _atualizar()
    caixas = _ultima_deteccao["caixas"]
    if not caixas:
        return "Rode detectar_paineis antes."
    validos = {"diario_preco", "diario_indicadores", "semanal_preco", "semanal_indicadores", "mensal_preco",
               "mensal_indicadores", "juros_di1", "dolar_wdo", "sp500", "lista_ativos"}
    cfg = core.carregar_config()
    cfg["paineis"] = {}
    erros = []
    for nome, n in mapa.items():
        if nome not in validos:
            erros.append(f"nome desconhecido: {nome}")
        elif not (1 <= int(n) <= len(caixas)):
            erros.append(f"número inválido para {nome}: {n}")
        else:
            cfg["paineis"][nome] = dict(caixas[int(n) - 1])
    core.salvar_config(cfg)
    pf.recarregar()
    faltam = [v for v in ("diario_preco", "diario_indicadores", "juros_di1", "dolar_wdo", "sp500")
              if v not in cfg["paineis"]]
    txt = f"Calibração salva com {len(cfg['paineis'])} painéis: {', '.join(cfg['paineis'])}."
    if faltam:
        txt += f" Atenção, faltam painéis essenciais: {', '.join(faltam)}."
    if erros:
        txt += " Erros: " + "; ".join(erros)
    return txt + " Confira com ver_paineis."


@mcp.prompt()
def calibrar_automatico() -> str:
    """Roteiro: a IA calibra o Profit sozinha."""
    return ("Calibra o Profit sozinho: 1) detectar_paineis. 2) Identifique cada janela numerada pelo título "
            "(ativo e tempo gráfico: 1D = diário, 1S = semanal, 1M = mensal; DI1FUT = juros; WDOFUT = dólar; "
            "ISPFUT = S&P 500; janelas com MACD/OBV/IFR são os indicadores do tempo gráfico indicado no título; "
            "a coluna com a lista de ações é lista_ativos). 3) salvar_calibracao. 4) ver_paineis com todos para "
            "conferir e me diga como ficou.")


@mcp.tool()
def diagnostico() -> str:
    """Confere se o Profit está aberto e quais painéis estão calibrados. Use quando algo falhar."""
    _atualizar()
    pf.recarregar()
    try:
        j = pf.janela()
        janela = f"Profit encontrado: '{j.title}' ({j.width}x{j.height})."
    except Exception as e:
        janela = f"PROBLEMA: {e}"
    p = list(pf.cfg.get("paineis", {}))
    cal = f"Painéis calibrados ({len(p)}): {', '.join(p)}" if p else "PROBLEMA: nenhum painel calibrado (abra o app Profit IA e clique em Calibrar)."
    return janela + "\n" + cal


@mcp.tool()
def calcular_estatistica(ativo: str, candles: list[dict]) -> str:
    """Teste histórico SEM API: depois de ler o histórico na tela, mande os candles do mais antigo
    ao mais recente, cada um como {"data":"dd/mm/aaaa","fech":63.35,"macd":"sobe|desce|igual",
    "ifr":"sobe|desce|igual","obv":"sobe|desce|igual","juros":"sobe|cai|parado",
    "dolar":"sobe_forte|sobe|parado|cai"}. Devolve o relatório: sinal x qualquer dia e juros x ação."""
    _atualizar()
    from estatistica import aplicar_regra_visual, relatorio
    validos = [dict(c) for c in candles if isinstance(c, dict) and c.get("fech")]
    if len(validos) < 10:
        return "Poucos candles (mínimo 10). Leia mais histórico antes de calcular."
    texto = ("AVISO: leitura VISUAL, valores aproximados.\n\n"
             + relatorio(aplicar_regra_visual(validos), f"Teste histórico VISUAL - {ativo.upper()}"))
    core.DIARIO_DIR.mkdir(exist_ok=True)
    (core.DIARIO_DIR / f"teste_historico_{ativo.upper()}_chat.txt").write_text(texto, encoding="utf-8")
    return texto


@mcp.prompt()
def teste_historico(ticker: str) -> str:
    """Roteiro: testar a checklist no passado de um ativo, sem API."""
    return (
        f"Use o conector do Profit para testar a minha checklist no passado de {ticker}. "
        f"1) ler_regras. 2) trocar_ativo('{ticker}'). 3) ver_paineis com diario_preco, diario_indicadores, "
        "juros_di1 e dolar_wdo; anote candle a candle (data, fechamento aproximado, e se MACD, IFR, OBV, juros "
        "e dólar subiram ou caíram em relação ao candle anterior). Só anote candles que você conseguir alinhar "
        "entre os painéis. 4) rolar_historico nesses 4 painéis ~40 candles para trás e repita, até ter uns "
        "150 candles. 5) calcular_estatistica com tudo. 6) rolar_historico de volta ao presente "
        "(para_tras=False). 7) Me explique o resultado em português simples."
    )


@mcp.prompt()
def analisar_ativo(ticker: str) -> str:
    """Roteiro: analisar um ativo com a checklist do usuário."""
    return (
        f"Use o conector do Profit. 1) ler_regras e ler_memoria. 2) trocar_ativo('{ticker}'). "
        "3) ver_paineis com todos os painéis calibrados. 4) Aplique a checklist item por item, "
        "candle a candle, no diário; mensal e semanal só como contexto. 5) Se algo estiver ilegível, "
        "use ver_painel no painel específico; se continuar ilegível, o resultado é INCERTO. "
        "6) registrar_sinal com itens, preço (Fch) e resultado. Não envie ordens."
    )


# ---------------------------------------------------------------- MEMÓRIA / APRENDIZADO
@mcp.tool()
def ler_memoria() -> str:
    """Leia ANTES de analisar: lições aprendidas, propostas pendentes, estatística de acertos
    e os sinais antigos que precisam ser conferidos hoje."""
    _atualizar()
    return mem.ler_memoria()


@mcp.tool()
def registrar_sinal(ativo: str, resultado: str, preco_atual: str, itens: dict, motivo: str,
                    contexto: dict | None = None, confianca: str = "") -> str:
    """Grava a análise do dia na memória para ser conferida depois (1, 5 e 10 pregões).
    resultado: COMPRA_LIBERADA, VENDA_LIBERADA, BLOQUEADO ou INCERTO. preco_atual = campo Fch.
    itens = {"macd": {"estado": "subindo"}, "ifr": {...}, "obv": {...}, "juros": {"estado": "parado",
    "variacao": "+0,18%"}, "dolar": {...}, "sp500": {...}}. Também grava no diário de leituras."""
    _atualizar()
    s = mem.registrar_sinal(ativo, resultado, preco_atual, itens, motivo, contexto, confianca)
    core.registrar({"ativo": s["ativo"], "resultado": s["resultado"], "motivo": motivo,
                    "preco_atual": preco_atual, "detalhes": json.dumps(itens, ensure_ascii=False),
                    "origem": "claude_desktop", "sinal_id": s["id"]})
    return f"Sinal {s['id']} gravado ({s['ativo']} {s['resultado']} a {s['preco']})."


@mcp.tool()
def ver_pendentes() -> str:
    """Sinais antigos que já completaram 1, 5 ou 10 pregões e precisam do preço de hoje."""
    _atualizar()
    p = mem.pendentes()
    return json.dumps(p, ensure_ascii=False, indent=1) if p else "Nada pendente hoje."


@mcp.tool()
def registrar_conferencia(sinal_id: str, horizonte: int, preco_agora: str) -> str:
    """Anota o preço de hoje (campo Fch) de um sinal pendente e diz se acertou."""
    _atualizar()
    return mem.registrar_conferencia(sinal_id, horizonte, preco_agora)


@mcp.tool()
def ver_estatisticas() -> str:
    """Taxa de acerto e retorno médio por tipo de sinal, ativo, estado de cada item e confiança."""
    _atualizar()
    return mem.estatisticas()


@mcp.tool()
def anotar_licao(licao: str, evidencia: str) -> str:
    """Grava uma lição na memória. Só com evidência nos números (cite n e % de acerto).
    Nunca tire lição de amostra com menos de 20 sinais conferidos: anote como 'hipótese'."""
    _atualizar()
    return mem.anotar_licao(licao, evidencia)


@mcp.tool()
def propor_ajuste_regra(regra_atual: str, proposta: str, evidencia: str) -> str:
    """Sugere mudar a checklist. NÃO altera regras.md: fica aguardando aprovação do Sérgio."""
    _atualizar()
    return mem.propor_ajuste(regra_atual, proposta, evidencia)


@mcp.tool()
def aprender_com_historico() -> str:
    """Refaz o backtest da checklist com os históricos exportados do Profit (hist_*.txt e obv_*.txt
    da pasta do projeto ou da pasta historico/). Use depois de exportar dados novos ou mudar a regra."""
    _atualizar()
    import contextlib
    import io as _io
    import importlib
    import aprender_historico as ah
    importlib.reload(ah)
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        ah.main()
    return buf.getvalue()


@mcp.tool()
def pesquisar_estrategia() -> str:
    """Pesquisa completa: teste em ativos novos, regras de saída com custo e efeito do macro
    (descoberta até 2018, confirmação 2019+). Usa os hist_*.txt/obv_*.txt exportados do Profit."""
    _atualizar()
    import contextlib
    import io as _io
    import importlib
    import pesquisa as pq
    importlib.reload(pq)
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        pq.main()
    return buf.getvalue()


@mcp.tool()
def descobrir_edge(orcamento: int = 4000) -> str:
    """Motor de descoberta autônoma: testa milhares de combinações de peças (técnico, macro,
    calendário), lados e saídas, e só aprova o que passar em descoberta (2005-2016), validação
    (2017-2020) e cofre (2021-2026 + ativos nunca usados). Aprende quais peças funcionam entre
    rodadas. Leva cerca de 30 s. Aprovadas viram propostas para acompanhar no papel, nunca ordens."""
    _atualizar()
    import contextlib
    import io as _io
    import importlib
    import descoberta as dc
    importlib.reload(dc)
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        dc.main(int(orcamento))
    return buf.getvalue()


# ------------------------------------------------------------------ ferramenta coringa
def _converter(res):
    try:
        from PIL import Image as _PIL
        if isinstance(res, _PIL.Image):
            return _img(res)
        if isinstance(res, (list, tuple)) and res and all(isinstance(x, _PIL.Image) for x in res):
            return [_img(x) for x in res]
    except Exception:
        pass
    if isinstance(res, str) or res is None:
        return res if res is not None else "OK"
    try:
        return json.dumps(res, ensure_ascii=False, indent=1, default=str)
    except Exception:
        return str(res)


@mcp.tool()
def listar_acoes(modulo: str = "") -> str:
    """Lista as ações (funções) disponíveis nos módulos do projeto, com a descrição de cada uma.
    Use com executar_acao para capacidades que ainda não têm botão próprio. modulo='pf' = o Profit aberto."""
    _atualizar()
    saida = []
    alvos = [modulo] if modulo else ["pf"] + _modulos_do_projeto()
    for nome in alvos:
        try:
            obj = pf if nome == "pf" else importlib.import_module(nome)
        except Exception as e:
            saida.append(f"## {nome}: não carregou ({e})")
            continue
        fns = [(n, f) for n, f in inspect.getmembers(obj, callable)
               if not n.startswith("_") and (nome == "pf" or getattr(f, "__module__", "") == nome)
               and not inspect.isclass(f)]
        if not fns:
            continue
        saida.append(f"## {nome}")
        for n, f in fns:
            try:
                sig = str(inspect.signature(f))
            except (TypeError, ValueError):
                sig = "(...)"
            doc = (inspect.getdoc(f) or "").split("\n")[0]
            saida.append(f"- {n}{sig}: {doc}")
    return "\n".join(saida) or "Nada encontrado."


@mcp.tool()
def executar_acao(modulo: str, funcao: str, argumentos: dict | None = None):
    """Executa uma função de um módulo do projeto (veja listar_acoes), já com o código mais novo.
    modulo='pf' usa o Profit aberto (ex.: funcao='trocar_ativo', argumentos={'ticker': 'PETR4'}).
    Nenhum módulo do projeto envia ordens."""
    _atualizar()
    if modulo in _PROTEGIDOS or (modulo != "pf" and modulo not in _modulos_do_projeto()):
        return f"Módulo '{modulo}' não disponível. Use listar_acoes."
    if funcao.startswith("_"):
        return "Funções internas (começando com _) não podem ser chamadas."
    obj = pf if modulo == "pf" else importlib.import_module(modulo)
    fn = getattr(obj, funcao, None)
    if not callable(fn) or inspect.isclass(fn):
        return f"'{funcao}' não existe em {modulo}. Use listar_acoes('{modulo}')."
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        res = fn(**(argumentos or {}))
    texto = buf.getvalue().strip()
    out = _converter(res)
    if texto and isinstance(out, str):
        return (texto + "\n\n" + out) if out != "OK" else texto
    return out


@mcp.prompt()
def rotina_diaria() -> str:
    """Roteiro do agente: conferir o passado, analisar hoje, aprender."""
    lista = ", ".join(core.carregar_config().get("lista_ativos", []))
    return (
        "Rotina diária do Profit (não envie ordens). "
        "1) diagnostico. 2) ler_regras e ler_memoria. "
        "3) CONFERIR: para cada item de ver_pendentes, trocar_ativo, ver_painel('diario_preco'), leia o Fch "
        "e registrar_conferencia. "
        f"4) ANALISAR cada ativo da lista ({lista}): trocar_ativo, ver_paineis com todos os painéis, confira o "
        "nome do ativo no topo de cada painel, aplique a checklist candle a candle (variação de juros e dólar "
        "pela aba/cabeçalho de HOJE), e registrar_sinal com itens e preço. Item ilegível = INCERTO. "
        "5) APRENDER: ver_estatisticas; se algum padrão tiver 20+ sinais conferidos, anotar_licao com os "
        "números; se a regra parecer errar sistematicamente, propor_ajuste_regra. Com menos de 20, só "
        "hipóteses. 6) Resumo curto em português: o que foi conferido (acertos/erros), o sinal de cada "
        "ativo hoje, e o que a memória está mostrando."
    )


if __name__ == "__main__":
    mcp.run()
