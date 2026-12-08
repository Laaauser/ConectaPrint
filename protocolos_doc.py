# -*- coding: utf-8 -*-
# protocolos_doc.py - camada dos protocolos com documentacao publica.
# WIZnet S2E (UDP 1460/5001, TCP 1461) - guia oficial WIZnet rev 0.3.0
# Gprinter (UDP 3000, texto)           - porte do SDK Android (nao verificado em campo)
# Epson ENPC (UDP 3289)                - UB-E02/UB-E04 Technical Reference
# Bematech ESC/Bema (TCP 9100)         - Manual de Programacao MP-4200 TH
# Xprinter XP0001 (UDP 9000)           - offsets do XP0001FOUND
# Regra: nada grava sem ter lido o estado atual antes.
import os
import re
import select
import socket
import struct
import time

P_WIZ, P_WIZ_LOCAL, P_GP, P_EP, P_XP = 1460, 5001, 3000, 3289, 9000
FMT_WIZ = (
    ">6sB4s4s4sH4sH"
    + "B" * 6
    + "HHH"
    + "B"
    + "2s"
    + "BBBB"
    + "4s32s"
    + "B3s"
    + "32s32s"
    + "B8s"
)
TAM_WIZ = struct.calcsize(FMT_WIZ)
assert TAM_WIZ == 159, TAM_WIZ

_RE_MAC_ARP = re.compile(r"([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}")


def ip_b(ip):
    p = [int(x) for x in str(ip).split(".")]
    if len(p) != 4 or any(x < 0 or x > 255 for x in p):
        raise ValueError("IP invalido: %s" % ip)
    return bytes(p)


def b_ip(b):
    return ".".join(str(x) for x in b)


def b_mac(b):
    return ":".join("%02X" % x for x in b)


def mac_b(txt):
    h = "".join(c for c in str(txt) if c in "0123456789abcdefABCDEF")
    if len(h) != 12:
        raise ValueError("MAC invalido: %s" % txt)
    return bytes(int(h[i : i + 2], 16) for i in range(0, 12, 2))


def ip_valido(txt):
    try:
        ip_b(txt)
        return True
    except (ValueError, TypeError):
        return False


def _ips_locais():
    ips = set(["127.0.0.1"])
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return ips


def broadcasts():
    lista = []
    for ip in _ips_locais():
        if ip.startswith("127."):
            continue
        bc = ".".join(ip.split(".")[:3]) + ".255"
        if bc not in lista:
            lista.append(bc)
    if "255.255.255.255" not in lista:
        lista.append("255.255.255.255")
    return lista


def _alvos(alvo):
    l = list(broadcasts())
    if alvo and alvo not in l:
        l.insert(0, alvo)
    return l


def _destinos_escrita(alvo):
    """Escrita vai para UM endereco. Broadcast so quando nao ha alvo."""
    if alvo and ip_valido(alvo):
        return [alvo]
    return list(broadcasts())


def _sock_udp(porta_local=0):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    if os.name == "nt" and hasattr(s, "ioctl"):
        try:
            s.ioctl(0x9800000C, False)
        except Exception:
            pass
    s.bind(("", porta_local))
    s.settimeout(0.3)
    return s


# --------------------------- WIZnet S2E ---------------------------
def parse_imin(dados):
    if len(dados) < 4 + TAM_WIZ or dados[:4] != b"IMIN":
        return None
    f = struct.unpack(FMT_WIZ, dados[4 : 4 + TAM_WIZ])
    info = dict(
        proto="WIZnet S2E",
        mac=b_mac(f[0]),
        modo=f[1],
        ip=b_ip(f[2]),
        mask=b_ip(f[3]),
        gw=b_ip(f[4]),
        port=f[5],
        dhcp=f[19],
        fw="%d.%d" % (f[18][0], f[18][1]),
    )
    if not ip_valido(info["ip"]):
        return None
    info["_payload"] = dados[4 : 4 + TAM_WIZ]
    return info


def wiz_find(alvo=None, espera=3.0, log=None):
    achados, vistos = [], set()
    try:
        s = _sock_udp(P_WIZ_LOCAL)
    except OSError as e:
        if log:
            log("WIZnet: porta 5001 ocupada (%s)" % e)
        return achados
    fim = time.time() + espera
    prox = 0.0
    try:
        while time.time() < fim:
            if time.time() >= prox:
                for d in _alvos(alvo):
                    try:
                        s.sendto(b"FIND", (d, P_WIZ))
                    except OSError:
                        pass
                prox = time.time() + 0.6
            try:
                dados, origem = s.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            info = parse_imin(dados)
            if info and info["mac"] not in vistos:
                vistos.add(info["mac"])
                info["fonte"] = origem[0]
                achados.append(info)
                if log:
                    log("WIZnet IMIN %s %s" % (info["ip"], info["mac"]))
    finally:
        s.close()
    return achados


def wiz_sett_pacote(info, ip, mask, gw, porta=9100, dhcp=False):
    if not info or "_payload" not in info:
        raise ValueError("sem leitura previa (IMIN)")
    f = list(struct.unpack(FMT_WIZ, info["_payload"]))
    f[2], f[3], f[4] = ip_b(ip), ip_b(mask), ip_b(gw)
    f[5] = int(porta)
    f[19] = 1 if dhcp else 0
    return b"SETT" + struct.pack(FMT_WIZ, *f)


def wiz_sett(info, ip, mask, gw, porta=9100, dhcp=False, espera=4.0, log=None):
    try:
        pacote = wiz_sett_pacote(info, ip, mask, gw, porta, dhcp)
    except ValueError as e:
        return False, str(e)
    try:
        s = _sock_udp(P_WIZ_LOCAL)
    except OSError as e:
        return False, "porta 5001 ocupada: %s" % e
    try:
        for _ in range(3):
            for d in _destinos_escrita(info.get("fonte") or info.get("ip")):
                try:
                    s.sendto(pacote, (d, P_WIZ))
                except OSError:
                    pass
            fim = time.time() + espera / 3.0
            while time.time() < fim:
                try:
                    dados, origem = s.recvfrom(2048)
                except (socket.timeout, OSError):
                    continue
                if dados[:4] == b"SETC":
                    return True, "SETC recebido de %s" % origem[0]
        return False, "enviado, sem SETC"
    finally:
        s.close()


def wiz_reler(mac, espera=6.0):
    fim = time.time() + espera
    while time.time() < fim:
        for info in wiz_find(espera=0.8):
            if info["mac"].upper() == str(mac).upper():
                return info
    return None


# --------------------------- Gprinter ---------------------------
GP_PREFIXO = b"YJKE02GPRINTERGP"


def parse_gp(dados):
    txt = dados.decode("latin-1", "ignore")
    if "MAC:" not in txt.upper():
        return None
    campos = {}
    for parte in txt.split(";"):
        if ":" in parte:
            k, v = parte.split(":", 1)
            campos.setdefault(k.strip().upper(), v.strip())
    mac = campos.get("MAC", "")
    ip = campos.get("IP", "")
    if not ip_valido(ip) or not mac:
        return None
    try:
        porta = int(campos.get("PRNPORT") or 9100)
    except ValueError:
        porta = 9100
    return dict(
        proto="Gprinter",
        mac=mac.upper(),
        ip=ip,
        mask=campos.get("SUBNETWORK", ""),
        gw=campos.get("GATEWAY", ""),
        port=porta,
        dhcp=campos.get("DHCP", "").upper() == "ENABLE",
        modelo=campos.get("DEVICENAME", ""),
        serial=campos.get("SN", ""),
        fw=campos.get("VER", ""),
    )


def gp_find(alvo=None, espera=2.5, log=None):
    achados, vistos = [], set()
    s = _sock_udp(0)
    fim = time.time() + espera
    prox = 0.0
    try:
        while time.time() < fim:
            if time.time() >= prox:
                for d in _alvos(alvo):
                    try:
                        s.sendto(b"B[]G", (d, P_GP))
                    except OSError:
                        pass
                prox = time.time() + 0.6
            try:
                dados, origem = s.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            info = parse_gp(dados)
            if info and info["mac"] not in vistos:
                vistos.add(info["mac"])
                info["fonte"] = origem[0]
                achados.append(info)
                if log:
                    log("Gprinter %s %s" % (info["ip"], info["mac"]))
    finally:
        s.close()
    return achados


def _gp_cmd(mac, sufixo, valor):
    return b"B[" + mac_b(mac) + b"]" + GP_PREFIXO + sufixo.encode() + str(valor).encode()


def gp_set(info, ip, mask, gw, dhcp=False, log=None):
    if not info or not ip_valido(info.get("ip", "")):
        return False, "sem leitura previa - abortado"
    try:
        pacotes = [
            _gp_cmd(info["mac"], "D", "1" if dhcp else "0"),
            _gp_cmd(info["mac"], "I", ip),
            _gp_cmd(info["mac"], "W", gw),
            _gp_cmd(info["mac"], "S", mask),
            b"B[" + mac_b(info["mac"]) + b"]EJKE02",
        ]
    except ValueError as e:
        return False, str(e)
    s = _sock_udp(0)
    try:
        for p in pacotes:
            for d in _destinos_escrita(info.get("fonte") or info.get("ip")):
                try:
                    s.sendto(p, (d, P_GP))
                except OSError:
                    pass
            time.sleep(0.15)
        if log:
            log("Gprinter: %d pacotes para %s" % (len(pacotes), info["mac"]))
        return True, "enviado (confirmar com nova busca)"
    finally:
        s.close()


# --------------------------- Epson ENPC ---------------------------
PROBE_EP = b"EPSONP\x00\xff\x00\x00\x00\x00\x00\x00\x00"


def _enpc(tipo, funcao, params=b""):
    return (
        b"EPSON"
        + tipo
        + b"\x03\x00"
        + struct.pack(">H", funcao)
        + b"\x00\x00"
        + struct.pack(">H", len(params))
        + params
    )


def _runs(dados, minimo=3):
    saida, atual = [], ""
    for c in dados:
        if 32 <= c < 127:
            atual += chr(c)
        else:
            if len(atual) >= minimo:
                saida.append(atual)
            atual = ""
    if len(atual) >= minimo:
        saida.append(atual)
    return saida


def ep_probe(alvo=None, espera=2.5, log=None):
    achados, vistos = [], set()
    s = _sock_udp(0)
    fim = time.time() + espera
    prox = 0.0
    try:
        while time.time() < fim:
            if time.time() >= prox:
                for d in _alvos(alvo):
                    try:
                        s.sendto(PROBE_EP, (d, P_EP))
                    except OSError:
                        pass
                prox = time.time() + 0.6
            try:
                dados, origem = s.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            if dados[:5] != b"EPSON" or origem[0] in vistos:
                continue
            if dados[5:6] == b"P":
                continue
            vistos.add(origem[0])
            mac = ""
            if len(dados) >= 12 and any(dados[6:12]) and dados[6:12] != b"\xff" * 6:
                mac = b_mac(dados[6:12])
            achados.append(
                dict(
                    proto="Epson ENPC",
                    ip=origem[0],
                    mac=mac,
                    mask="",
                    gw="",
                    port=9100,
                    dhcp=False,
                    bytes=len(dados),
                    hex=dados[:32].hex(" ").upper(),
                )
            )
            if log:
                log("Epson probe de %s (%d bytes)" % (origem[0], len(dados)))
    finally:
        s.close()
    return achados


def ep_query(ip, funcao=0x0000, espera=2.0, log=None):
    s = _sock_udp(0)
    try:
        try:
            s.sendto(_enpc(b"Q", funcao), (ip, P_EP))
        except OSError:
            return None
        fim = time.time() + espera
        while time.time() < fim:
            try:
                dados, origem = s.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            if dados[:5] == b"EPSON" and dados[5:6] == b"q":
                if log:
                    log("Epson reply %s %s" % (origem[0], dados[:40].hex(" ").upper()))
                return dados
        return None
    finally:
        s.close()


def _limpa_modelo(txt):
    while (
        len(txt) > 4
        and (txt[0].isdigit() or txt[0].islower())
        and (txt[1].isupper() or txt[1].isdigit())
    ):
        txt = txt[1:]
    return txt


def parse_ep_query(dados, ip=""):
    if not dados or dados[:6] != b"EPSONq" or len(dados) < 15:
        return None
    nomes = [n for n in _runs(dados[14:], 3) if "EPSON" not in n.upper()]
    return dict(
        proto="Epson ENPC",
        ip=ip,
        mac="",
        mask="",
        gw="",
        port=9100,
        dhcp=False,
        modelo=(_limpa_modelo(nomes[0]) if nomes else ""),
        bytes=len(dados),
        hex=dados[:48].hex(" ").upper(),
    )


def ep_info(ip, log=None):
    bruto = ep_query(ip, 0x0000, log=log)
    return parse_ep_query(bruto, ip) if bruto else None


TIPOS_EP = {
    "P": "Probe",
    "I": "Initialize",
    "Q": "Query",
    "C": "Command",
    "S": "Setup",
    "N": "Notify",
}
FUNCOES_EP = {
    0x0000: "info basica (nome do modelo)",
    0x0010: "status / dados de rede",
    0x0011: "transmissao forcada offline",
    0x0012: "reset",
    0x0013: "limpar buffer",
    0x0015: "DESCONHECIDA 0x0015 (candidata a gravacao)",
    0x0016: "checagem 0x0016 (candidata a confirmacao)",
    0x0017: "who is holding (controle de posse)",
}


def classificar_enpc(dados):
    if len(dados) < 14 or dados[:5] != b"EPSON":
        return None
    tipo = chr(dados[5])
    func = struct.unpack(">H", dados[8:10])[0]
    tam = struct.unpack(">I", dados[10:14])[0]
    return dict(
        tipo=tipo.upper(),
        resposta=tipo.islower(),
        tipo_txt=TIPOS_EP.get(tipo.upper(), "?"),
        func=func,
        func_txt=FUNCOES_EP.get(func, "nao mapeada"),
        tamanho=tam,
        hex=dados[:64].hex(" ").upper(),
    )


def parse_ep_rede(dados, ip):
    if not dados or len(dados) < 30:
        return None
    corpo = dados[14:]
    try:
        alvo = ip_b(ip)
    except ValueError:
        alvo = b""
    pos = corpo.find(alvo) if alvo else -1
    info = dict(
        proto="Epson ENPC",
        ip=ip,
        mac="",
        mask="",
        gw="",
        port=9100,
        dhcp=False,
        modelo="",
        func=0x0010,
        confiavel=False,
        hex=dados[:64].hex(" ").upper(),
    )
    if pos >= 6 and pos + 12 <= len(corpo):
        mac, mask, gw = (
            corpo[pos - 6 : pos],
            corpo[pos + 4 : pos + 8],
            corpo[pos + 8 : pos + 12],
        )
        if b_ip(mask) != "0.0.0.0" and ip_valido(b_ip(mask)):
            info["mask"] = b_ip(mask)
        if ip_valido(b_ip(gw)):
            info["gw"] = b_ip(gw)
        if any(mac) and mac != b"\xff" * 6:
            info["mac"] = b_mac(mac)
        info["confiavel"] = bool(info["mask"] and info["gw"])
    return info


def ep_rede(ip, log=None):
    bruto = ep_query(ip, 0x0010, log=log)
    return parse_ep_rede(bruto, ip) if bruto else None


def epson_arp_ping(mac, ip, log=None):
    import subprocess

    if os.name != "nt":
        return False, "arp+ping so no Windows"
    mac_traco = str(mac).replace(":", "-").replace(" ", "")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run(
            ["arp", "-s", ip, mac_traco],
            capture_output=True,
            text=True,
            timeout=15,
            shell=False,
            creationflags=flags,
        )
        if log:
            log(
                "arp -s %s %s -> rc=%s %s"
                % (ip, mac_traco, r.returncode, r.stderr.strip())
            )
        subprocess.run(
            ["ping", "-n", "3", "-w", "1000", ip],
            capture_output=True,
            text=True,
            timeout=20,
            shell=False,
            creationflags=flags,
        )
        return True, "arp+ping enviados para %s" % ip
    except Exception as e:
        return False, str(e)


def escutar_enpc(segundos=30, arquivo="enpc_captura.txt", log=None):
    linhas = []
    try:
        s = _sock_udp(P_EP)
    except OSError as e:
        return [], "porta 3289 ocupada: %s" % e
    fim = time.time() + segundos
    try:
        while time.time() < fim:
            try:
                dados, origem = s.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            c = classificar_enpc(dados)
            if c:
                marca = ""
                if c["tipo"] == "S" or c["func"] in (0x0015, 0x0016):
                    marca = "   <<< CANDIDATA A GRAVACAO"
                linha = (
                    "%s  %-15s:%-5d %4dB  EPSON%s %-8s func=0x%04X  %-38s len=%d%s"
                    % (
                        time.strftime("%H:%M:%S"),
                        origem[0],
                        origem[1],
                        len(dados),
                        c["tipo"].lower() if c["resposta"] else c["tipo"],
                        "resposta" if c["resposta"] else "envio",
                        c["func"],
                        c["func_txt"],
                        c["tamanho"],
                        marca,
                    )
                )
                linha += "\n            " + (
                    dados.hex(" ").upper() if marca else dados[:64].hex(" ").upper()
                )
            else:
                linha = "%s  %-15s:%-5d  %4d bytes  %s" % (
                    time.strftime("%H:%M:%S"),
                    origem[0],
                    origem[1],
                    len(dados),
                    dados.hex(" ").upper(),
                )
            linhas.append(linha)
            if log:
                log("ENPC " + linha)
    finally:
        s.close()
    try:
        with open(arquivo, "w", encoding="utf-8") as f:
            f.write("\n".join(linhas))
    except OSError:
        pass
    return linhas, "%d pacotes -> %s" % (len(linhas), arquivo)


# --------------------------- Bematech ESC/Bema ---------------------------
def bema_ler(ip, porta=9100, espera=3.0, log=None):
    s = None
    try:
        s = socket.create_connection((ip, porta), timeout=espera)
        s.settimeout(espera)
        s.sendall(bytes.fromhex("1DF92708"))
        dados = s.recv(64)
        if log:
            log("Bema IF %s: %s" % (ip, dados.hex(" ").upper()))
        return dict(
            proto="Bematech MP-4200",
            ip=ip,
            mac="",
            mask="",
            gw="",
            port=porta,
            dhcp=False,
            interface=(dados[0] if dados else -1),
            hex=dados.hex(" ").upper(),
        )
    except OSError as e:
        if log:
            log("Bema ler %s: %s" % (ip, e))
        return None
    finally:
        if s:
            s.close()


def bema_pacote(novo_ip, mask, gw, dhcp=0):
    return (
        bytes.fromhex("1DF7080022")
        + ip_b(novo_ip)
        + ip_b(mask)
        + bytes.fromhex("1DF7040027")
        + ip_b(gw)
        + bytes.fromhex("1DF945")
        + bytes([1 if dhcp else 0])
    )


def bema_set(ip, novo_ip, mask, gw, dhcp=0, porta=9100, log=None):
    try:
        pacote = bema_pacote(novo_ip, mask, gw, dhcp)
    except ValueError as e:
        return False, str(e)
    s = None
    try:
        s = socket.create_connection((ip, porta), timeout=4.0)
        s.sendall(pacote)
        time.sleep(0.4)
        return True, "comandos ESC/Bema enviados; confira o self-test"
    except OSError as e:
        return False, str(e)
    finally:
        if s:
            s.close()


# --------------------------- Xprinter XP0001 ---------------------------
def parse_xp(dados):
    """XP0001FOUND: NUL antes do MAC(6), depois NUL, IP, mascara, gateway, porta e DHCP."""
    if not dados.startswith(b"XP0001FOUND"):
        return None
    d = bytes(dados)
    inicio = 11
    while inicio < len(d) and d[inicio] == 0:
        inicio += 1
    if len(d) < inicio + 20:
        return None
    mac = d[inicio : inicio + 6]
    base = inicio + 6
    for extra in range(0, 4):
        off = base + extra
        if len(d) < off + 14:
            break
        ip_b_, mask_b, gw_b = d[off : off + 4], d[off + 4 : off + 8], d[off + 8 : off + 12]
        n = int.from_bytes(mask_b, "big")
        inv = (~n) & 0xFFFFFFFF
        if not n or (inv & (inv + 1)):
            continue
        ip, mask, gw = b_ip(ip_b_), b_ip(mask_b), b_ip(gw_b)
        porta = struct.unpack("<H", d[off + 12 : off + 14])[0]
        if not porta or ip.startswith("0.") or not ip_valido(ip):
            continue
        dhcp = bool(d[off + 14]) if len(d) > off + 14 else False
        return dict(
            proto="Xprinter XP0001",
            mac=b_mac(mac),
            ip=ip,
            mask=mask,
            gw=gw,
            port=porta,
            dhcp=dhcp,
        )
    return None


def xp_find(alvo=None, espera=2.5, log=None):
    achados, vistos = [], set()
    s = _sock_udp(0)
    fim = time.time() + espera
    prox = 0.0
    try:
        while time.time() < fim:
            if time.time() >= prox:
                for d in _alvos(alvo):
                    try:
                        s.sendto(b"XP0001FIND", (d, P_XP))
                    except OSError:
                        pass
                prox = time.time() + 0.6
            try:
                dados, origem = s.recvfrom(1024)
            except (socket.timeout, OSError):
                continue
            info = parse_xp(dados)
            if info and info["mac"] not in vistos:
                vistos.add(info["mac"])
                info["fonte"] = origem[0]
                info["endpoint_ip"] = origem[0]
                achados.append(info)
                if log:
                    log("XP0001 %s %s" % (info["ip"], info["mac"]))
    finally:
        s.close()
    return achados


def ler_por_ip(ip, log=None):
    resultados = []
    for info in xp_find(alvo=ip, espera=1.6, log=log):
        if info["fonte"] == ip:
            resultados.append(info)
    for info in wiz_find(alvo=ip, espera=1.6, log=log):
        if info["fonte"] == ip:
            resultados.append(info)
    for info in gp_find(alvo=ip, espera=1.6, log=log):
        if info["fonte"] == ip:
            resultados.append(info)
    e = ep_rede(ip, log=log) or ep_info(ip, log=log)
    if e:
        resultados.append(e)
    for g in gsk_find(alvo=ip, espera=1.5, log=log):
        if not g.get("fonte") or g.get("fonte") == ip or g.get("ip") == ip:
            resultados.append(g)
    return resultados


def descobrir_tudo(alvo=None, espera=3.0, log=None):
    itens = []
    for sondagem in (xp_find, wiz_find, gp_find, ep_probe, gsk_find):
        try:
            itens += sondagem(alvo=alvo, espera=espera, log=log)
        except Exception as e:
            if log:
                log("%s falhou: %s" % (sondagem.__name__, e))
    vistos, unicos = set(), []
    for it in itens:
        chave = (it["proto"], it.get("mac") or it["ip"])
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(it)
    return unicos


# --------------------------- Epson: gravacao por replay ---------------------------
def _mascara_valida(b):
    n = int.from_bytes(bytes(b), "big")
    if n == 0:
        return False
    inv = (~n) & 0xFFFFFFFF
    return (inv & (inv + 1)) == 0


def ep_extrai_rede(pacote, ip_atual=None):
    dados = bytes(pacote)
    for off in range(4, len(dados) - 7):
        mask = dados[off : off + 4]
        if not _mascara_valida(mask):
            continue
        ip = dados[off - 4 : off]
        gw = dados[off + 4 : off + 8]
        if not (ip_valido(b_ip(ip)) and ip_valido(b_ip(gw))):
            continue
        if b_ip(mask) == "0.0.0.0":
            continue
        if ip_atual and b_ip(ip) != str(ip_atual):
            continue
        return dict(
            offset_ip=off - 4,
            offset_mask=off,
            offset_gw=off + 4,
            ip=b_ip(ip),
            mask=b_ip(mask),
            gw=b_ip(gw),
        )
    return None


def ep_replay_prepara(pacote, novo_ip, nova_mask, novo_gw, ip_atual=None):
    achado = ep_extrai_rede(pacote, ip_atual)
    if not achado:
        raise ValueError("nao localizei IP/mascara/gateway no pacote")
    d = bytearray(pacote)
    d[achado["offset_ip"] : achado["offset_ip"] + 4] = ip_b(novo_ip)
    d[achado["offset_mask"] : achado["offset_mask"] + 4] = ip_b(nova_mask)
    d[achado["offset_gw"] : achado["offset_gw"] + 4] = ip_b(novo_gw)
    return bytes(d), achado


def ep_pacotes_do_arquivo(caminho="enpc_captura.txt"):
    achados = []
    try:
        with open(caminho, encoding="utf-8", errors="ignore") as f:
            for linha in f:
                limpa = linha.strip().replace(" ", "")
                if len(limpa) < 28 or len(limpa) % 2:
                    continue
                try:
                    b = bytes.fromhex(limpa)
                except ValueError:
                    continue
                if b[:5] == b"EPSON" and b[5:6] in (b"C", b"S"):
                    achados.append(b)
    except OSError:
        return []
    vistos, unicos = set(), []
    for b in achados:
        if b not in vistos:
            vistos.add(b)
            unicos.append(b)
    return unicos


def ep_envia(pacote, ip, espera=2.0, log=None):
    s = _sock_udp(0)
    try:
        try:
            s.sendto(pacote, (ip, P_EP))
        except OSError:
            return None
        fim = time.time() + espera
        while time.time() < fim:
            try:
                dados, origem = s.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            if dados[:5] == b"EPSON" and dados[5:6].islower():
                return dados
        return None
    finally:
        s.close()


def ep_replay(ip_atual, hex_pacote, novo_ip, nova_mask, novo_gw, log=None):
    limpo = "".join(c for c in str(hex_pacote) if c in "0123456789abcdefABCDEF")
    if len(limpo) < 28 or len(limpo) % 2:
        return False, "hex invalido ou truncado"
    try:
        pacote = bytes.fromhex(limpo)
    except ValueError as e:
        return False, "hex invalido: %s" % e
    if pacote[:5] != b"EPSON":
        return False, "o pacote nao comeca com EPSON"
    try:
        novo, achado = ep_replay_prepara(pacote, novo_ip, nova_mask, novo_gw, ip_atual)
    except ValueError as e:
        return False, str(e)
    resposta = ep_envia(novo, ip_atual, log=log)
    if resposta is None:
        return False, "sem resposta ao comando"
    c = classificar_enpc(resposta) or {}
    time.sleep(1.2)
    confirmado = ep_rede(novo_ip)
    if confirmado and confirmado.get("ip") == novo_ip:
        return True, "gravado e confirmado em %s" % novo_ip
    return True, "comando respondido (func 0x%04X); sem confirmacao em %s" % (
        c.get("func", 0),
        novo_ip,
    )


# --------------------------- Varredura TCP 9100 (Elgin i9) ---------------------------
PREFIXO_I9 = bytes.fromhex("1b1c2620563120")


def i9_comando(chave, tamanho):
    return (
        PREFIXO_I9
        + b"getkey"
        + bytes((13, 10))
        + bytes((1,))
        + chave.encode("ascii")
        + bytes((0, tamanho & 0xFF))
    )


def i9_comando_set(chave, valor):
    return (
        PREFIXO_I9
        + b"setkey"
        + bytes((13, 10))
        + bytes((1,))
        + chave.encode("ascii")
        + bytes((0, len(valor) & 0xFF))
        + bytes(valor)
    )


def _recebe_exato(s, quantos, limite=2.0):
    s.settimeout(limite)
    partes, faltam = [], quantos
    while faltam > 0:
        bloco = s.recv(faltam)
        if not bloco:
            break
        partes.append(bloco)
        faltam -= len(bloco)
    dados = b"".join(partes)
    if len(dados) != quantos:
        raise TimeoutError("resposta curta")
    return dados


def _i9_getkey(s, chave, tamanho, limite=0.8):
    s.sendall(i9_comando(chave, tamanho))
    return _recebe_exato(s, tamanho, limite)


def i9_probe(ip, timeout=0.35, porta=9100):
    """Envia comandos reais getkey (q/d/f/e/g) antes de ler a resposta da Elgin i9."""
    s = None
    try:
        s = socket.create_connection((ip, porta), timeout=timeout)
        mac_raw = _i9_getkey(s, "q", 8, limite=max(timeout, 0.6))
        if not any(mac_raw[:6]):
            return None
        dhcp_raw = _i9_getkey(s, "d", 1, limite=0.6)
        mask_raw = _i9_getkey(s, "f", 4, limite=0.6)
        ip_conf = _i9_getkey(s, "e", 4, limite=0.6)
        gw_raw = _i9_getkey(s, "g", 4, limite=0.6)
        ip_decl = b_ip(ip_conf)
        return dict(
            proto="Elgin i9",
            mac=b_mac(mac_raw[:6]),
            ip=ip_decl if ip_valido(ip_decl) and not ip_decl.startswith("0.") else ip,
            ip_declarado=ip_decl,
            mask=b_ip(mask_raw),
            gw=b_ip(gw_raw),
            port=porta,
            dhcp=dhcp_raw not in (b"\x00", bytes(4)),
            endpoint_ip=ip,
        )
    except (OSError, TimeoutError):
        return None
    finally:
        if s:
            try:
                s.close()
            except OSError:
                pass


def varredura_i9(subnet, porta=9100, workers=64, timeout=0.30, log=None):
    import ipaddress
    import threading

    try:
        rede = ipaddress.IPv4Network(subnet, strict=False)
    except ValueError:
        return []
    hosts = [str(h) for h in rede.hosts()]
    achados, trava = [], threading.Lock()
    fila, trava_fila = list(hosts), threading.Lock()

    def operario():
        while True:
            with trava_fila:
                if not fila:
                    return
                ip = fila.pop(0)
            achado = i9_probe(ip, timeout, porta)
            if achado:
                with trava:
                    achados.append(achado)
                if log:
                    log("i9 em %s (declara %s)" % (ip, achado["ip_declarado"]))

    threads = [
        threading.Thread(target=operario, daemon=True)
        for _ in range(min(workers, len(hosts)) or 1)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if log:
        log("varredura %s: %d i9" % (subnet, len(achados)))
    return achados


# --------------------------- Goldensky (UDP 6001 / 6144) ---------------------------
P_GSK_DEV = 6001
P_GSK_TOOL = 6144
PROBE_GSK = bytes.fromhex("240000000000030819") + b"\x00" * 8
SENHA_GSK = "12345678"


def _le_ip(b):
    v = struct.unpack("<I", bytes(b))[0]
    return "%d.%d.%d.%d" % (
        (v >> 24) & 0xFF,
        (v >> 16) & 0xFF,
        (v >> 8) & 0xFF,
        v & 0xFF,
    )


def _le_ip_b(txt):
    v = struct.unpack(">I", ip_b(txt))[0]
    return struct.pack("<I", v)


def gsk_extrai_rede(dados):
    d = bytes(dados)
    for off in range(4, len(d) - 7):
        n = struct.unpack("<I", d[off : off + 4])[0]
        if n in (0, 0xFFFFFFFF):
            continue
        inv = (~n) & 0xFFFFFFFF
        if inv & (inv + 1):
            continue
        ip = _le_ip(d[off - 4 : off])
        gw = _le_ip(d[off + 4 : off + 8])
        if ip_valido(ip) and ip_valido(gw) and not ip.startswith("0."):
            return dict(
                offset_ip=off - 4,
                offset_mask=off,
                offset_gw=off + 4,
                ip=ip,
                mask=_le_ip(d[off : off + 4]),
                gw=gw,
            )
    return None


def parse_gsk(dados, fonte=""):
    if len(dados) < 33 or dados[6:8] not in (b"\x03\x08", b"\x10\x08"):
        return None
    rede = gsk_extrai_rede(dados)
    if not rede:
        return None
    return dict(
        proto="Goldensky",
        ip=rede["ip"],
        mask=rede["mask"],
        gw=rede["gw"],
        port=9100,
        mac="",
        dhcp=False,
        fonte=fonte,
        confiavel=True,
        hex=dados.hex(" ").upper(),
    )


def gsk_find(alvo=None, espera=3.0, log=None):
    achados, vistos = [], set()
    try:
        s = _sock_udp(P_GSK_TOOL)
    except OSError as e:
        if log:
            log("Goldensky: porta %d ocupada (%s)" % (P_GSK_TOOL, e))
        return achados
    fim = time.time() + espera
    prox = 0.0
    try:
        while time.time() < fim:
            if time.time() >= prox:
                for d in _alvos(alvo):
                    try:
                        s.sendto(PROBE_GSK, (d, P_GSK_DEV))
                    except OSError:
                        pass
                prox = time.time() + 0.8
            try:
                dados, origem = s.recvfrom(2048)
            except (socket.timeout, OSError):
                continue
            info = parse_gsk(dados, origem[0])
            if info and (info["ip"], info["mask"]) not in vistos:
                vistos.add((info["ip"], info["mask"]))
                achados.append(info)
                if log:
                    log("Goldensky %s (%s)" % (info["ip"], info["mask"]))
    finally:
        s.close()
    return achados


def gsk_monta_config(anuncio, ip, mask, gw, senha=None, seq=None):
    """Aceita o anuncio do aparelho (44B, tipo 03 08) ou um frame de configuracao
    (41B, tipo 10 08): os dois compartilham o cabecalho de 9 bytes."""
    d = bytes(anuncio)
    if len(d) < 33:
        raise ValueError("frame curto (%d bytes)" % len(d))
    if d[6:8] == b"\x10\x08":
        bloco = d[17:29]
    else:
        bloco = d[9:21]
    if len(bloco) != 12:
        raise ValueError("frame inesperado")
    if seq is None:
        seq = (struct.unpack("<H", d[0:2])[0] + 0x10) & 0xFFFF
    senha_b = str(senha if senha is not None else SENHA_GSK).encode("latin-1", "replace")
    senha_b = senha_b[:8].ljust(8, b"\x00")
    return (
        struct.pack("<H", seq)
        + d[2:6]
        + b"\x10\x08"
        + d[8:9]
        + senha_b
        + bloco
        + _le_ip_b(ip)
        + _le_ip_b(mask)
        + _le_ip_b(gw)
    )


def gsk_set(info, ip, mask, gw, senha=None, espera=1.5, log=None):
    if not info:
        return False, "sem dados do aparelho"
    alvo = info.get("fonte") or info.get("ip")
    if not info.get("hex"):
        return False, "sem anuncio lido - use Descobrir ou Varrer faixa antes"
    try:
        anuncio = bytes.fromhex(str(info["hex"]).replace(" ", ""))
        pacote = gsk_monta_config(anuncio, ip, mask, gw, senha)
    except (ValueError, KeyError) as e:
        return False, "frame: %s" % e
    if log:
        log("Goldensky TX %s -> %s" % (pacote.hex(" ").upper(), alvo))
    try:
        s = _sock_udp(P_GSK_TOOL)
    except OSError as e:
        return False, "porta %d ocupada (utilitario da Goldensky aberto?): %s" % (
            P_GSK_TOOL,
            e,
        )
    enviados = 0
    try:
        for _ in range(3):
            for destino in _destinos_escrita(alvo):
                try:
                    s.sendto(pacote, (destino, P_GSK_DEV))
                    enviados += 1
                except OSError as e:
                    if log:
                        log("Goldensky envio %s: %s" % (destino, e))
            time.sleep(0.2)
    finally:
        s.close()
    if not enviados:
        return False, "nenhum pacote saiu - verifique rota/firewall"
    time.sleep(espera)
    for achado in gsk_find(alvo=ip, espera=2.0):
        if achado["ip"] == ip:
            return True, "gravacao confirmada: %s" % ip
    return False, (
        "enviado %d pacote(s), sem confirmacao. Causas: senha diferente de %s, "
        "aparelho fora de alcance ou firewall." % (enviados, SENHA_GSK)
    )


# --------------------------- Varredura unicast por faixa ---------------------------
def varredura_unicast(rede, espera=3.0, log=None):
    import ipaddress

    try:
        faixa = ipaddress.IPv4Network(rede, strict=False)
    except ValueError:
        if log:
            log("faixa invalida: %s" % rede)
        return []
    hosts = [str(h) for h in faixa.hosts()]
    if not hosts or len(hosts) > 4094:
        if log:
            log("faixa fora de limite: %s" % rede)
        return []
    achados, vistos = [], set()
    sg = None
    try:
        sg = _sock_udp(P_GSK_TOOL)
    except OSError:
        if log:
            log("Goldensky: porta %d ocupada, seguindo sem ele" % P_GSK_TOOL)
    so = _sock_udp(0)
    try:
        for h in hosts:
            if sg is not None:
                try:
                    sg.sendto(PROBE_GSK, (h, P_GSK_DEV))
                except OSError:
                    pass
            for pacote, porta in (
                (b"XP0001FIND", P_XP),
                (b"FIND", P_WIZ),
                (b"B[]G", P_GP),
                (PROBE_EP, P_EP),
            ):
                try:
                    so.sendto(pacote, (h, porta))
                except OSError:
                    pass
        fim = time.time() + espera
        sockets = [s for s in (sg, so) if s is not None]
        while time.time() < fim:
            prontos, _, _ = select.select(sockets, [], [], 0.2)
            for sk in prontos:
                try:
                    dados, origem = sk.recvfrom(4096)
                except OSError:
                    continue
                info = parse_gsk(dados, origem[0])
                if not info:
                    info = parse_xp(dados) or parse_imin(dados) or parse_gp(dados)
                if not info and dados[:6] == b"EPSONp":
                    info = dict(
                        proto="Epson ENPC",
                        ip=origem[0],
                        mac="",
                        mask="",
                        gw="",
                        port=9100,
                        dhcp=False,
                    )
                if not info:
                    continue
                chave = (info.get("proto"), info.get("mac") or info.get("ip"))
                if chave in vistos:
                    continue
                vistos.add(chave)
                info["fonte"] = origem[0]
                if not info.get("endpoint_ip"):
                    info["endpoint_ip"] = origem[0]
                achados.append(info)
    finally:
        for s in (sg, so):
            if s is not None:
                s.close()
    if log:
        log("varredura unicast %s: %d equipamento(s)" % (rede, len(achados)))
    return achados


# --------------------------- utilidades de rede local ---------------------------
def ip_em_uso(ip, espera_ms=700):
    """True apenas se outro host responder com TTL valido ou tiver MAC valido na tabela ARP."""
    import subprocess

    if not ip_valido(ip):
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run(
            ["ping", "-n", "1", "-w", str(int(espera_ms)), ip],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=flags,
        )
        saida_ping = (r.stdout or "").upper()
        # No Windows, 'Host de destino inacessivel' retorna rc=0 sem 'TTL='
        if r.returncode == 0 and "TTL=" in saida_ping:
            return True
    except Exception:
        pass
    try:
        r = subprocess.run(
            ["arp", "-a", ip],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=flags,
        )
        for linha in (r.stdout or "").splitlines():
            if ip not in linha:
                continue
            baixa = linha.lower()
            if "inv" in baixa or "incomplet" in baixa or "falh" in baixa:
                continue
            m = _RE_MAC_ARP.search(linha)
            if m:
                mac_achado = m.group(0).lower().replace(":", "-")
                if mac_achado not in ("ff-ff-ff-ff-ff-ff", "00-00-00-00-00-00"):
                    return True
    except Exception:
        pass
    return False