# ConectaPrint 6.18.25

Ferramenta de campo para descobrir e reconfigurar o IP de impressoras termicas.
Uso interno.

## Rodar

    py -3 -m pip install customtkinter
    py -3 app.py

## Correcoes desta versao (Goldensky)

1. Firewall nao abria as portas **6001/6144** - resposta do aparelho podia ser
   bloqueada na entrada.
2. `gsk_monta_config` aceita o anuncio do aparelho (44B, tipo `03 08`) **e** um frame
   de configuracao ja existente (41B, tipo `10 08`). Antes, se o card tivesse vindo
   de um frame `10 08`, o MAC era lido 8 bytes fora de lugar e o pacote saia
   invalido - o aparelho ignorava sem responder.
3. `gsk_set` usa o IP do proprio card quando nao ha `fonte`, conta quantos pacotes
   sairam e separa os dois erros: "nenhum pacote saiu" (rota/firewall) e "saiu mas
   nao confirmou" (senha).

## Goldensky - formato

Anuncio (44B, 6001 -> 6144):

    [seq LE 2][a1 b0 c5 04][03 08][19][mac 6 + id 4 + 00 00][IP LE][mascara LE][gw LE][zeros]

Configuracao (41B, tipo 10 08):

    [seq LE 2][a1 b0 c5 04][10 08][19][SENHA 8][mac 6 + id 4 + 00 00][IP LE][mascara LE][gw LE]

Senha padrao no campo: 12345678.

## Varredura por faixa (unicast)

Diagnostico -> campo `192.168.1.0/24` -> **Varrer faixa**. Sonda unicast de
Goldensky (6001), XP0001 (9000), WIZnet (1460), Gprinter (3000), Epson (3289) e
TCP 9100 (Elgin i9). Serve para aparelho em outra sub-rede, desde que haja rota.

## Protocolos

| Protocolo        | Porta    | Le    | Grava |
|------------------|----------|-------|-------|
| XP0001           | UDP 9000 | sim   | sim   |
| Elgin i9         | TCP 9100 | sim   | sim   |
| Bematech MP-4200 | TCP 9100 | sim   | sim   |
| WIZnet S2E       | UDP 1460 | sim   | sim   |
| Gprinter         | UDP 3000 | sim   | sim   |
| Epson ENPC       | UDP 3289 | sim   | replay|
| Goldensky        | UDP 6001 | sim   | sim   |
| Tanca            | UDP 3000 | sim   | sim   |
| Control iD       | UDP 1895 | sim   | sim   |

## Verificacao e bancada

    py -3 verificar.py      (26 provas, sem rede)
    py -3 emulador.py --painel

## Pastas

Snapshots: `%LOCALAPPDATA%\ConectaPrint\snapshots`

## Correcao da 6.18.25

`invalid command name ".!ctktoplevel.!ctkentry.!entry"` ao gravar Goldensky: a senha
era lida dentro da thread (`senha.get().strip()` no lambda), mas a janela ja tinha
sido destruida (`jan.destroy()`). O Tk reclamava do widget morto e **a gravacao nem
saia**. Agora a senha e lida antes de fechar a janela.

## Instalar no Windows com driver generico (6.18.25)

No dialogo de configuracao de qualquer impressora apareceu um campo com o nome da
impressora no Windows e dois botoes:

- **Instalar** - cria a porta TCP (`IP_<ip>`, porta 9100) com `Add-PrinterPort` e a
  fila com `Add-Printer -DriverName "Generic / Text Only"`. Se o PowerShell falhar,
  cai para `rundll32 printui.dll,PrintUIEntry /if /m "Generic / Text Only"`.
- **Remover** - apaga a fila pelo nome.

Nao depende do driver da marca: usa o generico que ja vem no Windows.
Precisa de administrador (o app ja eleva).

## Correcao da 6.18.25

A verificacao chamava `winprint.instalar("teste", ...)` para testar o caminho de erro.
No Windows isso **instalou de verdade** uma fila chamada `teste` e reprovou o build.

Agora `winprint.montar_script()` monta o PowerShell sem executar, e os testes validam
apenas o texto gerado. Nada e instalado ao rodar `verificar.py`.

Se a fila `teste` ficou na maquina:

    Remove-Printer -Name teste

ou use o botao **Remover** no dialogo de configuracao.

## Build (build.bat)

O script agora:

1. mostra o interpretador e a versao do Python usados;
2. instala customtkinter **e PyInstaller** se faltarem (antes so instalava o
   customtkinter - se o PyInstaller nao estivesse no PATH o build morria com
   "No module named PyInstaller");
3. para se a verificacao reprovar, dizendo que nada foi empacotado;
4. grava toda a saida do PyInstaller em `build_log.txt`;
5. se falhar, tenta de novo sem `--collect-all` (versões antigas do PyInstaller
   reclamam dessa opcao);
6. em caso de falha, mostra as 30 ultimas linhas do log na tela.

Se falhar, o arquivo a olhar e `build_log.txt` na mesma pasta.

## Correcao da 6.18.25 - duas impressoras recebiam a mesma configuracao

O `XP0001SAVE` montava o identificador com **5 bytes do MAC + 0x6D**, jogando fora o
6o byte. Toda impressora com os 5 primeiros bytes iguais (ou seja, quase todas da
mesma familia) casava com o comando, e o envio era em **broadcast** para
255.255.255.255. Resultado: mudar o IP de uma alterava as duas.

Agora:

1. O identificador usa o **MAC completo (6 bytes) + 0x20**, igual a captura a.etl.
2. A escrita vai em **unicast** para o IP da impressora escolhida. Broadcast so
   quando nao existe IP de destino.
3. A confirmacao compara o **MAC completo**, nao o prefixo.
4. Se o formato novo nao confirmar, tenta uma vez o formato legado.

O mesmo tratamento de unicast foi aplicado em WIZnet SETT, Gprinter e Goldensky.

## Confirmacao e card

Depois de gravar, o app reconsulta o IP novo. Se o equipamento responder, o card e
atualizado com o IP/mascara/gateway lidos. Se nao responder, o card fica como
estava e o LOG diz "card mantido em <ip> (gravacao nao confirmada)".

## Dialogo de configuracao

Agora mostra o IP do PC e a faixa (`Seu PC: 192.168.18.53 (192.168.18.0/24)`) e
avisa quando a impressora esta em outra faixa.

## Correcao da 6.18.25 - MAC deslocado em um byte

Pacote real do XP0001:

    58 50 30 30 30 31 46 4f 55 4e 44 | 00 | f6 5a c7 4e d8 22 | 00 | c0 a8 01 c9 ...
    "XP0001FOUND"                      NUL   MAC (6 bytes)       NUL  192.168.1.201

A camada nova lia o MAC em `[11:17]`, sem pular o NUL: saia `00:F6:5A:C7:4E:D8` -
zero na frente e ultimo byte perdido. O SAVE montado com esse MAC nunca casava com o
aparelho, e a gravacao nunca confirmava.

Agora: pula os NULs, pega 6 bytes de MAC e localiza IP/mascara/gateway ancorando na
mascara contigua. O pacote hex da captura real virou teste em `verificar.py`.

## Correcoes da 6.18.25

1. O dialogo mostrava so o **primeiro** IP do PC e avisava "outra faixa" mesmo quando
   havia outra placa naquela rede. Agora lista todos os IPs e todas as faixas, e o
   aviso so aparece quando nenhuma placa do PC esta na faixa da impressora.
2. O LOG ficava **atras** do dialogo - dava para ver so retalhos do texto. Agora o
   dialogo tem um mini-LOG proprio (ultimas mensagens, incluindo erros).
3. `winprint` passou a jogar no LOG a saida do PowerShell e do printui, para o motivo
   real da falha ficar visivel em vez de "erro" generico.
4. O dialogo abre como topmost, nada fica escondido atras dele.

## Correcao da 6.18.25 - IP declarado x endereco que responde

Os dois snapshots mostram o mesmo MAC (F6:5A:C7:4E:D8:22) com IPs diferentes:

    11:30:06  ip 192.168.1.201    gw 192.168.1.1
    11:31:42  ip 192.168.123.100  gw 192.168.123.1

Ou seja: o SAVE gravou o IP novo, mas o aparelho continua respondendo no endereco
antigo e passa a **declarar** o novo. Era o mesmo comportamento do Elgin i9.

Antes o app escrevia no IP declarado - que nao tem rota - e por isso falhava.

Agora:

- `xp_find` guarda `endpoint_ip` (quem respondeu) separado de `ip` (o declarado);
- `cfg_xp` envia o SAVE para `endpoint_ip`;
- o card mostra `192.168.123.100` e, abaixo, `responde em 192.168.1.201`;
- o dialogo avisa "este aparelho responde em X mas declara Y";
- a confirmacao consulta os dois enderecos e, se o MAC bater e o declarado for o IP
  novo, considera gravado - avisando que talvez seja preciso reiniciar o aparelho.

## 6.18.25 - gravacao revertida para a base que funcionava

Eu quebrei o que estava funcionando. Duas mudancas minhas na gravacao do XP0001:

1. **payload**: troquei `mac[:5] + 0x6D + 0x20` por `mac(6) + 0x20`.
2. **transporte**: troquei o broadcast `255.255.255.255` por unicast no IP do card.

O unicast foi o que matou. Quando o aparelho fica com IP de outra faixa
(`192.168.123.100`) mas continua respondendo na faixa do PC (`192.168.1.201`), o
pacote ia para um endereco sem rota e nunca chegava. No broadcast ele chegava.

As duas funcoes foram restauradas **byte a byte** como estavam no 6.16:

- `_build_xp_save_payload`: 11 + 5 bytes de MAC + `6D 20` + IP + mascara + gateway +
  porta LE + NUL = 33 bytes.
- `cfg_xp`: 3 envios para `255.255.255.255:9000`, confirmacao por FIND tambem em
  broadcast, casando pelos **5 primeiros bytes** do MAC.

O que continua da versao nova (so leitura, nao interfere em gravacao):

- parser do FOUND pula o NUL antes do MAC (corrige `00:F6:5A:C7:4E:D8`);
- `endpoint_ip` mostrado no card;
- mini-LOG dentro do dialogo e IPs do PC;
- instalacao pelo driver generico.

## 6.18.25 - duas impressoras na mesma rede

O payload continua **identico ao da base** (`5 bytes do MAC + 6D 20`), provado por
teste. O que muda e so para onde o pacote vai:

- **switch ligado (padrao)**: envio em **unicast** para o `endpoint_ip` - o endereco
  que de fato respondeu ao FIND. A outra impressora da rede nao recebe nada, entao
  da para alterar uma de cada vez.
- **switch desligado**: broadcast `255.255.255.255`, exatamente como a versao antiga.
- **se o unicast nao confirmar**: o app repete em broadcast automaticamente, para
  nunca perder o comportamento que ja funcionava.

O switch fica no dialogo de configuracao, abaixo de "usar DHCP", e vem ligado.

## 6.18.25 - a confirmacao estava atras da janela

O aviso pos-gravacao existia mas ficava **atras** do dialogo de configuracao, entao
parecia que nada tinha acontecido.

Agora:

- o dialogo **Confirmar** abre como filho de quem chamou, em topmost, com lift e focus;
- entrou um **aviso flutuante** (toast) no topo da tela mostrando a etapa:
  `gravando...` -> `confirmando 192.168.x...` -> `Confirmado: <mac> agora responde em X`
  em verde, ou `FALHOU: ...` em vermelho;
- se gravou mas o aparelho ainda nao responde no IP novo: aviso ambar
  `Gravado, mas nada respondeu em X - card mantido`.

## 6.18.25 - dois switches na gravacao do XP0001

Lido do log de campo (11:44):

- o SAVE em **unicast para 192.168.123.100 nao foi aplicado** (o aparelho seguiu
  declarando .123.100 por 4 s);
- o SAVE em **broadcast foi aplicado na hora** (a confirmacao ja voltou de
  192.168.1.100).

Ou seja: este modelo so obedece o SAVE quando ele chega por broadcast. O fallback
automatico foi o que salvou a gravacao.

Como broadcast chega em todas as impressoras, a unica forma de isolar e o
**identificador** dentro do pacote. Por isso entrou um segundo switch:

- `enviar so para esta impressora` (unicast) - ligado por padrao, cai para broadcast
  sozinho quando nao confirma;
- `identificar pelo MAC completo (6 bytes)` - **desligado por padrao** (payload da
  base). Ligue se a outra impressora tambem mudar; nesse caso o pacote passa a levar
  o MAC inteiro + `20` em vez de 5 bytes + `6D 20`.

O LOG agora registra qual identificador foi usado:

    XP0001 identificador: 5 bytes + 6D (base)
    XP0001 identificador: MAC completo (6 bytes)

## 6.18.25 - confirmacao sem janela

A janela "Confirmar" continuava aparecendo atras em algumas situacoes (janela
topmost + dialogo modal).

Agora **nao existe mais janela de confirmacao** no fluxo de gravar:

1. primeiro clique em **Gravar configuracao** -> o botao fica ambar com o texto
   "Clique de novo para confirmar";
2. segundo clique (dentro de 5 s) -> grava;
3. se nao clicar, ele volta ao normal sozinho.

O mesmo vale para **Gravar via Goldensky**. Nada mais pode ficar escondido atras de
outra janela, porque nao ha outra janela.

## 6.18.25

1. **A instalacao no Windows nunca sumiu** - ela estava fora da area visivel: a janela
   de configuracao tinha altura fixa (480x580) e, com o mini-LOG e os dois switches
   empilhados, o bloco "Instalar no Windows (driver generico)" saia abaixo da borda.
   Agora a janela abre em 520x720 (820 no Epson) e e **redimensionavel**.

2. **Switches removidos.** Nao existe mais "enviar so para esta impressora" nem
   "identificar pelo MAC completo".

3. **Gravacao separada por MAC, automatica.** Toda gravacao identifica a impressora
   pelo proprio MAC, sem escolha do usuario:

   - 1a tentativa: MAC completo (6 bytes) + `20`, em broadcast;
   - 2a tentativa: layout antigo (5 bytes + `6D 20`), em broadcast - garantia de que
     nao fica pior que a versao que funcionava.

   O LOG mostra qual foi usado:

       XP0001 identificador: MAC completo (F6:5A:C7:4E:D8:22)

4. Nada mais foi removido: instalar/remover no Windows, mini-LOG, IPs do PC,
   confirmacao em dois cliques, toast e a varredura por faixa seguem iguais.

## 6.18.25 - dialogo de configuracao refeito

Reescrito do zero em vez de remendar. Estrutura:

    topo    - protocolo, IP, IPs do PC, avisos (fixo)
    corpo   - ROLAVEL: campos, Ler, Gravar, Instalar no Windows, blocos por modelo
    rodape  - mini-LOG e botao Fechar (fixo)

Como o corpo rola e a janela e redimensionavel (560x720), nenhum bloco fica fora de
alcance - era o que escondia o "Instalar no Windows".

Continua tudo: ler do equipamento, gravar (confirmacao em dois cliques), instalar e
remover pelo driver generico, senha e gravacao do Goldensky, replay do Epson com
carregar captura e WebConfig, e o mini-LOG.

## 6.18.25 - confirmacao por nova pesquisa

Antes, depois de gravar, o app procurava o aparelho **no IP novo**. Quase sempre
falhava: no instante da gravacao a impressora derruba o endereco e leva alguns
segundos para voltar - a procura chegava antes dela.

Agora:

1. grava;
2. aviso `alteracao enviada - aguardando o aparelho voltar...`;
3. espera 4 s;
4. **refaz a descoberta inteira** (broadcast + todos os protocolos);
5. recarrega os cards e compara por MAC: `MAC F6:5A:...: 192.168.1.100 -> 192.168.1.205`;
6. se nao voltar: aviso ambar para pesquisar de novo em alguns segundos.

Nao existe mais sondagem de IP especifico para confirmar.

## 6.18.25

1. **Espera de 8 s** depois de gravar (era 4 s) antes de refazer a pesquisa.
2. **Escolha de driver na instalacao.** O bloco "Instalar no Windows" agora tem:

   - lista de drivers instalados (`Get-PrinterDriver`), aberta ja com
     **Generic / Text Only**;
   - se existir um driver cujo nome tenha **POS** e **80**, ele e selecionado
     automaticamente (ex. `POS-80`, `POS-80C`);
   - botao **Adicionar driver...** que pede o arquivo `.inf` e roda
     `pnputil /add-driver "<inf>" /install` (com `printui.dll /ia` como alternativa);
   - depois de instalar o .inf, a lista e recarregada e o driver novo fica escolhido.

   O botao **Instalar** usa o driver que estiver selecionado na lista.

## 6.18.25 - instalador do driver dentro do app

`pos_printer_driver_setup.exe` e Inno Setup (build 2016) e o conteudo esta comprimido
- nao da para ler o nome do driver de fora. Entao o app passou a **rodar o proprio
instalador** em modo silencioso:

    pos_printer_driver_setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-

Ha dois caminhos na janela de configuracao:

1. **Adicionar driver...** - aceita `.exe` (instalador do fabricante) ou `.inf`.
   - `.exe`: roda silencioso e depois recarrega a lista de drivers;
   - `.inf`: `pnputil /add-driver "<inf>" /install`.
2. **Instalar driver do pacote: <nome>** - aparece sozinho quando existe um
   `*driver*.exe` ou `*pos*.exe` na mesma pasta do ConectaPrint. Basta copiar o
   `pos_printer_driver_setup.exe` para a pasta e o botao aparece.

Depois de instalar, o driver entra na lista, e o botao **Instalar** cria a fila com ele.

## 6.18.25 - por que a repesquisa nao funcionava

Nao era a espera. Era o retorno da thread sendo **apagado**.

    elif self._pendente:
        self._pendente(valor)     # <- isso chamava _aplicado
    self._pendente = None         # <- e isso apagava o callback que _aplicado
                                  #    acabou de registrar para a repesquisa

O `_aplicado` agendava a pesquisa nova, e a linha seguinte zerava justamente esse
agendamento. A pesquisa rodava, mas o resultado nao tinha mais para onde voltar - a
tela nunca atualizava.

Agora o `_drena` guarda o callback **antes** de limpar e chama depois.

Alem disso, `Descobrir` e a repesquisa passaram a usar a **mesma rotina**
(`_coleta_rede` + `_aplica_descoberta`), entao a repesquisa faz exatamente o que o
botao Descobrir faz: broadcast, todos os protocolos e varredura TCP 9100.

## Checagem de IP em uso

Antes de gravar, o app testa o IP de destino (`ping` de 700 ms + cache ARP):

    ATENCAO: 192.168.1.50 ja responde na rede - pode dar conflito
    192.168.1.50 livre (checado)

O aviso e amarelo e nao bloqueia: voce ja confirmou no segundo clique. Ele so evita
escolher um IP que ja tem equipamento.

## Drivers

A escolha de driver continua: a lista mostra os drivers ja instalados, com
`Generic / Text Only` como padrao quando nao ha nada melhor (POS-80 e afins sao
detectados e pre-selecionados).
