# -*- coding: utf-8 -*-
# app.py - ConectaPrint 6.18.26 - interface (CustomTkinter)
import builtins
import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from datetime import datetime

import customtkinter as ctk

import nucleo
import protocolos_doc as PD
import winprint

BG, PAINEL, PAINEL2, BORDA = "#0f1117", "#1a1d29", "#222739", "#262b3a"
AZUL, TXT, MUT, CLARO = "#4f7cff", "#e6eaf2", "#8a93a6", "#7fa6ff"
VERDE, AMBAR, VERM = "#3ecf8e", "#f5a524", "#f2545b"
AVISO_BG = "#2a2210"

BASE = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ConectaPrint")
SNAPS = os.path.join(BASE, "snapshots")
for d in (BASE, SNAPS):
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass

builtins.input = lambda *a, **k: ""
nucleo.perguntar_busca_novamente_xp = lambda *a, **k: None

NIVEL = {
    "Goldensky": ("So leitura", AMBAR),
    "Xprinter XP0001": ("Validado", VERDE),
    "Elgin i9": ("Validado", VERDE),
    "Bematech MP-4200": ("Validado", VERDE),
    "Control iD": ("Validado", VERDE),
    "WIZnet S2E": ("Experimental", AMBAR),
    "Gprinter": ("Experimental", AMBAR),
    "Tanca": ("Experimental", AMBAR),
    "Epson ENPC": ("So leitura", AMBAR),
}
NOME_PADRAO = {
    "Goldensky": "Goldensky",
    "Xprinter XP0001": "Generica XP0001",
    "WIZnet S2E": "Modulo WIZnet",
    "Gprinter": "Gprinter",
    "Epson ENPC": "Epson",
    "Tanca": "Tanca",
    "Control iD": "Control iD",
    "Elgin i9": "Elgin i9",
    "Bematech MP-4200": "Bematech MP-4200",
}
SIGLA = {
    "Goldensky": "GK",
    "Xprinter XP0001": "XP",
    "Elgin i9": "i9",
    "Bematech MP-4200": "BM",
    "Control iD": "CI",
    "WIZnet S2E": "WZ",
    "Gprinter": "GP",
    "Tanca": "TA",
    "Epson ENPC": "EP",
}


def agora():
    return datetime.now().strftime("%H:%M:%S")


def elevar():
    if os.name != "nt":
        return False
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return True
        if getattr(sys, "frozen", False):
            alvo, args = sys.executable, sys.argv[1:]
        else:
            alvo = sys.executable
            args = [os.path.abspath(sys.argv[0])] + sys.argv[1:]
        r = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", alvo, subprocess.list2cmdline(args), None, 1
        )
        if int(r) > 32:
            sys.exit(0)
    except Exception:
        pass
    return False


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("ConectaPrint 6.18.26")
        self.geometry("1180x760")
        self.minsize(1020, 660)
        self.configure(fg_color=BG)
        self.fila = queue.Queue()
        self._pendentes = {}
        self._tarefas_ativas = 0
        self._dlg_log = None
        self.achados = []
        self.tela = "descobrir"
        self._monta_topo()
        self._monta_cabecalho()
        self.corpo = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.corpo.pack(fill="both", expand=True, padx=24, pady=(4, 0))
        self._monta_rodape()
        self.ir("descobrir")
        if nucleo.is_admin():
            threading.Thread(target=self._configura_firewall, daemon=True).start()
        self.after(120, self._drena)

    # ---------- estrutura ----------
    def _monta_topo(self):
        barra = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        barra.pack(fill="x", padx=24, pady=(14, 0))
        self.botoes_nav = {}
        for chave, rotulo in (
            ("descobrir", "Descobrir"),
            ("historico", "Historico"),
            ("diagnostico", "Diagnostico"),
            ("sobre", "Sobre"),
        ):
            b = ctk.CTkButton(
                barra,
                text=rotulo,
                width=96,
                height=28,
                corner_radius=8,
                fg_color="transparent",
                hover_color=PAINEL2,
                text_color=MUT,
                font=("Segoe UI", 11),
                command=lambda c=chave: self.ir(c),
            )
            b.pack(side="left", padx=(0, 14))
            self.botoes_nav[chave] = b
        self.lbl_ocupado = ctk.CTkLabel(
            barra, text="", font=("Segoe UI", 10, "bold"), text_color=CLARO
        )
        self.lbl_ocupado.pack(side="right")

    def _monta_cabecalho(self):
        self.cab = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.cab.pack(fill="x", padx=24, pady=(18, 10))
        self.lbl_titulo = ctk.CTkLabel(
            self.cab,
            text="Impressoras termicas",
            font=("Segoe UI", 26, "bold"),
            text_color=TXT,
        )
        self.lbl_titulo.pack(side="left")
        self.lbl_sub = ctk.CTkLabel(
            self.cab, text="", font=("Segoe UI", 11), text_color=CLARO
        )
        self.lbl_sub.pack(side="left", padx=(14, 0), pady=(10, 0))
        self.btn_config = ctk.CTkButton(
            self.cab,
            text="Configurar IP",
            width=140,
            height=34,
            corner_radius=9,
            fg_color=PAINEL2,
            hover_color=BORDA,
            text_color=TXT,
            font=("Segoe UI", 11),
            command=self.dialogo_manual,
        )
        self.btn_config.pack(side="right")
        self.btn_desc = ctk.CTkButton(
            self.cab,
            text="Descobrir",
            width=120,
            height=34,
            corner_radius=9,
            fg_color=AZUL,
            hover_color="#3f66d8",
            font=("Segoe UI", 11, "bold"),
            command=self.descobrir,
        )
        self.btn_desc.pack(side="right", padx=(0, 10))

    def _monta_rodape(self):
        self.aviso = ctk.CTkFrame(self, fg_color=AVISO_BG, corner_radius=10)
        self.aviso.pack(fill="x", padx=24, pady=(8, 6))
        ctk.CTkLabel(
            self.aviso, text="\u25CF", text_color=AMBAR, font=("Segoe UI", 12)
        ).pack(side="left", padx=(12, 6), pady=8)
        self.lbl_aviso = ctk.CTkLabel(
            self.aviso,
            text="Seguranca: um snapshot automatico e salvo antes de cada gravacao "
            "(use Restaurar no card ou veja a aba Historico se precisar reverter).",
            font=("Segoe UI", 10),
            text_color="#d8c9a8",
            anchor="w",
            justify="left",
        )
        self.lbl_aviso.pack(side="left", padx=(0, 12), pady=8)
        if not nucleo.is_admin():
            self.lbl_aviso.configure(
                text="Sem privilegio de administrador: o firewall pode bloquear o "
                "broadcast. Grave IP e descubra com elevacao."
            )
            ctk.CTkButton(
                self.aviso,
                text="Abrir como administrador",
                width=196,
                height=26,
                fg_color=AMBAR,
                hover_color="#c98a1c",
                text_color="#1a1d29",
                font=("Segoe UI", 10, "bold"),
                command=elevar,
            ).pack(side="right", padx=12, pady=6)
        ctk.CTkLabel(
            self, text="LOG", font=("Segoe UI", 10, "bold"), text_color=MUT
        ).pack(anchor="w", padx=28)
        self.log = ctk.CTkTextbox(
            self, height=96, fg_color=PAINEL, text_color=MUT, font=("Consolas", 9)
        )
        self.log.pack(fill="x", padx=24, pady=(2, 14))

    def ir(self, tela):
        self.tela = tela
        for chave, b in self.botoes_nav.items():
            b.configure(text_color=TXT if chave == tela else MUT)
        self.btn_desc.pack_forget()
        self.btn_config.pack_forget()
        for w in self.corpo.winfo_children():
            w.destroy()
        if tela == "descobrir":
            self.lbl_titulo.configure(text="Impressoras termicas")
            self.btn_config.pack(side="right")
            self.btn_desc.pack(side="right", padx=(0, 10))
            self.tela_descobrir()
        elif tela == "historico":
            self.lbl_titulo.configure(text="Historico")
            self.tela_historico()
        elif tela == "diagnostico":
            self.lbl_titulo.configure(text="Diagnostico")
            self.tela_diagnostico()
        else:
            self.lbl_titulo.configure(text="Sobre")
            self.tela_sobre()
        self.lbl_sub.configure(text=self._subtitulo())

    def _configura_firewall(self):
        try:
            res = nucleo.setup_firewall()
            self.fila.put(
                (
                    "log",
                    None,
                    "firewall: "
                    + ", ".join(
                        "%s %s" % (p, "ok" if ok else "erro") for p, ok, _ in res
                    ),
                )
            )
        except Exception as e:
            self.fila.put(("log", None, "firewall falhou: %s" % e))

    def _subtitulo(self):
        if self.tela == "descobrir":
            return (
                "Descoberta e configuracao de rede \u00b7 %d dispositivo(s) encontrado(s)"
                % len(self.achados)
            )
        if self.tela == "historico":
            return "Snapshots gravados antes de cada alteracao"
        if self.tela == "diagnostico":
            return "Leitura por IP \u00b7 escuta ENPC \u00b7 arp+ping"
        return "Uso interno \u00b7 v6.18.26"

    # ---------- infra ----------
    def _log_seguro(self, msg):
        """Enfileira mensagens de log de forma thread-safe a partir de workers."""
        self.fila.put(("log", None, str(msg)))

    def escreve_log(self, msg):
        texto = "%s  %s" % (agora(), msg)
        try:
            self.log.insert("end", texto + "\n")
            self.log.see("end")
        except Exception:
            pass
        try:
            painel = getattr(self, "_dlg_log", None)
            if painel is not None and painel.winfo_exists():
                painel.configure(state="normal")
                painel.insert("end", texto + "\n")
                painel.see("end")
                painel.configure(state="disabled")
        except Exception:
            pass

    def _atualiza_indicador(self, rotulo=""):
        try:
            if self._tarefas_ativas > 0:
                self.lbl_ocupado.configure(
                    text="\u23F3 %s" % (rotulo or "trabalhando...")
                )
            else:
                self.lbl_ocupado.configure(text="")
        except Exception:
            pass

    def _roda(self, tarefa, ao_terminar, rotulo="trabalhando", toast=True):
        tid = uuid.uuid4().hex
        self._pendentes[tid] = ao_terminar
        self._tarefas_ativas += 1
        self._atualiza_indicador(rotulo)
        self.escreve_log(rotulo)
        if toast:
            self._toast(rotulo, AZUL, 30)

        def alvo():
            try:
                self.fila.put(("ok", tid, tarefa()))
            except Exception as e:
                self.fila.put(("erro", tid, e))

        threading.Thread(target=alvo, daemon=True).start()
        return tid

    def _drena(self):
        try:
            while True:
                item = self.fila.get_nowait()
                if len(item) == 2:
                    tipo, valor = item
                    tid = None
                else:
                    tipo, tid, valor = item

                if tipo == "log":
                    self.escreve_log(valor)
                    continue

                self._tarefas_ativas = max(0, self._tarefas_ativas - 1)
                self._atualiza_indicador()
                chamada = self._pendentes.pop(tid, None)

                if tipo == "erro":
                    self.escreve_log("erro: %s" % valor)
                    self._toast("Erro: %s" % valor, VERM, 5)
                elif chamada:
                    try:
                        chamada(valor)
                    except Exception as e:
                        self.escreve_log("falha no retorno: %s" % e)
        except queue.Empty:
            pass
        self.after(120, self._drena)

    def _confirma(self, texto, pai=None):
        if pai is None:
            try:
                pai = self.grab_current() or self
            except Exception:
                pai = self
        janela = ctk.CTkToplevel(pai)
        janela.title("Confirmar")
        janela.geometry("440x210")
        janela.configure(fg_color=PAINEL)
        janela.transient(pai)
        try:
            janela.attributes("-topmost", True)
        except Exception:
            pass
        janela.lift()
        try:
            janela.focus_force()
        except Exception:
            pass
        janela.grab_set()
        ctk.CTkLabel(
            janela,
            text=texto,
            wraplength=400,
            justify="left",
            text_color=TXT,
            font=("Segoe UI", 11),
        ).pack(padx=20, pady=24)
        r = {"ok": False}
        linha = ctk.CTkFrame(janela, fg_color="transparent")
        linha.pack(pady=4)

        def fecha(v):
            r["ok"] = v
            janela.destroy()

        ctk.CTkButton(
            linha, text="Cancelar", width=130, fg_color=PAINEL2, command=lambda: fecha(False)
        ).pack(side="left", padx=8)
        ctk.CTkButton(
            linha, text="Confirmar", width=130, fg_color=AZUL, command=lambda: fecha(True)
        ).pack(side="left", padx=8)
        self.wait_window(janela)
        return r["ok"]

    def _toast(self, texto, cor=AZUL, segundos=4):
        """Aviso flutuante acima de tudo, inclusive do dialogo de configuracao."""
        try:
            antigo = getattr(self, "_toast_win", None)
            if antigo is not None and antigo.winfo_exists():
                antigo.destroy()
            jan = ctk.CTkToplevel(self)
            jan.overrideredirect(True)
            try:
                jan.attributes("-topmost", True)
            except Exception:
                pass
            jan.configure(fg_color=PAINEL)
            largura, altura = 460, 62
            try:
                x = self.winfo_rootx() + (self.winfo_width() - largura) // 2
                y = self.winfo_rooty() + 64
            except Exception:
                x = y = 200
            jan.geometry("%dx%d+%d+%d" % (largura, altura, max(x, 0), max(y, 0)))
            ctk.CTkLabel(
                jan,
                text=texto,
                font=("Segoe UI", 11, "bold"),
                text_color=TXT,
                wraplength=430,
                justify="left",
            ).pack(padx=14, pady=(8, 6))
            ctk.CTkFrame(jan, height=4, fg_color=cor, corner_radius=0).pack(
                fill="x", side="bottom"
            )
            self._toast_win = jan
            jan.update_idletasks()
            try:
                jan.lift()
            except Exception:
                pass
            jan.after(int(segundos * 1000), jan.destroy)
        except Exception:
            pass

    def _snapshot(self, p):
        ident = (p.get("mac") or p.get("device_id") or p.get("ip") or "alvo")
        ident_limpo = "".join(c for c in str(ident) if c.isalnum())
        nome = "%s_%s.json" % (datetime.now().strftime("%Y%m%d_%H%M%S"), ident_limpo)
        try:
            with open(os.path.join(SNAPS, nome), "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "quando": datetime.now().isoformat(timespec="seconds"),
                        "equipamento": {
                            k: v
                            for k, v in p.items()
                            if not isinstance(v, (bytes, bytearray))
                        },
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
            self.escreve_log("snapshot %s" % nome)
        except OSError as e:
            self.escreve_log("snapshot falhou: %s" % e)

    # ---------- tela descobrir ----------
    def tela_descobrir(self):
        self.area = ctk.CTkScrollableFrame(self.corpo, fg_color=BG)
        self.area.pack(fill="both", expand=True)
        for i in range(3):
            self.area.grid_columnconfigure(i, weight=1, uniform="col")
        self._desenha_cards()

    def _desenha_cards(self):
        for w in self.area.winfo_children():
            w.destroy()
        if not self.achados:
            ctk.CTkLabel(
                self.area,
                text="Nenhuma impressora ainda. Clique em Descobrir.",
                font=("Segoe UI", 11),
                text_color=MUT,
            ).grid(row=0, column=0, columnspan=3, pady=40)
            return
        for i, p in enumerate(self.achados):
            self._card(p).grid(
                row=i // 3, column=i % 3, padx=(0, 12), pady=(0, 12), sticky="nsew"
            )
        for i in range(3):
            self.area.grid_columnconfigure(i, weight=1, uniform="col")

    def _card(self, p):
        proto = p.get("proto", "?")
        card = ctk.CTkFrame(
            self.area,
            fg_color=PAINEL,
            corner_radius=12,
            border_width=1,
            border_color=BORDA,
        )
        topo = ctk.CTkFrame(card, fg_color="transparent")
        topo.pack(fill="x", padx=14, pady=(14, 0))
        ctk.CTkLabel(
            topo,
            text=SIGLA.get(proto, "??"),
            width=34,
            height=34,
            corner_radius=9,
            fg_color=PAINEL2,
            text_color=CLARO,
            font=("Segoe UI", 11, "bold"),
        ).pack(side="left")
        nome = p.get("modelo") or p.get("nome") or NOME_PADRAO.get(proto) or "\u2014"
        ctk.CTkLabel(
            topo,
            text=nome,
            font=("Segoe UI", 13, "bold"),
            text_color=TXT,
            anchor="w",
            justify="left",
        ).pack(side="left", padx=10)
        rotulo, cor = NIVEL.get(proto, ("\u2014", AMBAR))
        ctk.CTkLabel(
            topo,
            text=rotulo,
            font=("Segoe UI", 9),
            text_color=cor,
            fg_color=PAINEL2,
            corner_radius=9,
            width=76,
            height=22,
        ).pack(side="right")
        ctk.CTkLabel(
            card, text=p.get("ip", "\u2014"), font=("Consolas", 11), text_color=MUT
        ).pack(anchor="w", padx=14, pady=(6, 0))
        detalhe = "porta %s" % p.get("port", "-")
        if p.get("endpoint_ip") and p["endpoint_ip"] != p.get("ip"):
            detalhe = "responde em %s   %s" % (p["endpoint_ip"], detalhe)
        if p.get("mac") and p.get("mac") != "N/A":
            detalhe += "   MAC %s" % p["mac"]
        elif p.get("device_id"):
            detalhe += "   ID %s" % p["device_id"]
        ctk.CTkLabel(card, text=detalhe, font=("Consolas", 9), text_color=MUT).pack(
            anchor="w", padx=14, pady=(2, 10)
        )
        acoes = ctk.CTkFrame(card, fg_color="transparent")
        acoes.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkButton(
            acoes,
            text="Configurar",
            width=104,
            height=28,
            corner_radius=8,
            fg_color=AZUL,
            hover_color="#3f66d8",
            font=("Segoe UI", 10),
            command=lambda: self.dialogo_config(p),
        ).pack(side="left")
        ctk.CTkButton(
            acoes,
            text="Restaurar",
            width=88,
            height=28,
            corner_radius=8,
            fg_color="transparent",
            hover_color=PAINEL2,
            text_color=MUT,
            font=("Segoe UI", 10),
            command=lambda: self.restaurar(p),
        ).pack(side="left", padx=6)
        return card

    def _coleta_rede(self):
        """Mesma coleta do botao Descobrir - usada tambem depois de gravar."""
        itens = []
        try:
            itens += nucleo.descoberta_broadcast(timeout=6.0, on_msg=lambda m: None)
        except Exception as e:
            self._log_seguro("descoberta interna falhou: %s" % e)
        try:
            itens += PD.descobrir_tudo(espera=3.0, log=self._log_seguro)
        except Exception as e:
            self._log_seguro("camada documentada falhou: %s" % e)
        try:
            import ipaddress

            candidatos = [
                i for i in nucleo.get_all_ips() if not nucleo._eh_virtual(i) and i != "0.0.0.0"
            ]
            if candidatos:
                rede = str(ipaddress.IPv4Network(candidatos[0] + "/24", strict=False))
                self._log_seguro("varrendo TCP 9100 em %s..." % rede)
                itens += PD.varredura_i9(rede, log=self._log_seguro)
        except Exception as e:
            self._log_seguro("varredura TCP falhou: %s" % e)
        return itens

    def _chave_unica(self, it):
        ident = (
            (it.get("mac") if it.get("mac") not in (None, "", "N/A", "??:??:??:??:??:??") else None)
            or it.get("device_id")
            or it.get("serial_number")
            or it.get("ip")
        )
        return (str(ident).upper(), it.get("proto"))

    def _aplica_descoberta(self, itens):
        mapa = {
            "XP0001": "Xprinter XP0001",
            "ELGIN_I9": "Elgin i9",
            "BEMATECH_MP4200": "Bematech MP-4200",
            "RTSEARCH": "Tanca",
            "EPSONP": "Epson ENPC",
            "CONTROLID": "Control iD",
        }
        vistos, unicos = set(), []
        for it in itens:
            it["proto"] = mapa.get(it.get("proto"), it.get("proto"))
            chave = self._chave_unica(it)
            if chave not in vistos:
                vistos.add(chave)
                unicos.append(it)
        antes = {
            (a.get("mac") or a.get("device_id")): a.get("ip")
            for a in self.achados
            if (a.get("mac") or a.get("device_id"))
        }
        self.achados = unicos
        self.lbl_sub.configure(text=self._subtitulo())
        if getattr(self, "tela", "") == "descobrir" and hasattr(self, "area"):
            self._desenha_cards()
        self.escreve_log("%d dispositivo(s) na lista" % len(unicos))
        return antes

    def descobrir(self):
        try:
            self.btn_desc.configure(state="disabled", text="Buscando...")
        except Exception:
            pass

        def pronto(itens):
            try:
                self.btn_desc.configure(state="normal", text="Descobrir")
            except Exception:
                pass
            self._aplica_descoberta(itens)
            for it in self.achados:
                self.escreve_log(
                    "  %-18s %-15s %s"
                    % (
                        it.get("proto"),
                        it.get("ip"),
                        it.get("mac") or it.get("device_id") or "",
                    )
                )
            self._toast(
                "Descoberta concluida: %d impressora(s)" % len(self.achados),
                VERDE if self.achados else AMBAR,
                4,
            )

        def tarefa_segura():
            try:
                return self._coleta_rede()
            except Exception:
                try:
                    self.after(
                        0, lambda: self.btn_desc.configure(state="normal", text="Descobrir")
                    )
                except Exception:
                    pass
                raise

        self._roda(tarefa_segura, pronto, "descobrindo na rede...")

    def dialogo_config(self, p, protocolo=None):
        """Janela de configuracao - corpo rolavel, nada fica fora de alcance."""
        proto = p.get("proto", "")

        jan = ctk.CTkToplevel(self)
        jan.title("Configurar - %s" % proto)
        jan.geometry("560x720")
        jan.minsize(500, 520)
        jan.configure(fg_color=PAINEL)
        jan.transient(self)
        try:
            jan.attributes("-topmost", True)
        except Exception:
            pass
        jan.grab_set()

        topo = ctk.CTkFrame(jan, fg_color="transparent")
        topo.pack(fill="x", padx=16, pady=(14, 2))
        ctk.CTkLabel(
            topo,
            text="%s  \u00b7  %s" % (proto, p.get("ip")),
            font=("Consolas", 12, "bold"),
            text_color=CLARO,
        ).pack(anchor="w")
        ips_pc = [i for i in nucleo.get_all_ips() if not nucleo._eh_virtual(i) and i != "0.0.0.0"]
        if ips_pc:
            ctk.CTkLabel(
                topo,
                text="PC: %s" % ", ".join(ips_pc),
                font=("Consolas", 10),
                text_color=MUT,
            ).pack(anchor="w")
            ip_imp = str(p.get("ip", ""))
            if ip_imp and not any(
                i.rsplit(".", 1)[0] == ip_imp.rsplit(".", 1)[0] for i in ips_pc
            ):
                ctk.CTkLabel(
                    topo,
                    text="atencao: impressora em faixa que o PC nao tem",
                    font=("Segoe UI", 9),
                    text_color=AMBAR,
                ).pack(anchor="w")
        ponto = p.get("endpoint_ip")
        if ponto and ponto != p.get("ip"):
            ctk.CTkLabel(
                topo,
                text="responde em %s, declara %s" % (ponto, p.get("ip")),
                font=("Segoe UI", 9),
                text_color=AMBAR,
            ).pack(anchor="w")

        corpo = ctk.CTkScrollableFrame(jan, fg_color=PAINEL)
        corpo.pack(fill="both", expand=True, padx=8, pady=(4, 0))

        form = ctk.CTkFrame(corpo, fg_color="transparent")
        form.pack(fill="x", padx=8, pady=(8, 0))
        campos = {}
        for i, (rot, chave) in enumerate(
            (("IP", "ip"), ("Mascara", "mask"), ("Gateway", "gw"), ("Porta", "port"))
        ):
            ctk.CTkLabel(
                form, text=rot, width=90, anchor="w", text_color=MUT, font=("Segoe UI", 10)
            ).grid(row=i, column=0, pady=5, sticky="w")
            e = ctk.CTkEntry(form, width=240, fg_color=PAINEL2, border_width=0)
            valor = p.get(chave)
            if chave == "mask" and not valor:
                valor = "255.255.255.0"
            if chave == "gw" and not valor and PD.ip_valido(p.get("ip", "")):
                valor = str(p.get("ip")).rsplit(".", 1)[0] + ".1"
            if chave == "port" and not valor:
                valor = 9100
            e.insert(0, str(valor if valor is not None else ""))
            e.grid(row=i, column=1, pady=5, sticky="w")
            campos[chave] = e
        dhcp = ctk.CTkCheckBox(
            form, text="usar DHCP", font=("Segoe UI", 10), text_color=MUT
        )
        dhcp.grid(row=4, column=1, pady=5, sticky="w")
        if p.get("dhcp"):
            dhcp.select()
        ident_txt = p.get("mac") if p.get("mac") not in (None, "", "N/A") else (
            ("ID " + p["device_id"]) if p.get("device_id") else "-"
        )
        ctk.CTkLabel(
            form,
            text="identificacao: %s" % ident_txt,
            font=("Segoe UI", 9),
            text_color=MUT,
        ).grid(row=5, column=0, columnspan=2, sticky="w")

        def valores():
            v = {k: e.get().strip() for k, e in campos.items()}
            v["dhcp"] = bool(dhcp.get())
            return v

        def valida(v):
            if not all(PD.ip_valido(v[k]) for k in ("ip", "mask", "gw")):
                self.escreve_log("IP, mascara e gateway precisam ser validos")
                self._toast("IP, mascara e gateway precisam ser validos", VERM, 4)
                return False
            try:
                pt = int(v.get("port") or 9100)
                if not (1 <= pt <= 65535):
                    raise ValueError
            except ValueError:
                self.escreve_log("Porta TCP invalida (use 1 a 65535)")
                self._toast("Porta TCP invalida (use 1 a 65535)", VERM, 4)
                return False
            return True

        def arma(botao, texto_normal, acao, cor=AZUL):
            estado = {"armado": False}

            def desarma():
                estado["armado"] = False
                try:
                    if botao.winfo_exists():
                        botao.configure(text=texto_normal, fg_color=cor)
                except Exception:
                    pass

            def clique():
                if not estado["armado"]:
                    estado["armado"] = True
                    try:
                        botao.configure(
                            text="Clique de novo para confirmar", fg_color=AMBAR
                        )
                    except Exception:
                        pass
                    jan.after(5000, desarma)
                    return
                desarma()
                acao()

            botao.configure(command=clique)
            return botao

        def ler():
            def tarefa_ler():
                ip_alvo = str(p.get("endpoint_ip") or p.get("ip") or "")
                achados = PD.ler_por_ip(ip_alvo, log=self._log_seguro)
                if not achados and proto == "Elgin i9":
                    i9 = PD.i9_probe(ip_alvo, timeout=1.5)
                    if i9:
                        achados.append(i9)
                return achados

            def pronto(res):
                if not res:
                    self.escreve_log("sem resposta de leitura em %s" % p.get("ip"))
                    self._toast("Sem resposta em %s" % p.get("ip"), AMBAR, 4)
                    return
                d = res[0]
                p.update({k: v for k, v in d.items() if v is not None})
                for k in ("ip", "mask", "gw", "port"):
                    if d.get(k) and campos[k].winfo_exists():
                        campos[k].delete(0, "end")
                        campos[k].insert(0, str(d[k]))
                self.escreve_log("lido %s de %s" % (d.get("proto"), p.get("ip")))
                self._toast("Dados lidos de %s" % p.get("ip"), VERDE, 3)

            self._roda(tarefa_ler, pronto, "lendo...")

        def gravar():
            v = valores()
            if not valida(v):
                return
            self._snapshot(p)

            def tarefa_gravar():
                atual = str(p.get("endpoint_ip") or p.get("ip") or "")
                if v["ip"] != atual and PD.ip_em_uso(v["ip"]):
                    self._log_seguro(
                        "ATENCAO: %s ja responde na rede - pode dar conflito" % v["ip"]
                    )
                else:
                    self._log_seguro("%s livre (checado)" % v["ip"])
                self._log_seguro("gravando %s -> %s" % (proto, v["ip"]))
                return self._aplicar(p, v)

            self._roda(
                tarefa_gravar,
                lambda r: self._aplicado(r, p, v["ip"]),
                "gravando...",
            )

        ctk.CTkButton(
            corpo, text="Ler do equipamento", height=34, fg_color=PAINEL2, command=ler
        ).pack(fill="x", padx=10, pady=(12, 4))
        b_gravar = ctk.CTkButton(
            corpo,
            text="Gravar configuracao",
            height=38,
            fg_color=AZUL,
            font=("Segoe UI", 11, "bold"),
        )
        b_gravar.pack(fill="x", padx=10, pady=4)
        arma(b_gravar, "Gravar configuracao", gravar)

        ctk.CTkLabel(
            corpo,
            text="Instalar no Windows",
            font=("Segoe UI", 10, "bold"),
            text_color=CLARO,
        ).pack(anchor="w", padx=12, pady=(16, 2))

        linha_drv = ctk.CTkFrame(corpo, fg_color="transparent")
        linha_drv.pack(fill="x", padx=10, pady=2)
        menu_driver = ctk.CTkOptionMenu(
            linha_drv,
            values=["Generic / Text Only"],
            width=250,
            fg_color=PAINEL2,
            button_color=BORDA,
            font=("Segoe UI", 10),
        )
        menu_driver.pack(side="left")

        def carrega_drivers():
            def tarefa():
                return winprint.listar_drivers()

            def pronto(lista):
                if not jan.winfo_exists():
                    return
                nomes = sorted({n for n in (lista or []) if n})
                if "Generic / Text Only" not in nomes:
                    nomes.insert(0, "Generic / Text Only")
                try:
                    menu_driver.configure(values=nomes)
                except Exception:
                    return
                escolhido = next(
                    (n for n in nomes if "POS" in n.upper() and "80" in n), None
                )
                if escolhido:
                    try:
                        menu_driver.set(escolhido)
                    except Exception:
                        pass
                    self.escreve_log("driver POS-80 encontrado: %s" % escolhido)
                self.escreve_log("%d driver(s) de impressora disponiveis" % len(nomes))

            self._roda(tarefa, pronto, "lendo drivers do Windows...", toast=False)

        def instalar_arquivo(caminho, rotulo="instalando driver..."):
            def terminou(res):
                ok, msg = res if isinstance(res, tuple) else (bool(res), "concluido")
                self._aplicado((ok, msg))
                if ok:
                    carrega_drivers()

            self._roda(
                lambda: winprint.instalar_pacote(caminho, log=self._log_seguro),
                terminou,
                rotulo,
            )

        def adicionar_driver():
            from tkinter import filedialog

            caminho = filedialog.askopenfilename(
                parent=jan,
                title="Escolha o instalador do driver (exe) ou o .inf",
                filetypes=[
                    ("Instalador ou INF", "*.exe;*.inf"),
                    ("Driver INF", "*.inf"),
                    ("Executavel", "*.exe"),
                    ("Todos", "*.*"),
                ],
            )
            if caminho:
                instalar_arquivo(
                    caminho, "instalando %s..." % os.path.basename(caminho)
                )

        def pasta_app():
            base = sys.executable if getattr(sys, "frozen", False) else sys.argv[0]
            return os.path.dirname(os.path.abspath(base))

        pacotes = []
        try:
            for arq in os.listdir(pasta_app()):
                baixo = arq.lower()
                if (
                    baixo.endswith(".exe")
                    and "conectaprint" not in baixo
                    and ("driver" in baixo or "pos" in baixo)
                ):
                    pacotes.append(os.path.join(pasta_app(), arq))
        except OSError:
            pass
        for pacote in pacotes[:3]:
            ctk.CTkButton(
                corpo,
                text="Instalar driver do pacote: %s" % os.path.basename(pacote),
                height=30,
                fg_color=BORDA,
                font=("Segoe UI", 10),
                command=lambda c=pacote: instalar_arquivo(
                    c, "instalando %s..." % os.path.basename(c)
                ),
            ).pack(fill="x", padx=10, pady=2)
        if pacotes:
            self.escreve_log(
                "instalador de driver encontrado na pasta: %s"
                % ", ".join(os.path.basename(px) for px in pacotes)
            )

        ctk.CTkButton(
            linha_drv,
            text="Adicionar driver...",
            width=150,
            height=28,
            fg_color=PAINEL2,
            font=("Segoe UI", 10),
            command=adicionar_driver,
        ).pack(side="left", padx=6)
        ctk.CTkLabel(
            corpo,
            text="se o POS-80 nao aparecer na lista, use Adicionar driver "
            "(aceita .exe do fabricante ou .inf)",
            font=("Segoe UI", 9),
            text_color=MUT,
            wraplength=470,
            justify="left",
        ).pack(anchor="w", padx=12)

        linha_win = ctk.CTkFrame(corpo, fg_color="transparent")
        linha_win.pack(fill="x", padx=10, pady=2)
        nome_win = ctk.CTkEntry(linha_win, width=210, fg_color=PAINEL2, border_width=0)
        nome_win.insert(0, "%s %s" % (proto, p.get("ip", "")))
        nome_win.pack(side="left")

        def instalar_win(remover=False):
            nome = nome_win.get().strip()
            v = valores()
            try:
                porta_w = int(v.get("port") or 9100)
            except ValueError:
                porta_w = 9100
            if not nome:
                self.escreve_log("informe o nome da impressora no Windows")
                return
            if remover:
                self._roda(
                    lambda: winprint.remover(nome, log=self._log_seguro),
                    self._aplicado,
                    "removendo %s" % nome,
                )
                return
            if not PD.ip_valido(v["ip"]):
                self.escreve_log("IP invalido para instalar")
                return
            driver_escolhido = menu_driver.get()
            self._roda(
                lambda: winprint.instalar(
                    nome,
                    v["ip"],
                    porta_w,
                    driver=driver_escolhido,
                    log=self._log_seguro,
                ),
                self._aplicado,
                "instalando %s com %s" % (nome, driver_escolhido),
            )

        ctk.CTkButton(
            linha_win,
            text="Instalar",
            width=86,
            height=28,
            fg_color=AZUL,
            font=("Segoe UI", 10),
            command=lambda: instalar_win(False),
        ).pack(side="left", padx=6)
        ctk.CTkButton(
            linha_win,
            text="Remover",
            width=86,
            height=28,
            fg_color=PAINEL2,
            font=("Segoe UI", 10),
            command=lambda: instalar_win(True),
        ).pack(side="left")

        if proto == "Goldensky":
            ctk.CTkLabel(
                corpo,
                text="Senha do aparelho (8 caracteres)",
                font=("Segoe UI", 10, "bold"),
                text_color=CLARO,
            ).pack(anchor="w", padx=12, pady=(16, 2))
            senha = ctk.CTkEntry(corpo, width=200, fg_color=PAINEL2, border_width=0)
            senha.insert(0, PD.SENHA_GSK)
            senha.pack(anchor="w", padx=12, pady=2)

            def gravar_gsk():
                v = valores()
                if not valida(v):
                    return
                if not p.get("hex"):
                    self.escreve_log("sem anuncio lido - use Descobrir antes")
                    self._toast("Use Descobrir antes para ler o anuncio Goldensky", AMBAR, 5)
                    return
                valor_senha = senha.get().strip()
                self._snapshot(p)
                self._roda(
                    lambda: PD.gsk_set(
                        p, v["ip"], v["mask"], v["gw"], valor_senha, log=self._log_seguro
                    ),
                    lambda r: self._aplicado(r, p, v["ip"]),
                    "gravando Goldensky...",
                )

            b_gsk = ctk.CTkButton(
                corpo,
                text="Gravar via Goldensky",
                height=34,
                fg_color=AMBAR,
                hover_color="#c98a1c",
            )
            b_gsk.pack(fill="x", padx=10, pady=(8, 4))
            arma(b_gsk, "Gravar via Goldensky", gravar_gsk, AMBAR)

        if proto == "Epson ENPC":
            ctk.CTkLabel(
                corpo,
                text="Epson: replay do comando capturado",
                font=("Segoe UI", 10, "bold"),
                text_color=CLARO,
            ).pack(anchor="w", padx=12, pady=(16, 2))
            ctk.CTkLabel(
                corpo,
                text="Cole o hex do pacote EPSONC/EPSONS do EpsonNet Config.",
                font=("Segoe UI", 9),
                text_color=MUT,
            ).pack(anchor="w", padx=12)
            texto_ep = ctk.CTkTextbox(
                corpo, height=70, fg_color=PAINEL2, font=("Consolas", 9)
            )
            texto_ep.pack(fill="x", padx=10, pady=4)

            def carregar():
                achou = PD.ep_pacotes_do_arquivo("enpc_captura.txt")
                if achou:
                    texto_ep.delete("1.0", "end")
                    texto_ep.insert("end", achou[0].hex(" ").upper())
                    self.escreve_log("pacote de %d bytes carregado" % len(achou[0]))
                else:
                    self.escreve_log("nenhum EPSONC/EPSONS em enpc_captura.txt")

            def replay():
                v = valores()
                if not valida(v):
                    return
                hexa = texto_ep.get("1.0", "end").strip()
                if not hexa:
                    self.escreve_log("cole o hex do pacote")
                    return
                self._snapshot(p)
                self._roda(
                    lambda: PD.ep_replay(
                        p.get("ip"), hexa, v["ip"], v["mask"], v["gw"], log=self._log_seguro
                    ),
                    lambda r: self._aplicado(r, p, v["ip"]),
                    "replay Epson...",
                )

            def abrir_webconfig():
                ip_ep = str(p.get("ip") or "").strip()
                if PD.ip_valido(ip_ep):
                    webbrowser.open("http://%s/" % ip_ep)
                else:
                    self.escreve_log("IP invalido para abrir WebConfig")

            linha_ep = ctk.CTkFrame(corpo, fg_color="transparent")
            linha_ep.pack(fill="x", padx=10, pady=2)
            ctk.CTkButton(
                linha_ep,
                text="Carregar captura",
                width=150,
                height=30,
                fg_color=PAINEL2,
                command=carregar,
            ).pack(side="left")
            b_ep = ctk.CTkButton(
                linha_ep, text="Gravar via replay", width=160, height=30, fg_color=AMBAR
            )
            b_ep.pack(side="left", padx=6)
            arma(b_ep, "Gravar via replay", replay, AMBAR)
            ctk.CTkButton(
                linha_ep,
                text="WebConfig",
                width=110,
                height=30,
                fg_color=PAINEL2,
                command=abrir_webconfig,
            ).pack(side="left")

        jan.after(400, carrega_drivers)

        rodape = ctk.CTkFrame(jan, fg_color="transparent")
        rodape.pack(fill="x", padx=14, pady=(6, 10))
        self._dlg_log = ctk.CTkTextbox(
            rodape, height=58, fg_color=PAINEL2, text_color=MUT, font=("Consolas", 9)
        )
        self._dlg_log.pack(fill="x")
        self._dlg_log.configure(state="disabled")
        ctk.CTkButton(
            rodape, text="Fechar", width=100, height=28, fg_color=PAINEL2, command=jan.destroy
        ).pack(anchor="e", pady=(6, 0))

    def dialogo_manual(self):
        jan = ctk.CTkToplevel(self)
        jan.title("Configurar por IP")
        jan.geometry("420x240")
        jan.configure(fg_color=PAINEL)
        jan.transient(self)
        jan.grab_set()
        ctk.CTkLabel(
            jan, text="IP da impressora", text_color=MUT, font=("Segoe UI", 10)
        ).pack(anchor="w", padx=20, pady=(20, 2))
        campo = ctk.CTkEntry(jan, width=280, fg_color=PAINEL2, border_width=0)
        campo.pack(anchor="w", padx=20)
        opcoes = [
            "detectar pelo IP",
            "Xprinter XP0001",
            "Elgin i9",
            "Bematech MP-4200",
            "WIZnet S2E",
            "Gprinter",
            "Tanca",
            "Control iD",
        ]
        escolha = ctk.CTkOptionMenu(
            jan, values=opcoes, fg_color=PAINEL2, button_color=BORDA, width=280
        )
        escolha.pack(anchor="w", padx=20, pady=10)

        def ir():
            ip = campo.get().strip()
            if not PD.ip_valido(ip):
                self.escreve_log("IP invalido")
                self._toast("Informe um IPv4 valido", VERM, 4)
                return
            jan.destroy()
            proto = escolha.get()
            if proto == "detectar pelo IP":
                def detectar():
                    res = PD.ler_por_ip(ip, log=self._log_seguro)
                    if not res:
                        i9 = PD.i9_probe(ip, timeout=1.2)
                        if i9:
                            res.append(i9)
                    return res

                def pronto(res):
                    if res:
                        self.dialogo_config(res[0])
                    else:
                        self.escreve_log("nada respondeu em %s" % ip)
                        self._toast("Nada respondeu em %s" % ip, AMBAR, 4)

                self._roda(detectar, pronto, "detectando %s..." % ip)
            else:
                gw_padrao = ip.rsplit(".", 1)[0] + ".1"
                self.dialogo_config(
                    {
                        "proto": proto,
                        "ip": ip,
                        "endpoint_ip": ip,
                        "mask": "255.255.255.0",
                        "gw": gw_padrao,
                        "port": 9100,
                    }
                )

        ctk.CTkButton(jan, text="Continuar", height=34, fg_color=AZUL, command=ir).pack(
            fill="x", padx=20, pady=4
        )

    def _aplicar(self, p, v):
        proto = p.get("proto", "")
        ip, mask, gw = v["ip"], v["mask"], v["gw"]
        try:
            porta = int(v.get("port") or 9100)
        except ValueError:
            porta = 9100
        dhcp = bool(v.get("dhcp"))

        if proto == "Xprinter XP0001":
            if not p.get("mac") or p.get("mac") == "00:00:00:00:00:00":
                lidos = PD.xp_find(alvo=p.get("ip"), espera=2.0, log=self._log_seguro)
                if lidos:
                    p.update(lidos[0])
                else:
                    return False, "MAC nao identificado; execute Descobrir antes"
            ok = nucleo.CFG["XP0001"](p, ip, mask, gw, porta)
            return ok, ("confirmado em %s" % ip if ok else "sem confirmacao XP0001")

        if proto == "WIZnet S2E":
            if "_payload" not in p:
                lidos = PD.wiz_find(alvo=p.get("ip"), espera=2.5, log=self._log_seguro)
                if lidos:
                    p.update(lidos[0])
                else:
                    return False, "sem leitura IMIN previa da WIZnet"
            return PD.wiz_sett(p, ip, mask, gw, porta, dhcp, log=self._log_seguro)

        if proto == "Gprinter":
            if not p.get("mac"):
                lidos = PD.gp_find(alvo=p.get("ip"), espera=2.5, log=self._log_seguro)
                if lidos:
                    p.update(lidos[0])
                else:
                    return False, "MAC Gprinter desconhecido; use Descobrir antes"
            return PD.gp_set(p, ip, mask, gw, dhcp, log=self._log_seguro)

        if proto == "Elgin i9":
            ok = nucleo.cfg_elgin_i9(p, ip, mask, gw, porta)
            return ok, ("verificado em %s" % ip if ok else "falha ao configurar/verificar i9")

        if proto == "Bematech MP-4200":
            if not p.get("device_id"):
                self._log_seguro("buscando Device ID da Bematech na rede...")
                achadas = nucleo.descobrir_bematech(timeout=3.5)
                alvo_bema = next(
                    (b for b in achadas if b.get("ip") == p.get("ip")),
                    achadas[0] if len(achadas) == 1 else None,
                )
                if alvo_bema:
                    p.update(alvo_bema)
                else:
                    # Fallback documentado via TCP 9100 (ESC/Bema) quando UDP 5001 nao responde
                    return PD.bema_set(
                        p.get("ip"), ip, mask, gw, 1 if dhcp else 0, porta, log=self._log_seguro
                    )
            ok = nucleo.cfg_bematech(p, ip, mask, gw, porta)
            return ok, ("MP-4200 confirmada em %s" % ip if ok else "sem confirmacao MP4200FOUND")

        if proto == "Tanca":
            ok = nucleo.cfg_tanca(p, ip, mask, gw, porta)
            return ok, ("comando RTSET enviado" if ok else "falha RTSET")

        if proto == "Control iD":
            ok = nucleo.cfg_controlid(p, ip, mask, gw, porta)
            return ok, ("ACK OK recebido" if ok else "sem ACK da Control iD")

        if proto == "Epson ENPC":
            return False, "Epson: use o replay do pacote capturado"

        return False, "protocolo sem rotina de escrita"

    def _aplicado(self, res, p=None, novo_ip=None):
        if isinstance(res, tuple):
            ok, msg = res
        else:
            ok, msg = bool(res), "concluido"
        self.escreve_log(("ok: " if ok else "falhou: ") + str(msg))
        self._toast(("OK: " if ok else "FALHOU: ") + str(msg), VERDE if ok else VERM, 6)
        if ok and p is not None:
            self._repesquisar(p, novo_ip)

    def _repesquisar(self, p, novo_ip=None):
        """Espera a impressora reiniciar e refaz a MESMA descoberta do botao Descobrir."""
        def tarefa():
            self._log_seguro("alteracao enviada - aguardando 8s a impressora voltar...")
            time.sleep(8.0)
            self._log_seguro("refazendo a descoberta...")
            return self._coleta_rede()

        def pronto(itens):
            antes = self._aplica_descoberta(itens)
            alvo = None
            for it in self.achados:
                if p.get("mac") and p["mac"] != "N/A":
                    if (it.get("mac") or "").upper() == p["mac"].upper():
                        alvo = it
                        break
                elif p.get("device_id") and it.get("device_id") == p.get("device_id"):
                    alvo = it
                    break
                elif novo_ip and it.get("ip") == novo_ip and it.get("proto") == p.get("proto"):
                    alvo = it
                    break
            if alvo:
                chave_ant = p.get("mac") or p.get("device_id")
                velho = antes.get(chave_ant)
                if velho and velho != alvo.get("ip"):
                    self.escreve_log(
                        "%s: %s -> %s"
                        % (chave_ant or alvo.get("proto"), velho, alvo.get("ip"))
                    )
                self._toast(
                    "Confirmado: %s em %s"
                    % (alvo.get("mac") or alvo.get("device_id") or "impressora", alvo.get("ip")),
                    VERDE,
                    8,
                )
            else:
                self.escreve_log("o aparelho nao reapareceu - confira o IP")
                self._toast(
                    "Alteracao enviada, mas nao reapareceu. Pesquise de novo.",
                    AMBAR,
                    9,
                )

        self._roda(tarefa, pronto, "pesquisando novamente...")

    def _snap_do(self, p):
        ident = (p.get("mac") or p.get("device_id") or p.get("ip") or "")
        chave = "".join(c for c in str(ident) if c.isalnum())
        try:
            arquivos = sorted(os.listdir(SNAPS), reverse=True)
        except OSError:
            return None
        for nome in arquivos:
            if chave and chave in nome.replace(".", "") and nome.endswith(".json"):
                try:
                    with open(os.path.join(SNAPS, nome), encoding="utf-8") as f:
                        return nome, json.load(f)
                except (OSError, ValueError):
                    continue
        return None

    def restaurar(self, p):
        achado = self._snap_do(p)
        if not achado:
            self.escreve_log("sem snapshot para %s" % p.get("ip"))
            self._toast("Nenhum snapshot salvo para este equipamento", AMBAR, 4)
            return
        nome, dados = achado
        d = dados.get("equipamento", {})
        if not self._confirma(
            "Restaurar %s?\nIP %s / %s / gw %s"
            % (nome, d.get("ip"), d.get("mask"), d.get("gw"))
        ):
            return
        alvo = dict(p)
        alvo.update({k: d.get(k) for k in ("mask", "gw", "port") if d.get(k)})
        v = {
            "ip": d.get("ip", ""),
            "mask": d.get("mask", "255.255.255.0"),
            "gw": d.get("gw", ""),
            "port": d.get("port", 9100),
            "dhcp": d.get("dhcp", False),
        }
        self._roda(
            lambda: self._aplicar(alvo, v),
            lambda r: self._aplicado(r, alvo, v["ip"]),
            "restaurando %s" % nome,
        )

    # ---------- historico ----------
    def tela_historico(self):
        area = ctk.CTkScrollableFrame(self.corpo, fg_color=BG)
        area.pack(fill="both", expand=True)
        try:
            arquivos = [a for a in sorted(os.listdir(SNAPS), reverse=True) if a.endswith(".json")]
        except OSError:
            arquivos = []
        if not arquivos:
            ctk.CTkLabel(area, text="Nenhum snapshot ainda.", text_color=MUT).pack(
                pady=30
            )
            return
        for nome in arquivos[:200]:
            resumo = nome
            dados_eq = {}
            try:
                with open(os.path.join(SNAPS, nome), encoding="utf-8") as f:
                    lido = json.load(f)
                dados_eq = lido.get("equipamento", {})
                quando = lido.get("quando", "").replace("T", " ")
                resumo = "%s   |   %-18s   IP: %-15s   MAC/ID: %s" % (
                    quando or nome,
                    dados_eq.get("proto", "?"),
                    dados_eq.get("ip", "-"),
                    dados_eq.get("mac") or dados_eq.get("device_id") or "-",
                )
            except Exception:
                pass
            linha = ctk.CTkFrame(area, fg_color=PAINEL, corner_radius=10)
            linha.pack(fill="x", pady=4)
            ctk.CTkLabel(
                linha, text=resumo, font=("Consolas", 10), text_color=TXT, anchor="w"
            ).pack(side="left", padx=14, pady=10)
            ctk.CTkButton(
                linha,
                text="Ver no Log",
                width=90,
                height=26,
                fg_color=PAINEL2,
                command=lambda n=nome: self._ver_snap(n),
            ).pack(side="right", padx=10)
            if dados_eq.get("ip"):
                ctk.CTkButton(
                    linha,
                    text="Abrir Config",
                    width=100,
                    height=26,
                    fg_color=AZUL,
                    command=lambda eq=dict(dados_eq): self.dialogo_config(eq),
                ).pack(side="right", padx=(0, 4))

    def _ver_snap(self, nome):
        try:
            with open(os.path.join(SNAPS, nome), encoding="utf-8") as f:
                dados = json.load(f)
        except (OSError, ValueError) as e:
            self.escreve_log(str(e))
            return
        self.escreve_log(
            "%s -> %s"
            % (nome, json.dumps(dados.get("equipamento", {}), ensure_ascii=False))
        )

    # ---------- diagnostico ----------
    def tela_diagnostico(self):
        topo = ctk.CTkFrame(self.corpo, fg_color="transparent")
        topo.pack(fill="x", pady=(0, 8))
        campo = ctk.CTkEntry(
            topo, width=200, placeholder_text="192.168.1.87", fg_color=PAINEL2, border_width=0
        )
        campo.pack(side="left")

        def escreve_diag(txt):
            self.escreve_log(txt)
            try:
                if hasattr(self, "saida_diag") and self.saida_diag.winfo_exists():
                    self.saida_diag.insert("end", "%s  %s\n" % (agora(), txt))
                    self.saida_diag.see("end")
            except Exception:
                pass

        def ler():
            ip = campo.get().strip()
            if not PD.ip_valido(ip):
                self.escreve_log("IP invalido")
                return
            self._roda(
                lambda: PD.ler_por_ip(ip, log=self._log_seguro),
                lambda r: escreve_diag("-> %s" % json.dumps(
                    [{k: v for k, v in d.items() if not isinstance(v, bytes)} for d in r],
                    ensure_ascii=False,
                )),
                "lendo %s..." % ip,
            )

        def escutar():
            self._roda(
                lambda: PD.escutar_enpc(30, log=self._log_seguro),
                lambda r: escreve_diag(r[1]),
                "escutando 3289 por 30s...",
            )

        def arp():
            ip = campo.get().strip()
            mac = next(
                (p["mac"] for p in self.achados if p.get("ip") == ip and p.get("mac")),
                "",
            )
            if not mac or mac == "N/A":
                self.escreve_log("MAC desconhecido para esse IP")
                return
            self._roda(
                lambda: PD.epson_arp_ping(mac, ip, log=self._log_seguro),
                lambda r: escreve_diag(r[1]),
                "arp+ping em %s" % ip,
            )

        for rot, cmd in (
            ("Ler IP", ler),
            ("Escutar ENPC 30s", escutar),
            ("Epson arp+ping", arp),
        ):
            ctk.CTkButton(
                topo, text=rot, width=140, height=30, fg_color=PAINEL2, command=cmd
            ).pack(side="left", padx=6)

        faixa = ctk.CTkFrame(self.corpo, fg_color="transparent")
        faixa.pack(fill="x", pady=(0, 8))
        campo_faixa = ctk.CTkEntry(
            faixa,
            width=200,
            fg_color=PAINEL2,
            border_width=0,
            placeholder_text="192.168.1.0/24",
        )
        for endereco in nucleo.get_all_ips():
            if not nucleo._eh_virtual(endereco) and endereco != "0.0.0.0":
                campo_faixa.insert(0, endereco.rsplit(".", 1)[0] + ".0/24")
                break
        campo_faixa.pack(side="left")

        def varrer():
            rede = campo_faixa.get().strip()

            def tarefa():
                itens = PD.varredura_unicast(rede, log=self._log_seguro)
                try:
                    import ipaddress as _ip

                    itens += PD.varredura_i9(
                        str(_ip.IPv4Network(rede, strict=False)), log=self._log_seguro
                    )
                except Exception as e:
                    self._log_seguro("TCP 9100 falhou: %s" % e)
                return itens

            def pronto(itens):
                escreve_diag("varredura %s: %d equipamento(s)" % (rede, len(itens)))
                for it in itens:
                    escreve_diag(
                        "  %-18s %-15s %s"
                        % (it.get("proto"), it.get("ip"), it.get("mac") or "")
                    )
                if itens:
                    self._aplica_descoberta(self.achados + itens)

            self._roda(tarefa, pronto, "varrendo %s..." % rede)

        ctk.CTkButton(
            faixa, text="Varrer faixa", width=130, height=30, fg_color=PAINEL2, command=varrer
        ).pack(side="left", padx=6)
        ctk.CTkLabel(
            faixa,
            text="unicast: alcanca aparelho em outra sub-rede",
            font=("Segoe UI", 9),
            text_color=MUT,
        ).pack(side="left", padx=8)

        saida = ctk.CTkTextbox(
            self.corpo, fg_color=PAINEL, text_color=TXT, font=("Consolas", 10)
        )
        saida.pack(fill="both", expand=True)
        saida.insert(
            "end",
            "Pacotes capturados aparecem aqui e no LOG.\n"
            "Para gravar Epson: escute, altere o IP pelo EpsonNet Config,\n"
            "depois Configurar > Carregar captura > Gravar via replay.\n",
        )
        self.saida_diag = saida

    # ---------- sobre ----------
    def tela_sobre(self):
        texto = (
            "ConectaPrint 6.18.26\n\n"
            "Protocolos\n"
            "  XP0001 ......... UDP 9000 .... escrita validada em captura\n"
            "  Elgin i9 ....... TCP 9100 .... escrita validada em captura\n"
            "  Bematech ....... UDP 1460 / TCP 9100 .... captura + manual oficial\n"
            "  WIZnet S2E ..... UDP 1460 .... guia oficial da WIZnet\n"
            "  Gprinter ....... UDP 3000 .... SDK Android (a validar em campo)\n"
            "  Epson ENPC ..... UDP 3289 .... leitura + replay do Setup\n"
            "  Tanca .......... UDP 3000 .... experimental\n"
            "  Control iD ..... UDP 1895 .... JSON capturado\n"
            "  Goldensky ...... UDP 6001 .... leitura + escrita com senha\n\n"
            "Pastas\n  snapshots: %s\n  base: %s" % (SNAPS, BASE)
        )
        caixa = ctk.CTkTextbox(
            self.corpo, fg_color=PAINEL, text_color=MUT, font=("Consolas", 10)
        )
        caixa.pack(fill="both", expand=True, padx=0, pady=4)
        caixa.insert("end", texto)
        caixa.configure(state="disabled")


if __name__ == "__main__":
    elevar()
    App().mainloop()