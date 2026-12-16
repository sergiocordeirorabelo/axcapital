"""
Conector MCP do Profit: pluga no app Claude para desktop.
A IA ganha "botões" para ver a tela, ler cada painel, trocar de ativo,
voltar no histórico e explorar o Profit com mouse e teclado.

NÃO existe ferramenta de enviar ordem. A IA analisa; quem opera é você.
"""
import io
import json

from mcp.server.fastmcp import FastMCP, Image

import profit_core as core

mcp = FastMCP("profit")
pf = core.Profit()


def _img(pil):
    buf = io.BytesIO()
    pil.save(buf, format="PNG")
    return Image(data=buf.getvalue(), format="png")


@mcp.tool()
def listar_paineis() -> str:
    """Lista os painéis calibrados da tela do Profit (preço diário, indicadores, juros, dólar, S&P...)."""
    pf.recarregar()
    p = pf.cfg.get("paineis", {})
    if not p:
        return "Nenhum painel calibrado. Rode calibrar.py no computador."
    return "Painéis: " + ", ".join(p.keys())


@mcp.tool()
def ver_tela():
    """Print da janela inteira do Profit. Use as coordenadas desta imagem em clicar() e rolar_mouse()."""
    return _img(pf.capturar_tela())


@mcp.tool()
def ver_painel(nome: str):
    """Print nítido de UM painel (ex.: 'diario_indicadores', 'juros_di1'). Melhor para ler valores."""
    pf.recarregar()
    return _img(pf.capturar_painel(nome))


@mcp.tool()
def ver_paineis(nomes: list[str]):
    """Print de vários painéis de uma vez, cada um com o nome antes da imagem."""
    pf.recarregar()
    saida = []
    for n in nomes:
        saida.append(f"Painel: {n}")
        saida.append(_img(pf.capturar_painel(n)))
    return saida


@mcp.tool()
def trocar_ativo(ticker: str) -> str:
    """Troca o ativo no gráfico principal digitando o código (ex.: 'PETR4'), como um humano."""
    pf.recarregar()
    pf.trocar_ativo(ticker)
    return f"Ativo trocado para {ticker.upper()}. Confira com ver_tela() ou ver_painel()."


@mcp.tool()
def rolar_historico(painel: str, candles: int = 20, para_tras: bool = True) -> str:
    """Arrasta o gráfico de um painel para ver o passado (para_tras=True) ou voltar ao presente."""
    pf.recarregar()
    pf.rolar_historico(painel, candles, para_tras)
    return f"Painel {painel} arrastado ~{candles} candles {'para trás' if para_tras else 'para frente'}."


@mcp.tool()
def clicar(x: int, y: int, botao: str = "left", duplo: bool = False):
    """Clica num ponto da ÚLTIMA imagem de ver_tela(). Devolve um novo print depois do clique."""
    pf.clicar(x, y, botao, duplo)
    return _img(pf.capturar_tela())


@mcp.tool()
def rolar_mouse(x: int, y: int, quantidade: int):
    """Gira a rodinha do mouse num ponto da última imagem de ver_tela() (positivo = cima). Devolve novo print."""
    pf.rolar_mouse(x, y, quantidade)
    return _img(pf.capturar_tela())


@mcp.tool()
def tecla(combinacao: str):
    """Aperta uma tecla ou atalho no Profit (ex.: 'enter', 'esc', 'ctrl+a'). Devolve novo print."""
    pf.recarregar()
    pf.tecla(combinacao)
    return _img(pf.capturar_tela())


@mcp.tool()
def digitar(texto: str) -> str:
    """Digita um texto na janela do Profit (onde estiver o foco)."""
    pf.digitar(texto)
    return "Digitado."


@mcp.tool()
def ler_regras() -> str:
    """Devolve a checklist de operação do usuário. Leia antes de qualquer análise."""
    return core.ler_regras()


@mcp.tool()
def registrar_leitura(ativo: str, resultado: str, motivo: str, detalhes: str = "") -> str:
    """Grava a leitura no diário (memória do sistema). resultado: COMPRA_LIBERADA, VENDA_LIBERADA, BLOQUEADO ou INCERTO."""
    arq = core.registrar({"ativo": ativo.upper(), "resultado": resultado, "motivo": motivo,
                          "detalhes": detalhes, "origem": "claude_desktop"})
    return f"Registrado em {arq}"


@mcp.tool()
def ver_diario(ultimas: int = 20) -> str:
    """Mostra as últimas leituras gravadas, para comparar com o que aconteceu depois."""
    itens = core.ler_diario(ultimas)
    return json.dumps(itens, ensure_ascii=False, indent=1) if itens else "Diário vazio."


_ultima_deteccao = {"caixas": []}


@mcp.tool()
def detectar_paineis():
    """CALIBRAÇÃO AUTOMÁTICA, passo 1: tira um print do Profit, detecta as janelas sozinho e devolve
    a imagem com cada janela NUMERADA. Leia o título de cada janela (ex.: 'IRBR3 1D', 'MACD Histograma',
    'DI1FUT', 'WDOFUT', 'ISPFUT') e depois chame salvar_calibracao com o número de cada painel."""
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
        f"Use o conector do Profit. 1) ler_regras. 2) trocar_ativo('{ticker}'). "
        "3) ver_paineis com todos os painéis calibrados. 4) Aplique a checklist item por item, "
        "candle a candle, no diário; mensal e semanal só como contexto. 5) Se algo estiver ilegível, "
        "use ver_painel no painel específico; se continuar ilegível, o resultado é INCERTO. "
        "6) registrar_leitura com o resultado. Não envie ordens."
    )


if __name__ == "__main__":
    mcp.run()
