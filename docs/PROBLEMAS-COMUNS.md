# Problemas comuns

Cada item diz o que você ouve ou vê e o que fazer. Antes de tudo, rode `unissono verificar`: ele só lê o PC (não toca som nem muda nada) e diz a causa provável de cada falha, com o que fazer.

Os comandos abaixo rodam na pasta do projeto: `.venv\Scripts\unissono <comando>`.

---

## Sincronia

### Eco entre a TV e as outras saídas
- Rode `unissono conferir` (~2 min; cala um aparelho de cada vez). Ele mede sem mudar nada e sai 0 se tudo está a até 20 ms. (`conferir completa` é o mesmo.)
- Se estiver fora: `unissono calibrar rapida` (~31 s) ou `unissono calibrar` (a completa, ~6 min), com a música tocando e cada aparelho no volume de uso.
- O `unissono conferir bipes` usa os bipes (~11 s, sem calar ninguém), mas é **experimental**: com muitas saídas perto do microfone, já aceitou número errado. Se ele e o `conferir` discordarem, vale o `conferir`.

### Eco que volta minutos depois de sincronizar
- Sintoma: a sincronia fica certa e, minutos depois, a TV salta uns 0,3–0,4 s e o eco volta. O `registro/ligar.log` mostra a mensagem «captura perdeu N ms».
- Causa: quando o PC está ocupado, o Windows às vezes descarta um trecho da origem antes de o Uníssono ler. Antes, esse trecho simplesmente faltava: o som chegava à TV mais devagar que o tempo real, o buffer dela esvaziava e ela recarregava, saltando, enquanto as saídas locais não saltavam.
- Agora (*experimental*), o Uníssono percebe a perda e põe **silêncio do mesmo tamanho** no lugar, na TV e nas saídas locais: todos seguem no ritmo do relógio e ninguém sai do lugar. Foi provado só no teste sem som (`testes/teste_relogio.py`); a prova de 1 h tocando ainda falta.
- Se ainda acontecer: feche o que pesa no PC, rode `unissono conferir` e, se preciso, `unissono calibrar rapida`. Se o eco voltar sempre, abra uma *issue* com o relatório do `unissono provar` e o trecho do `ligar.log`.

### Fica bom e, depois de um tempo, sai do lugar
- A TV não mantém o atraso sempre igual: logo depois de ligar ela ainda «anda» uns 15–20 ms por alguns minutos e, depois de assentar, anda num ritmo quase constante (da ordem de 20 ms a cada 15 min).
- A checagem pela âncora (*experimental*) cuida disso: mede a TV contra uma saída de medida limpa aos 15 e 30 min e depois a cada 60 min, aprende o ritmo da TV e faz as saídas locais acompanharem entre uma checagem e outra.
- Espere ~3 min depois de ligar antes de calibrar à mão. Se sair do lugar mesmo assim, rode `unissono conferir` e, se preciso, `unissono calibrar rapida`.

### De vez em quando, só uma saída toca por ~1 min
- É a checagem pela âncora: ela cala as outras saídas enquanto mede a TV e a âncora (~1 min), ao ligar, ~2,5 min depois, aos 15 e 30 min e depois a cada 60 min.
- Para escolher a âncora: `"ancora": "<nome da saída>"` no `casa.json` (de preferência os alto-falantes do PC, perto do microfone). Para desligar a checagem periódica: `"checagem_min": 0`.

### Desliguei e liguei de novo, e a sincronia mudou
- É esperado: cada vez que o `ligar` abre, a TV monta um buffer de tamanho um pouco diferente (até ~100 ms de diferença).
- O `iniciar` religa com a calibração salva e acerta a TV sozinho pela âncora (*experimental*), com um ajuste fino ~2,5 min depois. Se o `registro/ligar.log` não disser «sincronizado» e «ajuste fino», rode `unissono conferir` e, se preciso, `unissono calibrar`.

### A calibração mede valores absurdos (vários segundos, «força» muito baixa)
- A música precisa estar **tocando** no app de música durante a calibração. Com o app fechado ou pausado, a medida é descartada («origem em silêncio: a música está tocando?»).
- Confira se cada aparelho está no volume de uso e se o microfone do PC ouve todos.
- Uma caixinha que o microfone «não ouve» mesmo estando perto: veja «Caixinha nova não toca» abaixo.

### Uma saída para de tocar por alguns segundos durante a calibração
- Não é defeito: `calibrar`, `calibrar rapida`, `conferir` e a checagem pela âncora calam aparelhos para medir.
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

### O programa parou numa casa sem TV
- Numa versão antiga, o codificador da TV abria mesmo sem TV, podia cair sem ninguém ouvindo e levava o `ligar` junto.
- Agora, com `"tv": {"tipo": "nenhuma"}` no `casa.json` (o `configurar --sem-tv` grava assim), o codificador nem abre e só as saídas locais tocam (*experimental*). Se você não usa TV, confira que o `casa.json` está assim.
- Com TV, se o codificador dela cair, as saídas locais seguem tocando e fica um aviso no `unissono estado`: desligue e ligue de novo para a TV voltar.

### Outra Roku da casa começou a tocar, ou alguém de fora pediu o som
- O Uníssono só atende o próprio PC e a TV cujo serial está no `casa.json`. Pedidos de outros aparelhos são recusados e viram um aviso no `unissono estado`.
- Sem TV no `casa.json`, ele nunca procura nem comanda uma Roku da rede.

---

## Caixinhas Bluetooth

### A caixinha caiu (bateria, distância) e voltou
- Ela volta a tocar sozinha quando o Windows a reconecta, e o volume do Windows dela volta a 100%.
- O atraso dela pode mudar ~30 ms na reconexão: rode `unissono conferir` e, se passar de 20 ms, `unissono calibrar rapida`.

### A caixinha está muito baixa depois de reconectar
- O Windows às vezes baixa o volume dela ao reconectar. Se o `casa.json` tem o `svcl_id` e o `volume_windows` dela (o `configurar` já grava), o volume volta sozinho.
- Senão, suba pelo ícone de som do Windows.

### Caixinha nova não toca, ou o microfone «não ouve» ela
- Ao conectar um aparelho novo, o Windows às vezes o deixa **mudo e em 0%**. Abra o mixer de volume do Windows e confira.
- Pelo `svcl` (o instalador o põe em `ferramentas\`): `svcl /Unmute "<id>"` e `svcl /SetVolume "<id>" 100`, **com o id entre aspas**.

### Conectei uma caixinha nova e o Windows passou a tocar tudo nela
- O Windows costuma pôr o aparelho novo como saída padrão. Volte o padrão em Configurações > Sistema > Som (ou `svcl /SetDefault "<id>" all`); senão, o `desligar` devolve o app de música para ela.

### Caixinha chiando ou estalando
- **Primeiro, proteja a caixinha:** cale a saída (`"mudo": true` no `eq.json`, vale na hora) e baixe o `ganho_db`. Grave pesado e ganho alto por muito tempo podem estragar uma caixinha pequena.
- **Estalos com grave forte:** o reforço de grave se soma, o do canal geral («Todas») mais o do aparelho. A caixinha pequena não aguenta e distorce, mesmo com o limitador (ele só segura o pico do sinal, não o que o alto-falante suporta). Volte à EQ plana de fábrica. A trava da caixinha pequena (`"caixa_pequena": true`, ou saída de tipo `bluetooth`) já impede grave acima do original e mais de +3 dB no resto.
- **Chiado em todas as saídas ao mesmo tempo:** confira se cada aparelho, tocando direto (sem o Uníssono), está limpo. Cada saída só corrige a própria hora quando sai mais de 30 ms do lugar, porque cada correção pula amostras e soa como um estalo (com uma folga de 3 ms, ela corrigia toda hora e chiava). Se estiver limpo direto e chiar pelo Uníssono, abra uma *issue* com o relatório do `unissono provar`.
- Se o chiado continuar mesmo com a caixinha tocando direto do celular, pode ser o alto-falante (ou o rádio Bluetooth) dela.

### A caixinha pequena não toca grave
- É do tamanho dela: uma caixinha Bluetooth pequena costuma tocar limpo só de ~150–250 Hz para cima. Abaixo disso, ela distorce, e o subgrave nem chega ao microfone.
- Ela não serve de subwoofer, e somar grave nela é o que faz estalar. A trava da caixinha pequena não deixa o grave passar do original.
- Para usá-la «como sub» sem estourar, só cortes: meça com `testes/medir_thd.py <saída>`, corte abaixo da frequência limpa com `["highpass", f, 0, 0.707]` repetido 3 vezes e ponha um `"limitador_teto_db"`; confira com `testes/prova_grave.py <saída>` (veja o [README](../README.md#caixinha-pequena-protegida)). Os dois **calam as outras saídas e tocam tons e grave pesado**: rode só quando ninguém estiver ouvindo.
- Grave de verdade vem da TV ou de uma caixa grande.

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

### Quero o som de um vídeo do navegador em todos os aparelhos
- Ponha `"apps_extra": ["msedge.exe"]` (ou o executável do seu navegador) no `casa.json` (*experimental*): o `ligar` prende esse app na origem junto com o de música e o `desligar` devolve todos.
- O vídeo fica **~1–2 s fora de sincronia** com o som, porque o som espera pela TV.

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
