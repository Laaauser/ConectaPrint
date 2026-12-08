#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ConectaPrint v6.17.0  —  base v4.3 estavel + camada documentada
Adicionado: setup automatico de firewall no startup
Protocolos: XP0001 (Elgin/HPRT) :9000 | RTSEARCH (Tanca) :3000 | EPSONP (Epson) :3289
"""

import socket, struct, threading, time, os, ipaddress, subprocess, ctypes, json, sys
from datetime import datetime

VERSION  = "6.18.26"
LOG_FILE = "thermal_log.txt"
TIMEOUT  = 5.0
TCP_TMO  = 5.0

C = {
    "R":"\033[0m","V":"\033[92m","A":"\033[94m","C":"\033[96m",
    "Y":"\033[93m","E":"\033[91m","W":"\033[97m","D":"\033[2m",
    "B":"\033[1m","M":"\033[95m",
}

PROTO_XP    = dict(id="XP0001",   cor="V", nome="Elgin i8 / generica (XP0001)",
                   udp_port=9000, find=b"XP0001FIND",                       tcp_port=9100)
PROTO_ELGIN_I9 = dict(id="ELGIN_I9", cor="Y", nome="Elgin i9 Ethernet (TCP/9100)", tcp_port=9100)
PROTO_BEMATECH = dict(id="BEMATECH_MP4200", cor="M", nome="Bematech MP-4200 TH (Ethernet)", udp_port=1460, local_port=5001)
PROTO_TANCA = dict(id="RTSEARCH", cor="Y", nome="Tanca TP-620 (RTSEARCH)",
                   udp_port=3000, find=b"RTSEARCH\x00\x00\x00\x00",        tcp_port=9100)
PROTO_EPSON = dict(id="EPSONP",   cor="M", nome="Epson TM (EpsonNet)",
                   udp_port=3289, find=b"EPSONP\x00\xff\x00\x00\x00\x00\x00\x00", tcp_port=9100)
PROTO_CONTROLID = dict(id="CONTROLID", cor="C", nome="Control iD Print iD Touch", udp_port=1895, find=b"ControliD?")
PROTOCOLOS  = [PROTO_XP, PROTO_TANCA, PROTO_EPSON, PROTO_CONTROLID]

_VIRTUAL = ["192.168.56.","192.168.57.","192.168.123.","192.168.137.",
            "192.168.240.","192.168.248.","172.17.","172.18.","172.19.","10.0.2."]
def _eh_virtual(ip): return any(ip.startswith(r) for r in _VIRTUAL)

_log_lock = threading.Lock()
def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    with _log_lock:
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(f"[{ts}] {msg}\n")
        except Exception: pass

# ═══════════════════════════════════════════════════════════════════════════════
#  FIREWALL — adiciona regras UDP no Windows antes de escanear
# ═══════════════════════════════════════════════════════════════════════════════
def is_admin():
    try:    return ctypes.windll.shell32.IsUserAnAdmin()
    except: return False

def setup_firewall():
    """
    Adiciona regras de entrada UDP para as portas 9000, 3000, 3289.
    Roda silenciosamente. Se ja existe a regra, o netsh ignora.
    Requer privilegios de administrador.
    Retorna lista de resultados: (porta, ok, msg)
    """
    if os.name != "nt":
        return []   # Apenas Windows

    portas = [9000, 3000, 3289, 1895, 5001, 6001, 6144]
    resultados = []

    for porta in portas:
        nome = f"ConectaPrint UDP {porta}"
        cmd  = [
            "netsh", "advfirewall", "firewall", "add", "rule",
            f"name={nome}",
            "dir=in", "action=allow", "protocol=UDP",
            f"localport={porta}",
            "enable=yes", "profile=any"
        ]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               timeout=5, creationflags=0x08000000)  # CREATE_NO_WINDOW
            ok  = (r.returncode == 0)
            msg = (r.stdout or "").strip() or (r.stderr or "").strip() or "sem mensagem"
            resultados.append((porta, ok, msg))
            log(f"Firewall porta {porta}: {'OK' if ok else 'ERRO'} — {msg[:60]}")
        except Exception as e:
            resultados.append((porta, False, str(e)))
            log(f"Firewall porta {porta}: excecao — {e}")

    # Control iD replies return to the request socket's ephemeral local port.
    # Scope inbound UDP allowance to this app executable rather than one port.
    nome = "ConectaPrint UDP replies app"
    cmd = [
        "netsh", "advfirewall", "firewall", "add", "rule",
        f"name={nome}", "dir=in", "action=allow", "protocol=UDP",
        f"program={sys.executable}", "localport=any", "remoteport=any",
        "enable=yes", "profile=any"
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5,
                           creationflags=0x08000000)
        ok = (r.returncode == 0)
        msg = (r.stdout or "").strip() or (r.stderr or "").strip() or "sem mensagem"
        resultados.append(("Control iD replies", ok, msg))
        log(f"Firewall Control iD replies: {'OK' if ok else 'ERRO'} — {msg[:100]}")
    except Exception as e:
        resultados.append(("Control iD replies", False, str(e)))
        log(f"Firewall Control iD replies excecao: {e}")

    try:
        r = subprocess.run(["netsh", "advfirewall", "firewall", "add", "rule",
                            "name=ConectaPrint UDP saida", "dir=out", "action=allow",
                            "protocol=UDP", f"program={sys.executable}",
                            "enable=yes", "profile=any"],
                           capture_output=True, text=True, timeout=5,
                           creationflags=0x08000000)
        ok = (r.returncode == 0)
        msg = (r.stdout or "").strip() or (r.stderr or "").strip() or "sem mensagem"
        resultados.append(("UDP saida", ok, msg))
        log(f"Firewall UDP saida: {'OK' if ok else 'ERRO'} - {msg[:60]}")
    except Exception as e:
        resultados.append(("UDP saida", False, str(e)))

    return resultados

def mostrar_status_firewall(resultados):
    """Exibe resultado do setup de firewall na tela."""
    if not resultados:
        return

    todas_ok = all(ok for _, ok, _ in resultados)
    if todas_ok:
        print(f"  {C['V']}[FW] Portas UDP liberadas: "
              f"{', '.join(str(p) for p,_,_ in resultados)}{C['R']}")
    else:
        print(f"  {C['Y']}[FW] Algumas portas nao foram liberadas automaticamente.{C['R']}")
        for porta, ok, msg in resultados:
            ico = f"{C['V']}OK{C['R']}" if ok else f"{C['E']}FALHOU{C['R']}"
            print(f"       Porta {porta}: {ico}")
        print(f"  {C['Y']}     Execute o app como Administrador para liberar.{C['R']}")
    print()

# ─── REDE ─────────────────────────────────────────────────────────────────────
def get_all_ips():
    ips = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except Exception: pass
    return ips or ["0.0.0.0"]

def get_broadcasts():
    bcasts = []
    for ip in get_all_ips():
        try:
            bc = str(ipaddress.IPv4Network(f"{ip}/24", strict=False).broadcast_address)
            if bc not in bcasts: bcasts.append(bc)
        except Exception: pass
    if "255.255.255.255" not in bcasts: bcasts.append("255.255.255.255")
    return bcasts

def ip2sub(ip):
    p = ip.split(".")
    return f"{p[0]}.{p[1]}.{p[2]}.0/24" if len(p) == 4 else "192.168.1.0/24"

def disable_udp_connreset(sock):
    """Prevent Windows ICMP port-unreachable from aborting UDP scans."""
    if os.name == "nt":
        try:
            sock.ioctl(0x9800000C, False)  # SIO_UDP_CONNRESET
        except Exception:
            pass

def ip_b(ip): return bytes(int(x) for x in ip.split("."))
def b_ip(b):  return ".".join(str(x) for x in b)
def b_mac(b): return ":".join(f"{x:02X}" for x in b)

# ─── PARSERS ──────────────────────────────────────────────────────────────────
def parse_xp(data, addr):
    if not data.startswith(b"XP0001FOUND"): return None
    off = 11
    while off < len(data) and data[off] == 0: off += 1
    if len(data) < off + 6: return None
    mac = b_mac(data[off:off+6]); off += 6
    while off < len(data) and data[off] == 0: off += 1
    if len(data) < off + 14: return None
    ip   = b_ip(data[off:off+4])
    mask = b_ip(data[off+4:off+8])
    gw   = b_ip(data[off+8:off+12])
    port = struct.unpack("<H", data[off+12:off+14])[0]
    try: ipaddress.IPv4Address(ip)
    except: return None
    return dict(mac=mac, ip=ip, mask=mask, gw=gw, port=port,
                proto="XP0001", nome=PROTO_XP["nome"], cor=PROTO_XP["cor"])

def parse_rt(data, addr):
    if not data.startswith(b"RTFOUND"): return None
    off = 7
    while off < len(data) and data[off] == 0: off += 1
    if len(data) < off + 10: return None
    if len(data) >= off + 18:
        mac  = b_mac(data[off:off+6])
        ip   = b_ip(data[off+6:off+10])
        mask = b_ip(data[off+10:off+14])
        gw   = b_ip(data[off+14:off+18])
        port = struct.unpack(">H", data[off+18:off+20])[0] if len(data) >= off+20 else 9100
    else:
        mac = "??:??:??:??:??:??"; ip = b_ip(data[off:off+4])
        mask = "255.255.255.0"; gw = ".".join(ip.split(".")[:3])+".1"; port = 9100
    try: ipaddress.IPv4Address(ip)
    except: return None
    return dict(mac=mac, ip=ip, mask=mask, gw=gw, port=port,
                proto="RTSEARCH", nome=PROTO_TANCA["nome"], cor=PROTO_TANCA["cor"])

def parse_ep(data, addr):
    if not data.startswith(b"EPSONQ"): return None
    src = addr[0]
    try: ipaddress.IPv4Address(src)
    except: return None
    mac = "??:??:??:??:??:??"; r = data[6:]
    if len(r) >= 6 and any(b != 0 for b in r[:6]): mac = b_mac(r[:6])
    return dict(mac=mac, ip=src, mask="255.255.255.0",
                gw=".".join(src.split(".")[:3])+".1", port=9100,
                proto="EPSONP", nome=PROTO_EPSON["nome"], cor=PROTO_EPSON["cor"])

def parse_controlid(data, addr):
    try:
        obj = json.loads(data.decode("utf-8"))
    except Exception:
        return None
    eth = obj.get("eth_config") or {}
    ip = eth.get("IP") or addr[0]
    try: ipaddress.IPv4Address(ip)
    except Exception: return None
    mac = obj.get("MAC") or "??:??:??:??:??:??"
    mask = eth.get("mask") or "255.255.255.0"
    gw = eth.get("default_gateway") or ".".join(ip.split(".")[:3]) + ".1"
    try: port = int(eth.get("port", 9100))
    except (ValueError, TypeError): port = 9100
    return dict(mac=mac, ip=ip, mask=mask, gw=gw, port=port,
                proto="CONTROLID", nome=PROTO_CONTROLID["nome"], cor=PROTO_CONTROLID["cor"],
                serial_number=obj.get("serial_number", ""), dhcp=bool(eth.get("DHCP", False)),
                dns=eth.get("DNS", "8.8.8.8"), product=obj.get("product", "Print iD Touch"),
                firmware=obj.get("fw_version", ""))

def parse_bematech_found(data, addr):
    """Parse MP4200FOUND payload from the provided ETL capture."""
    if not data.startswith(b"MP4200FOUND") or len(data) < 33:
        return None
    # Captured layout: command(11), NUL, 5-byte device token, NUL, flags(0x0f),
    # IPv4, mask, gateway, RAW port (little-endian), trailing status bytes.
    token=data[12:17]
    if len(token)!=5:
        return None
    try:
        ip=".".join(map(str,data[19:23]))
        mask=".".join(map(str,data[23:27]))
        gateway=".".join(map(str,data[27:31]))
        port=struct.unpack("<H",data[31:33])[0]
        ipaddress.IPv4Address(ip);ipaddress.IPv4Address(mask);ipaddress.IPv4Address(gateway)
    except Exception:
        return None
    token_hex=token.hex().upper()
    return dict(mac="N/A",device_id=token_hex,ip=ip,mask=mask,gw=gateway,port=port,
                proto="BEMATECH_MP4200",nome=PROTO_BEMATECH["nome"],cor=PROTO_BEMATECH["cor"],
                response_ip=addr[0])

PARSERS = {"XP0001": parse_xp, "RTSEARCH": parse_rt, "EPSONP": parse_ep,
           "CONTROLID": parse_controlid}

# ═══════════════════════════════════════════════════════════════════════════════
#  DISCOVERY — base v4.3 (nao mexer)
# ═══════════════════════════════════════════════════════════════════════════════
def descoberta_broadcast(timeout=TIMEOUT, on_msg=None):
    """Discovery: XP0001 uses same ephemeral UDP socket to send/receive.

    POS-80 ETL proves XP0001FIND is sent to UDP/9000 from an ephemeral
    source port, and XP0001FOUND is returned to that source port.
    RTSEARCH and Epson retain the existing listener/sender approach.
    """
    if on_msg is None:
        on_msg = log
    encontradas = {}
    lock = threading.Lock()
    stop = threading.Event()
    meus_ips = set(get_all_ips())

    def ouvir(proto):
        porta = proto["udp_port"]
        parser = PARSERS[proto["id"]]
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.settimeout(0.5)
            s.bind(("", porta))
            on_msg(f"[OK] {proto['id']} ouvindo :{porta}")
        except Exception as e:
            on_msg(f"[ERRO] {proto['id']} :{porta} — {e}")
            log(f"bind erro {proto['id']}: {e}")
            return
        while not stop.is_set():
            try:
                data, addr = s.recvfrom(1024)
                if addr[0] in meus_ips:
                    continue
                log(f"RX {proto['id']} {addr[0]}: {data[:20].hex()}")
                result = parser(data, addr)
                if result:
                    with lock:
                        if result['ip'] not in encontradas:
                            encontradas[result['ip']] = result
                            on_msg(f"[ACHEI] {result['proto']}  {result['ip']}  MAC:{result['mac']}")
                            log(f"FOUND {result['proto']} {result['ip']} MAC={result['mac']}")
            except socket.timeout:
                pass
            except Exception:
                pass
        s.close()

    def xp0001_worker():
        proto = PROTO_XP
        porta = proto['udp_port']
        parser = PARSERS[proto['id']]
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.settimeout(0.25)
            # Intentionally unbound: Windows assigns an ephemeral source port,
            # which is where POS-80 sends XP0001FOUND replies.
            on_msg(f"[OK] XP0001 socket unico (porta origem efemera) -> UDP:{porta}")
        except Exception as e:
            on_msg(f"[ERRO] XP0001 socket: {e}")
            log(f"XP0001 socket erro: {e}")
            return

        broadcasts = get_broadcasts()
        deadline = time.time() + timeout
        next_tx = 0.0
        while time.time() < deadline:
            now = time.time()
            if now >= next_tx:
                for bc in broadcasts:
                    try:
                        s.sendto(proto['find'], (bc, porta))
                        log(f"TX XP0001 -> {bc}:{porta} (socket efemero)")
                    except Exception as e:
                        log(f"TX XP0001 {bc}: {e}")
                next_tx = now + 1.5
            try:
                data, addr = s.recvfrom(1024)
                if addr[0] in meus_ips:
                    continue
                log(f"RX XP0001 {addr[0]}: {data[:40].hex()}")
                result = parser(data, addr)
                if result:
                    with lock:
                        if result['ip'] not in encontradas:
                            encontradas[result['ip']] = result
                            on_msg(f"[ACHEI] {result['proto']}  {result['ip']}  MAC:{result['mac']}")
                            log(f"FOUND {result['proto']} {result['ip']} MAC={result['mac']}")
            except socket.timeout:
                pass
            except Exception as e:
                log(f"RX XP0001: {e}")
        s.close()

    # Existing XP0001/Tanca/Epson discovery paths remain intact.
    others = [p for p in PROTOCOLOS if p['id'] not in ('XP0001', 'CONTROLID')]
    for proto in others:
        threading.Thread(target=ouvir, args=(proto,), daemon=True).start()
    xp_thread = threading.Thread(target=xp0001_worker, daemon=True)
    xp_thread.start()

    def bematech_worker():
        found={}
        sock=None
        try:
            sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
            disable_udp_connreset(sock)
            sock.bind(("",PROTO_BEMATECH["local_port"]))
            sock.settimeout(0.3)
        except Exception as e:
            on_msg(f"[ERRO] Bematech UDP/{PROTO_BEMATECH['local_port']}: {e}")
            log(f"Bematech listener bind: {e}")
            if sock:
                try:sock.close()
                except Exception:pass
            return
        on_msg("[OK] Bematech listener UDP:5001")
        deadline=time.time()+timeout
        next_tx=0.0
        rebind_feito=[False]
        while time.time()<deadline:
            if time.time()>=next_tx:
                for destination in list(dict.fromkeys(["255.255.255.255"]+get_broadcasts())):
                    try:
                        # Match captured traffic: source UDP/5001 -> broadcast UDP/1460.
                        sock.sendto(b"MP4200FIND",(destination,PROTO_BEMATECH['udp_port']))
                        log(f"TX MP4200FIND 5001 -> {destination}:1460")
                    except Exception as e:
                        if getattr(e, "winerror", None) == 10013 and not rebind_feito[0]:
                            rebind_feito[0] = True
                            try: sock.close()
                            except Exception: pass
                            novo = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                            novo.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                            novo.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                            disable_udp_connreset(novo)
                            novo.bind(("", 0))
                            novo.settimeout(0.3)
                            sock = novo
                            on_msg("[AVISO] Bematech: porta 5001 recusada, usando efemera")
                        else:
                            log(f"Bematech FIND {destination}: {e}")
                next_tx=time.time()+1.3
            try:
                data,addr=sock.recvfrom(1024)
                if addr[0] in meus_ips:continue
                result=parse_bematech_found(data,addr)
                if result:
                    key=result.get("device_id") or result["ip"]
                    with lock:
                        if key not in encontradas:
                            encontradas[key]=result
                            found[key]=result
                            on_msg(f"[ACHEI] BEMATECH MP-4200 {result['ip']} ID:{result['device_id']}")
                            log(f"FOUND MP4200 {result['ip']} ID={result['device_id']}")
                else:
                    log(f"RX Bematech unmatched {addr[0]}:{addr[1]} {data[:80].hex()}")
            except socket.timeout:pass
            except Exception as e:log(f"RX Bematech: {e}")
        sock.close()

    bematech_thread=threading.Thread(target=bematech_worker,daemon=True)
    bematech_thread.start()

    def controlid_worker():
        proto = PROTO_CONTROLID
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.settimeout(0.3)
        except Exception as e:
            on_msg(f"[ERRO] Control iD UDP: {e}"); log(f"Control iD socket: {e}"); return
        on_msg("[OK] Control iD socket efemero -> UDP:1895")
        deadline = time.time() + timeout
        next_tx = 0.0
        while time.time() < deadline:
            if time.time() >= next_tx:
                for bc in get_broadcasts():
                    try:
                        sock.sendto(proto['find'], (bc, proto['udp_port']))
                        log(f"TX CONTROLID -> {bc}:1895 ControliD?")
                    except Exception as e: log(f"TX CONTROLID {bc}: {e}")
                next_tx = time.time() + 1.5
            try:
                data, addr = sock.recvfrom(4096)
                if addr[0] in meus_ips: continue
                if data.strip() == b"OK":
                    log(f"RX CONTROLID OK de {addr[0]}"); continue
                result = PARSERS['CONTROLID'](data, addr)
                if result:
                    key = result.get('serial_number') or result.get('mac') or result['ip']
                    with lock:
                        if key not in encontradas:
                            encontradas[key] = result
                            on_msg(f"[ACHEI] CONTROLID {result['ip']} MAC:{result['mac']} SN:{result.get('serial_number','')}")
                            log(f"FOUND CONTROLID {result['ip']} SN={result.get('serial_number','')}")
                else:
                    log(f"RX CONTROLID desconhecido {addr[0]}: {data[:80].hex()}")
            except socket.timeout: pass
            except Exception as e: log(f"RX CONTROLID: {e}")
        sock.close()

    cid_thread = threading.Thread(target=controlid_worker, daemon=True)
    cid_thread.start()
    time.sleep(0.3)

    def enviar_outros():
        for proto in others:
            for bc in get_broadcasts():
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                    s.settimeout(2)
                    s.sendto(proto['find'], (bc, proto['udp_port']))
                    s.close()
                    log(f"TX {proto['id']} -> {bc}:{proto['udp_port']}")
                except Exception as e:
                    log(f"TX erro {proto['id']} {bc}: {e}")

    for attempt in range(3):
        enviar_outros()
        if attempt < 2:
            time.sleep(1.5)
    remaining = timeout - 3.0
    if remaining > 0:
        time.sleep(remaining)
    xp_thread.join(timeout=0.5)
    stop.set()
    return list(encontradas.values())

def arp_scan(subnet, timeout=TIMEOUT):
    """Scan a subnet using per-request sockets that also receive replies.

    POS-80 ETL shows XP0001FOUND goes to the ephemeral source port of FIND.
    Therefore each probe keeps its UDP socket open to receive the response.
    The working broadcast discovery function is deliberately unchanged.
    """
    try:
        net = ipaddress.IPv4Network(subnet, strict=False)
    except Exception:
        return []

    hosts = list(net.hosts())
    if not hosts:
        return []

    encontradas = {}
    lock = threading.Lock()
    meus_ips = set(get_all_ips())
    total = len(hosts)
    bar_len = 36
    protocols = list(PROTOCOLOS)

    bematech_stop=threading.Event()
    def bematech_broadcast_listener():
        sock=None
        try:
            sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
            disable_udp_connreset(sock)
            sock.bind(("",PROTO_BEMATECH["local_port"]))
            sock.settimeout(0.25)
        except Exception as e:
            log(f"ARP Bematech bind UDP/{PROTO_BEMATECH['local_port']}: {e}")
            if sock:
                try:sock.close()
                except Exception:pass
            return
        destinations=[str(net.broadcast_address),"255.255.255.255"]
        # Include interface broadcasts that match this selected subnet.
        for local_ip in get_all_ips():
            try:
                candidate=ipaddress.IPv4Network(f"{local_ip}/{net.prefixlen}",strict=False)
                if candidate.network_address==net.network_address:
                    destinations.append(str(candidate.broadcast_address))
            except Exception:pass
        destinations=list(dict.fromkeys(destinations))
        deadline=time.time()+max(float(timeout),5.0)
        next_send=0.0
        while not bematech_stop.is_set() and time.time()<deadline:
            if time.time()>=next_send:
                for destination in destinations:
                    try:
                        sock.sendto(b"MP4200FIND",(destination,PROTO_BEMATECH["udp_port"]))
                        log(f"ARP MP4200FIND source=5001 -> {destination}:1460")
                    except Exception as e:
                        log(f"ARP Bematech TX {destination}: {e}")
                next_send=time.time()+1.0
            try:
                data,addr=sock.recvfrom(1024)
            except socket.timeout:
                continue
            except Exception as e:
                log(f"ARP Bematech RX: {e}");continue
            if addr[0] in meus_ips:continue
            result=parse_bematech_found(data,addr)
            if result:
                key="BEMATECH:"+(result.get("device_id") or result["ip"])
                with lock:
                    if key not in encontradas:
                        encontradas[key]=result
                        log(f"ARP FOUND BEMATECH_MP4200 {result['ip']} ID={result['device_id']} reply={addr[0]}:{addr[1]}")
            else:
                log(f"ARP Bematech nonmatch {addr[0]}:{addr[1]} {data[:64].hex()}")
        sock.close()

    bematech_thread=threading.Thread(target=bematech_broadcast_listener,daemon=True)
    bematech_thread.start()
    time.sleep(0.15)

    def probe_host(ip_str):
        """Send each protocol request and listen on the same source socket."""
        for proto in protocols:
            sock = None
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                disable_udp_connreset(sock)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.settimeout(0.45)
                sock.sendto(proto['find'], (ip_str, proto['udp_port']))
                # Keep this same socket open: device replies target its ephemeral port.
                parser = PARSERS[proto['id']]
                deadline = time.time() + 0.45
                while time.time() < deadline:
                    try:
                        data, addr = sock.recvfrom(1024)
                    except socket.timeout:
                        break
                    if addr[0] in meus_ips:
                        continue
                    result = parser(data, addr)
                    if result:
                        with lock:
                            if result['ip'] not in encontradas:
                                encontradas[result['ip']] = result
                                log(f"ARP FOUND {result['proto']} {result['ip']} MAC={result['mac']}")
            except Exception as e:
                log(f"ARP probe {proto['id']} {ip_str}: {e}")
            finally:
                if sock is not None:
                    try:
                        sock.close()
                    except Exception:
                        pass

        # Generic printer identification: only test standard printing services,
        # do not send print data or alter configuration. Open ports are candidates,
        # not proof of printer identity.
        open_print_ports=[]
        for tcp_port in (9100, 515, 631):
            conn=None
            try:
                conn=socket.create_connection((ip_str,tcp_port),timeout=0.22)
                open_print_ports.append(tcp_port)
            except (OSError,TimeoutError,ConnectionError):
                pass
            except Exception as e:
                log(f"Generic TCP probe {ip_str}:{tcp_port}: {e}")
            finally:
                if conn is not None:
                    try: conn.close()
                    except Exception: pass
        if open_print_ports:
            with lock:
                existing=next((item for item in encontradas.values() if item.get("ip")==ip_str),None)
                if existing is not None:
                    existing["open_print_ports"]=sorted(set(existing.get("open_print_ports",[])+open_print_ports))
                    log(f"Generic print ports {ip_str}: {open_print_ports} (merged with {existing.get('proto')})")
                else:
                    candidate=dict(mac="N/A",ip=ip_str,mask="N/A",gw="N/A",
                                   port=open_print_ports[0],open_print_ports=open_print_ports,
                                   proto="GENERIC_TCP",nome="Possivel impressora (servico TCP aberto)",cor="Y")
                    encontradas["GENERIC_TCP:"+ip_str]=candidate
                    log(f"Possible printer {ip_str}: open TCP print ports {open_print_ports}")

    # Bound concurrency to avoid hundreds of simultaneous sockets.
    workers = 48
    next_index = [0]
    index_lock = threading.Lock()

    def worker():
        while True:
            with index_lock:
                if next_index[0] >= total:
                    return
                idx = next_index[0]
                next_index[0] += 1
            probe_host(str(hosts[idx]))

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(min(workers, total))]
    for thread in threads:
        thread.start()

    # Progress display while workers probe addresses.
    while any(thread.is_alive() for thread in threads):
        with index_lock:
            done_count = min(next_index[0], total)
        filled = int(bar_len * done_count / total)
        bar = "=" * filled + "-" * (bar_len - filled)
        print(f"\r  [{bar}] {done_count}/{total} | {len(encontradas)} achada(s)  ",
              end="", flush=True)
        time.sleep(0.15)
    for thread in threads:
        thread.join()
    print(f"\r  {'':70}", end="")

    bematech_stop.set()
    bematech_thread.join(timeout=1.0)
    return list(encontradas.values())

def teste_direto_ip(ip_alvo, on_msg=None):
    if on_msg is None: on_msg = print
    encontradas = {}; meus_ips = set(get_all_ips())

    def testar(proto):
        porta  = proto["udp_port"]
        parser = PARSERS[proto["id"]]
        on_msg(f"\n  [{proto['id']}] porta {porta}")
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", porta)); s.settimeout(2.0)
        except Exception as e:
            on_msg(f"  ERRO bind :{porta} — {e}"); return

        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sender.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for dst in [ip_alvo] + get_broadcasts():
            try:
                sender.sendto(proto["find"], (dst, porta))
                on_msg(f"  TX -> {dst}:{porta}")
            except Exception as e: on_msg(f"  TX erro {dst}: {e}")
        sender.close()

        fim = time.time() + 2.5; got = False
        while time.time() < fim:
            try:
                data, addr = s.recvfrom(1024)
                if addr[0] in meus_ips: continue
                got = True
                on_msg(f"  RX {addr[0]}: {data[:24].hex()}")
                try: on_msg(f"         {data[:24].decode('latin-1')!r}")
                except: pass
                r = parser(data, addr)
                if r:
                    on_msg(f"  [ACHEI] IP={r['ip']} MAC={r['mac']}")
                    encontradas[r["ip"]] = r
            except socket.timeout: pass
        if not got: on_msg(f"  SEM RESPOSTA em :{porta}")
        s.close()

    for p in PROTOCOLOS: testar(p)
    return list(encontradas.values())

# ─── CONFIGURACAO ─────────────────────────────────────────────────────────────
def _build_xp_save_payload(mac_text, ip, mask, gw, port):
    """Build the exact XP0001SAVE layout observed in a.etl and aaa.etl."""
    mac = bytes(int(part, 16) for part in mac_text.split(":"))
    if len(mac) != 6:
        raise ValueError("MAC deve conter 6 bytes")
    # 33-byte capture layout: command, NUL, first 5 MAC bytes,
    # marker 0x6D + space, IP/mask/gateway, LE port, trailing NUL.
    return (b"XP0001SAVE\x00" + mac[:5] + bytes((0x6D, 0x20))
            + ip_b(ip) + ip_b(mask) + ip_b(gw)
            + struct.pack("<H", int(port)) + b"\x00")

def buscar_xp_por_mac(mac, timeout=5.0):
    """Repeat XP0001 FIND and return the matching printer by its 5-byte ID prefix."""
    wanted = [x.upper() for x in mac.split(":")[:5]]
    sock = None
    found = {}
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        disable_udp_connreset(sock)
        sock.settimeout(0.25)
        deadline = time.time() + timeout
        next_find = 0.0
        broadcasts = get_broadcasts()
        local_ips = set(get_all_ips())
        while time.time() < deadline:
            if time.time() >= next_find:
                for bc in broadcasts:
                    sock.sendto(PROTO_XP["find"], (bc, PROTO_XP["udp_port"]))
                    log(f"XP0001FIND recheck -> {bc}:9000")
                next_find = time.time() + 1.0
            try:
                data, addr = sock.recvfrom(1024)
            except socket.timeout:
                continue
            if addr[0] in local_ips:
                continue
            result = parse_xp(data, addr)
            if result and result["mac"].upper().split(":")[:5] == wanted:
                found[result["ip"]] = result
                log(f"XP0001 recheck found MAC={result['mac']} IP={result['ip']}")
        return list(found.values())
    except Exception as e:
        log(f"XP0001 recheck error: {e}")
        return list(found.values())
    finally:
        if sock is not None:
            sock.close()

def perguntar_busca_novamente_xp(printer, novo_ip):
    """Offer an explicit post-save rediscovery and compare the observed IP."""
    while True:
        choice = input("  Buscar novamente para verificar? (S/n): ").strip().lower()
        if choice in ("n", "nao", "não", "no"):
            return
        if choice in ("", "s", "sim", "y", "yes"):
            break
        print("  Responda S ou N.")
    print("  Aguarde a impressora aplicar a configuracao; iniciando busca XP0001...")
    matches = buscar_xp_por_mac(printer["mac"], timeout=6.0)
    if not matches:
        print(f"  {C['Y']}Nao recebi resposta da impressora durante a busca.{C['R']}")
        print("  Isso nao confirma se a configuracao foi aplicada; confira o thermal_log.txt.")
        return
    for result in matches:
        if result["ip"] == novo_ip:
            print(f"  {C['V']}Confirmado: a impressora respondeu em {result['ip']}.{C['R']}")
            return
    observed = ", ".join(x["ip"] for x in matches)
    print(f"  {C['Y']}A impressora respondeu, mas ainda aparece em: {observed}.{C['R']}")
    print(f"  IP esperado: {novo_ip}. Isso pode indicar que a mudanca ainda nao foi aplicada.")

def _build_xp_save_payload_mac6(mac_text, ip, mask, gw, port):
    """Variante com o MAC completo (6 bytes) + 0x20, para isolar por identificador."""
    mac = bytes(int(part, 16) for part in mac_text.split(":"))
    if len(mac) != 6:
        raise ValueError("MAC deve conter 6 bytes")
    return (b"XP0001SAVE\x00" + mac + b"\x20"
            + ip_b(ip) + ip_b(mask) + ip_b(gw)
            + struct.pack("<H", int(port)) + b"\x00")


def _xp_envia(p, packet, ip, destinos, rotulo):
    """Envia o SAVE para os destinos dados e confirma pelo prefixo de 5 bytes do MAC."""
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        disable_udp_connreset(sock)
        sock.settimeout(0.25)
        for attempt in range(3):
            for destino in destinos:
                sock.sendto(packet, (destino, PROTO_XP["udp_port"]))
            log(f"XP0001SAVE[{attempt+1}/3] {rotulo} -> {','.join(destinos)}:9000 payload={packet.hex()}")
            if attempt < 2:
                time.sleep(0.35)
        consulta = [c for c in dict.fromkeys(list(destinos) + [ip] + get_broadcasts()) if c]
        deadline = time.time() + 4.0
        next_find = 0.0
        wanted_mac_prefix = p["mac"].upper().split(":")[:5]
        while time.time() < deadline:
            if time.time() >= next_find:
                for destino in consulta:
                    try:
                        sock.sendto(PROTO_XP["find"], (destino, PROTO_XP["udp_port"]))
                    except Exception:
                        pass
                log(f"XP0001FIND verification {rotulo} -> {','.join(consulta)}:9000")
                next_find = time.time() + 0.8
            try:
                data, addr = sock.recvfrom(1024)
            except socket.timeout:
                continue
            if addr[0] in set(get_all_ips()):
                continue
            result = parse_xp(data, addr)
            if not result:
                log(f"XP0001 verification: unknown RX {addr[0]} {data[:40].hex()}")
                continue
            if result["mac"].upper().split(":")[:5] != wanted_mac_prefix:
                continue
            log(f"XP0001 verification MAC={result['mac']} IP={result['ip']}")
            if result["ip"] == ip:
                return True
            log(f"XP0001 config not confirmed: wanted {ip}, got {result['ip']}")
        return False
    except Exception as e:
        log(f"XP0001 config error ({rotulo}): {e}")
        return False
    finally:
        if sock is not None:
            sock.close()


def cfg_xp(p, ip, mask, gw, port):
    """Grava UMA impressora, identificada pelo proprio MAC.

    1a tentativa: MAC completo (6 bytes) + 0x20, em broadcast.
    2a tentativa: layout antigo (5 bytes + 6D 20), em broadcast - garantia de que
    nao fica pior que a versao que funcionava.
    """
    for rotulo, montar in (("MAC completo", _build_xp_save_payload_mac6),
                           ("5 bytes + 6D", _build_xp_save_payload)):
        try:
            packet = montar(p["mac"], ip, mask, gw, port)
        except Exception as e:
            log(f"XP0001 config MAC invalido ({e}); nada enviado")
            return False
        log(f"XP0001 identificador: {rotulo} ({p['mac']})")
        if _xp_envia(p, packet, ip, ["255.255.255.255"], "broadcast"):
            return True
        log(f"XP0001 sem confirmacao com {rotulo}")
    return False


def _elgin_i9_command(command, key=None, value=None):
    """Build exact i9 parameter command bytes observed in the Ethernet capture."""
    prefix = bytes.fromhex("1b1c2620563120")
    crlf = bytes((13, 10))
    if command == "getkey":
        if key not in ("d", "f", "e", "g", "q") or value is None:
            raise ValueError("Chave ou tamanho getkey invalido")
        return prefix + b"getkey" + crlf + bytes((1,)) + key.encode("ascii") + bytes((0, int(value)))
    if command == "setkey":
        if key not in ("d", "f", "e", "g") or value is None:
            raise ValueError("Chave setkey invalida")
        raw = bytes(value)
        return prefix + b"setkey" + crlf + bytes((1,)) + key.encode("ascii") + bytes((0, len(raw))) + raw
    if command == "do" and value in ("unlock_para", "save_param_zone"):
        return prefix + b'do "' + value.encode("ascii") + b'"' + crlf
    raise ValueError("Comando i9 nao permitido")

def _elgin_i9_recv_exact(sock, count, timeout=2.0):
    sock.settimeout(timeout)
    chunks=[]
    remaining=int(count)
    while remaining:
        chunk=sock.recv(remaining)
        if not chunk: break
        chunks.append(chunk)
        remaining-=len(chunk)
    result=b"".join(chunks)
    if len(result)!=count:
        raise TimeoutError(f"Resposta curta: esperado {count} bytes, recebido {len(result)}")
    return result

def descobrir_elgin_i9(subnet, timeout_per_host=0.30, workers=48):
    """Search a selected subnet for Elgin i9 TCP/9100 and identify via getkey q."""
    try: network = ipaddress.IPv4Network(subnet, strict=False)
    except Exception: return []
    hosts=list(network.hosts())
    if not hosts:return []
    results={}; result_lock=threading.Lock(); index_lock=threading.Lock(); next_host=[0]
    total=len(hosts)
    def probe(ip):
        sock=None
        try:
            sock=socket.create_connection((ip,9100),timeout=timeout_per_host)
            sock.settimeout(timeout_per_host)
            mac_raw=_elgin_i9_getkey(sock,"q",8)
            if not any(mac_raw[:6]):return
            mac=":".join(f"{b:02X}" for b in mac_raw[:6])
            dhcp=_elgin_i9_getkey(sock,"d",1)
            mask_raw=_elgin_i9_getkey(sock,"f",4)
            ip_raw=_elgin_i9_getkey(sock,"e",4)
            gw_raw=_elgin_i9_getkey(sock,"g",4)
            configured_ip=".".join(map(str,ip_raw))
            result=dict(mac=mac,ip=configured_ip,endpoint_ip=ip,
                        mask=".".join(map(str,mask_raw)),gw=".".join(map(str,gw_raw)),
                        port=9100,proto="ELGIN_I9",nome=PROTO_ELGIN_I9["nome"],
                        cor=PROTO_ELGIN_I9["cor"],dhcp=dhcp not in (bytes((0,)),bytes(4)),
                        serial_number="",dns="8.8.8.8")
            with result_lock:results[mac]=result
            log(f"ELGIN_I9 found endpoint={ip}:9100 MAC={mac} configured_ip={result['ip']}")
        except (OSError,TimeoutError,ConnectionError):pass
        except Exception as e:log(f"i9 probe {ip}: {e}")
        finally:
            if sock:
                try:sock.close()
                except Exception:pass
    def worker():
        while True:
            with index_lock:
                if next_host[0]>=total:return
                idx=next_host[0];next_host[0]+=1
            probe(str(hosts[idx]))
    threads=[threading.Thread(target=worker,daemon=True) for _ in range(min(int(workers),total))]
    for t in threads:t.start()
    barlen=36
    while any(t.is_alive() for t in threads):
        with index_lock:done=min(next_host[0],total)
        fill=int(barlen*done/total);bar="="*fill+"-"*(barlen-fill)
        print(f"\r  [{bar}] {done}/{total} IPs | {len(results)} i9  ",end="",flush=True)
        time.sleep(0.12)
    for t in threads:t.join()
    print(f"\r  {'':72}",end="")
    return list(results.values())

def _elgin_i9_getkey(sock, key, size):
    sock.sendall(_elgin_i9_command("getkey", key, size))
    data=_elgin_i9_recv_exact(sock,size)
    log(f"i9 getkey {key}: {data.hex()}")
    return data

def _elgin_i9_setkey(sock, key, value):
    sock.sendall(_elgin_i9_command("setkey", key, value))
    ack=_elgin_i9_recv_exact(sock,3)
    expected=key.encode("ascii")+bytes((0,0))
    if ack!=expected:
        raise RuntimeError(f"ACK setkey {key} inesperado: {ack.hex()}")
    log(f"i9 setkey {key} ACK {ack.hex()}")

def cfg_elgin_i9(printer, ip, mask, gw, port):
    """Configure the Elgin i9 using captured TCP/9100 setkey commands."""
    if int(port) != 9100:
        log(f"i9: porta solicitada {port}; o canal de configuracao observado e TCP/9100")
    try:
        mask_bytes=ip_b(mask); ip_bytes=ip_b(ip); gw_bytes=ip_b(gw)
    except Exception as e:
        log(f"i9 parametros de rede invalidos: {e}"); return False
    sock=None
    try:
        endpoint_ip=printer.get("endpoint_ip") or printer["ip"]
        sock=socket.create_connection((endpoint_ip,9100),timeout=4.0)
        log(f"Elgin i9 config: conectando ao endpoint que respondeu {endpoint_ip}:9100; IP configurado informado={printer['ip']}")
        current={k:_elgin_i9_getkey(sock,k,n) for k,n in (("d",1),("f",4),("e",4),("g",4),("q",8))}
        log(f"i9 valores atuais d/f/e/g/q={[current[k].hex() for k in ('d','f','e','g','q')]}")
        sock.sendall(_elgin_i9_command("do",value="unlock_para"))
        # Captured vendor sequence: DHCP off, subnet, IP, gateway.
        for key,value in (("d",bytes(4)),("f",mask_bytes),("e",ip_bytes),("g",gw_bytes)):
            _elgin_i9_setkey(sock,key,value)
        sock.sendall(_elgin_i9_command("do",value="save_param_zone"))
        ack=_elgin_i9_recv_exact(sock,1)
        if ack!=bytes((0,)):
            raise RuntimeError(f"ACK save inesperado: {ack.hex()}")
        log(f"i9 save_param_zone ACK {ack.hex()}")
    except Exception as e:
        log(f"Elgin i9 TCP config error {printer.get('ip')}: {e}")
        return False
    finally:
        if sock is not None:
            try:sock.close()
            except Exception:pass
    # Verify by reconnecting at requested IP and reading back the captured keys.
    deadline=time.time()+20.0
    expected={"d":bytes((0,)),"f":mask_bytes,"e":ip_bytes,"g":gw_bytes}
    last_error="sem resposta"
    while time.time()<deadline:
        verify=None
        try:
            verify=socket.create_connection((ip,9100),timeout=2.0)
            got={k:_elgin_i9_getkey(verify,k,n) for k,n in (("d",1),("f",4),("e",4),("g",4))}
            if got==expected:
                log(f"Elgin i9 verificado em {ip}")
                return True
            last_error=f"valores lidos diferentes: {[got[k].hex() for k in ('d','f','e','g')] }"
            log(f"Elgin i9 verify mismatch {ip}: {last_error}")
        except Exception as e:
            last_error=str(e)
            log(f"Elgin i9 aguardando reconexao {ip}: {e}")
        finally:
            if verify is not None:
                try:verify.close()
                except Exception:pass
        time.sleep(1.0)
    log(f"Elgin i9 verificacao falhou em {ip}: {last_error}")
    return False

def cfg_tanca(p, ip, mask, gw, port):
    try:    mac = bytes(int(x,16) for x in p["mac"].split(":"))
    except: mac = b"\x00"*6
    pkt = b"RTSET"+ip_b(ip)+ip_b(mask)+ip_b(gw)+struct.pack(">H",port)+mac
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(TCP_TMO); s.connect((p["ip"], PROTO_TANCA["tcp_port"]))
        s.sendall(pkt); log(f"RTSET TCP -> {p['ip']}")
        try:
            resp=s.recv(256); s.close()
            rs=resp.decode("latin-1",errors="replace").lower()
            if "success" in rs: return True
            if "fail"    in rs: return False
            return len(resp) > 0
        except socket.timeout: s.close(); return True
    except Exception as e: log(f"RTSET TCP ({e}), UDP fallback")
    for bc in get_broadcasts():
        try:
            s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.settimeout(TCP_TMO); s.sendto(pkt,(bc,PROTO_TANCA["udp_port"])); s.close()
        except Exception: pass
    return True

def cfg_epson(p, ip, mask, gw, port):
    import http.client
    ip_at=p["ip"]; body=f"IP_ADDR={ip}&SUBNET={mask}&DEFAULT_GW={gw}&PORT={port}".encode()
    for ep in ["/cgi-bin/eaipconf.cgi","/cgi-bin/ipconf.cgi",
               "/cgi-bin/netconf.cgi","/PRESENTATION/ADVANCED/IPV4/SET"]:
        try:
            conn=http.client.HTTPConnection(ip_at,80,timeout=TCP_TMO)
            conn.request("POST",ep,body,{"Content-Type":"application/x-www-form-urlencoded",
                                          "Content-Length":str(len(body))})
            resp=conn.getresponse(); txt=resp.read().decode("latin-1",errors="replace").lower()
            conn.close()
            if resp.status in (200,302) and ("success" in txt or resp.status==302): return True
        except Exception as e: log(f"Epson {ep}: {e}")
    print(f"\n  {C['Y']}Acesse: http://{ip_at}/ -> TCP/IP -> Configurar{C['R']}")
    try:
        if os.name=="nt": subprocess.Popen(["start","",f"http://{ip_at}/"],shell=True)
        else:              subprocess.Popen(["xdg-open",f"http://{ip_at}/"])
    except Exception: pass
    return True

def cfg_controlid(printer, ip, mask, gw, port):
    """Send captured Control iD CID-set_network JSON over UDP/1895."""
    body = {
        "MAC": None,
        "eth_config": {"DHCP": False, "IP": ip, "default_gateway": gw,
                       "mask": mask, "port": int(port),
                       "DNS": printer.get("dns") or "8.8.8.8"},
        "fw_version": None, "product": None,
        "serial_number": printer.get("serial_number") or "",
        "wifi_config": None,
    }
    packet = b"CID-set_network:" + json.dumps(body, separators=(",", ":")).encode("utf-8")
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(0.7)
        bcasts = get_broadcasts()
        # Send directly to the selected printer as well as the captured broadcasts.
        destinations = list(dict.fromkeys([printer.get("ip", "")] + bcasts))
        destinations = [d for d in destinations if d]
        for _ in range(3):
            for destination in destinations:
                sock.sendto(packet, (destination, PROTO_CONTROLID["udp_port"]))
                log(f"TX CONTROLID set_network -> {destination}:1895 {packet.decode('utf-8')}")
            deadline = time.time() + 0.7
            while time.time() < deadline:
                try: data, addr = sock.recvfrom(4096)
                except socket.timeout: break
                if data.strip() == b"OK":
                    log(f"RX CONTROLID OK de {addr[0]}"); return True
                try:
                    response = json.loads(data.decode("utf-8"))
                    if response.get("serial_number") == body["serial_number"] and body["serial_number"]:
                        log(f"RX CONTROLID JSON de {addr[0]}"); return True
                except Exception: pass
        log("Control iD set_network: sem ACK OK recebido")
        return False
    except Exception as e:
        log(f"Control iD set_network erro: {e}"); return False
    finally:
        if sock is not None: sock.close()

def descobrir_bematech(timeout=6.0):
    """MP-4200 discovery: bind UDP/5001, send FIND to broadcast UDP/1460."""
    found={}
    sock=None
    try:
        sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
        disable_udp_connreset(sock)
        sock.bind(("",PROTO_BEMATECH["local_port"]))
        sock.settimeout(0.25)
    except Exception as e:
        log(f"Bematech bind UDP/{PROTO_BEMATECH['local_port']}: {e}")
        print(f"  {C['E']}Nao foi possivel abrir UDP {PROTO_BEMATECH['local_port']}: {e}{C['R']}")
        if sock:
            try:sock.close()
            except Exception:pass
        return []
    broadcasts=get_broadcasts()
    local=set(get_all_ips())
    deadline=time.time()+timeout
    next_send=0.0
    while time.time()<deadline:
        if time.time()>=next_send:
            # Capture shows request source port 5001 and destination broadcast port 1460.
            for destination in list(dict.fromkeys(["255.255.255.255"]+broadcasts)):
                try:
                    sock.sendto(b"MP4200FIND",(destination,PROTO_BEMATECH["udp_port"]))
                    log(f"TX MP4200FIND {destination}:1460 source=5001")
                except Exception as e:log(f"TX Bematech {destination}: {e}")
            next_send=time.time()+1.2
        try:
            data,addr=sock.recvfrom(1024)
            if addr[0] in local:continue
            result=parse_bematech_found(data,addr)
            if result:
                found[result["device_id"]]=result
                log(f"FOUND MP4200 id={result['device_id']} IP={result['ip']} MAC-L2 unavailable to UDP socket")
            else:
                log(f"RX Bematech nonmatch {addr[0]}:{addr[1]} {data[:64].hex()}")
        except socket.timeout:pass
        except Exception as e:log(f"RX Bematech: {e}")
    sock.close()
    return list(found.values())

def _build_bematech_save_packet(device_id, ip, mask, gw, port):
    """Build the 34-byte MP4200SAVE packet from the successful pcapng sample."""
    token = bytes.fromhex(device_id)
    if len(token) != 5:
        raise ValueError("ID do dispositivo deve ter 5 bytes")
    fields = bytes((0,)) + token + bytes((0x0F, 0))
    fields += ip_b(ip) + ip_b(mask) + ip_b(gw)
    fields += struct.pack(">H", int(port))
    # The provided successful packet ends with 00 00; preserve those bytes.
    fields += bytes((0, 0))
    packet = b"MP4200SAVE" + fields
    if len(packet) != 34:
        raise ValueError(f"Tamanho de pacote inesperado: {len(packet)} (esperado 34)")
    return packet

def cfg_bematech(p, ip, mask, gw, port):
    """Send exact 34-byte MP4200SAVE packet and verify with MP4200FIND."""
    try:
        packet = _build_bematech_save_packet(p["device_id"], ip, mask, gw, port)
    except Exception as e:
        log(f"MP4200 config packet: {e}")
        return False
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        disable_udp_connreset(sock)
        sock.bind(("", PROTO_BEMATECH["local_port"]))
        sock.settimeout(0.25)
        sock.sendto(packet, ("255.255.255.255", PROTO_BEMATECH["udp_port"]))
        log(f"TX MP4200SAVE -> 255.255.255.255:1460 id={p['device_id']} bytes={packet.hex()}")
        deadline = time.time() + 8.0
        next_find = 0.0
        local = set(get_all_ips())
        while time.time() < deadline:
            if time.time() >= next_find:
                sock.sendto(b"MP4200FIND", ("255.255.255.255", PROTO_BEMATECH["udp_port"]))
                log("MP4200FIND verify -> broadcast:1460")
                next_find = time.time() + 1.0
            try:
                data, addr = sock.recvfrom(1024)
            except socket.timeout:
                continue
            if addr[0] in local:
                continue
            result = parse_bematech_found(data, addr)
            if result and result["device_id"] == p["device_id"].upper():
                log(f"MP4200 verify id={result['device_id']} ip={result['ip']}")
                if result["ip"] == ip:
                    return True
        log(f"MP4200 SAVE sent but IP {ip} was not confirmed")
        return False
    except Exception as e:
        log(f"MP4200 config error: {e}")
        return False
    finally:
        if sock is not None:
            try: sock.close()
            except Exception: pass

CFG = {"XP0001":cfg_xp, "ELGIN_I9":cfg_elgin_i9, "BEMATECH_MP4200":cfg_bematech, "RTSEARCH":cfg_tanca, "EPSONP":cfg_epson,
       "CONTROLID":cfg_controlid}

# ─── UI ───────────────────────────────────────────────────────────────────────
def cls():  os.system("cls" if os.name=="nt" else "clear")
_PC_NETWORK_CACHE = None

def obter_detalhes_rede_pc():
    """Read adapter IPv4/mask/gateway for display only; never changes PC config."""
    global _PC_NETWORK_CACHE
    if _PC_NETWORK_CACHE is not None:
        return _PC_NETWORK_CACHE
    rows=[]
    if os.name == "nt":
        # Base64 only for adapter names prevents Windows local codepage decode errors.
        ps = r"""$ErrorActionPreference='SilentlyContinue'; Get-NetIPConfiguration | Where-Object {$_.IPv4Address -and $_.NetAdapter.Status -eq 'Up'} | ForEach-Object { $n=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]$_.InterfaceAlias)); $ip=$_.IPv4Address[0].IPAddress; $prefix=[int]$_.IPv4Address[0].PrefixLength; $gw=if ($_.IPv4DefaultGateway) {$_.IPv4DefaultGateway[0].NextHop} else {'-'}; Write-Output ($n+'|'+$ip+'|'+$prefix+'|'+$gw) }"""
        try:
            flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
            result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-Command",ps],capture_output=True,text=False,timeout=8,creationflags=flags)
            output=(result.stdout or b"").decode("utf-8",errors="replace")
            import base64
            for line in output.splitlines():
                parts=line.strip().split("|",3)
                if len(parts)!=4:continue
                try:
                    alias=base64.b64decode(parts[0]).decode("utf-8",errors="replace")
                    ip=parts[1];prefix=int(parts[2]);gateway=parts[3]
                    mask=str(ipaddress.IPv4Network("0.0.0.0/"+str(prefix)).netmask)
                    rows.append(dict(adapter=alias,ip=ip,mask=mask,gateway=gateway))
                except Exception:continue
        except Exception as e:
            log(f"Network info PowerShell read failed: {e}")
        if not rows:
            # Fallback to ipconfig.exe using the system code page.
            try:
                result=subprocess.run(["ipconfig"],capture_output=True,text=False,timeout=8,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                text=(result.stdout or b"").decode("mbcs",errors="replace")
                import re
                alias="Adaptador";ip=mask=gateway=None
                for line in text.splitlines()+[""]:
                    stripped=line.strip()
                    if stripped.endswith(":") and not any(k in stripped.lower() for k in ("gateway:","gateway padrão:","gateway padrao:")):
                        if ip:rows.append(dict(adapter=alias,ip=ip,mask=mask or "-",gateway=gateway or "-"))
                        alias=stripped.rstrip(":");ip=mask=gateway=None
                    if "IPv4" in stripped and ":" in stripped:
                        ip=stripped.rsplit(":",1)[1].strip().replace("(Preferred)","").strip()
                    elif ("Subnet Mask" in stripped or "Mascara de Sub-rede" in stripped or "Máscara de sub-rede" in stripped) and ":" in stripped:
                        mask=stripped.rsplit(":",1)[1].strip()
                    elif ("Default Gateway" in stripped or "Gateway Padrao" in stripped or "Gateway padrão" in stripped) and ":" in stripped:
                        value=stripped.rsplit(":",1)[1].strip()
                        if value:gateway=value
                if ip:rows.append(dict(adapter=alias,ip=ip,mask=mask or "-",gateway=gateway or "-"))
            except Exception as e:log(f"ipconfig fallback failed: {e}")
    if not rows:
        rows=[dict(adapter="IP local",ip=ip,mask="-",gateway="-") for ip in get_all_ips() if ip!="0.0.0.0"]
    _PC_NETWORK_CACHE=rows
    return rows

def header():
    print(f"{C['A']}{'='*78}{C['R']}")
    print(f"{C['C']}{C['B']}   ConectaPrint v{VERSION} - Impressoras Termicas{C['R']}")
    print(f"{C['D']}   Log: {LOG_FILE}{C['R']}")
    print(f"{C['A']}{'─'*78}{C['R']}")
    print(f"{C['B']}   REDE DO PC (somente leitura; o app nao altera estes dados){C['R']}")
    network_rows=obter_detalhes_rede_pc()
    if network_rows:
        for row in network_rows:
            print(f"   {row['adapter']} | IP: {row['ip']} | Mascara: {row['mask']} | Gateway: {row['gateway']}")
    else:
        print("   Nenhum adaptador IPv4 ativo detectado")
    print(f"{C['A']}{'='*78}{C['R']}\n")
def linha(): print(f"  {C['V']}{'─'*58}{C['R']}")

def pedir_ip(prompt, pad=""):
    while True:
        v = input(f"  {prompt} [{pad}]: ").strip()
        if v == "0": return None
        if not v: v = pad
        try:    ipaddress.IPv4Address(v); return v
        except: print(f"  {C['E']}IP invalido. (0=voltar){C['R']}")

def exibir_lista(lista):
    if not lista: print(f"\n  {C['Y']}Nenhuma impressora encontrada.{C['R']}\n"); return
    linha()
    for i, p in enumerate(lista, 1):
        cc = C.get(p["cor"], C["W"])
        print(f"  {C['B']}[{i}]{C['R']} {C['W']}{p['ip']:16s}{C['R']}  MAC:{C['D']}{p['mac']}{C['R']}")
        print(f"       Mask:{p['mask']}  GW:{p['gw']}  TCP:{p['port']}")
        print(f"       {cc}> {p['nome']}{C['R']}")
        if p.get("proto") == "GENERIC_TCP":
            print(f"       Portas TCP abertas: {', '.join(map(str,p.get('open_print_ports',[])))}")
        if p.get("proto") == "BEMATECH_MP4200":
            print(f"       Device ID:{p.get('device_id','')}")
        if p.get("proto") == "CONTROLID":
            print(f"       Serial:{p.get('serial_number','')} DHCP:{'ON' if p.get('dhcp') else 'OFF'}")
        linha()
    print()

def tela_resultado(lista):
    while True:
        cls(); header()
        print(f"  {C['B']}RESULTADO{C['R']} — {len(lista)} impressora(s)\n")
        exibir_lista(lista)
        print(f"  {C['D']}[0] Voltar{C['R']}\n")
        if not lista: input("  Enter..."); return
        sel = input(f"  [1-{len(lista)}] para configurar: ").strip()
        if sel == "0": return
        if sel.isdigit():
            idx = int(sel)-1
            if 0 <= idx < len(lista):
                if lista[idx].get("proto") == "GENERIC_TCP":
                    cls(); header()
                    item=lista[idx]
                    print(f"  {C['Y']}Possivel impressora em {item['ip']}{C['R']}\n")
                    print(f"  Portas de impressao abertas: {', '.join(map(str,item.get('open_print_ports',[])))}")
                    print("  Portas abertas sugerem um servico de impressao, mas nao identificam marca/protocolo.")
                    print("  Use o protocolo especifico do modelo antes de alterar qualquer configuracao.")
                    input(f"\n  {C['D']}Enter para voltar...{C['R']}")
                else:
                    tela_config(lista[idx])

def tela_config(printer):
    while True:
        cls(); header()
        cc = C.get(printer["cor"], C["W"])
        print(f"  {C['B']}CONFIGURAR{C['R']}\n")
        print(f"  IP atual  : {C['W']}{printer['ip']}{C['R']}")
        print(f"  Protocolo : {cc}{printer['nome']}{C['R']}")
        print(f"  MAC       : {C['D']}{printer['mac']}{C['R']}")
        if printer.get("proto") == "ELGIN_I9" and printer.get("endpoint_ip"):
            print(f"  Endpoint  : {printer['endpoint_ip']} (IP que respondeu na busca)")
        if printer.get("proto") == "BEMATECH_MP4200":
            print(f"  Device ID : {printer.get('device_id','')}")
        if printer.get("proto") == "CONTROLID":
            print(f"  Serial    : {printer.get('serial_number','')}")
            print(f"  DHCP      : {'ON' if printer.get('dhcp') else 'OFF'}")
        print()
        print(f"  {C['D']}(0 em qualquer campo = voltar){C['R']}\n")
        n_ip   = pedir_ip("Novo IP",   printer["ip"])
        if n_ip   is None: return
        n_mask = pedir_ip("Mascara",   printer["mask"])
        if n_mask is None: return
        n_gw   = pedir_ip("Gateway",   printer["gw"])
        if n_gw   is None: return
        pt = input(f"  Porta TCP [{printer['port']}] (0=voltar): ").strip()
        if pt == "0": return
        n_port = int(pt) if pt.isdigit() else printer["port"]

        cls(); header()
        print(f"  {C['Y']}CONFIRMAR{C['R']}\n")
        print(f"  IP atual : {printer['ip']}")
        print(f"  Novo IP  : {C['V']}{n_ip}{C['R']}")
        print(f"  Mascara  : {n_mask}  GW:{n_gw}  Porta:{n_port}\n")
        print(f"  {C['D']}[0] Cancelar{C['R']}\n")
        if input(f"  {C['B']}Aplicar? (S/n/0): {C['R']}").strip().lower() in ("0","n","nao","no"):
            return
        print(f"\n  Enviando...", end="", flush=True)
        fn = CFG.get(printer["proto"])
        ok = fn(printer, n_ip, n_mask, n_gw, n_port) if fn else False
        if ok:
            print(f"\r  {C['V']}OK! Configuracao enviada.{C['R']}             ")
            print(f"  {C['D']}Aguarde ~10s para reiniciar.{C['R']}")
            log(f"Config OK: {printer['ip']} -> {n_ip}")
        else:
            print(f"\r  {C['E']}Falha. Verifique a conexao.{C['R']}")
            log(f"Config FALHOU: {printer['ip']}")
        if printer.get("proto") == "XP0001" and ok:
            perguntar_busca_novamente_xp(printer, n_ip)
        input(f"\n  {C['D']}Enter...{C['R']}"); return

def tela_broadcast():
    cls(); header()
    print(f"  {C['B']}UDP BROADCAST{C['R']}\n")
    print(f"  IPs locais : {C['W']}{', '.join(get_all_ips())}{C['R']}")
    print(f"  Broadcasts : {C['W']}{', '.join(get_broadcasts())}{C['R']}\n")
    print(f"  Envia 3x em todas as interfaces, aguarda {int(TIMEOUT)}s.\n")
    print(f"  {C['D']}[0] Voltar{C['R']}\n")
    if input("  Enter=iniciar, 0=voltar: ").strip() == "0": return

    cls(); header()
    print(f"  {C['B']}BUSCANDO...{C['R']}\n")
    print(f"  {C['D']}{'─'*54}{C['R']}")

    msgs = []; mlock = threading.Lock()
    def on_msg(m):
        with mlock: msgs.append(m)

    resultado = []; done = threading.Event()
    def rodar():
        resultado.extend(descoberta_broadcast(TIMEOUT, on_msg)); done.set()
    threading.Thread(target=rodar, daemon=True).start()

    impressos = 0
    while not done.is_set():
        time.sleep(0.3)
        with mlock: novas = msgs[impressos:]; impressos = len(msgs)
        for m in novas:
            cor = C["V"] if "[ACHEI]" in m else (C["E"] if "[ERRO]" in m else C["D"])
            print(f"  {cor}{m}{C['R']}")
    with mlock: novas = msgs[impressos:]
    for m in novas:
        cor = C["V"] if "[ACHEI]" in m else (C["E"] if "[ERRO]" in m else C["D"])
        print(f"  {cor}{m}{C['R']}")
    print(f"\n  {C['D']}{'─'*54}{C['R']}")
    tela_resultado(resultado)

def tela_teste_ip():
    cls(); header()
    print(f"  {C['B']}TESTE DIRETO POR IP{C['R']}\n")
    print(f"  Envia os 3 payloads para o IP informado.")
    print(f"  Use quando ja sabe o IP da impressora.\n")
    print(f"  {C['D']}[0] Voltar{C['R']}\n")
    ip_alvo = pedir_ip("IP da impressora", "192.168.99.54")
    if ip_alvo is None: return

    cls(); header()
    print(f"  {C['B']}TESTANDO {ip_alvo}{C['R']}\n")
    print(f"  {C['D']}{'─'*54}{C['R']}")

    def on_msg(m):
        cor = C["V"] if "ACHEI" in m else (C["E"] if "ERRO" in m or "SEM" in m else C["D"])
        print(f"  {cor}{m}{C['R']}")

    resultado = []; done = threading.Event()
    def rodar():
        resultado.extend(teste_direto_ip(ip_alvo, on_msg)); done.set()
    threading.Thread(target=rodar, daemon=True).start()
    done.wait()

    print(f"\n  {C['D']}{'─'*54}{C['R']}")
    if resultado:
        tela_resultado(resultado)
    else:
        print(f"\n  {C['Y']}Nao respondeu. Possiveis causas:{C['R']}")
        print(f"  - Firewall bloqueando UDP 9000/3000/3289")
        print(f"  - Impressora desligada ou IP incorreto")
        print(f"  - Protocolo diferente dos suportados\n")
        op = input(f"  Configurar manualmente mesmo assim? (S/n): ").strip().lower()
        if op not in ("n","nao","no"):
            print(f"\n  {C['V']}[1]{C['R']} Elgin/HPRT/Generica (XP0001)")
            print(f"  {C['Y']}[2]{C['R']} Tanca TP-620        (RTSEARCH)")
            print(f"  {C['M']}[3]{C['R']} Epson TM            (EpsonNet)")
            print(f"  {C['D']}[0]{C['R']} Cancelar\n")
            op2 = input("  Protocolo [1]: ").strip()
            if op2 != "0":
                proto = {"2":PROTO_ELGIN_I9,"3":PROTO_TANCA,"4":PROTO_EPSON,"5":PROTO_CONTROLID}.get(op2, PROTO_XP)
                tela_config(dict(ip=ip_alvo, mac="00:00:00:00:00:00",
                                 mask="255.255.255.0",
                                 gw=".".join(ip_alvo.split(".")[:3])+".1",
                                 port=9100, proto=proto["id"],
                                 nome=proto["nome"], cor=proto["cor"]))
    input(f"\n  {C['D']}Enter para voltar...{C['R']}")

def descoberta_controlid(timeout=6.0, on_msg=None, target_ip=None):
    """Dedicated Control iD discovery using the captured UDP protocol."""
    if on_msg is None:
        on_msg = log
    found = {}
    local_ips = set(get_all_ips())
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        disable_udp_connreset(sock)
        disable_udp_connreset(sock)
        sock.bind(("", 0))
        sock.settimeout(0.3)
        local_port = sock.getsockname()[1]
        on_msg(f"[OK] Control iD socket local :{local_port} -> UDP:1895")
        broadcasts = get_broadcasts()
        destinations = []
        if target_ip:
            destinations.append(target_ip)
        destinations.extend(broadcasts)
        destinations = list(dict.fromkeys(destinations))
        deadline = time.time() + timeout
        next_tx = 0.0
        while time.time() < deadline:
            now = time.time()
            if now >= next_tx:
                for dst in destinations:
                    try:
                        sock.sendto(b"ControliD?", (dst, 1895))
                        on_msg(f"[TX] {dst}:1895")
                        log(f"TX CONTROLID -> {dst}:1895 ControliD? local={local_port}")
                    except Exception as e:
                        on_msg(f"[TX ERRO] {dst}: {e}")
                        log(f"TX CONTROLID {dst}: {e}")
                next_tx = now + 1.5
            try:
                data, addr = sock.recvfrom(4096)
                if addr[0] in local_ips:
                    continue
                on_msg(f"[RX] {addr[0]}:{addr[1]} {len(data)} bytes")
                log(f"RX CONTROLID {addr[0]}:{addr[1]} {data[:256].hex()}")
                if data.strip() == b"OK":
                    log(f"RX CONTROLID OK de {addr[0]}")
                    continue
                result = PARSERS["CONTROLID"](data, addr)
                if result:
                    key = result.get("serial_number") or result.get("mac") or result["ip"]
                    found[key] = result
                    on_msg(f"[ACHEI] Control iD {result['ip']} | MAC {result['mac']} | SN {result.get('serial_number','')}")
                    log(f"FOUND CONTROLID {result['ip']} SN={result.get('serial_number','')}")
                else:
                    on_msg(f"[RX NAO RECONHECIDO] {data[:80]!r}")
                    log(f"RX CONTROLID invalido de {addr[0]}: {data[:100].hex()}")
            except socket.timeout:
                pass
        if not found:
            on_msg("[SEM RESPOSTA] Nenhum JSON Control iD recebido na UDP/1895")
    finally:
        sock.close()
    return list(found.values())

# ─── TEMPORARY PC IP (secondary alias; original config is untouched) ─────────
TEMP_IP_STATE = os.path.join(os.path.expanduser("~"), ".thermalipconfig_temp_ip.json")

def _powershell(script, timeout=20):
    """Run PowerShell while tolerating Windows console code pages (e.g. CP1252)."""
    if os.name != "nt":
        raise RuntimeError("Este recurso requer Windows.")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True, text=False, timeout=timeout, creationflags=flags
    )
    stdout = (result.stdout or b"").decode("utf-8", errors="replace").strip()
    stderr = (result.stderr or b"").decode("utf-8", errors="replace").strip()
    if result.returncode != 0:
        raise RuntimeError(stderr or stdout or f"PowerShell retornou codigo {result.returncode}")
    return stdout

def listar_adaptadores_windows():
    # Emit only ASCII-safe JSON (base64 UTF-8 names) so Windows locale does not
    # break subprocess decoding. Properties are parsed explicitly below.
    script = r"""$ErrorActionPreference='Stop'; Get-NetAdapter -IncludeHidden | Where-Object {$_.Status -eq 'Up'} | ForEach-Object { $n=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]$_.Name)); $d=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]$_.InterfaceDescription)); Write-Output (([string]$_.ifIndex)+','+$n+','+$d) }"""
    raw = _powershell(script)
    result = []
    for line in raw.splitlines():
        parts = line.strip().split(",", 2)
        if len(parts) != 3:
            continue
        try:
            index = int(parts[0])
            name = __import__("base64").b64decode(parts[1]).decode("utf-8", errors="replace")
            desc = __import__("base64").b64decode(parts[2]).decode("utf-8", errors="replace")
            result.append({"ifIndex": index, "Name": name, "InterfaceDescription": desc})
        except Exception:
            continue
    return result

def adicionar_ip_temporario(if_index, temp_ip, prefix):
    # Inputs are already IPv4-validated and numeric; alias is not interpolated.
    script = (
        f"$ErrorActionPreference='Stop'; "
        f"New-NetIPAddress -InterfaceIndex {int(if_index)} "
        f"-IPAddress '{temp_ip}' -PrefixLength {int(prefix)} "
        f"-AddressFamily IPv4 -SkipAsSource $true | Out-Null; "
        f"Write-Output 'OK'"
    )
    return _powershell(script)

def remover_ip_temporario(if_index, temp_ip):
    script = (
        f"$ErrorActionPreference='Stop'; "
        f"$a=Get-NetIPAddress -InterfaceIndex {int(if_index)} -IPAddress '{temp_ip}' "
        f"-AddressFamily IPv4 -ErrorAction SilentlyContinue; "
        f"if ($a) {{$a | Remove-NetIPAddress -Confirm:$false -ErrorAction Stop}}; "
        f"Write-Output 'RESTORED'"
    )
    return _powershell(script)

def recuperar_ip_pendente():
    """On next start, remove a temporary alias left by an interrupted run."""
    if not os.path.isfile(TEMP_IP_STATE):
        return
    try:
        with open(TEMP_IP_STATE, "r", encoding="utf-8") as f:
            state = json.load(f)
        remover_ip_temporario(state["ifIndex"], state["ip"])
        os.remove(TEMP_IP_STATE)
        log(f"Recuperacao: removido IP temporario {state['ip']} do adaptador {state['ifIndex']}")
        print(f"  {C['Y']}IP temporario pendente {state['ip']} removido do adaptador.{C['R']}")
        time.sleep(1)
    except Exception as e:
        log(f"Falha recuperando IP temporario: {e}")
        print(f"  {C['E']}Nao consegui remover IP temporario automaticamente: {e}{C['R']}")
        input("  Pressione Enter para continuar...")

def tela_ip_temporario_controlid():
    """Temporarily add a secondary PC IP, configure/test Touch, then remove it."""
    if os.name != "nt":
        print("  Recurso disponivel somente no Windows.")
        input("  Enter para voltar...")
        return
    if not is_admin():
        print(f"  {C['E']}Execute o aplicativo como Administrador para alterar IPs.{C['R']}")
        input("  Enter para voltar...")
        return

    cls(); header()
    print(f"  {C['B']}ACESSO A OUTRA SUB-REDE (CONTROL iD){C['R']}\\n")
    print("  O app adiciona um IP secundario temporario ao PC.")
    print("  O IP atual do adaptador nao e removido nem substituido.")
    print("  Ao sair deste fluxo, o IP temporario e removido.\\n")
    print(f"  {C['D']}[0] Voltar\\n{C['R']}")
    printer_ip = input("  IP atual da Touch [10.6.0.223]: ").strip() or "10.6.0.223"
    if printer_ip == "0": return
    try:
        ipaddress.IPv4Address(printer_ip)
    except ValueError:
        print(f"  {C['E']}IP invalido.{C['R']}"); input("  Enter..."); return

    mask = input("  Mascara da sub-rede [255.255.255.0]: ").strip() or "255.255.255.0"
    try:
        prefix = ipaddress.IPv4Network("0.0.0.0/" + mask).prefixlen
        network = ipaddress.IPv4Network(f"{printer_ip}/{prefix}", strict=False)
    except ValueError:
        print(f"  {C['E']}Mascara invalida.{C['R']}"); input("  Enter..."); return

    default_host = int(str(network.broadcast_address).split(".")[-1]) - 1
    if default_host == int(printer_ip.split(".")[-1]): default_host -= 1
    parts = str(network.network_address).split(".")
    parts[3] = str(max(1, min(254, default_host)))
    default_temp = ".".join(parts)
    temp_ip = input(f"  IP temporario do PC na rede {network} [{default_temp}]: ").strip() or default_temp
    if temp_ip == "0": return
    try:
        temp_obj = ipaddress.IPv4Address(temp_ip)
        if temp_obj not in network or temp_ip == printer_ip or temp_obj in (network.network_address, network.broadcast_address):
            raise ValueError
    except ValueError:
        print(f"  {C['E']}IP temporario invalido, fora da sub-rede ou reservado.{C['R']}")
        input("  Enter..."); return

    try:
        adapters = listar_adaptadores_windows()
    except Exception as e:
        print(f"  {C['E']}Falha listando adaptadores: {e}{C['R']}")
        input("  Enter..."); return
    if not adapters:
        print(f"  {C['E']}Nenhum adaptador ativo encontrado.{C['R']}")
        input("  Enter..."); return

    print(f"\\n  Adaptadores ativos:")
    for i, a in enumerate(adapters, 1):
        print(f"  [{i}] {a.get('Name')} | {a.get('InterfaceDescription')} | ifIndex {a.get('ifIndex')}")
    print("  [0] Voltar")
    selection = input("  Escolha o adaptador Ethernet/Wi-Fi ligado a impressora: ").strip()
    if selection == "0": return
    if not selection.isdigit() or not 1 <= int(selection) <= len(adapters):
        print(f"  {C['E']}Opcao invalida.{C['R']}"); input("  Enter..."); return
    adapter = adapters[int(selection)-1]

    print(f"\\n  CONFIRME:")
    print(f"  Adaptador: {adapter.get('Name')} (ifIndex {adapter.get('ifIndex')})")
    print(f"  Impressora: {printer_ip}/{prefix}")
    print(f"  IP secundario temporario: {temp_ip}/{prefix}")
    print(f"  O IP original do PC permanece configurado.")
    print(f"  Garanta que {temp_ip} nao esta em uso na rede.")
    if input("  Continuar? (S/n): ").strip().lower() in ("n", "nao", "no"):
        return

    state = {"ifIndex": int(adapter["ifIndex"]), "ip": temp_ip, "adapter": adapter.get("Name", "")}
    added = False
    try:
        # Persist recovery info before changing Windows networking.
        with open(TEMP_IP_STATE, "w", encoding="utf-8") as f:
            json.dump(state, f)
        adicionar_ip_temporario(state["ifIndex"], temp_ip, prefix)
        added = True
        log(f"IP temporario adicionado {temp_ip}/{prefix} adapter={state['adapter']} ifIndex={state['ifIndex']}")
        print(f"\\n  {C['V']}IP secundario temporario aplicado.{C['R']}")
        print(f"  Testando descoberta Control iD em {printer_ip}...\\n")
        msgs=[]; lock=threading.Lock(); results=[]; done=threading.Event()
        def status(msg):
            with lock: msgs.append(msg)
        def run_scan():
            results.extend(descoberta_controlid(8.0, status, printer_ip))
            done.set()
        threading.Thread(target=run_scan, daemon=True).start()
        seen=0
        while not done.is_set():
            time.sleep(0.2)
            with lock: batch=msgs[seen:]; seen=len(msgs)
            for msg in batch: print("  "+msg)
        with lock: batch=msgs[seen:]
        for msg in batch: print("  "+msg)
        if results:
            print(f"\\n  {C['V']}Touch encontrada. Selecione para configurar.{C['R']}")
            tela_resultado(results)
        else:
            print(f"\\n  {C['Y']}Sem resposta da Control iD neste adaptador/IP.{C['R']}")
            print("  O log da busca mostra os TX/RX e fica em thermal_log.txt.")
            input("  Enter para restaurar e voltar...")
    except Exception as e:
        log(f"Erro no fluxo de IP temporario: {e}")
        print(f"\\n  {C['E']}Erro aplicando IP temporario: {e}{C['R']}")
        input("  Enter para restaurar...")
    finally:
        if added:
            try:
                remover_ip_temporario(state["ifIndex"], temp_ip)
                log(f"IP temporario removido {temp_ip} ifIndex={state['ifIndex']}")
                print(f"\\n  {C['V']}IP temporario removido; configuracao original preservada.{C['R']}")
                if os.path.isfile(TEMP_IP_STATE): os.remove(TEMP_IP_STATE)
            except Exception as e:
                log(f"Falha removendo IP temporario {temp_ip}: {e}")
                print(f"\\n  {C['E']}Nao foi possivel remover {temp_ip}: {e}{C['R']}")
                print(f"  O app tentara remover no proximo inicio; arquivo: {TEMP_IP_STATE}")
                input("  Enter para continuar...")
        elif os.path.isfile(TEMP_IP_STATE):
            try: os.remove(TEMP_IP_STATE)
            except Exception: pass

def tela_controlid():
    cls(); header()
    print(f"  {C['B']}BUSCA CONTROL iD PRINT iD TOUCH{C['R']}\n")
    print("  STATUS: protocolo UDP/1895 capturado; busca pelo app ainda nao confirmada.\n")
    print(f"  Descoberta UDP 1895: ControliD?; resposta JSON.\n")
    print(f"  Interfaces: {', '.join(get_all_ips())}")
    print(f"  Broadcasts: {', '.join(get_broadcasts())}\n")
    print(f"  IP conhecido da Touch: digite-o para tentar unicast também.")
    print(f"  [B] pula unicast e usa somente broadcast; [0] voltar.\n")
    raw = input("  IP da Touch [10.6.0.223]: ").strip()
    if raw == "0": return
    target = None if raw.lower() == "b" else (raw or "10.6.0.223")
    if target:
        try: ipaddress.IPv4Address(target)
        except ValueError:
            print(f"  {C['E']}IP invalido.{C['R']}")
            input("  Enter para voltar...")
            return
    cls(); header()
    print(f"  {C['B']}BUSCANDO CONTROL iD...{C['R']}\n")
    messages=[]; mlock=threading.Lock(); results=[]; done=threading.Event()
    def on_msg(msg):
        with mlock: messages.append(msg)
    def run():
        results.extend(descoberta_controlid(8.0, on_msg, target)); done.set()
    threading.Thread(target=run,daemon=True).start()
    shown=0
    while not done.is_set():
        time.sleep(0.2)
        with mlock: new=messages[shown:]; shown=len(messages)
        for msg in new:
            color=C['V'] if '[ACHEI]' in msg else (C['E'] if 'ERRO' in msg or 'NAO RECONHECIDO' in msg else C['D'])
            print(f"  {color}{msg}{C['R']}")
    with mlock: new=messages[shown:]
    for msg in new:
        color=C['V'] if '[ACHEI]' in msg else (C['E'] if 'ERRO' in msg or 'NAO RECONHECIDO' in msg else C['D'])
        print(f"  {color}{msg}{C['R']}")
    if results:
        tela_resultado(results)
    else:
        print(f"\n  {C['Y']}Sem resposta. Confira se o IP informado está acessível e se o PC está na rede correta.{C['R']}")
        print(f"  A porta local efêmera do socket está liberada para o executável; consulte thermal_log.txt.")
        input(f"\n  {C['D']}Enter para voltar...{C['R']}")

def tela_arp_scan():
    while True:
        cls(); header()
        all_ips = get_all_ips()
        print(f"  {C['B']}ARP SCAN{C['R']}\n")
        opcoes = []
        for ip in all_ips:
            sub = ip2sub(ip)
            tag = f"{C['D']}(virtual){C['R']}" if _eh_virtual(ip) else f"{C['V']}(real){C['R']}"
            opcoes.append((ip, sub))
            print(f"  {C['B']}[{len(opcoes)}]{C['R']} {ip:16s}  {sub}  {tag}")
        print(f"  {C['B']}[M]{C['R']} Sub-rede manual")
        print(f"\n  {C['D']}[0] Voltar{C['R']}\n")
        sel = input("  Escolha: ").strip().lower()
        if sel == "0": return
        subnet = ""
        if sel == "m":
            v = input("  Sub-rede (0=voltar): ").strip()
            if v == "0": continue
            try:    ipaddress.IPv4Network(v, strict=False); subnet = v
            except: print(f"  {C['E']}Invalido.{C['R']}"); time.sleep(1.5); continue
        elif sel.isdigit():
            idx = int(sel)-1
            if 0 <= idx < len(opcoes): subnet = opcoes[idx][1]
            else: continue
        else: continue
        cls(); header()
        print(f"  {C['B']}ARP SCAN{C['R']} -> {subnet}\n")
        log(f"ARP scan: {subnet}")
        lista = arp_scan(subnet); print()
        tela_resultado(lista); return

def tela_busca_bematech():
    cls();header()
    print(f"  {C['B']}BUSCA BEMATECH MP-4200 TH{C['R']}\\n")
    print("  Protocolo capturado: UDP 5001 -> broadcast:1460, MP4200FIND.")
    print("  STATUS: protocolo capturado; busca/configuracao pelo app ainda requer teste.")
    print("  A resposta MP4200FOUND inclui IP, mascara, gateway e ID do equipamento.\\n")
    print(f"  Interfaces: {', '.join(get_all_ips())}")
    print(f"  Broadcasts: {', '.join(get_broadcasts())}\\n")
    print(f"  {C['D']}[0] Voltar{C['R']}\\n")
    if input("  Enter para buscar (0=voltar): ").strip()=="0":return
    cls();header();print(f"  {C['B']}BUSCANDO BEMATECH MP-4200...{C['R']}\\n")
    results=descobrir_bematech()
    if results:tela_resultado(results)
    else:
        print(f"\\n  {C['Y']}Nenhuma MP-4200 respondeu ao MP4200FIND.{C['R']}")
        print("  Confira a mesma sub-rede, cabo/rede e se UDP/5001 nao esta ocupado.")
        input(f"\\n  {C['D']}Enter para voltar...{C['R']}")

def tela_busca_elgin_i9():
    cls(); header()
    print(f"  {C['B']}BUSCA ELGIN i9 PELA REDE{C['R']}\n")
    print("  Primeiro, ative a Ethernet pelo utilitario USB da impressora.")
    print("  Se o IP estiver em 0.0.0.0, a Ethernet ainda nao esta pronta para a busca.")
    print("  Quando a impressora tiver IP valido e estiver conectada, informe a sub-rede.\n")
    print("  STATUS: comandos capturados; busca/configuracao pelo app experimental.\n")
    print(f"  {C['D']}[0] Voltar{C['R']}\n")
    default=""
    for ip in get_all_ips():
        if ip!="0.0.0.0":default=ip2sub(ip);break
    subnet=input(f"  Sub-rede [ex. 192.168.3.0/24] [{default}]: ").strip() or default
    if subnet=="0":return
    if not subnet:
        print(f"  {C['E']}Informe uma sub-rede.{C['R']}");input("  Enter...");return
    try:ipaddress.IPv4Network(subnet,strict=False)
    except ValueError:
        print(f"  {C['E']}Sub-rede invalida.{C['R']}");input("  Enter...");return
    cls();header();print(f"  {C['B']}PROCURANDO ELGIN i9 NA REDE {subnet}{C['R']}\n")
    found=descobrir_elgin_i9(subnet)
    if found:tela_resultado(found)
    else:
        print(f"\n  {C['Y']}Nenhuma Elgin i9 respondeu nesta rede.{C['R']}")
        print("  Confirme que a Ethernet foi ativada pelo utilitario USB e que a impressora tem IP diferente de 0.0.0.0.")
        input(f"\n  {C['D']}Enter para voltar...{C['R']}")

def tela_descoberta():
    while True:
        cls(); header()
        print(f"  {C['B']}DESCOBERTA — ESCOLHA O TIPO DE BUSCA{C['R']}\n")
        print(f"  {C['V']}[1] Busca geral (broadcast){C['R']}")
        print("      Para impressoras compatíveis, realiza a configuração com IP padrão de fábrica.")
        print("      XP0001: validado em Elgin i8 e POS-80 chinesa; outros XP0001 ainda sem validação.")
        print(f"\n  {C['V']}[2] Busca na sub-rede{C['R']}")
        print("      Varre os endereços da rede selecionada e testa protocolos e portas comuns de impressão.")
        print("      Portas abertas são apenas prováveis impressoras, não é uma regra.")
        print(f"\n  {C['Y']}[3] Teste direto por IP{C['R']}")
        print("      Use quando você já conhece o IP atual da impressora.")
        print(f"\n  {C['C']}[4] Control iD Print iD Touch{C['R']} — UDP/1895; Não validado.")
        print(f"  {C['Y']}[5] Elgin i9{C['R']} — Busca pela rede experimental, não validado alteração.")
        print(f"  {C['M']}[6] Bematech MP-4200 TH{C['R']} — Procura e altera IP FUNCIONAIS/VALIDADAS.")
        print(f"\n  {C['D']}[7] Ver estado detalhado dos protocolos{C['R']}")
        print(f"  {C['D']}[0] Voltar{C['R']}\n")
        op=input("  Escolha: ").strip()
        if op=="0": return
        if op=="1": tela_broadcast()
        elif op=="2": tela_arp_scan()
        elif op=="3": tela_teste_ip()
        elif op=="4": tela_controlid()
        elif op=="5": tela_busca_elgin_i9()
        elif op=="6": tela_busca_bematech()
        elif op=="7": tela_status_protocolos()

def tela_manual():
    cls(); header()
    print(f"  {C['B']}CONFIGURACAO MANUAL{C['R']}\n")
    print(f"  {C['D']}(0 em qualquer campo = voltar){C['R']}\n")
    ip_at = pedir_ip("IP da impressora", "192.168.1.87")
    if ip_at is None: return
    print(f"\n  {C['V']}[1]{C['R']} Elgin i8 / generica (XP0001 UDP)")
    print(f"  {C['Y']}[2]{C['R']} Elgin i9 Ethernet   (TCP/9100, experimental)")
    print(f"  {C['Y']}[3]{C['R']} Tanca TP-620        (RTSEARCH)")
    print(f"  {C['M']}[4]{C['R']} Epson TM            (EpsonNet)")
    print(f"  {C['C']}[5]{C['R']} Control iD Print iD Touch")
    print(f"  {C['M']}[6]{C['R']} Bematech MP-4200 TH (ID obtido pela busca)")
    print(f"  {C['D']}[0]{C['R']} Voltar\n")
    op = input("  Protocolo [1]: ").strip()
    if op == "0": return
    proto = {"2":PROTO_ELGIN_I9,"3":PROTO_TANCA,"4":PROTO_EPSON,"5":PROTO_CONTROLID,"6":PROTO_BEMATECH}.get(op, PROTO_XP)
    printer=dict(ip=ip_at,mac="00:00:00:00:00:00",mask="255.255.255.0",
                 gw=".".join(ip_at.split(".")[:3])+".1",port=9100,
                 proto=proto["id"],nome=proto["nome"],cor=proto["cor"])
    if proto["id"]=="BEMATECH_MP4200":
        token=input("  Device ID de 5 bytes (10 hex chars, [0]=voltar): ").strip().replace(":","").replace(" ","")
        if token=="0":return
        try:
            if len(bytes.fromhex(token))!=5:raise ValueError
        except ValueError:
            print(f"  {C['E']}ID invalido. Use 10 caracteres hex.{C['R']}");input("  Enter...");return
        printer["device_id"]=token.upper()
    tela_config(printer)

# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════════════════
def status_protocolos():
    return [
        ("Elgin i8 / XP0001", "FUNCIONAL VALIDADO", "Alteração de IP testada pelo usuário."),
        ("POS-80 chinesa / XP0001", "FUNCIONAL VALIDADO", "Busca e alteração testadas pelo usuário. Não generalizar automaticamente para outros modelos."),
        ("Bematech MP-4200 TH", "FUNCIONAL VALIDADO", "Busca e alteração de IP confirmadas pelo usuário e pela captura."),
        ("Elgin i9 Ethernet", "EXPERIMENTAL", "Ative Ethernet pelo utilitário USB; busca e configuração pelo app ainda em teste."),
        ("Control iD Print iD Touch", "CAPTURADO / NÃO VALIDADO", "Protocolo UDP/1895 analisado; descoberta no app ainda não confirmada."),
        ("Tanca TP-620", "EXPERIMENTAL", "RTSEARCH investigado; configuração ainda não testada com captura real."),
        ("Epson TM", "NÃO VALIDADO", "Tráfego observado; descoberta/configuração no app pendentes de teste."),
        ("Outros XP0001", "NÃO VALIDADO", "Compatibilidade depende do modelo; testar antes de usar em produção."),
    ]

def tela_status_protocolos():
    while True:
        cls(); header()
        print(f"  {C['B']}ESTADO DE VALIDACAO DOS MODELOS{C['R']}\n")
        for model,status,details in status_protocolos():
            color=C['V'] if status=="FUNCIONAL VALIDADO" else (C['Y'] if status=="EXPERIMENTAL" else C['D'])
            print(f"  {C['B']}{model}{C['R']}")
            print(f"    Estado: {color}{status}{C['R']}")
            print(f"    {details}\n")
        print("  Nota: protocolo capturado não significa, por si só, que o modelo foi testado pelo app.")
        print(f"\n  {C['D']}[0] Voltar{C['R']}\n")
        if input("  Opção: ").strip()=="0": return

def _wizard_protocolo(option):
    return {
        "1":PROTO_XP,
        "2":PROTO_BEMATECH,
        "3":PROTO_ELGIN_I9,
        "4":PROTO_CONTROLID,
        "5":PROTO_TANCA,
        "6":PROTO_EPSON,
    }.get(option)

def _wizard_buscar(proto):
    print(f"\\n  Iniciando busca para {proto['nome']}...\\n")
    log(f"Assistente: busca {proto['id']}")
    if proto["id"]=="BEMATECH_MP4200":
        return descobrir_bematech()
    if proto["id"]=="ELGIN_I9":
        default=""
        for ip in get_all_ips():
            if ip!="0.0.0.0":default=ip2sub(ip);break
        subnet=input(f"  Sub-rede da i9 [ex. 192.168.3.0/24] [{default}]: ").strip() or default
        if subnet=="0":return None
        try:ipaddress.IPv4Network(subnet,strict=False)
        except ValueError:
            print(f"  {C['E']}Sub-rede invalida.{C['R']}");input("  Enter...");return None
        return descobrir_elgin_i9(subnet)
    if proto["id"]=="CONTROLID":
        target=input("  IP conhecido da Control iD (Enter=broadcast, 0=voltar): ").strip()
        if target=="0":return None
        if target:
            try:ipaddress.IPv4Address(target)
            except ValueError:
                print(f"  {C['E']}IP invalido.{C['R']}");input("  Enter...");return None
        return descoberta_controlid(8.0,log,target or None)
    # Preserve the existing discovery implementation and filter its results.
    all_found=descoberta_broadcast(TIMEOUT,log)
    return [p for p in all_found if p.get("proto")==proto["id"]]

def _wizard_config_manual(proto):
    ip_at=pedir_ip("IP atual da impressora", "192.168.1.87")
    if ip_at is None:return
    printer=dict(ip=ip_at,endpoint_ip=ip_at,mac="00:00:00:00:00:00",
                 mask="255.255.255.0",gw=".".join(ip_at.split(".")[:3])+".1",
                 port=9100,proto=proto["id"],nome=proto["nome"],cor=proto["cor"])
    if proto["id"]=="BEMATECH_MP4200":
        token=input("  Device ID de 5 bytes (10 hex chars, 0=voltar): ").strip().replace(":","").replace(" ","")
        if token=="0":return
        try:
            if len(bytes.fromhex(token))!=5:raise ValueError
            printer["device_id"]=token.upper()
        except ValueError:
            print(f"  {C['E']}Device ID invalido; use 10 caracteres hex.{C['R']}");input("  Enter...");return
    if proto["id"]=="CONTROLID":
        printer["serial_number"]=input("  Numero de serie da impressora (Enter se nao souber): ").strip()
    tela_config(printer)

def tela_assistente():
    while True:
        cls();header()
        print(f"  {C['B']}ASSISTENTE PASSO A PASSO{C['R']}\\n")
        print("  1. Escolha o modelo/protocolo.")
        print("  2. Escolha busca ou configuracao por IP conhecido.")
        print("  3. Confira o IP, mascara e gateway do PC na barra fixa acima.")
        print("  4. Revise os dados antes de enviar; o app nao altera o IP do PC.\\n")
        print(f"  {C['B']}ESTADO DOS PROTOCOLOS{C['R']}")
        for modelo,estado in status_protocolos():print(f"  - {modelo}: {estado}")
        print(f"\\n  {C['B']}MODELO{C['R']}")
        labels=[
            ("1","Elgin / HPRT generica (XP0001)"),
            ("2","Bematech MP-4200 TH"),
            ("3","Elgin i9 Ethernet (ative pelo USB primeiro)"),
            ("4","Control iD Print iD Touch"),
            ("5","Tanca TP-620"),
            ("6","Epson TM"),
        ]
        for key,label in labels:print(f"  [{key}] {label}")
        print("  [0] Voltar")
        choice=input("  Escolha o modelo: ").strip()
        if choice=="0":return
        proto=_wizard_protocolo(choice)
        if not proto:
            print(f"  {C['E']}Opcao invalida.{C['R']}");time.sleep(1);continue
        self_status=dict(status_protocolos()).get(proto["nome"],"")
        cls();header()
        print(f"  {C['B']}PASSO 2 — {proto['nome']}{C['R']}\\n")
        print(f"  Estado: {self_status}\\n")
        print("  [1] Buscar automaticamente")
        print("  [2] Ja sei o IP; configurar manualmente")
        print("  [0] Voltar a selecao de modelo\\n")
        action=input("  Escolha: ").strip()
        if action=="0":continue
        if action=="2":
            _wizard_config_manual(proto)
            continue
        if action!="1":
            print(f"  {C['E']}Opcao invalida.{C['R']}");time.sleep(1);continue
        results=_wizard_buscar(proto)
        if results is None:continue
        if results:
            tela_resultado(results)
        else:
            print(f"\\n  {C['Y']}Nenhum dispositivo desse protocolo foi encontrado.{C['R']}")
            print(f"  Verifique que PC e impressora estao na mesma rede e que o adaptador correto esta ativo.")
            print(f"  Protocolo/estado: {self_status}\\n")
            action=input("  [1] Tentar configurar pelo IP conhecido  [0] Voltar: ").strip()
            if action=="1":_wizard_config_manual(proto)

def main():
    if os.name == "nt":
        os.system("color")
        try:
            ctypes.windll.kernel32.SetConsoleMode(
                ctypes.windll.kernel32.GetStdHandle(-11), 7)
        except Exception: pass

    log(f"=== ConectaPrint v{VERSION} iniciado ===")
    log(f"Admin: {is_admin()}")

    # ── Setup de Firewall no startup ─────────────────────────────────────────
    cls(); header()
    print(f"  {C['D']}Configurando firewall...{C['R']}", end="", flush=True)
    fw_result = setup_firewall()
    print(f"\r  {'':40}", end="")
    mostrar_status_firewall(fw_result)

    if not is_admin() and os.name == "nt":
        print(f"  {C['Y']}Dica: execute como Administrador para garantir{C['R']}")
        print(f"  {C['Y']}      que as regras de firewall sejam aplicadas.{C['R']}\n")
        time.sleep(1.5)

    while True:
        cls(); header()
        print(f"  {C['B']}MENU PRINCIPAL{C['R']}\n")
        print(f"  {C['V']}[1]{C['R']} Descobrir impressoras")
        print(f"  {C['V']}[2]{C['R']} Configurar por IP manual")
        print(f"  {C['C']}[3]{C['R']} Configurar IP temporario do computador (não utilizar)")
        print(f"  {C['B']}[4]{C['R']} Assistente passo a passo")
        print(f"  {C['D']}[5] Quais impresssoras realiza a alteração de IP?{C['R']}")
        print(f"  {C['D']}[0]{C['R']} Sair\n")
        print(f"  {C['D']}Protocolos: "
              f"{C['V']}XP0001{C['R']} :9000  "
              f"{C['Y']}RTSEARCH{C['R']} :3000  "
              f"{C['M']}EPSONP{C['R']} :3289  "
              f"{C['C']}Control iD{C['R']} :1895  "
              f"{C['M']}Bematech MP-4200{C['R']} :1460\n")
        op = input("  Opcao: ").strip()
        if   op == "1": tela_descoberta()
        elif op == "2": tela_manual()
        elif op == "3": tela_ip_temporario_controlid()
        elif op == "4": tela_assistente()
        elif op == "5": tela_status_protocolos()
        elif op == "0":
            log("Encerrado."); print(f"\n  Encerrando...\n"); break
        else: time.sleep(0.4)

if __name__ == "__main__":
    main()
