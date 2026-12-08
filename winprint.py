# -*- coding: utf-8 -*-
# winprint.py - cria a fila de impressao no Windows com o driver generico
# ("Generic / Text Only"), sem depender do driver da marca.
import json, os, subprocess

DRIVER_PADRAO = "Generic / Text Only"
SEM_JANELA = 0x08000000


def _ps(script, timeout=90):
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                            "-ExecutionPolicy", "Bypass", "-Command", script],
                           capture_output=True, text=True, timeout=timeout,
                           creationflags=SEM_JANELA)
    except FileNotFoundError:
        return 1, "", "powershell nao encontrado"
    except subprocess.TimeoutExpired:
        return 1, "", "tempo esgotado"
    except OSError as e:
        return 1, "", str(e)
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def _q(txt):
    return str(txt).replace("'", "''")


def nome_porta(ip):
    return "IP_%s" % str(ip).strip()


def montar_script(nome, ip, porta=9100, driver=DRIVER_PADRAO):
    """Monta o PowerShell de instalacao sem executar nada (testavel)."""
    modelo = """$ErrorActionPreference='Stop'
$porta='__PORTA__'
if (-not (Get-PrinterPort -Name $porta -ErrorAction SilentlyContinue)) {
  Add-PrinterPort -Name $porta -PrinterHostAddress '__IP__' -PortNumber __NUM__
}
if (Get-Printer -Name '__NOME__' -ErrorAction SilentlyContinue) {
  Remove-Printer -Name '__NOME__'
}
Add-Printer -Name '__NOME__' -DriverName '__DRIVER__' -PortName $porta
Write-Output $porta
"""
    return (modelo.replace("__PORTA__", _q(nome_porta(ip)))
                  .replace("__IP__", _q(ip))
                  .replace("__NUM__", str(int(porta)))
                  .replace("__NOME__", _q(nome))
                  .replace("__DRIVER__", _q(driver)))


def instalar(nome, ip, porta=9100, driver=DRIVER_PADRAO, log=None):
    if os.name != "nt":
        return False, "instalacao so no Windows"
    script = montar_script(nome, ip, porta, driver)
    rc, out, err = _ps(script)
    if log:
        for linha in (out or "").splitlines()[:6]:
            log("winprint: " + linha)
        for linha in (err or "").splitlines()[:6]:
            log("winprint(erro): " + linha)
    if rc == 0:
        return True, "instalada na porta %s com %s" % (nome_porta(ip), driver)

    motivo = (err or out or "").strip().splitlines()
    motivo = motivo[-1][:140] if motivo else "sem detalhe"

    inf = os.path.join(os.environ.get("windir", r"C:\Windows"), "inf", "ntprint.inf")
    try:
        r = subprocess.run(["rundll32", "printui.dll,PrintUIEntry", "/if", "/b", nome,
                            "/f", inf, "/r", nome_porta(ip), "/m", driver],
                           capture_output=True, text=True, timeout=90,
                           creationflags=SEM_JANELA)
        if r.returncode == 0:
            return True, "instalada via printui na porta %s" % nome_porta(ip)
    except OSError as e:
        motivo = str(e)

    return False, "falhou: %s (driver '%s' existe? rode como administrador)" % (motivo, driver)


def remover(nome, log=None):
    if os.name != "nt":
        return False, "remocao so no Windows"
    rc, out, err = _ps("Remove-Printer -Name '%s' -ErrorAction Stop" % _q(nome))
    if log:
        for linha in (err or "").splitlines()[:6]:
            log("winprint(erro): " + linha)
    if rc == 0:
        return True, "removida: %s" % nome
    return False, (err or out or "falhou").splitlines()[-1][:140]


def listar():
    if os.name != "nt":
        return []
    rc, out, err = _ps("Get-Printer | Select-Object Name,DriverName,PortName "
                       "| ConvertTo-Json -Compress")
    if rc != 0 or not out:
        return []
    try:
        dados = json.loads(out)
    except ValueError:
        return []
    if isinstance(dados, dict):
        dados = [dados]
    return dados


def listar_drivers():
    """Drivers de impressora instalados no Windows."""
    if os.name != "nt":
        return []
    rc, out, err = _ps("Get-PrinterDriver | Select-Object Name | ConvertTo-Json -Compress")
    if rc != 0 or not out:
        return []
    try:
        dados = json.loads(out)
    except ValueError:
        return []
    if isinstance(dados, dict):
        dados = [dados]
    return [d.get("Name", "") for d in dados if d.get("Name")]


def instalar_driver(inf, log=None):
    """Adiciona um pacote de driver (.inf) ao Windows. Precisa de administrador."""
    if os.name != "nt":
        return False, "instalacao so no Windows"
    if not os.path.isfile(inf):
        return False, "arquivo nao encontrado: %s" % inf
    try:
        r = subprocess.run(["pnputil", "/add-driver", inf, "/install"],
                           capture_output=True, text=True, timeout=240,
                           creationflags=SEM_JANELA)
        if log:
            for linha in (r.stdout or "").splitlines()[:8]:
                log("pnputil: " + linha)
            for linha in (r.stderr or "").splitlines()[:6]:
                log("pnputil(erro): " + linha)
        if r.returncode == 0:
            return True, "driver adicionado: %s" % os.path.basename(inf)
    except Exception as e:
        if log:
            log("pnputil falhou: %s" % e)
    for acao in ("/ia", "/if"):
        try:
            r = subprocess.run(["rundll32", "printui.dll,PrintUIEntry", acao, "/f", inf],
                               capture_output=True, text=True, timeout=240,
                               creationflags=SEM_JANELA)
            if r.returncode == 0:
                return True, "driver instalado via printui %s" % acao
        except Exception:
            continue
    return False, "nao consegui instalar o driver - veja o LOG"


def instalar_pacote(caminho, log=None, espera=300):
    """Instala o driver do fabricante.

    .inf -> pnputil /add-driver
    .exe -> roda o instalador em modo silencioso (Inno Setup / NSIS)
    """
    if os.name != "nt":
        return False, "instalacao so no Windows"
    if not os.path.isfile(caminho):
        return False, "arquivo nao encontrado: %s" % caminho
    if caminho.lower().endswith(".inf"):
        return instalar_driver(caminho, log=log)
    argumentos = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"]
    if log:
        log("executando %s %s" % (os.path.basename(caminho), " ".join(argumentos)))
    try:
        r = subprocess.run([caminho] + argumentos, capture_output=True, text=True,
                           timeout=espera, creationflags=SEM_JANELA)
    except subprocess.TimeoutExpired:
        return False, "o instalador passou de %d s" % espera
    except OSError as e:
        return False, str(e)
    if log:
        for linha in (r.stdout or "").splitlines()[:6]:
            log("driver: " + linha)
        for linha in (r.stderr or "").splitlines()[:4]:
            log("driver(erro): " + linha)
    if r.returncode == 0:
        return True, "instalador do driver concluido"
    return False, "instalador terminou com codigo %s" % r.returncode
