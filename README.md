# ConectaPrint

> Ferramenta de campo para descobrir e reconfigurar o IP de impressoras térmicas na rede local.

<p>
  <img src="https://img.shields.io/badge/Python-3.x-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/GUI-CustomTkinter-1f6feb?style=flat-square" alt="CustomTkinter" />
  <img src="https://img.shields.io/badge/Plataforma-Windows-0078D4?style=flat-square&logo=windows&logoColor=white" alt="Windows" />
  <img src="https://img.shields.io/badge/Build-PyInstaller-2E9EF7?style=flat-square" alt="PyInstaller" />
</p>

Impressora térmica sem IP conhecido é um problema recorrente em assistência técnica: o aparelho está na bancada, responde na rede, mas ninguém sabe em qual endereço. O ConectaPrint varre a rede, identifica o fabricante pelo protocolo de anúncio e permite gravar IP, máscara e gateway no equipamento — sem abrir o software do fabricante.

## Recursos

- **Descoberta por broadcast e unicast** — varredura por faixa no formato CIDR (`192.168.1.0/24`), inclusive para aparelho em outra sub-rede, desde que exista rota.
- **Leitura e gravação** de IP, máscara e gateway direto no firmware de rede da impressora.
- **Seis famílias de protocolo** reconhecidas automaticamente (ver tabela abaixo).
- **Emulador de bancada** para testar a aplicação sem hardware físico.
- **Verificação pós-gravação**: confirma se o aparelho respondeu no novo endereço antes de dar o serviço como concluído.
- **Instalador de driver genérico** embutido, para deixar a impressora utilizável logo após a reconfiguração.
- **Build em executável único** via PyInstaller, pronto para uso em máquina de campo sem Python instalado.

## Protocolos suportados

| Protocolo | Porta | Leitura | Gravação |
|---|---|---|---|
| XP0001 | UDP 9000 | sim | sim |
| Elgin i9 | TCP 9100 | sim | sim |
| Bematech MP-4200 | TCP 9100 | sim | sim |
| WIZnet S2E | UDP 1460 | sim | sim |
| Gprinter | UDP 3000 | sim | sim |
| Epson ENPC | UDP 3289 | sim | replay |
| Goldensky | UDP 6001 → 6144 | sim | sim |

## Como rodar

```bash
py -3 -m pip install -r requirements.txt
py -3 app.py
