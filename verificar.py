# -*- coding: utf-8 -*-
# verificar.py - provas de layout de pacote, sem depender de rede.
import inspect, struct, sys, os

falhas = []


def checa(nome, cond, det=""):
    falhas.append((nome, bool(cond), det))


def _sem_rede(P, pacote):
    try:
        P.ep_replay_prepara(pacote, "10.0.0.2", "255.255.255.0", "10.0.0.1", "10.9.9.9")
        return False
    except ValueError:
        return True


def _levanta(P, ip):
    try:
        P.wiz_sett_pacote({}, ip, "255.0.0.0", ip)
        return False
    except ValueError:
        return True


def _bloqueia(nucleo):
    try:
        nucleo._elgin_i9_command("qualquer", "x", b"")
        return False
    except ValueError:
        return True


REAL = "585030303031464f554e4400f65ac74ed82200c0a801c9ffffff00c0a801018c2300"


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import protocolos_doc as P
    import nucleo

    checa("versao do nucleo", nucleo.VERSION == "6.18.26", nucleo.VERSION)
    checa("CFG completo", set(nucleo.CFG) >= {"XP0001", "ELGIN_I9", "BEMATECH_MP4200",
                                              "RTSEARCH", "EPSONP", "CONTROLID"},
          sorted(nucleo.CFG))
    checa("struct WIZnet 159", P.TAM_WIZ == 159, P.TAM_WIZ)

    xp = (b"XP0001FOUND" + bytes.fromhex("AABBCCDDEEFF") + b"\x00\x00"
          + bytes([192, 168, 1, 62]) + bytes([255, 255, 255, 0]) + bytes([192, 168, 1, 1])
          + struct.pack("<H", 9100) + b"\x01")
    r = P.parse_xp(xp)
    checa("XP0001 offsets publicados",
          r and r["ip"] == "192.168.1.62" and r["mask"] == "255.255.255.0"
          and r["gw"] == "192.168.1.1" and r["port"] == 9100 and r["dhcp"] is True, r)
    checa("XP0001 payload de escrita tem 33 bytes",
          len(nucleo._build_xp_save_payload("AA:BB:CC:DD:EE:FF", "192.168.1.62",
                                            "255.255.255.0", "192.168.1.1", 9100)) == 33)

    corpo = struct.pack(P.FMT_WIZ, bytes.fromhex("0008DC112233"), 1,
                        bytes([10, 0, 0, 5]), bytes([255, 255, 255, 0]), bytes([10, 0, 0, 1]),
                        9100, bytes(4), 0, 0xFF, 8, 0, 1, 0, 0, 0, 0, 0, 1, b"\x01\x02",
                        0, 0, 1, 0, bytes(4), b"\x00" * 32, 0, b"\x00" * 3, b"\x00" * 32,
                        b"\x00" * 32, 0, b"\x00" * 8)
    info = P.parse_imin(b"IMIN" + corpo)
    checa("WIZnet IMIN", info and info["ip"] == "10.0.0.5" and info["port"] == 9100, info)
    pk = P.wiz_sett_pacote(info, "192.168.1.71", "255.255.255.0", "192.168.1.1", 9100, False)
    checa("WIZnet SETT 163 bytes", len(pk) == 163 and pk[11:15] == bytes([192, 168, 1, 71])
          and pk[46] == 0, pk[:24].hex())
    checa("WIZnet SETT recusa sem leitura", _levanta(P, "1.1.1.1"))

    gp = (b"MAC:AA:BB:CC:DD:EE:09;IP:192.168.1.87;SUBNETWORK:255.255.255.0;"
          b"GATEWAY:192.168.1.1;DHCP:DISABLE;PRNPORT:9100;DEVICENAME:TP-650;SN:42;")
    checa("Gprinter", P.parse_gp(gp)["modelo"] == "TP-650")

    ep = (b"EPSON" + b"q" + b"\x03\x00" + b"\x00\x00" + b"\x00\x00" + b"\x00\x00"
          + bytes([0x05, 0x00, 0x20, 0x02, 0x64]) + b"TM-T88V" + b"\x00" * 20)
    checa("Epson modelo", P.parse_ep_query(ep, "1.2.3.4")["modelo"] == "TM-T88V")

    pk = P.bema_pacote("192.168.1.62", "255.255.255.0", "192.168.1.1", 0)
    checa("Bematech manual", pk.hex().upper()
          == "1DF7080022C0A8013EFFFFFF001DF7040027C0A801011DF94500")

    checa("i9 getkey", nucleo._elgin_i9_command("getkey", "e", 4) == P.i9_comando("e", 4))
    checa("i9 setkey", nucleo._elgin_i9_command("setkey", "f", b"\xff\xff\xff\x00")
          == P.i9_comando_set("f", b"\xff\xff\xff\x00"))
    checa("i9 bloqueia comando invalido", _bloqueia(nucleo))

    # frame real do Goldensky (captura captura.etl, aparelho em 192.168.1.100)
    gsk = (bytes.fromhex("410d") + bytes.fromhex("a1b0c504") + bytes.fromhex("0308")
           + b"\x19" + bytes.fromhex("a1b0c504") + bytes.fromhex("02a0fcef1e0a")
           + b"\x00\x00" + bytes.fromhex("6401a8c0") + bytes.fromhex("00ffffff")
           + bytes.fromhex("0101a8c0") + b"\x00" * 11)
    g = P.parse_gsk(gsk, "192.168.1.100")
    checa("Goldensky le IP/mascara/gateway",
          g and g["ip"] == "192.168.1.100" and g["mask"] == "255.255.255.0"
          and g["gw"] == "192.168.1.1", g)
    gsk2 = bytearray(gsk)
    gsk2[21:25] = bytes.fromhex("6412a8c0")
    gsk2[29:33] = bytes.fromhex("0112a8c0")
    g2 = P.parse_gsk(bytes(gsk2))
    checa("Goldensky le segundo anuncio (192.168.18.100)",
          g2 and g2["ip"] == "192.168.18.100" and g2["gw"] == "192.168.18.1", g2)
    checa("Goldensky ignora pacote invalido", P.parse_gsk(b"nada") is None)

    # o frame que o utilitario da Goldensky enviou na captura, byte a byte
    ferramenta = bytes.fromhex(
        "f20ea1b0c504100819" + "31323334353637 38".replace(" ", "")
        + "a1b0c50402a0fcef1e0a0000" + "6401a8c0" + "00ffffff" + "0101a8c0")
    montado = P.gsk_monta_config(gsk, "192.168.1.100", "255.255.255.0",
                                 "192.168.1.1", "12345678", seq=0x0EF2)
    checa("Goldensky monta o frame igual ao utilitario", montado == ferramenta,
          montado.hex(" "))
    outro = P.gsk_monta_config(gsk, "192.168.18.100", "255.255.255.0",
                               "192.168.18.1", "12345678", seq=0x0EF2)
    checa("Goldensky troca IP no frame", outro[29:41] == bytes.fromhex("6412a8c000ffffff0112a8c0")
          and outro[:29] == ferramenta[:29], outro.hex(" "))

    antigo_ip, antiga_mask, antigo_gw = (bytes([192, 168, 1, 90]), bytes([255, 255, 255, 0]),
                                         bytes([192, 168, 1, 1]))
    base_cmd = (b"EPSONC" + b"\x03\x00" + b"\x00\x15" + struct.pack(">I", 12)
                + b"\x00" * 4 + antigo_ip + antiga_mask + antigo_gw)
    novo, achado = P.ep_replay_prepara(base_cmd, "192.168.1.99", "255.255.0.0",
                                       "192.168.1.254", "192.168.1.90")
    checa("Epson replay troca 12 bytes",
          novo[18:30] == bytes([192, 168, 1, 99, 255, 255, 0, 0, 192, 168, 1, 254]), novo.hex())
    checa("Epson replay respeita ip_atual", _sem_rede(P, base_cmd))

    _nome = P.os.name
    P.os.name = "nt"
    try:
        sk = P._sock_udp()
        sk.close()
        ok_io = True
    except Exception:
        ok_io = False
    finally:
        P.os.name = _nome
    checa("ioctl indisponivel nao derruba o socket", ok_io)
    checa("firewall cobre saida UDP", "dir=out" in inspect.getsource(nucleo.setup_firewall))
    checa("app eleva para administrador",
          "ShellExecuteW" in open("app.py", encoding="utf-8").read())

    checa("varredura unicast rejeita faixa invalida",
          P.varredura_unicast("nao-e-rede") == [])

    checa("Goldensky aceita frame de configuracao como base",
          P.gsk_monta_config(ferramenta, "192.168.1.100", "255.255.255.0",
                             "192.168.1.1", "12345678", seq=0x0EF2) == ferramenta)

    import winprint
    checa("winprint nome de porta", winprint.nome_porta("192.168.18.100") == "IP_192.168.18.100")
    texto = winprint.montar_script("Minha Fila", "10.1.2.3", 9100)
    checa("winprint monta script com IP, porta e driver",
          "IP_10.1.2.3" in texto and "'10.1.2.3'" in texto and "9100" in texto
          and "Generic / Text Only" in texto and "'Minha Fila'" in texto, texto[:60])
    checa("winprint escapa apostrofo no nome",
          "O''Brien" in winprint.montar_script("O'Brien", "1.2.3.4"))
    checa("winprint nao executa nada ao montar",
          "Add-Printer -Name" in winprint.montar_script("x", "1.2.3.4"))

    pk = nucleo._build_xp_save_payload("AA:BB:CC:DD:EE:02", "192.168.1.60",
                                       "255.255.255.0", "192.168.1.1", 9100)
    base_pk = nucleo._build_xp_save_payload("AA:BB:CC:DD:EE:02", "192.168.1.60",
                                            "255.255.255.0", "192.168.1.1", 9100)
    checa("XP0001 SAVE mantem o layout da base (5 bytes + 6D 20)",
          len(base_pk) == 33 and base_pk[:11] == b"XP0001SAVE\x00"
          and base_pk[11:16] == bytes.fromhex("AABBCCDDEE")
          and base_pk[16:18] == bytes.fromhex("6D20")
          and base_pk[18:22] == bytes([192, 168, 1, 60]), base_pk.hex())

    checa("escrita vai em unicast quando ha alvo",
          P._destinos_escrita("10.0.0.5") == ["10.0.0.5"])
    checa("escrita sem alvo cai para broadcast", len(P._destinos_escrita("")) >= 1)

    real = bytes.fromhex(REAL)
    r = P.parse_xp(real)
    checa("XP0001 le MAC e IP do pacote real",
          r and r["mac"] == "F6:5A:C7:4E:D8:22" and r["ip"] == "192.168.1.201"
          and r["mask"] == "255.255.255.0" and r["gw"] == "192.168.1.1"
          and r["port"] == 9100, r)
    pk_real = nucleo._build_xp_save_payload(r["mac"], "192.168.1.201",
                                            "255.255.255.0", "192.168.1.1", 9100)
    pk_real = nucleo._build_xp_save_payload(r["mac"], "192.168.1.201",
                                            "255.255.255.0", "192.168.1.1", 9100)
    checa("SAVE montado com o MAC lido segue o layout da base",
          pk_real[11:16] == bytes.fromhex("F65AC74ED8") and pk_real[16:18] == bytes.fromhex("6D20"),
          pk_real.hex())

    import inspect as _insp
    params = list(_insp.signature(nucleo.cfg_xp).parameters)
    checa("cfg_xp sem flags - grava sempre pelo MAC",
          params == ["p", "ip", "mask", "gw", "port"], params)

    checa("payload do SAVE continua o da base",
          nucleo._build_xp_save_payload("F6:5A:C7:4E:D8:22", "192.168.1.201",
                                        "255.255.255.0", "192.168.1.1", 9100)[16:18]
          == bytes.fromhex("6D20"))

    base_p = nucleo._build_xp_save_payload("F6:5A:C7:4E:D8:22", "192.168.1.100",
                                           "255.255.255.0", "192.168.1.1", 9100)
    mac6_p = nucleo._build_xp_save_payload_mac6("F6:5A:C7:4E:D8:22", "192.168.1.100",
                                                "255.255.255.0", "192.168.1.1", 9100)
    checa("as duas variantes tem 33 bytes e so o identificador muda",
          len(base_p) == len(mac6_p) == 33
          and base_p[16:18] == bytes.fromhex("6D20")
          and mac6_p[11:18] == bytes.fromhex("F65AC74ED82220")
          and base_p[18:32] == mac6_p[18:32], mac6_p.hex())
    import winprint as _wp
    checa("winprint recusa .inf inexistente",
          _wp.instalar_driver("nao_existe.inf")[0] is False
          or os.name != "nt")
    checa("winprint aceita driver no script de instalacao",
          "MinhaDrv" in _wp.montar_script("fila", "1.2.3.4", 9100, "MinhaDrv"))

    checa("winprint instala pacote .exe em modo silencioso",
          hasattr(_wp, "instalar_pacote")
          and _wp.instalar_pacote("nao_existe.exe")[0] is False)

    checa("ip_em_uso existe e valida IP", hasattr(P, "ip_em_uso")
          and P.ip_em_uso("nao-e-ip") is False)

    largura = max(len(n) for n, _, _ in falhas)
    for nome, ok, det in falhas:
        print(("OK    " if ok else "FALHA ") + nome.ljust(largura) + ("" if ok else "  " + str(det)))
    total = sum(1 for _, ok, _ in falhas if ok)
    print("\n%d/%d verificacoes OK" % (total, len(falhas)))
    return 0 if total == len(falhas) else 1


if __name__ == "__main__":
    sys.exit(main())
