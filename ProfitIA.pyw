"""
Profit IA - aplicativo de controle.
Abre pelo atalho "Profit IA" na Área de Trabalho (ou dois cliques neste arquivo).
"""
import json
import os
import queue
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk

import customtkinter as ctk

import atualizador

BASE = Path(__file__).resolve().parent
DIARIO = BASE / "diario"
PY = str(Path(sys.executable).with_name("python.exe")) if os.name == "nt" else sys.executable
if not Path(PY).exists():
    PY = sys.executable
SEM_JANELA = 0x08000000 if os.name == "nt" else 0

# ---------- visual ----------
FUNDO = "#0b1220"
LATERAL = "#0f172a"
CARTAO = "#111c2e"
BORDA = "#1e293b"
TEXTO = "#e2e8f0"
SUAVE = "#94a3b8"
VERDE = "#22c55e"
VERMELHO = "#ef4444"
AMARELO = "#f59e0b"
LARANJA = "#f97316"
AZUL = "#3b82f6"
CINZA = "#64748b"
FONTE = "Segoe UI"
MONO = "Consolas"
COR_RESULTADO = {"COMPRA_LIBERADA": VERDE, "VENDA_LIBERADA": LARANJA, "BLOQUEADO": VERMELHO,
                 "INCERTO": AMARELO, "ERRO": CINZA}
NOME_RESULTADO = {"COMPRA_LIBERADA": "Compra liberada", "VENDA_LIBERADA": "Venda liberada",
                  "BLOQUEADO": "Bloqueado", "INCERTO": "Incerto", "ERRO": "Erro"}
PAINEIS_ESSENCIAIS = ["diario_preco", "diario_indicadores", "juros_di1", "dolar_wdo", "sp500"]


# ---------- configuração ----------
def cfg_carregar() -> dict:
    cfg = json.loads((BASE / "config.exemplo.json").read_text(encoding="utf-8"))
    arq = BASE / "config.json"
    if arq.exists():
        cfg.update(json.loads(arq.read_text(encoding="utf-8")))
    return cfg


def cfg_salvar(mudancas: dict) -> None:
    arq = BASE / "config.json"
    atual = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    atual.update(mudancas)
    arq.write_text(json.dumps(atual, indent=2, ensure_ascii=False), encoding="utf-8")


def chave_api() -> str:
    arq = BASE / "chave_api.txt"
    return (arq.read_text(encoding="utf-8").strip() if arq.exists() else "") or os.environ.get("ANTHROPIC_API_KEY", "")


def ler_leituras(limite: int = 1000) -> list:
    arq = DIARIO / "leituras.jsonl"
    if not arq.exists():
        return []
    linhas = arq.read_text(encoding="utf-8").strip().splitlines()[-limite:]
    saida = []
    for l in linhas:
        try:
            saida.append(json.loads(l))
        except json.JSONDecodeError:
            pass
    return saida


def conector_ligado() -> bool:
    caminhos = []
    if os.environ.get("APPDATA"):
        caminhos.append(Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json")
    if os.environ.get("LOCALAPPDATA"):
        caminhos += list((Path(os.environ["LOCALAPPDATA"]) / "Packages").glob(
            "Claude_*/LocalCache/Roaming/Claude/claude_desktop_config.json"))
    for c in caminhos:
        try:
            srv = json.loads(c.read_text(encoding="utf-8")).get("mcpServers", {}).get("profit", {})
            if str(BASE) in " ".join(srv.get("args", [])):
                return True
        except Exception:
            pass
    return False


def abrir(caminho: Path):
    caminho.mkdir(parents=True, exist_ok=True) if not caminho.suffix else None
    if os.name == "nt":
        os.startfile(caminho)  # noqa
    else:
        subprocess.Popen(["xdg-open", str(caminho)])


# ---------- tarefas em segundo plano ----------
class Tarefa:
    def __init__(self, app, nome, args, ao_terminar=None):
        self.app, self.nome, self.ao_terminar = app, nome, ao_terminar
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        k = chave_api()
        if k:
            env["ANTHROPIC_API_KEY"] = k
        self.p = subprocess.Popen([PY, "-u", *args], cwd=BASE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                  errors="replace", env=env, creationflags=SEM_JANELA)
        threading.Thread(target=self._ler, daemon=True).start()

    def _ler(self):
        for linha in self.p.stdout:
            self.app.fila.put(("log", linha.rstrip()))
        self.app.fila.put(("fim", self, self.p.wait()))

    def parar(self):
        if self.p.poll() is None:
            self.p.terminate()


# ---------- componentes ----------
def cartao(pai, **kw):
    return ctk.CTkFrame(pai, fg_color=CARTAO, corner_radius=14, border_width=1, border_color=BORDA, **kw)


def titulo_pagina(pai, texto, sub):
    f = ctk.CTkFrame(pai, fg_color="transparent")
    ctk.CTkLabel(f, text=texto, font=(FONTE, 26, "bold"), text_color=TEXTO).pack(anchor="w")
    ctk.CTkLabel(f, text=sub, font=(FONTE, 13), text_color=SUAVE).pack(anchor="w")
    return f


def botao(pai, texto, cmd, cor=VERDE, largura=150, **kw):
    hover = {VERDE: "#16a34a", AZUL: "#2563eb", VERMELHO: "#dc2626", CINZA: "#475569"}.get(cor, cor)
    return ctk.CTkButton(pai, text=texto, command=cmd, fg_color=cor, hover_color=hover, width=largura,
                         height=36, corner_radius=10, font=(FONTE, 13, "bold"), **kw)


def botao_sec(pai, texto, cmd, largura=150, **kw):
    return ctk.CTkButton(pai, text=texto, command=cmd, fg_color="transparent", hover_color=BORDA,
                         border_width=1, border_color="#334155", text_color=TEXTO, width=largura,
                         height=36, corner_radius=10, font=(FONTE, 13), **kw)


def tabela(pai, colunas, larguras):
    f = ctk.CTkFrame(pai, fg_color=CARTAO, corner_radius=12)
    t = ttk.Treeview(f, columns=colunas, show="headings", style="PI.Treeview")
    for c, w in zip(colunas, larguras):
        t.heading(c, text=c, anchor="w")
        t.column(c, width=w, anchor="w", stretch=(c == colunas[-1]))
    sb = ctk.CTkScrollbar(f, command=t.yview)
    t.configure(yscrollcommand=sb.set)
    t.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
    sb.pack(side="right", fill="y", pady=8, padx=4)
    for res, cor in COR_RESULTADO.items():
        t.tag_configure(res, foreground=cor)
    return f, t


# =====================================================================
class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("green")
        super().__init__(fg_color=FUNDO)
        self.title("Profit IA")
        self.geometry("1360x880")
        self.minsize(1180, 760)
        ico = BASE / "icone.ico"
        if ico.exists() and os.name == "nt":
            try:
                self.iconbitmap(str(ico))
            except Exception:
                pass
        self.fila = queue.Queue()
        self.tarefa = None
        self.status_profit = {"profit": None, "erro": "verificando...", "paineis": []}
        self._estilo_tabela()

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._lateral()
        self.area = ctk.CTkFrame(self, fg_color="transparent")
        self.area.grid(row=0, column=1, sticky="nsew", padx=28, pady=(22, 0))
        self.area.grid_columnconfigure(0, weight=1)
        self.area.grid_rowconfigure(1, weight=1)
        self.banner = ctk.CTkFrame(self.area, fg_color="#052e1a", corner_radius=12, border_width=1,
                                   border_color=VERDE)
        self._console()

        self.paginas = {}
        for nome, criar in [("Início", self.pg_inicio), ("Analisar", self.pg_analisar),
                            ("Histórico", self.pg_historico), ("Diário", self.pg_diario),
                            ("Regras", self.pg_regras), ("Configurações", self.pg_config)]:
            fr = ctk.CTkFrame(self.area, fg_color="transparent")
            fr.grid(row=1, column=0, sticky="nsew")
            criar(fr)
            self.paginas[nome] = fr
        self.ir("Início")
        self.after(120, self._bombear)
        self.after(400, self.atualizar_status)
        self.after(1500, self.checar_atualizacao)

    # ---------- estrutura ----------
    def _estilo_tabela(self):
        st = ttk.Style()
        st.theme_use("clam")
        st.configure("PI.Treeview", background=CARTAO, fieldbackground=CARTAO, foreground=TEXTO,
                     rowheight=32, borderwidth=0, font=(FONTE, 11))
        st.configure("PI.Treeview.Heading", background=LATERAL, foreground=SUAVE, relief="flat",
                     font=(FONTE, 10, "bold"), padding=(6, 6))
        st.map("PI.Treeview", background=[("selected", "#1e3a5f")])
        st.map("PI.Treeview.Heading", background=[("active", BORDA)])
        st.layout("PI.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    def _lateral(self):
        lat = ctk.CTkFrame(self, fg_color=LATERAL, corner_radius=0, width=230)
        lat.grid(row=0, column=0, rowspan=2, sticky="nsw")
        lat.grid_propagate(False)
        topo = ctk.CTkFrame(lat, fg_color="transparent")
        topo.pack(fill="x", padx=22, pady=(26, 30))
        ctk.CTkLabel(topo, text="▮▮▮", font=(FONTE, 18, "bold"), text_color=VERDE).pack(anchor="w")
        ctk.CTkLabel(topo, text="Profit IA", font=(FONTE, 24, "bold"), text_color=TEXTO).pack(anchor="w")
        ctk.CTkLabel(topo, text="operador que lê a tela", font=(FONTE, 12), text_color=SUAVE).pack(anchor="w")
        self.botoes_nav = {}
        icones = {"Início": "⌂", "Analisar": "◎", "Histórico": "↺", "Diário": "▤",
                  "Regras": "✎", "Configurações": "⚙"}
        for nome, ic in icones.items():
            b = ctk.CTkButton(lat, text=f"  {ic}   {nome}", anchor="w", height=42, corner_radius=10,
                              font=(FONTE, 14), fg_color="transparent", hover_color=BORDA,
                              text_color=SUAVE, command=lambda n=nome: self.ir(n))
            b.pack(fill="x", padx=14, pady=3)
            self.botoes_nav[nome] = b
        rodape = ctk.CTkFrame(lat, fg_color="transparent")
        rodape.pack(side="bottom", fill="x", padx=22, pady=20)
        self.lbl_mini_status = ctk.CTkLabel(rodape, text="● verificando Profit...", font=(FONTE, 12),
                                            text_color=SUAVE, anchor="w", justify="left")
        self.lbl_mini_status.pack(anchor="w")
        ctk.CTkLabel(rodape, text="Não envia ordens. Você opera.", font=(FONTE, 11),
                     text_color=CINZA).pack(anchor="w", pady=(6, 0))
        ctk.CTkLabel(rodape, text=f"versão {atualizador.info_local().get('versao', '?')}", font=(FONTE, 11),
                     text_color=CINZA).pack(anchor="w")

    def _console(self):
        base = ctk.CTkFrame(self, fg_color=LATERAL, corner_radius=0, height=130)
        base.grid(row=1, column=1, sticky="nsew")
        base.grid_propagate(False)
        barra = ctk.CTkFrame(base, fg_color="transparent")
        barra.pack(fill="x", padx=20, pady=(10, 4))
        self.lbl_tarefa = ctk.CTkLabel(barra, text="●  Pronto", font=(FONTE, 13, "bold"), text_color=SUAVE)
        self.lbl_tarefa.pack(side="left")
        self.prog = ctk.CTkProgressBar(barra, width=180, mode="indeterminate", progress_color=VERDE)
        self.btn_parar = botao(barra, "■  Parar", self.parar_tarefa, cor=VERMELHO, largura=100)
        botao_sec(barra, "Limpar", lambda: self.log.delete("1.0", "end"), largura=80).pack(side="right")
        self.log = ctk.CTkTextbox(base, height=78, font=(MONO, 12), fg_color=FUNDO, text_color="#cbd5e1",
                                  corner_radius=10, border_width=1, border_color=BORDA)
        self.log.pack(fill="both", expand=True, padx=20, pady=(0, 12))
        self.escrever("Bem-vindo ao Profit IA. Mensagens das tarefas aparecem aqui.")

    def ir(self, nome):
        for n, b in self.botoes_nav.items():
            ativo = n == nome
            b.configure(fg_color=BORDA if ativo else "transparent", text_color=TEXTO if ativo else SUAVE)
        self.paginas[nome].tkraise()
        if nome == "Diário":
            self.carregar_diario()
        if nome == "Analisar":
            self.carregar_resultados()
        if nome == "Início":
            self.atualizar_status()

    # ---------- tarefas ----------
    def escrever(self, txt):
        self.log.insert("end", f"{datetime.now():%H:%M:%S}  {txt}\n")
        self.log.see("end")

    def rodar(self, nome, args, ao_terminar=None, precisa_api=False):
        if self.tarefa:
            self.escrever(f"Aguarde: '{self.tarefa.nome}' ainda está rodando (ou clique em Parar).")
            return
        if precisa_api and not chave_api():
            self.aviso_api()
            return
        self.escrever(f"▶ {nome}")
        self.tarefa = Tarefa(self, nome, args, ao_terminar)
        self.lbl_tarefa.configure(text=f"●  {nome}", text_color=VERDE)
        self.prog.pack(side="left", padx=14)
        self.prog.start()
        self.btn_parar.pack(side="right", padx=(8, 0))

    def parar_tarefa(self):
        if self.tarefa:
            self.tarefa.parar()
            self.escrever("■ Interrompido.")

    def _bombear(self):
        try:
            while True:
                tipo, *dados = self.fila.get_nowait()
                if tipo == "log" and dados[0].strip():
                    self.escrever(dados[0])
                elif tipo == "fim":
                    t, cod = dados
                    self.tarefa = None
                    self.prog.stop()
                    self.prog.pack_forget()
                    self.btn_parar.pack_forget()
                    self.lbl_tarefa.configure(text="●  Pronto", text_color=SUAVE)
                    self.escrever(f"✔ {t.nome}: concluído." if cod == 0 else f"✖ {t.nome}: terminou com erro ({cod}).")
                    if t.ao_terminar:
                        t.ao_terminar(cod)
                    self.carregar_resultados()
        except queue.Empty:
            pass
        if self.tarefa and self.tarefa.nome.startswith(("Analisando", "Modo pregão")):
            self._tique = getattr(self, "_tique", 0) + 1
            if self._tique % 25 == 0:
                self.carregar_resultados()
        self.after(120, self._bombear)

    # ---------- atualização automática ----------
    def checar_atualizacao(self, manual=False):
        def trabalho():
            try:
                nova = atualizador.verificar()
                erro = None
            except Exception as e:
                nova, erro = None, e
            self.after(0, lambda: self._resultado_atualizacao(nova, erro, manual))
        threading.Thread(target=trabalho, daemon=True).start()

    def _resultado_atualizacao(self, nova, erro, manual):
        if nova:
            self.mostrar_banner(nova)
        elif manual:
            self.escrever("Não consegui verificar atualizações (sem internet?)." if erro
                          else "Você já está na versão mais recente.")

    def mostrar_banner(self, nova):
        for w in self.banner.winfo_children():
            w.destroy()
        txt = ctk.CTkFrame(self.banner, fg_color="transparent")
        txt.pack(side="left", padx=18, pady=10, fill="x", expand=True)
        ctk.CTkLabel(txt, text=f"✨  Nova versão {nova.get('versao')} disponível", font=(FONTE, 14, "bold"),
                     text_color=VERDE).pack(anchor="w")
        notas = "  ·  ".join(nova.get("notas", [])[:3])
        if notas:
            ctk.CTkLabel(txt, text=notas, font=(FONTE, 12), text_color=TEXTO, wraplength=700,
                         justify="left").pack(anchor="w")
        botao_sec(self.banner, "Depois", lambda: self.banner.grid_forget(), largura=90).pack(side="right", padx=(6, 16))
        botao(self.banner, "Atualizar agora", self.atualizar_app, largura=150).pack(side="right")
        self.banner.grid(row=0, column=0, sticky="ew", pady=(0, 14))

    def atualizar_app(self):
        self.banner.grid_forget()
        self.rodar("Atualizando o Profit IA", ["atualizador.py", "--aplicar"],
                   lambda c: self.reiniciar() if c == 0 else None)

    def voltar_versao(self):
        self.rodar("Voltando para a versão anterior", ["atualizador.py", "--voltar"],
                   lambda c: self.reiniciar() if c == 0 else None)

    def reiniciar(self):
        self.escrever("Reiniciando o app na versão nova... (feche e abra o app Claude para o conector "
                      "também usar a versão nova)")
        pyw = Path(sys.executable).with_name("pythonw.exe")
        exe = str(pyw) if pyw.exists() else sys.executable
        self.after(1500, lambda: (subprocess.Popen([exe, str(BASE / "ProfitIA.pyw")], cwd=BASE), self.destroy()))

    def aviso_api(self):
        self.escrever("Esta função roda sozinha e precisa de chave de API. Configure em Configurações, "
                      "ou faça o mesmo pelo app Claude com o conector (sem custo extra).")
        self.ir("Configurações")

    # =================================================================
    # INÍCIO
    # =================================================================
    def pg_inicio(self, p):
        titulo_pagina(p, "Visão geral", "Situação do sistema e atalhos para começar").pack(anchor="w", pady=(0, 18))
        grade = ctk.CTkFrame(p, fg_color="transparent")
        grade.pack(fill="x")
        for i in range(4):
            grade.grid_columnconfigure(i, weight=1, uniform="c")
        self.cards = {}
        defs = [
            ("profit", "Profit", "Janela do Profit aberta", "Testar conexão",
             lambda: self.rodar("Testando conexão com o Profit", ["verificar.py"], lambda c: self.atualizar_status())),
            ("calib", "Calibração", "Onde fica cada painel", "Calibrar",
             self.calibrar_tudo),
            ("claude", "Conector no Claude", "Uso pelo app Claude, sem API", "Religar",
             lambda: self.rodar("Ligando o conector no app Claude", ["configurar_claude.py"],
                                lambda c: self.atualizar_status())),
            ("api", "Modo automático", "Chave de API (opcional)", "Configurar",
             lambda: self.ir("Configurações")),
        ]
        for i, (k, tit, sub, txt_b, cmd) in enumerate(defs):
            c = cartao(grade)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0 if i == 3 else 8))
            ctk.CTkLabel(c, text=tit, font=(FONTE, 15, "bold"), text_color=TEXTO).pack(anchor="w", padx=18, pady=(16, 0))
            ctk.CTkLabel(c, text=sub, font=(FONTE, 12), text_color=SUAVE).pack(anchor="w", padx=18)
            st = ctk.CTkLabel(c, text="● ...", font=(FONTE, 14, "bold"), text_color=SUAVE, anchor="w",
                              justify="left", wraplength=220)
            st.pack(anchor="w", padx=18, pady=(14, 10))
            b = botao_sec(c, txt_b, cmd, largura=140)
            b.pack(anchor="w", padx=18, pady=(0, 18 if k != "calib" else 6))
            if k == "calib":
                um = ctk.CTkOptionMenu(c, values=["diario_preco", "diario_indicadores", "semanal_preco",
                                                  "semanal_indicadores", "mensal_preco", "mensal_indicadores",
                                                  "juros_di1", "dolar_wdo", "sp500", "lista_ativos"],
                                       width=190, height=30, fg_color=BORDA, button_color="#334155",
                                       font=(FONTE, 12), command=self.calibrar_um)
                um.set("Refazer um painel")
                um.pack(anchor="w", padx=18, pady=(0, 16))
                self.opt_um = um
            self.cards[k] = (st, b)

        # Como usar pelo Claude
        c = cartao(p)
        c.pack(fill="both", expand=True, pady=(18, 18))
        topo_c = c
        ctk.CTkLabel(topo_c, text="Use pelo app Claude para desktop (sem custo extra)", font=(FONTE, 16, "bold"),
                     text_color=TEXTO).pack(anchor="w", padx=20, pady=(16, 2))
        ctk.CTkLabel(c, text="Abra uma conversa nova no app Claude e cole um destes pedidos:",
                     font=(FONTE, 12), text_color=SUAVE).pack(anchor="w", padx=20, pady=(0, 10))
        pedidos = [
            "Usa o conector do Profit: lê minhas regras e analisa IRBR3.",
            "Passa por PETR4, VALE3 e ITUB4 e me diz qual está alinhado com as minhas regras.",
            "Volta 80 candles no diário de IRBR3 e me explica onde subiu, onde caiu e por quê.",
            "Faz o teste histórico de IRBR3 pela tela e calcula a estatística.",
            "Calibra o Profit sozinho.",
            "Roda o diagnóstico do Profit.",
        ]
        lista = ctk.CTkScrollableFrame(c, fg_color="transparent")
        lista.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        for txt in pedidos:
            linha = ctk.CTkFrame(lista, fg_color=FUNDO, corner_radius=10)
            linha.pack(fill="x", padx=10, pady=4)
            ctk.CTkLabel(linha, text=f"“{txt}”", font=(FONTE, 13), text_color=TEXTO, anchor="w").pack(
                side="left", padx=14, pady=8)
            botao_sec(linha, "Copiar", lambda t=txt: self.copiar(t), largura=80).pack(side="right", padx=8, pady=6)

    def copiar(self, t):
        self.clipboard_clear()
        self.clipboard_append(t)
        self.escrever("Copiado. Cole no app Claude.")

    def calibrar_tudo(self):
        self.escrever("Deixe o Profit aberto e maximizado. O app detecta as janelas sozinho: é só clicar no "
                      "painel pedido. Ou peça no app Claude: “Calibra o Profit sozinho”.")
        self.rodar("Calibrando", ["calibrar.py"], lambda c: self.atualizar_status())

    def calibrar_um(self, nome):
        self.opt_um.set("Refazer um painel")
        self.escrever(f"Recalibrando {nome}: clique na janela dele no print.")
        self.rodar(f"Calibrando {nome}", ["calibrar.py", nome], lambda c: self.atualizar_status())

    def atualizar_status(self):
        def trabalho():
            try:
                r = subprocess.run([PY, "verificar.py", "--rapido"], cwd=BASE, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=25, creationflags=SEM_JANELA)
                linhas = [l for l in r.stdout.strip().splitlines() if l.startswith("{")]
                st = json.loads(linhas[-1]) if linhas else {"profit": None, "erro": r.stderr[-200:], "paineis": []}
            except Exception as e:
                st = {"profit": None, "erro": str(e), "paineis": []}
            self.after(0, lambda: self._mostrar_status(st))
        threading.Thread(target=trabalho, daemon=True).start()

    def _mostrar_status(self, st):
        self.status_profit = st
        if st.get("profit"):
            self._card("profit", VERDE, "● Conectado")
            self.lbl_mini_status.configure(text="● Profit conectado", text_color=VERDE)
        else:
            msg = "● Não encontrado" if "não encontrada" in str(st.get("erro", "")).lower() else "● Verificar"
            self._card("profit", VERMELHO, msg + "\nAbra o Profit")
            self.lbl_mini_status.configure(text="● Profit não encontrado", text_color=VERMELHO)
        pn = st.get("paineis", [])
        faltam = [x for x in PAINEIS_ESSENCIAIS if x not in pn]
        if not pn:
            self._card("calib", AMARELO, "● Não calibrado")
            self.cards["calib"][1].configure(fg_color=VERDE, text_color="white", border_width=0)
        elif faltam:
            self._card("calib", AMARELO, f"● {len(pn)} painéis\nFaltam: {', '.join(faltam)}")
        else:
            self._card("calib", VERDE, f"● {len(pn)} painéis prontos")
        self._card("claude", VERDE, "● Ligado") if conector_ligado() else self._card("claude", AMARELO, "● Desligado")
        self._card("api", VERDE, "● Chave salva") if chave_api() else self._card("api", CINZA, "● Sem chave\n(opcional)")

    def _card(self, k, cor, txt):
        self.cards[k][0].configure(text=txt, text_color=cor)

    # =================================================================
    # ANALISAR
    # =================================================================
    def pg_analisar(self, p):
        titulo_pagina(p, "Analisar", "A IA percorre a lista no Profit e aplica as suas regras").pack(anchor="w", pady=(0, 18))
        corpo = ctk.CTkFrame(p, fg_color="transparent")
        corpo.pack(fill="both", expand=True, pady=(0, 18))
        corpo.grid_columnconfigure(1, weight=1)
        corpo.grid_rowconfigure(0, weight=1)

        esq = cartao(corpo, width=290)
        esq.grid(row=0, column=0, sticky="nsw", padx=(0, 16))
        esq.grid_propagate(False)
        ctk.CTkLabel(esq, text="Lista de ativos", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(anchor="w", padx=18, pady=(16, 0))
        ctk.CTkLabel(esq, text="Um código por linha", font=(FONTE, 12), text_color=SUAVE).pack(anchor="w", padx=18)
        self.txt_ativos = ctk.CTkTextbox(esq, height=130, font=(MONO, 14), fg_color=FUNDO, corner_radius=10,
                                         border_width=1, border_color=BORDA)
        self.txt_ativos.pack(fill="x", padx=18, pady=(10, 8))
        self.txt_ativos.insert("1.0", "\n".join(cfg_carregar().get("lista_ativos", [])))
        botao_sec(esq, "Salvar lista", self.salvar_lista, largura=254).pack(padx=18, pady=(0, 16))

        ctk.CTkFrame(esq, height=1, fg_color=BORDA).pack(fill="x", padx=18, pady=4)
        botao(esq, "▶  Analisar agora", self.analisar_agora, largura=254).pack(padx=18, pady=(14, 10))
        f = ctk.CTkFrame(esq, fg_color="transparent")
        f.pack(fill="x", padx=18)
        ctk.CTkLabel(f, text="Modo pregão a cada", font=(FONTE, 12), text_color=SUAVE).pack(side="left")
        self.opt_intervalo = ctk.CTkOptionMenu(f, values=["5 min", "10 min", "15 min", "30 min"], width=90,
                                               fg_color=BORDA, button_color="#334155", font=(FONTE, 12))
        self.opt_intervalo.set("15 min")
        self.opt_intervalo.pack(side="right")
        botao(esq, "◷  Iniciar modo pregão", self.modo_pregao, cor=AZUL, largura=254).pack(padx=18, pady=(10, 6))
        ctk.CTkLabel(esq, text="Precisa de chave de API.\nSem chave: use o app Claude\n(veja a tela Início).",
                     font=(FONTE, 11), text_color=CINZA, justify="left").pack(anchor="w", padx=18, pady=(8, 0))

        dir_ = ctk.CTkFrame(corpo, fg_color="transparent")
        dir_.grid(row=0, column=1, sticky="nsew")
        cab = ctk.CTkFrame(dir_, fg_color="transparent")
        cab.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(cab, text="Resultados de hoje", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(side="left")
        self.resumo = ctk.CTkLabel(cab, text="", font=(FONTE, 12), text_color=SUAVE)
        self.resumo.pack(side="right")
        fr, self.tab_res = tabela(dir_, ("Hora", "Ativo", "Resultado", "Confiança", "Motivo"), (80, 90, 150, 100, 400))
        fr.pack(fill="both", expand=True)
        self.tab_res.bind("<Double-1>", lambda e: self.detalhe(self.tab_res))

    def salvar_lista(self):
        ativos = [a.strip().upper() for a in self.txt_ativos.get("1.0", "end").split() if a.strip()]
        cfg_salvar({"lista_ativos": ativos})
        self.escrever(f"Lista salva: {', '.join(ativos)}")
        return ativos

    def analisar_agora(self):
        ativos = self.salvar_lista()
        self.rodar(f"Analisando {len(ativos)} ativos", ["scanner.py"], precisa_api=True)

    def modo_pregao(self):
        self.salvar_lista()
        n = self.opt_intervalo.get().split()[0]
        self.rodar(f"Modo pregão (a cada {n} min)", ["scanner.py", "--loop", n], precisa_api=True)

    def carregar_resultados(self):
        if not hasattr(self, "tab_res"):
            return
        hoje = datetime.now().strftime("%Y-%m-%d")
        itens = [l for l in ler_leituras(500) if l.get("quando", "").startswith(hoje) and l.get("ativo")
                 and l.get("resultado")]
        self.tab_res.delete(*self.tab_res.get_children())
        self._linhas_res = {}
        for l in reversed(itens):
            res = l.get("resultado", "")
            iid = self.tab_res.insert("", "end", tags=(res,), values=(
                l["quando"][11:16], l["ativo"], NOME_RESULTADO.get(res, res),
                l.get("confianca", "-"), l.get("motivo", "")))
            self._linhas_res[iid] = l
        lib = sum(1 for l in itens if l.get("resultado") in ("COMPRA_LIBERADA", "VENDA_LIBERADA"))
        self.resumo.configure(text=f"{len(itens)} leituras  ·  {lib} liberadas" if itens else "Nenhuma leitura hoje")

    def detalhe(self, tab):
        sel = tab.selection()
        mapa = self._linhas_res if tab is self.tab_res else self._linhas_diario
        if not sel or sel[0] not in mapa:
            return
        l = mapa[sel[0]]
        win = ctk.CTkToplevel(self, fg_color=FUNDO)
        win.title(f"{l.get('ativo', '')} - detalhe")
        win.geometry("620x560")
        win.after(100, win.lift)
        res = l.get("resultado", "")
        ctk.CTkLabel(win, text=f"{l.get('ativo', '')}  ·  {NOME_RESULTADO.get(res, res)}", font=(FONTE, 20, "bold"),
                     text_color=COR_RESULTADO.get(res, TEXTO)).pack(anchor="w", padx=22, pady=(18, 2))
        ctk.CTkLabel(win, text=l.get("quando", "").replace("T", "  "), font=(FONTE, 12), text_color=SUAVE).pack(anchor="w", padx=22)
        ctk.CTkLabel(win, text=l.get("motivo", ""), font=(FONTE, 13), text_color=TEXTO, wraplength=570,
                     justify="left").pack(anchor="w", padx=22, pady=(10, 10))
        itens = l.get("itens", {})
        if isinstance(itens, dict) and itens:
            c = cartao(win)
            c.pack(fill="x", padx=22, pady=4)
            for nome, v in itens.items():
                estado = v.get("estado", "") if isinstance(v, dict) else str(v)
                obs = v.get("obs", "") if isinstance(v, dict) else ""
                var = v.get("variacao", "") if isinstance(v, dict) else ""
                if (nome in ("macd", "ifr", "obv", "sp500") and estado == "subindo") or \
                        (nome in ("juros", "dolar") and estado in ("caindo", "parado")):
                    cor = VERDE
                elif estado in ("lateral", "parado", "ilegivel", ""):
                    cor = AMARELO
                else:
                    cor = VERMELHO
                linha = ctk.CTkFrame(c, fg_color="transparent")
                linha.pack(fill="x", padx=14, pady=3)
                ctk.CTkLabel(linha, text=nome.upper(), width=70, anchor="w", font=(FONTE, 12, "bold"),
                             text_color=SUAVE).pack(side="left")
                ctk.CTkLabel(linha, text=f"{estado} {var}".strip(), width=130, anchor="w", font=(FONTE, 12, "bold"),
                             text_color=cor).pack(side="left")
                ctk.CTkLabel(linha, text=obs, anchor="w", font=(FONTE, 11), text_color=SUAVE, wraplength=320,
                             justify="left").pack(side="left")
        ctx = l.get("contexto", {})
        if isinstance(ctx, dict) and ctx:
            ctk.CTkLabel(win, text="Contexto: " + "  ·  ".join(f"{k}: {v}" for k, v in ctx.items()),
                         font=(FONTE, 11), text_color=SUAVE, wraplength=570, justify="left").pack(anchor="w", padx=22, pady=8)
        data = l.get("quando", "")[:10]
        botao_sec(win, "Abrir prints deste dia", lambda: abrir(DIARIO / "capturas" / data), largura=200).pack(
            anchor="w", padx=22, pady=12)

    # =================================================================
    # HISTÓRICO
    # =================================================================
    def pg_historico(self, p):
        titulo_pagina(p, "Teste histórico", "A sua checklist teria funcionado no passado?").pack(anchor="w", pady=(0, 18))
        topo = ctk.CTkFrame(p, fg_color="transparent")
        topo.pack(fill="x")
        topo.grid_columnconfigure((0, 1), weight=1, uniform="h")

        a = cartao(topo)
        a.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ctk.CTkLabel(a, text="Pela tela do Profit", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(anchor="w", padx=18, pady=(16, 0))
        ctk.CTkLabel(a, text="A IA volta no gráfico e lê candle a candle. Aproximado. Precisa de API\n"
                             "(sem API: peça no app Claude, veja a tela Início).",
                     font=(FONTE, 12), text_color=SUAVE, justify="left").pack(anchor="w", padx=18)
        f = ctk.CTkFrame(a, fg_color="transparent")
        f.pack(fill="x", padx=18, pady=(12, 16))
        self.ent_hist_ativo = ctk.CTkEntry(f, placeholder_text="Ativo (ex.: IRBR3)", width=150, height=36,
                                           fg_color=FUNDO, border_color=BORDA)
        self.ent_hist_ativo.pack(side="left")
        ctk.CTkLabel(f, text="Telas:", font=(FONTE, 12), text_color=SUAVE).pack(side="left", padx=(14, 4))
        self.opt_janelas = ctk.CTkOptionMenu(f, values=["3", "5", "8", "12"], width=70, fg_color=BORDA,
                                             button_color="#334155")
        self.opt_janelas.set("5")
        self.opt_janelas.pack(side="left")
        botao(f, "▶  Rodar", self.hist_tela, largura=110).pack(side="right")

        b = cartao(topo)
        b.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        ctk.CTkLabel(b, text="Por planilha (exato)", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(anchor="w", padx=18, pady=(16, 0))
        ctk.CTkLabel(b, text="CSV diário com Data e Fechamento. Não precisa de API.", font=(FONTE, 12),
                     text_color=SUAVE).pack(anchor="w", padx=18)
        self.csv = {}
        for k, rot in [("ativo", "Ativo (com volume)"), ("juros", "Juros DI1"), ("dolar", "Dólar")]:
            linha = ctk.CTkFrame(b, fg_color="transparent")
            linha.pack(fill="x", padx=18, pady=(6, 0))
            lbl = ctk.CTkLabel(linha, text=f"{rot}: nenhum arquivo", font=(FONTE, 12), text_color=SUAVE, anchor="w")
            lbl.pack(side="left")
            botao_sec(linha, "Escolher", lambda kk=k, l=lbl, r=rot: self.escolher_csv(kk, l, r), largura=90).pack(side="right")
        botao(b, "▶  Rodar", self.hist_csv, largura=110).pack(anchor="e", padx=18, pady=(10, 16))

        cab = ctk.CTkFrame(p, fg_color="transparent")
        cab.pack(fill="x", pady=(18, 8))
        ctk.CTkLabel(cab, text="Relatório", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(side="left")
        self.opt_rel = ctk.CTkOptionMenu(cab, values=["(nenhum)"], width=330, command=self.mostrar_relatorio,
                                         fg_color=BORDA, button_color="#334155")
        self.opt_rel.pack(side="right")
        self.txt_rel = ctk.CTkTextbox(p, font=(MONO, 12), fg_color=CARTAO, corner_radius=12, border_width=1,
                                      border_color=BORDA)
        self.txt_rel.pack(fill="both", expand=True, pady=(0, 18))
        self.atualizar_relatorios()

    def escolher_csv(self, k, lbl, rot):
        arq = filedialog.askopenfilename(title=f"CSV - {rot}", filetypes=[("Planilha CSV", "*.csv *.txt"), ("Todos", "*.*")])
        if arq:
            self.csv[k] = arq
            lbl.configure(text=f"{rot}: {Path(arq).name}", text_color=TEXTO)

    def hist_tela(self):
        at = self.ent_hist_ativo.get().strip().upper()
        if not at:
            self.escrever("Digite o ativo para o teste histórico.")
            return
        self.rodar(f"Teste histórico pela tela - {at}",
                   ["teste_historico.py", "tela", "--ativo", at, "--janelas", self.opt_janelas.get()],
                   lambda c: self.atualizar_relatorios(True), precisa_api=True)

    def hist_csv(self):
        if "ativo" not in self.csv:
            self.escrever("Escolha pelo menos o CSV do ativo.")
            return
        args = ["teste_historico.py", "csv", "--ativo", self.csv["ativo"]]
        for k in ("juros", "dolar"):
            if k in self.csv:
                args += [f"--{k}", self.csv[k]]
        self.rodar("Teste histórico por planilha", args, lambda c: self.atualizar_relatorios(True))

    def atualizar_relatorios(self, mostrar_ultimo=False):
        rels = sorted(DIARIO.glob("teste_historico_*.txt"), key=lambda x: x.stat().st_mtime, reverse=True) \
            if DIARIO.exists() else []
        self._rels = {r.name: r for r in rels}
        self.opt_rel.configure(values=list(self._rels) or ["(nenhum)"])
        if rels:
            self.opt_rel.set(rels[0].name)
            self.mostrar_relatorio(rels[0].name)
        else:
            self.txt_rel.delete("1.0", "end")
            self.txt_rel.insert("1.0", "Nenhum teste ainda. Rode um teste acima, ou peça no app Claude:\n"
                                       "“Faz o teste histórico de IRBR3 pela tela e calcula a estatística.”")

    def mostrar_relatorio(self, nome):
        if nome in getattr(self, "_rels", {}):
            self.txt_rel.delete("1.0", "end")
            self.txt_rel.insert("1.0", self._rels[nome].read_text(encoding="utf-8"))

    # =================================================================
    # DIÁRIO
    # =================================================================
    def pg_diario(self, p):
        titulo_pagina(p, "Diário", "Tudo o que a IA leu, com os prints. A memória do sistema").pack(anchor="w", pady=(0, 18))
        barra = ctk.CTkFrame(p, fg_color="transparent")
        barra.pack(fill="x", pady=(0, 10))
        self.ent_filtro = ctk.CTkEntry(barra, placeholder_text="Filtrar por ativo", width=180, height=36,
                                       fg_color=CARTAO, border_color=BORDA)
        self.ent_filtro.pack(side="left")
        self.ent_filtro.bind("<KeyRelease>", lambda e: self.carregar_diario())
        self.opt_filtro = ctk.CTkOptionMenu(barra, values=["Todos", "Liberados", "Bloqueados", "Incertos"],
                                            width=130, command=lambda v: self.carregar_diario(),
                                            fg_color=BORDA, button_color="#334155")
        self.opt_filtro.pack(side="left", padx=10)
        botao_sec(barra, "Abrir prints", lambda: abrir(DIARIO / "capturas"), largura=120).pack(side="right")
        botao(barra, "✓  Conferir sinais", lambda: self.rodar("Conferindo sinais", ["conferir.py"],
                                                             lambda c: self.carregar_diario(), precisa_api=True),
              cor=AZUL, largura=160).pack(side="right", padx=10)
        fr, self.tab_diario = tabela(p, ("Data e hora", "Ativo", "Resultado", "Origem", "Motivo"), (140, 90, 150, 110, 420))
        fr.pack(fill="both", expand=True, pady=(0, 18))
        self.tab_diario.bind("<Double-1>", lambda e: self.detalhe(self.tab_diario))

    def carregar_diario(self):
        if not hasattr(self, "tab_diario"):
            return
        filtro = self.ent_filtro.get().strip().upper()
        tipo = self.opt_filtro.get()
        quer = {"Liberados": ("COMPRA_LIBERADA", "VENDA_LIBERADA"), "Bloqueados": ("BLOQUEADO",),
                "Incertos": ("INCERTO", "ERRO")}.get(tipo)
        self.tab_diario.delete(*self.tab_diario.get_children())
        self._linhas_diario = {}
        origem_nome = {"scanner": "Automático", "claude_desktop": "App Claude", "conferir": "Conferência"}
        for l in reversed(ler_leituras(1000)):
            if filtro and filtro not in str(l.get("ativo", "")):
                continue
            res = l.get("resultado", "")
            if quer and res not in quer:
                continue
            motivo = l.get("motivo") or l.get("resumo", "")
            iid = self.tab_diario.insert("", "end", tags=(res,), values=(
                l.get("quando", "").replace("T", " ")[:16], l.get("ativo", "-"), NOME_RESULTADO.get(res, res or "-"),
                origem_nome.get(l.get("origem"), l.get("origem", "")), motivo))
            self._linhas_diario[iid] = l

    # =================================================================
    # REGRAS
    # =================================================================
    def pg_regras(self, p):
        titulo_pagina(p, "Regras de operação", "A checklist que a IA aplica. Escreva em português simples").pack(anchor="w", pady=(0, 18))
        lim = cartao(p)
        lim.pack(fill="x", pady=(0, 12))
        f = ctk.CTkFrame(lim, fg_color="transparent")
        f.pack(fill="x", padx=18, pady=14)
        cfg = cfg_carregar()
        ctk.CTkLabel(f, text="Juros “parado” até ±", font=(FONTE, 13), text_color=TEXTO).pack(side="left")
        self.ent_juros = ctk.CTkEntry(f, width=70, height=34, fg_color=FUNDO, border_color=BORDA)
        self.ent_juros.insert(0, str(cfg.get("limite_juros_parado", 0.2)).replace(".", ","))
        self.ent_juros.pack(side="left", padx=4)
        ctk.CTkLabel(f, text="%      Dólar bloqueia acima de +", font=(FONTE, 13), text_color=TEXTO).pack(side="left")
        self.ent_dolar = ctk.CTkEntry(f, width=70, height=34, fg_color=FUNDO, border_color=BORDA)
        self.ent_dolar.insert(0, str(cfg.get("limite_dolar_sobe", 0.5)).replace(".", ","))
        self.ent_dolar.pack(side="left", padx=4)
        ctk.CTkLabel(f, text="%", font=(FONTE, 13), text_color=TEXTO).pack(side="left")
        botao(f, "Salvar regras", self.salvar_regras, largura=140).pack(side="right")
        botao_sec(f, "Restaurar padrão", self.restaurar_regras, largura=150).pack(side="right", padx=10)
        ctk.CTkLabel(p, text="Onde aparece {LIMITE_JUROS} ou {LIMITE_DOLAR}, a IA usa os valores dos campos acima.",
                     font=(FONTE, 12), text_color=SUAVE).pack(anchor="w", pady=(0, 6))
        self.txt_regras = ctk.CTkTextbox(p, font=(MONO, 13), fg_color=CARTAO, corner_radius=12, border_width=1,
                                         border_color=BORDA, wrap="word")
        self.txt_regras.pack(fill="both", expand=True, pady=(0, 18))
        self._carregar_regras()

    def _carregar_regras(self):
        arq = BASE / "regras.md"
        modelo = (BASE / "regras.exemplo.md").read_text(encoding="utf-8")
        if not arq.exists() or "mude nos dois lugares" in arq.read_text(encoding="utf-8"):
            arq.write_text(modelo, encoding="utf-8")
        self.txt_regras.delete("1.0", "end")
        self.txt_regras.insert("1.0", arq.read_text(encoding="utf-8"))

    def salvar_regras(self):
        try:
            j = float(self.ent_juros.get().replace(",", "."))
            d = float(self.ent_dolar.get().replace(",", "."))
        except ValueError:
            self.escrever("Limites inválidos: use números, ex.: 0,20")
            return
        cfg_salvar({"limite_juros_parado": j, "limite_dolar_sobe": d})
        (BASE / "regras.md").write_text(self.txt_regras.get("1.0", "end").rstrip() + "\n", encoding="utf-8")
        self.escrever(f"Regras salvas (juros parado até ±{j:.2f}%, dólar bloqueia acima de +{d:.2f}%).")

    def restaurar_regras(self):
        (BASE / "regras.md").write_text((BASE / "regras.exemplo.md").read_text(encoding="utf-8"), encoding="utf-8")
        self._carregar_regras()
        self.escrever("Regras restauradas para o padrão.")

    # =================================================================
    # CONFIGURAÇÕES
    # =================================================================
    def pg_config(self, p):
        titulo_pagina(p, "Configurações", "Modo automático, avisos e ajustes finos").pack(anchor="w", pady=(0, 18))
        rolagem = ctk.CTkScrollableFrame(p, fg_color="transparent")
        rolagem.pack(fill="both", expand=True, pady=(0, 18))
        cfg = cfg_carregar()

        a = cartao(rolagem)
        a.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(a, text="Chave de API (modo automático)", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(anchor="w", padx=18, pady=(16, 0))
        ctk.CTkLabel(a, text="Opcional. Só para o sistema rodar sozinho. É cobrada à parte da assinatura do Claude.",
                     font=(FONTE, 12), text_color=SUAVE).pack(anchor="w", padx=18)
        f = ctk.CTkFrame(a, fg_color="transparent")
        f.pack(fill="x", padx=18, pady=(10, 16))
        self.ent_chave = ctk.CTkEntry(f, show="•", width=420, height=36, fg_color=FUNDO, border_color=BORDA,
                                      placeholder_text="sk-ant-...")
        k = chave_api()
        if k:
            self.ent_chave.insert(0, k)
        self.ent_chave.pack(side="left")
        botao_sec(f, "Mostrar", lambda: self.ent_chave.configure(
            show="" if self.ent_chave.cget("show") else "•"), largura=80).pack(side="left", padx=8)
        botao(f, "Salvar chave", self.salvar_chave, largura=130).pack(side="left")
        botao_sec(f, "Criar chave ↗", lambda: webbrowser.open("https://console.anthropic.com/settings/keys"),
                  largura=130).pack(side="right")

        b = cartao(rolagem)
        b.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(b, text="Modo automático", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(anchor="w", padx=18, pady=(16, 6))
        self.campos = {}

        def campo(pai, rotulo, chave, largura=160, valores=None):
            linha = ctk.CTkFrame(pai, fg_color="transparent")
            linha.pack(fill="x", padx=18, pady=4)
            ctk.CTkLabel(linha, text=rotulo, font=(FONTE, 13), text_color=TEXTO, width=290, anchor="w").pack(side="left")
            if valores:
                w = ctk.CTkOptionMenu(linha, values=valores, width=largura, fg_color=BORDA, button_color="#334155")
                w.set(str(cfg.get(chave, valores[0])))
            else:
                w = ctk.CTkEntry(linha, width=largura, height=34, fg_color=FUNDO, border_color=BORDA)
                v = cfg.get(chave, "")
                w.insert(0, ", ".join(v) if isinstance(v, list) else str(v if v is not None else ""))
            w.pack(side="left")
            self.campos[chave] = w

        campo(b, "Modelo da IA", "modelo", 220, ["claude-sonnet-5-5", "claude-opus-5-5"])
        campo(b, "Início do pregão (modo contínuo)", "horario_inicio", 90)
        campo(b, "Fim do pregão (modo contínuo)", "horario_fim", 90)
        campo(b, "Espera após trocar ativo (segundos)", "espera_apos_trocar", 90)
        ctk.CTkFrame(b, height=8, fg_color="transparent").pack()

        c = cartao(rolagem)
        c.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(c, text="Aviso no Telegram", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(anchor="w", padx=18, pady=(16, 0))
        ctk.CTkLabel(c, text="Opcional. Crie um bot com o @BotFather e cole aqui o token e o seu chat id.",
                     font=(FONTE, 12), text_color=SUAVE).pack(anchor="w", padx=18, pady=(0, 6))
        campo(c, "Token do bot", "telegram_token", 420)
        campo(c, "Chat id", "telegram_chat_id", 200)
        ctk.CTkFrame(c, height=8, fg_color="transparent").pack()

        d = cartao(rolagem)
        d.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(d, text="Segurança e ajustes finos", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(anchor="w", padx=18, pady=(16, 6))
        campo(d, "Teclas que a IA nunca aperta (vírgula)", "teclas_bloqueadas", 300)
        campo(d, "Pixels por candle (arrastar gráfico)", "px_por_candle", 90)
        campo(d, "Candles por tela (teste histórico)", "candles_por_janela", 90)
        ctk.CTkFrame(d, height=8, fg_color="transparent").pack()

        botao(rolagem, "Salvar configurações", self.salvar_config, largura=220).pack(anchor="e", pady=(4, 12))

        e = cartao(rolagem)
        e.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(e, text="Sobre e atualizações", font=(FONTE, 15, "bold"), text_color=TEXTO).pack(anchor="w", padx=18, pady=(16, 0))
        info = atualizador.info_local()
        ctk.CTkLabel(e, text=f"Versão {info.get('versao', '?')} ({info.get('data', '')}). O app verifica sozinho "
                             "se há versão nova toda vez que abre. Sua calibração, regras e diário nunca são apagados.",
                     font=(FONTE, 12), text_color=SUAVE, wraplength=820, justify="left").pack(anchor="w", padx=18)
        f = ctk.CTkFrame(e, fg_color="transparent")
        f.pack(fill="x", padx=18, pady=(10, 16))
        botao(f, "Verificar atualizações", lambda: self.checar_atualizacao(manual=True), cor=AZUL, largura=190).pack(side="left")
        botao_sec(f, "Voltar para a versão anterior", self.voltar_versao, largura=230).pack(side="left", padx=10)

    def salvar_chave(self):
        k = self.ent_chave.get().strip()
        (BASE / "chave_api.txt").write_text(k, encoding="utf-8")
        self.escrever("Chave de API salva." if k else "Chave de API removida.")
        self.atualizar_status()

    def salvar_config(self):
        novos = {}
        for chave, w in self.campos.items():
            v = w.get().strip()
            if chave == "teclas_bloqueadas":
                novos[chave] = [t.strip() for t in v.split(",") if t.strip()]
            elif chave in ("espera_apos_trocar", "px_por_candle"):
                try:
                    novos[chave] = float(v.replace(",", "."))
                except ValueError:
                    self.escrever(f"Valor inválido em {chave}.")
                    return
            elif chave == "candles_por_janela":
                novos[chave] = int(float(v or 40))
            else:
                novos[chave] = v
        cfg_salvar(novos)
        self.escrever("Configurações salvas.")


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
