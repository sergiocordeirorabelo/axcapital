"""Cria o ícone do app e o atalho 'Profit IA' na Área de Trabalho (Windows)."""
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

BASE = Path(__file__).resolve().parent
ICONE = BASE / "icone.ico"
APP = BASE / "ProfitIA.pyw"


def criar_icone():
    t = 256
    img = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, t - 8, t - 8), radius=56, fill=(17, 24, 39, 255))
    # candles subindo
    velas = [(52, 150, 190, (239, 68, 68)), (100, 120, 175, (34, 197, 94)),
             (148, 95, 150, (34, 197, 94)), (196, 60, 120, (34, 197, 94))]
    for x, topo, base, cor in velas:
        d.line((x, topo - 22, x, base + 22), fill=cor + (255,), width=6)
        d.rounded_rectangle((x - 16, topo, x + 16, base), radius=5, fill=cor + (255,))
    img.save(ICONE, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def criar_atalho():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable)
    ps = f"""
$desk = [Environment]::GetFolderPath('Desktop')
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desk 'Profit IA.lnk'))
$s.TargetPath = '{pythonw}'
$s.Arguments = '"{APP}"'
$s.WorkingDirectory = '{BASE}'
$s.IconLocation = '{ICONE}'
$s.Description = 'Profit IA - operador que lê o Profit'
$s.Save()
"""
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], check=True)
    print("OK: atalho 'Profit IA' criado na Área de Trabalho.")


def abrir_app():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pythonw if pythonw.exists() else sys.executable), str(APP)], cwd=BASE)


if __name__ == "__main__":
    criar_icone()
    try:
        criar_atalho()
    except Exception as e:
        print(f"Não consegui criar o atalho ({e}). Abra o app pelo arquivo ProfitIA.pyw.")
    if "--abrir" in sys.argv:
        abrir_app()
