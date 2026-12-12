# Problemas comuns

Cada item diz o que você ouve ou vê e o que fazer. Antes de tudo, rode `unissono verificar`: ele só lê o PC (não toca som nem muda nada) e diz a causa provável de cada falha, com o que fazer.

Os comandos abaixo rodam na pasta do projeto: `.venv\Scripts\unissono <comando>`.

---

## Sincronia

### Eco entre a TV e as outras saídas
- Rode `unissono conferir completa` (~2 min; cala um aparelho de cada vez). Ele mede sem mudar nada e sai 0 se tudo está a até 20 ms.
- Se estiver fora: `unissono calibrar` (a completa, ~6 min) com a música tocando e cada aparelho no volume de uso.
- O `unissono conferir` sem nada usa os bipes (~11 s, sem calar ninguém), mas é **experimental**. Se ele e o `conferir completa` discordarem, vale o `completa`.

### Fica bom e, depois de um tempo, sai do lugar
- A TV não mantém o atraso sempre igual: logo depois de ligar ela ainda «anda» uns 15–20 ms por alguns minutos, e às vezes anda um pouco mais com o tempo.
- Espere ~3 min depois de ligar antes de calibrar.
- Se sair do lugar com o uso, recalibre. A checagem automática a cada 10 min (pelos bipes) tenta corrigir isso, mas é **experimental**; para desligá-la, ponha `"checagem_min": 0` no `casa.json`.

### Desliguei e liguei de novo, e a sincronia mudou
- É esperado: cada vez que o `ligar` abre, a TV monta um buffer de tamanho um pouco diferente (até ~100 ms de diferença).
- O `iniciar` já tenta acertar a TV pelos bipes ao ligar (**experimental**). Se o `registro/ligar.log` não disser «sincronizado», rode `unissono conferir completa` e, se preciso, `unissono calibrar`.

### A calibração mede valores absurdos (vários segundos, «força» muito baixa)
- A música precisa estar **tocando** no app de música durante a calibração. Com o app fechado ou pausado, a medida é descartada («origem em silêncio: a música está tocando?»).
- Confira se cada aparelho está no volume de uso e se o microfone do PC ouve todos.
- Uma caixinha que o microfone «não ouve» mesmo estando perto: veja «Caixinha nova não toca» abaixo.

### Uma saída para de tocar por alguns segundos durante a calibração
- Não é defeito: `calibrar`, `calibrar rapida` e `conferir completa` calam um aparelho de cada vez para medir.
- Se uma medição for interrompida no meio, o aparelho volta sozinho em até 90 s. `unissono desligar` também tira todos os mudos.

---

## TV

### A TV não começa a tocar («NÃO tocou» no registro)
- Rode `unissono tv`: ele abre de novo o Roku Media Player e escolhe o «Som do notebook».
- Se não der, escolha pelo controle: Roku Media Player → servidor «Notebook» → «Som do notebook».
- Confira se a TV e o PC estão na mesma rede e se o Roku Media Player está instalado na TV.

### A TV fica em «carregando» e nunca toca, mas o PC toca
- Quase sempre é o firewall do Windows. Rode `unissono verificar` e siga o que ele disser.
- A rede do PC precisa estar como **Privada** (Configurações > Rede e Internet).
- Se alguém recusou um dia o aviso do firewall para o Python, o Windows guarda uma regra que **bloqueia** o programa e vence a liberação. Apague essa regra em Segurança do Windows > Firewall > Configurações avançadas > Regras de Entrada (procure por «python»).

### Outra Roku da casa começou a tocar, ou alguém de fora pediu o som
- O Uníssono só atende o próprio PC e a TV cujo serial está no `casa.json`. Pedidos de outros aparelhos são recusados e viram um aviso no `unissono estado`.
- Sem TV no `casa.json`, ele nunca procura nem comanda uma Roku da rede.

---

## Caixinhas Bluetooth

### A caixinha caiu (bateria, distância) e voltou
- Ela volta a tocar sozinha quando o Windows a reconecta, e o volume do Windows dela volta a 100%.
- O atraso dela pode mudar ~30 ms na reconexão: rode `unissono conferir completa` e, se passar de 20 ms, `unissono calibrar`.

### A caixinha está muito baixa depois de reconectar
- O Windows às vezes baixa o volume dela ao reconectar. Se o `casa.json` tem o `svcl_id` e o `volume_windows` dela (o `configurar` já grava), o volume volta sozinho.
- Senão, suba pelo ícone de som do Windows.

### Caixinha nova não toca, ou o microfone «não ouve» ela
- Ao conectar um aparelho novo, o Windows às vezes o deixa **mudo e em 0%**. Abra o mixer de volume do Windows e confira.
- Pelo `svcl` (o instalador o põe em `ferramentas\`): `svcl /Unmute "<id>"` e `svcl /SetVolume "<id>" 100`, **com o id entre aspas**.

### Conectei uma caixinha nova e o Windows passou a tocar tudo nela
- O Windows costuma pôr o aparelho novo como saída padrão. Volte o padrão em Configurações > Sistema > Som (ou `svcl /SetDefault "<id>" all`); senão, o `desligar` devolve o app de música para ela.

### Estalos e «estouros» na caixinha pequena
- O reforço de grave se soma: o do canal geral («Todas») mais o do aparelho. Uma caixinha pequena não aguenta e distorce, mesmo com o limitador (ele só segura o pico do sinal, não o que o alto-falante suporta).
- Mantenha a soma do reforço de grave até ~+5 dB e corte o subgrave nela: `["lowshelf", 55, -8, 0.7]` no `eq.json`. Caixinha pequena não serve de subwoofer.

### Distorce ao subir o volume
- Ligue o limitador na saída (`"limitador": true` no `eq.json`).
- Suba o volume pelas saídas (o Windows, a TV, o `ganho_db` do `eq.json`), não pelo app de música. O `conferir` mostra a folga de cada saída.

---

## App de música

### Depois de desligar, o app de música ficou mudo
- Enquanto o Uníssono toca, o app de música vai para a «origem» (um aparelho que ninguém ouve). Ao desligar, ele volta ao aparelho padrão.
- Se o PC desligou ou o programa morreu no meio, o próximo comando do `unissono` devolve o app sozinho. Rode `unissono desligar` para garantir.

### Pausei (ou mudei o volume) e demorou para mudar
- É o atraso do sistema: tudo sai ~1,5–2 s depois, para acompanhar a TV. Por isso não serve para vídeo, chamada ou jogo.

---

## Instalação

### «No matching distribution found for numpy»
- O Uníssono pede Python 3.12 ou mais novo. O `instalar.ps1` instala o 3.13 pelo winget se não achar um que sirva.

### Erros de módulo do PowerShell («não foi possível carregar o módulo», «AuditToString já está presente»)
- Acontece quando o Windows PowerShell 5.1 é aberto de dentro do PowerShell 7. O `instalar.ps1` já corrige isso sozinho; se ainda falhar, rode-o num PowerShell aberto pelo menu Iniciar.

### `unissono verificar` diz que não dá para listar os microfones ou as saídas
- Confira em Configurações > Sistema > Som se os aparelhos aparecem. Se aparecem, rode de novo; se repetir, abra uma *issue* com o relatório do `unissono provar`.

---

## Nada disso resolveu
1. Rode `unissono provar`. Ele grava em `registro/` um relatório **anônimo** (Windows, Python, o resultado do `verificar` e das últimas conferências; sem nomes de aparelhos, IP, serial nem MAC). Não toca som.
2. Abra uma *issue* no GitHub com o sintoma e o relatório.

## Caminhos que não funcionam (não tente)
- **Bluetooth da TV direto para a caixinha:** a Roku só pareia fone ou caixa da própria Roku.
- **Escuta privada da Roku** (manda o som da TV ao celular ou PC): cala os alto-falantes da TV, então nunca toca nos dois.
- **Spotify Connect em vários aparelhos:** toca num aparelho por vez.
- **Mandar uma URL ao Roku Media Player:** o app abre mas não busca a URL; ele só toca o que acha num servidor de mídia (DLNA) ou num pen drive. Por isso o Uníssono tem um servidor DLNA próprio.
