"""
Núcleo do conector: encontra a janela do Profit, tira prints da tela ou de
cada painel e mexe no programa como um humano (mouse e teclado).
Não usa DLL nem data feed: só o que aparece na tela.
"""
import ctypes
import json
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.json"
REGRAS_PATH = BASE / "regras.md"
DIARIO_DIR = BASE / "diario"


def _tornar_dpi_aware():
    """Sem isso, no Windows com escala de 125%/150% o mouse e o print não batem."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


_tornar_dpi_aware()

import mss  # noqa: E402
import pyautogui  # noqa: E402
import pygetwindow as gw  # noqa: E402
from PIL import Image  # noqa: E402

pyautogui.FAILSAFE = True  # levar o mouse ao canto superior esquerdo interrompe tudo
pyautogui.PAUSE = 0.12


def carregar_config() -> dict:
    """Usa config.exemplo.json como base e aplica por cima o seu config.json (a calibração fica nele).
    Assim, atualizar o sistema nunca apaga a sua calibração."""
    cfg = json.loads((BASE / "config.exemplo.json").read_text(encoding="utf-8"))
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    else:
        salvar_config(cfg)
    return cfg


def salvar_config(cfg: dict) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def _num_br(v) -> str:
    return f"{float(v):.2f}".replace(".", ",")


def ler_regras(bruto: bool = False) -> str:
    """Texto das regras. Os limites {LIMITE_JUROS} e {LIMITE_DOLAR} vêm do config.
    bruto=True devolve o texto sem substituir (para o editor do app)."""
    modelo = (BASE / "regras.exemplo.md").read_text(encoding="utf-8")
    if not REGRAS_PATH.exists() or "mude nos dois lugares" in REGRAS_PATH.read_text(encoding="utf-8"):
        REGRAS_PATH.write_text(modelo, encoding="utf-8")  # primeira vez, ou versão antiga sem edição
    texto = REGRAS_PATH.read_text(encoding="utf-8")
    if bruto:
        return texto
    cfg = carregar_config()
    return (texto.replace("{LIMITE_JUROS}", _num_br(cfg.get("limite_juros_parado", 0.2)))
                 .replace("{LIMITE_DOLAR}", _num_br(cfg.get("limite_dolar_sobe", 0.5))))


def _grab(left: int, top: int, width: int, height: int):
    """Captura uma região da tela, recortando o que estiver fora dos monitores.
    Devolve (imagem, (left_real, top_real))."""
    with mss.mss() as s:
        v = s.monitors[0]  # área virtual de todos os monitores
        l = max(left, v["left"])
        t = max(top, v["top"])
        r = min(left + width, v["left"] + v["width"])
        b = min(top + height, v["top"] + v["height"])
        if r <= l or b <= t:
            raise RuntimeError("A região pedida está fora da tela ou tem tamanho zero.")
        raw = s.grab({"left": l, "top": t, "width": r - l, "height": b - t})
    img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    return img, (l, t)


class Profit:
    def __init__(self):
        self.cfg = carregar_config()
        # última captura da tela inteira: usada para converter coordenadas de clique
        self.ultima_tela = {"origem": (0, 0), "escala": 1.0}

    def recarregar(self):
        self.cfg = carregar_config()

    # ---------- janela ----------
    def janela(self):
        titulo = self.cfg.get("titulo_janela", "Profit")
        ignorar = ("claude", "chrome", "edge", "firefox", "explorador", "explorer",
                   "prompt", "cmd", "python", "bloco de notas", "notepad", "profit-ia", "profit ia")
        jans = [j for j in gw.getWindowsWithTitle(titulo)
                if j.width > 400 and j.height > 300
                and not any(p in j.title.lower() for p in ignorar)]
        if not jans:
            raise RuntimeError(
                f"Janela do Profit não encontrada (título contendo '{titulo}'). "
                "Abra o Profit ou ajuste 'titulo_janela' no config.json."
            )
        return max(jans, key=lambda j: j.width * j.height)

    def focar(self):
        j = self.janela()
        if j.isMinimized:
            j.restore()
            time.sleep(0.5)
        try:
            j.activate()
        except Exception:
            # Não aperta ALT: no Profit isso abre o menu e "rouba" o que for digitado.
            # Um clique dentro da janela (feito pelas próprias ações) já traz o foco.
            pass
        time.sleep(0.3)
        return j

    # ---------- visão ----------
    def _reduzir(self, img: Image.Image):
        lim = int(self.cfg.get("largura_max_imagem", 1568))
        escala = 1.0
        if max(img.size) > lim:
            escala = lim / max(img.size)
            img = img.resize((int(img.width * escala), int(img.height * escala)), Image.LANCZOS)
        return img, escala

    def capturar_tela(self) -> Image.Image:
        """Print da janela inteira do Profit (reduzido para a IA ler)."""
        j = self.focar()
        img, origem = _grab(j.left, j.top, j.width, j.height)
        img, escala = self._reduzir(img)
        self.ultima_tela = {"origem": origem, "escala": escala}
        return img

    def capturar_janela_bruta(self):
        """Print da janela em tamanho real. Devolve (imagem, origem_na_tela).
        A calibração e os recortes usam ESTA mesma imagem, então nunca desalinham."""
        j = self.focar()
        return _grab(j.left, j.top, j.width, j.height)

    def capturar_painel(self, nome: str) -> Image.Image:
        """Print de um painel calibrado (recorte em tamanho real, mais nítido)."""
        paineis = self.cfg.get("paineis", {})
        if nome not in paineis:
            disp = ", ".join(paineis) or "nenhum (rode calibrar.py)"
            raise ValueError(f"Painel '{nome}' não existe. Disponíveis: {disp}")
        p = paineis[nome]
        if p["w"] < 20 or p["h"] < 20:
            raise ValueError(f"Painel '{nome}' calibrado errado (tamanho {p['w']}x{p['h']}). "
                             f"Recalibre só ele no app Profit IA: Início > Refazer um painel > {nome}")
        j = self.focar()
        tela, _ = _grab(j.left, j.top, j.width, j.height)
        x0, y0 = max(0, p["x"]), max(0, p["y"])
        x1, y1 = min(tela.width, p["x"] + p["w"]), min(tela.height, p["y"] + p["h"])
        if x1 - x0 < 20 or y1 - y0 < 20:
            raise ValueError(f"Painel '{nome}' está fora da janela do Profit. Recalibre no app Profit IA (Início > Calibrar).")
        img, _ = self._reduzir(tela.crop((x0, y0, x1, y1)))
        return img

    # ---------- ações de humano ----------
    def _abs_de_config(self, x: int, y: int):
        """Converte coordenadas da calibração (sobre o print da janela) para a tela."""
        j = self.janela()
        with mss.mss() as s:
            v = s.monitors[0]
        return max(j.left, v["left"]) + x, max(j.top, v["top"]) + y

    def _abs_de_tela(self, x: int, y: int):
        """Converte um ponto da última captura da tela inteira para a posição real."""
        (ox, oy), esc = self.ultima_tela["origem"], self.ultima_tela["escala"]
        ax, ay = int(ox + x / esc), int(oy + y / esc)
        j = self.janela()
        if not (j.left <= ax <= j.left + j.width and j.top <= ay <= j.top + j.height):
            raise ValueError("Clique fora da janela do Profit bloqueado.")
        return ax, ay

    def clicar(self, x: int, y: int, botao: str = "left", duplo: bool = False):
        """x, y = coordenadas na última imagem de capturar_tela()."""
        self.focar()
        ax, ay = self._abs_de_tela(x, y)
        pyautogui.click(ax, ay, clicks=2 if duplo else 1, interval=0.08, button=botao)
        time.sleep(0.6)

    def rolar_mouse(self, x: int, y: int, quantidade: int):
        """Roda a rodinha do mouse sobre um ponto (positivo = para cima)."""
        self.focar()
        ax, ay = self._abs_de_tela(x, y)
        pyautogui.moveTo(ax, ay)
        pyautogui.scroll(quantidade)
        time.sleep(0.5)

    def _checar_tecla(self, combo: str):
        bloqueadas = [t.lower().replace(" ", "") for t in self.cfg.get("teclas_bloqueadas", [])]
        if combo.lower().replace(" ", "") in bloqueadas:
            raise ValueError(f"A tecla '{combo}' está bloqueada no config.json.")

    def tecla(self, combo: str):
        """Ex.: 'enter', 'esc', 'ctrl+a', 'alt+f4' (bloqueie no config o que não quiser)."""
        self._checar_tecla(combo)
        self.focar()
        partes = [p.strip().lower() for p in combo.split("+")]
        pyautogui.hotkey(*partes)
        time.sleep(0.4)

    def digitar(self, texto: str):
        self.focar()
        pyautogui.write(texto, interval=0.04)
        time.sleep(0.3)

    def trocar_ativo(self, ticker: str):
        """Troca o ativo como um humano: clica no NOME do ativo no topo do gráfico principal,
        espera abrir a janela "Busque Ativos", digita o código e aperta Enter.
        (Digitar direto no gráfico ou no campo Ticker não funciona neste Profit.)"""
        ticker = ticker.strip().upper()
        self.focar()
        nome = self.cfg.get("painel_principal", "diario_preco")
        p = self.cfg["paineis"][nome]
        off = self.cfg.get("busca_offset", {"dx": 77, "dy": 35})
        ax, ay = self._abs_de_config(p["x"] + int(off["dx"]), p["y"] + int(off["dy"]))
        pyautogui.click(ax, ay)              # abre "Busque Ativos, Períodos ou Indicadores"
        time.sleep(float(self.cfg.get("espera_busca", 1.5)))
        pyautogui.write(ticker, interval=0.06)  # sem focar() de novo: isso fecharia a busca
        time.sleep(1.5)                      # a lista filtra; o código exato fica em 1º
        pyautogui.press("enter")
        time.sleep(float(self.cfg.get("espera_apos_trocar", 3.0)))
        self.mira_no_ultimo_candle()

    def mira_no_ultimo_candle(self):
        """Estaciona o mouse sobre o último candle do gráfico principal: a mira (sincronizada entre
        as janelas) fica no dia de HOJE e os cabeçalhos mostram os valores de hoje, sem balões."""
        nome = self.cfg.get("painel_principal", "diario_preco")
        p = self.cfg["paineis"][nome]
        fx = float(self.cfg.get("x_ultimo_candle", 0.744))  # fração da largura do painel
        ax, ay = self._abs_de_config(p["x"] + int(p["w"] * fx), p["y"] + int(p["h"] * 0.45))
        pyautogui.moveTo(ax, ay)
        time.sleep(0.3)
        pyautogui.press("esc")  # solta a mira que o clique no nome do ativo deixa presa
        time.sleep(0.4)
        return ("Mira solta no gráfico principal (cabeçalho = hoje). Nas outras janelas, leia HOJE "
                "pelas etiquetas pretas do eixo e pela variação % da aba.")

    def rolar_historico(self, painel: str, candles: int = 20, para_tras: bool = True):
        """Arrasta o gráfico para os lados para ver a história (como um humano faz)."""
        p = self.cfg["paineis"][painel]
        self.focar()
        dist = int(candles * float(self.cfg.get("px_por_candle", 8)))
        y = p["y"] + p["h"] // 2
        if para_tras:  # arrastar para a direita mostra o passado
            x0 = p["x"] + int(p["w"] * 0.2)
            x1 = min(x0 + dist, p["x"] + int(p["w"] * 0.95))
        else:
            x0 = p["x"] + int(p["w"] * 0.8)
            x1 = max(x0 - dist, p["x"] + int(p["w"] * 0.05))
        ax0, ay = self._abs_de_config(x0, y)
        ax1, _ = self._abs_de_config(x1, y)
        pyautogui.moveTo(ax0, ay)
        pyautogui.dragTo(ax1, ay, duration=0.5, button="left")
        time.sleep(0.6)


# ---------- diário de leituras (a memória do sistema) ----------
def registrar(entrada: dict) -> Path:
    DIARIO_DIR.mkdir(exist_ok=True)
    arq = DIARIO_DIR / "leituras.jsonl"
    entrada = {"quando": datetime.now().isoformat(timespec="seconds"), **entrada}
    with open(arq, "a", encoding="utf-8") as f:
        f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
    return arq


def ler_diario(ultimas: int = 20) -> list:
    arq = DIARIO_DIR / "leituras.jsonl"
    if not arq.exists():
        return []
    linhas = arq.read_text(encoding="utf-8").strip().splitlines()
    return [json.loads(l) for l in linhas[-ultimas:]]


def salvar_captura(img: Image.Image, ativo: str, painel: str) -> Path:
    agora = datetime.now()
    pasta = DIARIO_DIR / "capturas" / agora.strftime("%Y-%m-%d")
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / f"{ativo}_{agora.strftime('%H%M%S')}_{painel}.png"
    img.save(arq)
    return arq


def salvar_clipboard(nome_arquivo: str) -> str:
    """Salva o que o Profit copiou em 'Copiar estudos para o Excel' como historico/hist_ATIVO.txt
    (gráfico de preço) ou historico/obv_ATIVO.txt (janela de indicadores, com o mouse sobre o OBV).
    Confere o cabeçalho antes de gravar, para não salvar a coisa errada."""
    import re
    import tkinter
    nome = nome_arquivo.strip()
    m = re.fullmatch(r"(hist|obv)_([A-Z0-9]{4,8})\.txt", nome)
    if not m:
        return "Nome inválido. Use hist_ATIVO.txt ou obv_ATIVO.txt (ex.: hist_B3SA3.txt)."
    raiz = tkinter.Tk()
    raiz.withdraw()
    try:
        texto = raiz.clipboard_get()
    except tkinter.TclError:
        return "A área de transferência está vazia ou não tem texto."
    finally:
        raiz.destroy()
    linhas = texto.replace("\r\n", "\n").strip().split("\n")
    cab = linhas[0].split("\t") if linhas else []
    esperado = ("Data", "Abertura") if m.group(1) == "hist" else ("Data", "OBV")
    if tuple(cab[:2]) != esperado:
        return (f"Não salvei: o conteúdo copiado começa com {cab[:3]} e para {nome} deveria começar com "
                f"{list(esperado)}. Copie da janela certa e tente de novo.")
    if len(linhas) < 300:
        return f"Não salvei: só {len(linhas)} linhas (o gráfico precisa estar no diário com histórico longo)."
    pasta = BASE / "historico"
    pasta.mkdir(exist_ok=True)
    (pasta / nome).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return f"Salvo {pasta / nome}: {len(linhas) - 1} dias, de {linhas[-1].split(chr(9))[0]} a {linhas[1].split(chr(9))[0]}."
