# -*- coding: utf-8 -*-
# emulador.py - bancada local: XP0001, WIZnet S2E, Gprinter, Epson ENPC e Elgin i9.
import argparse, socket, struct, threading, time

FMT_WIZ = (">6sB4s4s4sH4sH" + "B" * 6 + "HHH" + "B" + "2s" + "BBBB"
           + "4s32s" + "B3s" + "32s32s" + "B8s")

ESTADO = dict(
    xp=dict(mac="AABBCCDDEE02", ip="192.168.1.62", mask="255.255.255.0",
            gw="192.168.1.1", port=9100, dhcp=False),
    wiz=dict(mac="00:08:DC:11:22:33", ip="192.168.1.70", mask="255.255.255.0",
             gw="192.168.1.1", port=9100, dhcp=0),
    gp=dict(mac="AA:BB:CC:DD:EE:09", ip="192.168.1.87", mask="255.255.255.0",
            gw="192.168.1.1", port=9100, dhcp=False, modelo="TP-650",
            serial="0000000001"),
    ep=dict(ip="192.168.1.90", modelo="TM-T88V", mac=bytes.fromhex("000048830001")),
    i9=dict(mac=bytes.fromhex("A8C000FFFFFF"), ip=bytes([192, 168, 1, 18]),
            mask=bytes([255, 255, 255, 0]), gw=bytes([192, 168, 1, 1]),
            dhcp=bytes([4])),
)
LOG = []
TRAVA = threading.Lock()
LIXO = False


def registra(msg):
    linha = "%s  %s" % (time.strftime("%H:%M:%S"), msg)
    with TRAVA:
        LOG.append(linha)
        del LOG[:-400]
    print(linha, flush=True)


def ip_b(ip):
    return bytes(int(x) for x in ip.split("."))


def _responde(destino, dados, origem):
    try:
        destino.sendto(dados, origem)
    except OSError:
        t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            t.sendto(dados, origem)
        finally:
            t.close()



def b_ip(b):
    return ".".join(str(x) for x in b)


def _ip_ok(txt):
    partes = str(txt).split(".")
    if len(partes) != 4:
        return False
    try:
        return all(0 <= int(p) <= 255 for p in partes)
    except ValueError:
        return False


def servidor_xp(porta=9000):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", porta))
    registra("XP0001 ouvindo UDP %d" % porta)
    while True:
        dados, origem = s.recvfrom(1024)
        e = ESTADO["xp"]
        if dados.startswith(b"XP0001FIND"):
            p = (b"XP0001FOUND" + bytes.fromhex(e["mac"]) + b"\x00\x00"
                 + ip_b(e["ip"]) + ip_b(e["mask"]) + ip_b(e["gw"])
                 + struct.pack("<H", e["port"]) + bytes([1 if e["dhcp"] else 0]))
            _responde(s, p, origem)
            registra("XP0001 FIND de %s -> %s" % (origem[0], e["ip"]))
            if LIXO:
                _responde(s, b"XP0001FOUND\x00\x00\x00lixo", origem)
        elif dados.startswith(b"XP0001SAVE"):
            if len(dados) >= 33:
                # payload: "XP0001SAVE\0"(11) + id(5) + 6D 20(2) -> IP comeca no byte 18
                candidato = b_ip(dados[18:22])
                if not _ip_ok(candidato):
                    candidato = b_ip(dados[19:23])
                if _ip_ok(candidato) and candidato != "0.0.0.0":
                    e["ip"] = candidato
            registra("XP0001 SAVE de %s -> %s (%d bytes)"
                     % (origem[0], e["ip"], len(dados)))


def servidor_wiz(porta=1460):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", porta))
    registra("WIZnet ouvindo UDP %d" % porta)
    while True:
        dados, origem = s.recvfrom(2048)
        e = ESTADO["wiz"]
        if dados[:4] == b"FIND":
            corpo = struct.pack(
                FMT_WIZ, bytes.fromhex(e["mac"].replace(":", "")), 1,
                ip_b(e["ip"]), ip_b(e["mask"]), ip_b(e["gw"]), e["port"],
                bytes([0, 0, 0, 0]), 0, 0xFF, 8, 0, 1, 0, 0, 0, 0, 0, 1,
                b"\x01\x02", e["dhcp"], 0, 1, 0, bytes([0, 0, 0, 0]), b"\x00" * 32,
                0, b"\x00" * 3, b"\x00" * 32, b"\x00" * 32, 0, b"\x00" * 8)
            _responde(s, b"IMIN" + corpo, origem)
            registra("WIZnet FIND de %s -> %s" % (origem[0], e["ip"]))
        elif dados[:4] == b"SETT" and len(dados) >= 163:
            f = struct.unpack(FMT_WIZ, dados[4:163])
            e["mac"] = ":".join("%02X" % x for x in f[0])
            e["ip"], e["mask"], e["gw"] = b_ip(f[2]), b_ip(f[3]), b_ip(f[4])
            e["port"], e["dhcp"] = f[5], f[19]
            _responde(s, b"SETC" + dados[4:163], origem)
            registra("WIZnet SETT de %s -> %s/%s gw %s"
                     % (origem[0], e["ip"], e["mask"], e["gw"]))


def servidor_gp(porta=3000):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", porta))
    registra("Gprinter ouvindo UDP %d" % porta)
    while True:
        dados, origem = s.recvfrom(2048)
        e = ESTADO["gp"]
        if dados.startswith(b"B[]G"):
            txt = ("MAC:%s;IP:%s;SUBNETWORK:%s;GATEWAY:%s;DHCP:%s;DTIMEOUT:30;"
                   "PRNPORT:%d;DEVICENAME:%s;VER:1.0;SN:%s;") % (
                e["mac"], e["ip"], e["mask"], e["gw"],
                "ENABLE" if e["dhcp"] else "DISABLE", e["port"], e["modelo"], e["serial"])
            if LIXO:
                txt += "PRNPORT:9100;T:30;IP:1;"
            _responde(s, txt.encode(), origem)
            registra("Gprinter B[]G de %s -> %s" % (origem[0], e["ip"]))
        elif dados.startswith(b"B[") and b"]" in dados:
            corpo = dados[dados.index(b"]") + 1:]
            campo = corpo[17:].decode("latin-1", "ignore")
            if corpo.startswith(b"YJKE02GPRINTERGPI"):
                e["ip"] = campo
                registra("Gprinter IP -> %s" % campo)
            elif corpo.startswith(b"YJKE02GPRINTERGPS"):
                e["mask"] = campo
                registra("Gprinter mascara -> %s" % campo)
            elif corpo.startswith(b"YJKE02GPRINTERGPW"):
                e["gw"] = campo
                registra("Gprinter gateway -> %s" % campo)
            elif corpo.startswith(b"YJKE02GPRINTERGPD"):
                e["dhcp"] = campo[:1] == "1"
                registra("Gprinter DHCP -> %s" % e["dhcp"])
            elif corpo.startswith(b"EJKE02"):
                registra("Gprinter reboot")


def servidor_ep(porta=3289):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", porta))
    registra("Epson ENPC ouvindo UDP %d" % porta)
    while True:
        dados, origem = s.recvfrom(2048)
        e = ESTADO["ep"]
        if dados[:6] == b"EPSONP":
            p = b"EPSON" + b"p" + e["mac"] + b"\x00" * (76 - 12)
            _responde(s, p, origem)
            registra("Epson PROBE de %s" % origem[0])
        elif dados[:6] == b"EPSONQ":
            func = struct.unpack(">H", dados[8:10])[0]
            nome = e["modelo"].encode().ljust(128, b"\x00")
            corpo = bytes([0x05, 0x00, 0x20, 0x02, 0x64]) + nome
            p = (b"EPSON" + b"q" + b"\x03\x00" + struct.pack(">H", func)
                 + b"\x00\x00" + struct.pack(">H", len(corpo)) + corpo)
            _responde(s, p, origem)
            registra("Epson QUERY func=%04X de %s" % (func, origem[0]))
        elif dados[:6] in (b"EPSONC", b"EPSONS"):
            func = struct.unpack(">H", dados[8:10])[0]
            alvo = dados.find(bytes([192, 168]))
            if alvo > 0 and alvo + 12 <= len(dados):
                e["ip"] = b_ip(dados[alvo:alvo + 4])
            resp = b"EPSON" + dados[5:6].lower() + dados[6:10] + b"\x00\x00\x00\x00"
            _responde(s, resp, origem)
            registra("Epson COMANDO %s func=0x%04X (%d bytes) -> ip=%s"
                     % (dados[5:6].decode(), func, len(dados), e["ip"]))


def _i9_cmd(s, dados):
    chaves = {"d": "dhcp", "e": "ip", "f": "mask", "g": "gw", "q": "mac"}
    if b"getkey" in dados:
        i = dados.index(b"getkey") + 6
        chave = dados[i:i + 1].decode("latin-1", "ignore")
        valor = ESTADO["i9"].get(chaves.get(chave, ""), b"\x00")
        s.sendall(valor)
        registra("i9 getkey %s -> %s" % (chave, valor.hex()))
    elif b"setkey" in dados:
        i = dados.index(b"setkey") + 6
        chave = dados[i:i + 1].decode("latin-1", "ignore")
        tam = dados[i + 1]
        valor = dados[i + 2:i + 2 + tam]
        if chave in chaves:
            ESTADO["i9"][chaves[chave]] = valor
        s.sendall(chave.encode() + b"\x00\x00")
        registra("i9 setkey %s = %s" % (chave, valor.hex()))
    elif b"save_param_zone" in dados:
        s.sendall(b"\x00")
        registra("i9 save_param_zone aplicado")


def servidor_i9(porta=9100):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", porta))
    s.listen(8)
    registra("Elgin i9 ouvindo TCP %d" % porta)
    while True:
        c, origem = s.accept()
        try:
            while True:
                dados = c.recv(4096)
                if not dados:
                    break
                _i9_cmd(c, dados)
        except OSError:
            pass
        finally:
            c.close()


def iniciar():
    for fn in (servidor_xp, servidor_wiz, servidor_gp, servidor_ep, servidor_i9):
        threading.Thread(target=fn, daemon=True).start()
    time.sleep(0.6)


def painel(duracao=None):
    try:
        import tkinter as tk
    except ImportError:
        return console(duracao)
    raiz = tk.Tk()
    raiz.title("ConectaPrint - bancada de testes")
    raiz.geometry("880x520")
    raiz.configure(bg="#0f1117")
    tk.Label(raiz, text="BANCADA DE TESTES", bg="#0f1117", fg="#4f7cff",
             font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=16, pady=(14, 2))
    tk.Label(raiz, text="UDP 9000 XP0001   UDP 1460 WIZnet   UDP 3000 Gprinter   "
                        "UDP 3289 Epson   TCP 9100 Elgin i9",
             bg="#0f1117", fg="#8a93a6", font=("Consolas", 9)).pack(anchor="w", padx=16)
    caixa = tk.Text(raiz, bg="#1a1d29", fg="#d7dce8", insertbackground="#d7dce8",
                    relief="flat", font=("Consolas", 9), padx=10, pady=8)
    caixa.pack(fill="both", expand=True, padx=16, pady=12)
    visto = [0]

    def atualiza():
        with TRAVA:
            novas = LOG[visto[0]:]
            visto[0] = len(LOG)
        for l in novas:
            caixa.insert("end", l + "\n")
            caixa.see("end")
        raiz.after(300, atualiza)

    atualiza()
    if duracao:
        raiz.after(int(duracao * 1000), raiz.destroy)
    raiz.mainloop()


def console(duracao=None):
    registra("modo console. Ctrl+C para sair.")
    fim = time.time() + duracao if duracao else None
    try:
        while True:
            time.sleep(0.5)
            if fim and time.time() > fim:
                return
    except KeyboardInterrupt:
        return


def main():
    global LIXO
    ap = argparse.ArgumentParser()
    ap.add_argument("--painel", action="store_true")
    ap.add_argument("--sem-painel", action="store_true")
    ap.add_argument("--duracao", type=float, default=None)
    ap.add_argument("--lixo", action="store_true")
    ap.add_argument("--xp-ip", default=None)
    ap.add_argument("--i9-ip", default=None)
    a = ap.parse_args()
    LIXO = a.lixo
    if a.xp_ip:
        ESTADO["xp"]["ip"] = a.xp_ip
    if a.i9_ip:
        ESTADO["i9"]["ip"] = ip_b(a.i9_ip)
    iniciar()
    if a.painel and not a.sem_painel:
        painel(a.duracao)
    else:
        console(a.duracao)


if __name__ == "__main__":
    main()
