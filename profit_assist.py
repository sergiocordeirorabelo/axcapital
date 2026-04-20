"""
Profit Assist - Claude analisa o gráfico do Profit Chart via screenshot.

Aperte Ctrl+Shift+A com o Profit visível na tela. O script captura a tela,
manda pro Claude junto com sua estratégia (strategy.md) e mostra a resposta
no console + notificação do Windows.

Uso:
    python profit_assist.py

Config via variáveis de ambiente (ou arquivo .env):
    ANTHROPIC_API_KEY   - obrigatório
    CLAUDE_MODEL        - default: claude-sonnet-4-6
    HOTKEY              - default: ctrl+shift+a
    STRATEGY_FILE       - default: strategy.md
"""

import base64
import io
import os
import sys
import time
from pathlib import Path

import mss
import mss.tools
from PIL import Image
from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("ANTHROPIC_API_KEY")
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
HOTKEY = os.getenv("HOTKEY", "ctrl+shift+a")
STRATEGY_FILE = os.getenv("STRATEGY_FILE", "strategy.md")
MAX_IMAGE_WIDTH = 1568  # Limite recomendado pela Anthropic pra Vision

if not API_KEY:
    print("ERRO: defina ANTHROPIC_API_KEY (env var ou arquivo .env)")
    sys.exit(1)

client = Anthropic(api_key=API_KEY)


def load_strategy() -> str:
    path = Path(STRATEGY_FILE)
    if not path.exists():
        print(f"AVISO: {STRATEGY_FILE} não encontrado. Usando prompt genérico.")
        return "Analise o gráfico e dê uma opinião sobre a tendência atual."
    return path.read_text(encoding="utf-8")


def capture_screen() -> bytes:
    with mss.mss() as sct:
        shot = sct.grab(sct.monitors[1])  # monitor principal
        img = Image.frombytes("RGB", shot.size, shot.rgb)

    if img.width > MAX_IMAGE_WIDTH:
        ratio = MAX_IMAGE_WIDTH / img.width
        img = img.resize((MAX_IMAGE_WIDTH, int(img.height * ratio)), Image.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def analyze(image_bytes: bytes, strategy: str) -> str:
    b64 = base64.standard_b64encode(image_bytes).decode("utf-8")

    system = [
        {
            "type": "text",
            "text": (
                "Você é um assistente de análise técnica. Recebe screenshots "
                "do Profit Chart e responde se o setup da estratégia do trader "
                "está presente. Seja direto e objetivo. Formato obrigatório:\n\n"
                "SINAL: COMPRA | VENDA | FORA\n"
                "CONFIANÇA: BAIXA | MÉDIA | ALTA\n"
                "MOTIVO: 1-2 frases.\n"
                "OBSERVAÇÃO: riscos ou alertas, se houver.\n"
            ),
        },
        {
            "type": "text",
            "text": f"# Estratégia do trader\n\n{strategy}",
            "cache_control": {"type": "ephemeral"},
        },
    ]

    msg = client.messages.create(
        model=MODEL,
        max_tokens=500,
        system=system,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": b64,
                        },
                    },
                    {
                        "type": "text",
                        "text": "Avalie este gráfico conforme a estratégia.",
                    },
                ],
            }
        ],
    )

    usage = msg.usage
    cost_info = (
        f"[tokens: in={usage.input_tokens} "
        f"cache_read={getattr(usage, 'cache_read_input_tokens', 0)} "
        f"cache_write={getattr(usage, 'cache_creation_input_tokens', 0)} "
        f"out={usage.output_tokens}]"
    )
    return msg.content[0].text + "\n\n" + cost_info


def notify(title: str, body: str) -> None:
    try:
        from win10toast import ToastNotifier

        ToastNotifier().show_toast(title, body[:250], duration=10, threaded=True)
    except Exception:
        pass


def on_hotkey(strategy: str) -> None:
    print("\n" + "=" * 60)
    print(f"[{time.strftime('%H:%M:%S')}] Capturando tela...")
    try:
        img = capture_screen()
        print("Enviando pro Claude...")
        result = analyze(img, strategy)
        print(result)
        first_line = result.splitlines()[0] if result else "Sem resposta"
        notify("Profit Assist", first_line)
    except Exception as e:
        print(f"ERRO: {e}")
        notify("Profit Assist - ERRO", str(e))
    print("=" * 60 + "\n")


def main() -> None:
    import keyboard

    strategy = load_strategy()
    print(f"Profit Assist iniciado.")
    print(f"Modelo: {MODEL}")
    print(f"Hotkey: {HOTKEY}")
    print(f"Estratégia: {STRATEGY_FILE} ({len(strategy)} chars)")
    print(f"Aperte {HOTKEY} com o Profit na tela. Ctrl+C pra sair.\n")

    keyboard.add_hotkey(HOTKEY, lambda: on_hotkey(strategy))
    keyboard.wait()


if __name__ == "__main__":
    main()
