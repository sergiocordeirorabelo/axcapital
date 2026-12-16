"""
Calibração inteligente.

O sistema tira um print do Profit e DETECTA sozinho as janelas (painéis).
Você só clica no painel pedido. Se precisar, também dá para arrastar um
retângulo; as bordas "grudam" nas bordas detectadas (encaixe magnético).

Uso: python calibrar.py                       -> todos os painéis
     python calibrar.py semanal_indicadores   -> só os painéis citados
"""
import sys
import tkinter as tk

import customtkinter as ctk
from PIL import ImageEnhance, ImageTk

import deteccao
import profit_core as core

PAINEIS = [
    ("diario_preco", "Gráfico DIÁRIO do ativo", "candles + volume"),
    ("diario_indicadores", "Indicadores do DIÁRIO", "MACD, OBV e IFR"),
    ("semanal_preco", "Gráfico SEMANAL do ativo", "contexto"),
    ("semanal_indicadores", "Indicadores do SEMANAL", "contexto"),
    ("mensal_preco", "Gráfico MENSAL do ativo", "contexto"),
    ("mensal_indicadores", "Indicadores do MENSAL", "contexto"),
    ("juros_di1", "JUROS (DI1FUT)", "diário"),
    ("dolar_wdo", "DÓLAR (WDOFUT)", "diário"),
    ("sp500", "S&P 500 (ISPFUT)", "diário"),
    ("lista_ativos", "Lista de ativos", "coluna da esquerda"),
]
CORES = ["#22c55e", "#3b82f6", "#f59e0b", "#a855f7", "#06b6d4", "#ec4899", "#ef4444", "#eab308", "#14b8a6", "#f97316"]
FUNDO, LATERAL, CARTAO, BORDA, TEXTO, SUAVE = "#0b1220", "#0f172a", "#111c2e", "#1e293b", "#e2e8f0", "#94a3b8"
FONTE = "Segoe UI"
IMA = 14  # pixels de atração do encaixe magnético (na tela)


class Calibrador(ctk.CTk):
    def __init__(self, img, lista, cfg, com_ticker):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=FUNDO)
        self.title("Calibração inteligente - Profit IA")
        self.img, self.lista, self.cfg, self.com_ticker = img, lista, cfg, com_ticker
        self.caixas = deteccao.detectar_paineis(img)
        self.xs, self.ys = deteccao.linhas_de_encaixe(self.caixas)
        self.feitos = {}          # nome -> caixa
        self.historico = []       # para desfazer
        self.i = 0
        self.fase_ticker = False
        self.arrasto = None
        self.salvo = False

        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        larg_lat = 300
        self.esc = min((sw - larg_lat - 60) / img.width, (sh - 190) / img.height, 1.0)
        vis = ImageEnhance.Brightness(img.resize((int(img.width * self.esc), int(img.height * self.esc)))).enhance(0.55)
        self.foto = ImageTk.PhotoImage(vis)
        self.geometry(f"{vis.width + larg_lat + 40}x{vis.height + 150}+10+10")

        # ---- topo ----
        topo = ctk.CTkFrame(self, fg_color="transparent")
        topo.pack(fill="x", padx=20, pady=(14, 6))
        self.lbl_passo = ctk.CTkLabel(topo, text="", font=(FONTE, 13), text_color=SUAVE)
        self.lbl_passo.pack(anchor="w")
        self.lbl_titulo = ctk.CTkLabel(topo, text="", font=(FONTE, 22, "bold"), text_color=TEXTO)
        self.lbl_titulo.pack(anchor="w")
        self.lbl_dica = ctk.CTkLabel(topo, text="", font=(FONTE, 13), text_color=SUAVE)
        self.lbl_dica.pack(anchor="w")
        self.barra = ctk.CTkProgressBar(topo, height=6, progress_color="#22c55e")
        self.barra.pack(fill="x", pady=(8, 0))

        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=20, pady=(8, 16))

        # ---- tela com o print ----
        self.cv = tk.Canvas(corpo, width=vis.width, height=vis.height, bg=FUNDO, highlightthickness=0,
                            cursor="hand2")
        self.cv.pack(side="left", anchor="n")
        self.cv.create_image(0, 0, anchor="nw", image=self.foto)
        self.ids_caixa = []
        for c in self.caixas:
            self.ids_caixa.append(self.cv.create_rectangle(*self._tela(c), outline="#475569", width=1, dash=(4, 3)))
        self.hover_id = self.cv.create_rectangle(0, 0, 0, 0, outline="", width=3)
        self.hover_txt = self.cv.create_text(0, 0, text="", anchor="nw", fill="white", font=(FONTE, 12, "bold"))
        self.cv.bind("<Motion>", self.mover)
        self.cv.bind("<ButtonPress-1>", self.press)
        self.cv.bind("<B1-Motion>", self.drag)
        self.cv.bind("<ButtonRelease-1>", self.release)
        self.cv.bind("<Leave>", lambda e: self._esconder_hover())

        # ---- lateral ----
        lat = ctk.CTkFrame(corpo, fg_color=LATERAL, corner_radius=14, width=larg_lat)
        lat.pack(side="right", fill="y", padx=(16, 0))
        lat.pack_propagate(False)
        ctk.CTkLabel(lat, text="Painéis", font=(FONTE, 16, "bold"), text_color=TEXTO).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(lat, text=f"{len(self.caixas)} janelas detectadas no Profit", font=(FONTE, 12),
                     text_color=SUAVE).pack(anchor="w", padx=16, pady=(0, 8))
        self.itens_lat = {}
        for k, (nome, desc, _) in enumerate(self.lista):
            b = ctk.CTkButton(lat, text="", anchor="w", height=34, corner_radius=8, fg_color="transparent",
                              hover_color=BORDA, font=(FONTE, 13), command=lambda kk=k: self.ir_para(kk))
            b.pack(fill="x", padx=10, pady=1)
            self.itens_lat[nome] = b
        rod = ctk.CTkFrame(lat, fg_color="transparent")
        rod.pack(side="bottom", fill="x", padx=14, pady=14)
        self.btn_concluir = ctk.CTkButton(rod, text="✓  Concluir", height=38, corner_radius=10,
                                          font=(FONTE, 14, "bold"), fg_color="#22c55e", hover_color="#16a34a",
                                          command=self.concluir)
        self.btn_concluir.pack(fill="x", pady=(6, 0))
        f = ctk.CTkFrame(rod, fg_color="transparent")
        f.pack(fill="x")
        ctk.CTkButton(f, text="↶ Desfazer", height=34, corner_radius=10, fg_color="transparent", border_width=1,
                      border_color="#334155", hover_color=BORDA, command=self.desfazer).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ctk.CTkButton(f, text="Pular ⏭", height=34, corner_radius=10, fg_color="transparent", border_width=1,
                      border_color="#334155", hover_color=BORDA, command=self.pular).pack(side="left", expand=True, fill="x", padx=(4, 0))

        self.bind("<Control-z>", lambda e: self.desfazer())
        self.bind("<space>", lambda e: self.pular())
        self.bind("<Return>", lambda e: self.concluir() if self.i >= len(self.lista) else None)
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(200, lambda: (self.lift(), self.focus_force()))
        self.atualizar()

    # ---------- coordenadas ----------
    def _tela(self, c):
        e = self.esc
        return (c["x"] * e, c["y"] * e, (c["x"] + c["w"]) * e, (c["y"] + c["h"]) * e)

    def _real(self, x, y):
        return x / self.esc, y / self.esc

    def _ima(self, v, linhas):
        """Encaixe magnético: gruda na borda detectada mais próxima."""
        perto = min(linhas, key=lambda L: abs(L * self.esc - v), default=None)
        return perto * self.esc if perto is not None and abs(perto * self.esc - v) <= IMA else v

    # ---------- estado ----------
    def atual(self):
        return self.lista[self.i] if self.i < len(self.lista) else None

    def atualizar(self):
        n = len(self.lista)
        self.barra.set(len(self.feitos) / max(n, 1))
        a = self.atual()
        if self.fase_ticker:
            self.lbl_passo.configure(text="Último passo (opcional)")
            self.lbl_titulo.configure(text="Clique no campo  Ticker  da barra do Profit")
            self.lbl_dica.configure(text="Ajuda a trocar de ativo. Se não quiser, clique em Concluir.")
        elif a:
            self.lbl_passo.configure(text=f"Passo {self.i + 1} de {n}")
            self.lbl_titulo.configure(text=f"Clique no painel:  {a[1]}")
            self.lbl_dica.configure(text=f"({a[2]})  ·  As janelas detectadas acendem ao passar o mouse.  "
                                         "Também dá para arrastar um retângulo.  Espaço = pular · Ctrl+Z = desfazer")
        else:
            self.lbl_passo.configure(text="Tudo pronto")
            self.lbl_titulo.configure(text="Confira os painéis e clique em  Concluir")
            self.lbl_dica.configure(text="Clique num item da lista ao lado para refazer.")
        for k, (nome, desc, _) in enumerate(self.lista):
            if nome in self.feitos:
                txt, cor = f"✓  {desc}", "#22c55e"
            elif k == self.i and not self.fase_ticker:
                txt, cor = f"➜  {desc}", TEXTO
            else:
                txt, cor = f"○  {desc}", SUAVE
            self.itens_lat[nome].configure(text=txt, text_color=cor,
                                           fg_color=BORDA if k == self.i and not self.fase_ticker else "transparent")
        self._redesenhar()

    def _redesenhar(self):
        self.cv.delete("feito")
        for k, (nome, desc, _) in enumerate(self.lista):
            if nome in self.feitos:
                cor = CORES[k % len(CORES)]
                x0, y0, x1, y1 = self._tela(self.feitos[nome])
                cabe = max(4, int((x1 - x0 - 24) / 7))
                desc = desc if len(desc) <= cabe else desc[:cabe - 1] + "…"
                self.cv.create_rectangle(x0 + 2, y0 + 2, x1 - 2, y1 - 2, outline=cor, width=3, tags="feito")
                self.cv.create_rectangle(x0 + 2, y0 + 2, x0 + 14 + 7 * len(desc), y0 + 26, fill=cor, outline="",
                                         tags="feito")
                self.cv.create_text(x0 + 9, y0 + 6, text=desc, anchor="nw", fill="#0b1220",
                                    font=(FONTE, 10, "bold"), tags="feito")
        if "campo_ticker" in self.feitos:
            t = self.feitos["campo_ticker"]
            x, y = t["x"] * self.esc, t["y"] * self.esc
            self.cv.create_oval(x - 9, y - 9, x + 9, y + 9, outline="#22c55e", width=3, tags="feito")
        self.cv.tag_raise(self.hover_id)
        self.cv.tag_raise(self.hover_txt)

    def ir_para(self, k):
        self.fase_ticker = False
        self.i = k
        self.atualizar()

    def _avancar(self):
        while self.i < len(self.lista) and self.lista[self.i][0] in self.feitos:
            self.i += 1
        if self.i >= len(self.lista) and self.com_ticker and "campo_ticker" not in self.feitos:
            self.fase_ticker = True
        self.atualizar()

    def atribuir(self, caixa):
        if self.fase_ticker:
            return
        a = self.atual()
        if not a:
            return
        # o mesmo retângulo não pode ser de dois painéis
        for n, c in list(self.feitos.items()):
            if c == caixa:
                del self.feitos[n]
        self._esconder_hover()
        self.historico.append((a[0], self.feitos.get(a[0])))
        self.feitos[a[0]] = caixa
        self.i += 1
        self._avancar()

    def desfazer(self):
        if not self.historico:
            return
        nome, anterior = self.historico.pop()
        if anterior is None:
            self.feitos.pop(nome, None)
        else:
            self.feitos[nome] = anterior
        self.fase_ticker = False
        self.i = [n for n, _, _ in self.lista].index(nome) if nome in [n for n, _, _ in self.lista] else self.i
        self.atualizar()

    def pular(self):
        if self.fase_ticker:
            self.concluir()
            return
        self.i += 1
        if self.i >= len(self.lista) and self.com_ticker:
            self.fase_ticker = True
        self.atualizar()

    # ---------- mouse ----------
    def _esconder_hover(self):
        self.cv.coords(self.hover_id, 0, 0, 0, 0)
        self.cv.itemconfig(self.hover_txt, text="")

    def mover(self, e):
        if self.arrasto or self.fase_ticker:
            return
        rx, ry = self._real(e.x, e.y)
        c = deteccao.caixa_no_ponto(self.caixas, rx, ry)
        if not c or not self.atual():
            self._esconder_hover()
            return
        cor = CORES[self.i % len(CORES)]
        self.cv.coords(self.hover_id, *self._tela(c))
        self.cv.itemconfig(self.hover_id, outline=cor)
        x0, y0, x1, y1 = self._tela(c)
        self.cv.coords(self.hover_txt, x0 + 10, y1 - 26)
        self.cv.itemconfig(self.hover_txt, text=f"Clique: {self.atual()[1]}", fill=cor)

    def press(self, e):
        if self.fase_ticker:
            rx, ry = self._real(e.x, e.y)
            self.historico.append(("campo_ticker", self.feitos.get("campo_ticker")))
            self.feitos["campo_ticker"] = {"x": int(rx), "y": int(ry)}
            self.atualizar()
            self.lbl_titulo.configure(text="Campo Ticker marcado.  Clique em  Concluir")
            return
        self.arrasto = {"x0": e.x, "y0": e.y, "id": None, "moveu": False}

    def drag(self, e):
        if not self.arrasto:
            return
        a = self.arrasto
        if abs(e.x - a["x0"]) + abs(e.y - a["y0"]) < 8 and not a["moveu"]:
            return
        a["moveu"] = True
        self._esconder_hover()
        x0, y0 = self._ima(a["x0"], self.xs), self._ima(a["y0"], self.ys)
        x1, y1 = self._ima(e.x, self.xs), self._ima(e.y, self.ys)
        cor = CORES[self.i % len(CORES)]
        if a["id"] is None:
            a["id"] = self.cv.create_rectangle(x0, y0, x1, y1, outline=cor, width=3)
        self.cv.coords(a["id"], x0, y0, x1, y1)
        a["fim"] = (x0, y0, x1, y1)

    def release(self, e):
        a, self.arrasto = self.arrasto, None
        if not a:
            return
        if a["moveu"] and a.get("fim"):
            self.cv.delete(a["id"])
            x0, y0, x1, y1 = a["fim"]
            x0, x1 = sorted((x0, x1))
            y0, y1 = sorted((y0, y1))
            rx0, ry0 = self._real(x0, y0)
            rx1, ry1 = self._real(x1, y1)
            if rx1 - rx0 >= 20 and ry1 - ry0 >= 20:
                self.atribuir({"x": int(rx0), "y": int(ry0), "w": int(rx1 - rx0), "h": int(ry1 - ry0)})
            return
        rx, ry = self._real(e.x, e.y)
        c = deteccao.caixa_no_ponto(self.caixas, rx, ry)
        if c:
            self.atribuir(dict(c))
        else:
            self.lbl_dica.configure(text="Nenhuma janela detectada aqui. Arraste um retângulo em volta do painel.")

    # ---------- fim ----------
    def concluir(self):
        paineis = self.cfg.setdefault("paineis", {})
        for nome, c in self.feitos.items():
            if nome == "campo_ticker":
                self.cfg["campo_ticker"] = c
            else:
                paineis[nome] = c
        core.salvar_config(self.cfg)
        self.salvo = True
        self.destroy()


def main():
    pedidos = [a.lower() for a in sys.argv[1:]]
    lista = [p for p in PAINEIS if not pedidos or p[0] in pedidos]
    if pedidos and not lista:
        print("Nome de painel não reconhecido. Opções: " + ", ".join(p[0] for p in PAINEIS))
        return
    pf = core.Profit()
    j = pf.janela()
    print(f"Profit encontrado: '{j.title}'. Tirando o print e detectando os painéis...")
    img, _ = pf.capturar_janela_bruta()
    cfg = core.carregar_config()
    if not pedidos:
        cfg["paineis"] = {}
    app = Calibrador(img, lista, cfg, com_ticker=not pedidos)
    print(f"{len(app.caixas)} janelas detectadas. Siga as instruções na janela de calibração.")
    app.mainloop()
    if not app.salvo:
        print("Calibração cancelada; nada foi alterado.")
        return
    pf.recarregar()
    print("Calibração salva. Prints de conferência:")
    for nome, *_ in lista:
        if nome in pf.cfg.get("paineis", {}):
            try:
                print(f"   {core.salvar_captura(pf.capturar_painel(nome), 'CALIBRACAO', nome).name}")
            except Exception as e:
                print(f"   PROBLEMA em {nome}: {e}")


if __name__ == "__main__":
    main()
