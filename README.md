<div align="center">

# Uníssono

**A mesma música, ao mesmo tempo, na TV, nas caixinhas Bluetooth e nos alto-falantes do PC — sincronizados pelo microfone e cada um com a sua equalização.**

[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](#o-que-você-precisa)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

</div>

---

Você toca a música no PC (Spotify, YouTube Music, o que for) e ela sai **junto** na TV Roku da sala, nas caixinhas Bluetooth e nos alto-falantes do próprio PC, sem eco entre eles. O microfone do PC mede o atraso de cada aparelho e o Uníssono acerta tudo para cair no mesmo instante. Cada aparelho ganha a sua equalização, com um limitador para não distorcer.

## Sumário
- [O que você precisa](#o-que-você-precisa)
- [Instalação](#instalação)
- [Primeiro uso](#primeiro-uso)
- [Como funciona](#como-funciona)
- [Comandos](#comandos)
- [Equalização e perfis](#equalização-e-perfis)
- [Outras opções do casa.json](#outras-opções-do-casajson)
- [Para que serve e para que não serve](#para-que-serve-e-para-que-não-serve)
- [Provado, experimental e não suportado](#provado-experimental-e-não-suportado)
- [Problemas comuns](#problemas-comuns)
- [Usando com um agente de IA](#usando-com-um-agente-de-ia)
- [Como contribuir](#como-contribuir)
- [Licença](#licença)

## O que você precisa
- **Um PC com Windows 10 ou 11** que fique ligado e acordado enquanto toca (o Uníssono não deixa ele dormir enquanto está ligado).
- **Um microfone no PC** (o do notebook, o de uma webcam ou um USB; não pode ser Bluetooth). É por ele que a sincronia é medida.
- **Pelo menos um destes:**
  - uma **TV com Roku** (Roku TV ou aparelho Roku) **na mesma rede** do PC, com o app **Roku Media Player** instalado;
  - **caixinhas Bluetooth** pareadas com o PC;
  - os **alto-falantes do próprio PC**.
- **Um app de música no PC** (Spotify, YouTube Music no navegador, etc.).
- **Uma saída de som que ninguém ouve**, para ser a «origem»: um dongle ou fone USB sem nada ligado, a saída de um monitor sem caixas, ou o cabo virtual VB-CABLE (o instalador oferece; experimental como origem).

## Instalação
1. Baixe este repositório (botão **Code → Download ZIP**, ou `git clone` com o endereço desta página) e abra a pasta.
2. Na pasta, abra o PowerShell e rode:
   ```powershell
   powershell -ExecutionPolicy Bypass -File instalar.ps1
   ```
   O instalador confere cada passo e pula o que já está pronto (pode rodar de novo sem estragar nada):
   1. **Python 3.12 ou mais novo** (pelo winget, só para o seu usuário, se faltar);
   2. o ambiente **`.venv`** com as versões travadas (`requirements.txt`) e os comandos **`unissono`** e `som` (apelido);
   3. o **ffmpeg** (winget `Gyan.FFmpeg`);
   4. o **`svcl`** da NirSoft (controla as saídas de som do Windows), em `ferramentas\`, conferido pelo SHA-256;
   5. o cabo virtual **VB-CABLE**, **só se você aceitar** (pede administrador; nunca vira o aparelho padrão);
   6. uma **regra do firewall** só na rede **privada**, só para o Python que roda o Uníssono e só nas portas dele (se a rede estiver como Pública, só avisa);
   7. a **skill** para agentes de IA (veja [abaixo](#usando-com-um-agente-de-ia));
   8. um **autoteste**.

   Opções: `-Simular` (só mostra os passos), `-SemPerguntas`, `-CaboVirtual` / `-SemCaboVirtual`, e `-Desinstalar` (tira só o que ele pôs; a sua configuração só sai se você disser que sim).

O `svcl` e o VB-CABLE são de terceiros: o instalador baixa dos sites oficiais e eles não vêm neste repositório.

## Primeiro uso
Todos os comandos rodam na pasta do projeto:

```powershell
.venv\Scripts\unissono configurar    # até 3 perguntas: acha a TV, as saídas, a origem e o microfone
.venv\Scripts\unissono verificar     # o PC está pronto? cada falha vem com a causa e o que fazer
.venv\Scripts\unissono iniciar       # liga em segundo plano (a TV entra em ~30 s)
.venv\Scripts\unissono calibrar      # com a música tocando: mede e acerta o atraso de cada aparelho (~6 min)
.venv\Scripts\unissono atalho        # põe «Uníssono» e «Uníssono - desligar» na Área de Trabalho
```

- O `configurar` grava `casa.json` e `eq.json`, que ficam **só no seu PC** (fora do git). Ele nunca troca um `casa.json` que já existe sem `--forcar`; com `--simular`, só mostra o que gravaria.
- **Antes de calibrar:** a música tem de estar tocando e cada aparelho no volume em que você vai ouvir. A calibração **cala um aparelho de cada vez** por alguns segundos: é normal.
- Depois disso, no dia a dia, basta o atalho «Uníssono» (ou `unissono iniciar`) e dar play no app de música. Ao ligar, o Uníssono parte da calibração salva e confere a TV sozinho (veja [a checagem pela âncora](#a-checagem-pela-âncora)). Para parar: «Uníssono - desligar» (ou `unissono desligar`), que devolve o app de música ao aparelho de som padrão.

## Como funciona

<p align="center"><img src="docs/esquema.svg" alt="Esquema: app de música → origem → Uníssono → TV pela rede e saídas locais com o atraso da TV; o microfone mede cada aparelho" width="820"></p>

1. O app de música toca numa **origem**: uma saída do Windows que ninguém ouve.
2. O Uníssono **captura** esse som e:
   - manda para a **TV** como MP3 ao vivo, por um **servidor de mídia DLNA** próprio («Notebook» → «Som do notebook»), que ele mesmo abre no **Roku Media Player** pelo controle de rede da Roku;
   - toca nas **saídas locais** (caixinhas, alto-falantes do PC) com o **mesmo atraso da TV**, mais um ajuste fino por aparelho. Cada saída confere a própria hora o tempo todo e só corrige quando sai mais de **30 ms** do lugar: uma folga menor (3 ms) fazia a saída corrigir toda hora, e cada correção era um estalo.
3. A TV é sempre a mais lenta (~1,5–2 s de buffer), então ela é a **referência**: todos os outros esperam por ela.
4. O **microfone** do PC ouve cada aparelho e o `calibrar` acerta o atraso de cada um.
5. Cada aparelho passa pela sua **equalização** (de fase linear: mexer nela não muda a sincronia) e por um **limitador**.
6. Ao ligar e de tempos em tempos, a **checagem pela âncora** mede a TV contra uma saída de medida limpa e desloca todas as saídas locais juntas.

### A checagem pela âncora
*Experimental.* De uma ligação para outra, quem muda de atraso é a TV; as saídas locais andam juntas. Por isso, ao ligar, o Uníssono não recalibra tudo: mede só a **TV** e **uma saída de medida limpa** (a «âncora»; em geral os alto-falantes do PC, perto do microfone), 2 × 12 s cada, e desloca todas as saídas locais pelo mesmo tanto. Leva ~1 min, e **as outras saídas ficam caladas enquanto ela mede**.

- **Ao ligar:** a checagem logo que a TV entra e um ajuste fino ~2,5 min depois (no começo a TV ainda «anda» uns 15–20 ms).
- **Enquanto toca:** de novo aos **15** e **30 min** e depois **a cada 60 min**. Depois de assentar, a TV anda num ritmo quase constante (da ordem de 20 ms a cada 15 min); a soma das correções dá esse **ritmo da TV**, e as saídas locais passam a acompanhá-lo sozinhas entre uma checagem e outra.
- **Ajustes no `casa.json`:** `"ancora": "<nome da saída>"` escolhe a âncora; `"checagem_min": N` fixa o intervalo (0 desliga a checagem periódica); `"checagem": "rapida"` mede todas as saídas pela calibração rápida; `"checagem": "bipes"` usa os bipes (experimental, sem calar ninguém). Com esses dois, a checagem periódica só roda se houver `checagem_min`.
- Ainda falta a prova longa (várias ligações seguidas e 1 h tocando, com conferência a cada 15 min). Se o `registro/ligar.log` não disser «sincronizado», rode `unissono conferir`.

Detalhes técnicos em [docs/COMO-FUNCIONA.md](docs/COMO-FUNCIONA.md).

## Comandos
`.venv\Scripts\unissono <comando>` (ou `python -m som <comando>` com o Python do `.venv`).

| Comando | O que faz |
|---|---|
| `configurar [--simular] [--forcar] [--sem-perguntas] [--sem-tv]` | assistente: acha TV, saídas, origem e microfone; grava `casa.json` e `eq.json` |
| `verificar` | confere se o PC está pronto (só lê: não toca som nem muda nada) |
| `iniciar` | liga em segundo plano, sem janela (é o que o atalho faz) |
| `ligar` | o mesmo, no terminal (Ctrl+C para) |
| `desligar` | para tudo, tira os mudos e devolve o app de música ao aparelho padrão |
| `estado` | está ligado? desde quando, última conferência e avisos (com o que fazer) |
| `atalho` | cria «Uníssono» e «Uníssono - desligar» na Área de Trabalho |
| `calibrar` | **calibração completa** pelo microfone (~6 min; cala um aparelho de cada vez) |
| `calibrar rapida` | uma passada só (~31 s); menos precisa |
| `calibrar bipes` | *experimental:* bipes por cima da música, ~10 s, sem calar ninguém |
| `conferir` | **teste de volta**: mede sem mudar nada, calando um aparelho de cada vez; sai 0 se tudo está a até 20 ms (~2 min). `conferir completa` é o mesmo |
| `conferir bipes` | *experimental:* o mesmo pelos bipes (~11 s, sem calar ninguém) |
| `tv` | reabre o «Som do notebook» na TV |
| `tipos` / `tipo <nome>` | lista / aplica um tipo de equalização no canal geral |
| `medir` | uma medida de atraso pelo microfone |
| `bipes` + `calibrar arquivo <gravação>` | *experimental:* calibrar com o celular como microfone |
| `gravar [min]` + `comparar <áudio>` | *experimental:* conferir com uma gravação do celular |
| `live <canal>` / `alinhar` / `live parar` | *experimental:* o som de uma live que a TV passa no app Kick, também nas outras saídas |
| `provar [saída\|tudo]` | relatório **anônimo** para mandar a quem mantém o projeto (não toca som) |

## Equalização e perfis
A equalização fica no `eq.json` (exemplo em [`eq.exemplo.json`](eq.exemplo.json)) e vale **na hora** ao salvar, sem mexer na sincronia.

**Padrão: plana, de fábrica.** Sem filtros e com ganhos em 0 (ou negativos), cada aparelho toca como veio. Só equalize se quiser mudar o som, e de leve:

```json
{
  "Todas":    { "tipo": "plano", "ganho_db": -6, "filtros": [] },
  "TV":       { "ganho_db": 0, "filtros": [["peak", 3000, 2, 1.0]] },
  "CAIXINHA": { "ganho_db": 0, "filtros": [], "limitador": true, "caixa_pequena": true },
  "PC":       { "ganho_db": -2, "filtros": [["highshelf", 8000, 2, 0.7]], "limitador": true }
}
```

- **Filtros:** `[tipo, Hz, dB, Q]`, com `tipo` = `peak`, `lowshelf`, `highshelf`, `lowpass` ou `highpass`. Os dois últimos são cortes de 12 dB/oitava (o dB não conta; use 0); repetir o mesmo filtro soma a inclinação (3 vezes = 36 dB/oitava). Os nomes são os `nome` das saídas no `casa.json`; `"mudo": true` cala uma saída.
- **Canal geral** («Todas»): vale para todos e **se soma** ao de cada aparelho. `unissono tipos` lista os tipos prontos (`plano`, `rap`, `funk`, `rock`, `latina`, `eletronica`, `pop`, `voz`, `noite`) e `unissono tipo <nome>` aplica na hora. Perfis próprios vão em `eq-tipos.local.json` (só no seu PC), no mesmo formato do [`eq-tipos.json`](eq-tipos.json).
- **Limitador** (`"limitador": true`): segura o pico depois da EQ para não cortar o sinal. `"limitador_teto_db": -6` baixa o teto daquela saída (o padrão é −1 dBFS); ele só baixa o volume, nunca sobe. O limitador protege o **sinal**, não o alto-falante.
- **Dicas:** mexa de 1,5 a 3 dB por vez; se o reforço somar mais de +3 dB, baixe o `ganho_db` na mesma medida. Suba o volume pelas saídas (o Windows, a TV, o `ganho_db`), não pelo app de música. O `conferir` mostra a folga de cada saída.

### Caixinha pequena: protegida
Grave somado (canal geral + aparelho) e ganho alto fazem uma caixinha Bluetooth pequena **estalar e chiar, e podem estragá-la**, mesmo com o limitador. Por isso o Uníssono trava a curva dela:

- vale para a saída com `"caixa_pequena": true` no `eq.json` (o `configurar` marca toda saída Bluetooth) e, sem a marca, para toda saída de tipo `bluetooth` no `casa.json`;
- **abaixo de 200 Hz, nunca acima do original** (nenhum reforço de grave), e **no máximo +3 dB no resto**, já contando o ganho, qualquer que seja o perfil;
- para tirar a trava de uma caixa grande de verdade, ponha `"caixa_pequena": false` nela.

**Caixinha pequena não é subwoofer.** Se quiser usá-la «como sub» sem estourar, a regra é **só cortar, nunca somar grave**:

1. Meça com `testes/medir_thd.py <saída>`: ele acha, por frequência, até onde ela toca limpo (THD abaixo de ~10%).
2. Corte o que vem abaixo da frequência limpa com `["highpass", f, 0, 0.707]` repetido 3 vezes, ligue o `"limitador": true` e ponha o `"limitador_teto_db"` no nível em que a THD ainda fica baixa.
3. Se a frequência limpa ficar acima de ~150 Hz, ela não faz grave de sub: um passa-baixa ali deixaria só o que ela estoura. O grave de verdade vai para a TV ou para uma caixa grande.
4. Confira com `testes/prova_grave.py <saída>`: toca uma faixa de grave pesado e mede o pico na saída (tem de ficar abaixo do teto) e os saltos (têm de ser 0).

> ⚠️ `medir_thd.py` e `prova_grave.py` **calam as outras saídas e tocam tons e grave pesado**: rode só quando ninguém estiver ouvindo.

## Outras opções do casa.json
- **Sem TV** (*experimental*): `"tv": {"tipo": "nenhuma"}` (o `configurar --sem-tv` já grava assim). Só as saídas locais tocam, e o codificador da TV nem abre. Se, com TV, o codificador dela cair, as saídas locais seguem tocando e fica um aviso no `unissono estado`.
- **Outros apps junto** (*experimental*): `"apps_extra": ["msedge.exe"]` prende esses apps na origem junto com o de música, e o `desligar` devolve todos ao aparelho padrão. Serve, por exemplo, para o som de um vídeo no navegador tocar em todos os aparelhos, mas **o vídeo fica ~1–2 s fora de sincronia com o som** (veja [para que não serve](#para-que-serve-e-para-que-não-serve)).
- **A checagem:** `ancora`, `checagem` e `checagem_min` (veja [a checagem pela âncora](#a-checagem-pela-âncora)).

## Para que serve e para que não serve
**Serve para** música numa **sala**: a mesma música, ao mesmo tempo, em vários aparelhos que o microfone do PC consegue ouvir.

**Não serve para:**
- **vídeo, chamada ou jogo:** todo o som sai **~1,5–2 s depois** (o atraso da TV), então não acompanha imagem nem conversa (o `apps_extra` leva o som de um vídeo para todos os aparelhos, mas fora de sincronia com a imagem);
- **controles imediatos:** pausar, pular e mudar o volume no app de música só se ouvem ~2 s depois;
- **várias salas**, ou aparelhos que o microfone não ouve: a calibração depende do microfone;
- **PC desligado ou dormindo:** é o PC que toca;
- **Mac e Linux:** ainda não.

## Provado, experimental e não suportado

| | |
|---|---|
| ✅ **Provado** (numa casa real) | Windows 11 · TV Roku pelo Roku Media Player com o servidor DLNA próprio · caixinhas Bluetooth · alto-falantes do notebook · calibração completa pelo microfone (`calibrar`, `conferir`) · equalização por aparelho com limitador, plana de fábrica por padrão · trava da caixinha pequena (nada de grave acima do original, no máximo +3 dB no resto) · instalador · `configurar` · `verificar` · `provar` |
| 🧪 **Experimental** (funcionou, mas sem prova repetida) | **captura que preenche com silêncio as amostras perdidas**, para a TV não esvaziar o buffer e saltar (provada só no teste sem som `testes/teste_relogio.py`; ainda sem a prova de 1 h tocando) · a checagem pela âncora ao ligar e aos 15, 30 e 60 min, com o ritmo da TV (falta a prova longa de várias ligações e 1 h tocando) · cortes `lowpass`/`highpass` e `limitador_teto_db` para usar uma caixinha «como sub» (provados numa caixinha só) · uso sem TV (`"tv": {"tipo": "nenhuma"}`) · `apps_extra` (outros apps junto com o de música) · calibração e conferência por bipes (`calibrar bipes`, `conferir bipes`, `checagem: "bipes"`) · o celular como microfone (`bipes` + `calibrar arquivo`, `gravar` + `comparar`) · a live (`live`, `alinhar`) · o cabo virtual VB-CABLE como origem |
| ❌ **Não suportado** | Bluetooth da TV direto para a caixinha (a Roku só pareia acessórios da Roku) · escuta privada da Roku (cala a TV) · Spotify Connect em vários aparelhos · TVs DLNA de outras marcas e Chromecast (ainda sem código) · TV sem rede · Mac e Linux |

## Problemas comuns
O guia completo está em **[docs/PROBLEMAS-COMUNS.md](docs/PROBLEMAS-COMUNS.md)**. Os mais comuns:

- **Eco entre a TV e as outras saídas:** `unissono conferir`; se estiver fora, `unissono calibrar` com a música tocando. Espere ~3 min depois de ligar: a TV ainda «anda» um pouco no começo.
- **Eco que volta minutos depois de sincronizar:** a captura da origem perdeu um trecho e a TV saltou. A versão nova preenche a perda com silêncio (*experimental*); veja o guia.
- **A TV não começa a tocar:** `unissono tv`. Se ficar em «carregando» e o PC tocar, é quase sempre o firewall: rode `unissono verificar` e confira se a rede está como **Privada**.
- **A caixinha caiu e voltou:** ela volta sozinha, mas o atraso dela pode mudar ~30 ms; rode `conferir`.
- **Caixinha nova não toca ou o microfone «não ouve» ela:** o Windows às vezes deixa o aparelho novo **mudo e em 0%** (e às vezes o põe como saída padrão). Confira no mixer de volume.
- **Caixinha chiando ou estalando:** cale a saída (`"mudo": true`) e tire o reforço de grave; veja [caixinha pequena](#caixinha-pequena-protegida).
- **Saídas caladas por ~1 min de vez em quando:** é a checagem pela âncora (aos 15, 30 e 60 min); `"checagem_min": 0` no `casa.json` desliga.

## Usando com um agente de IA
O Uníssono traz uma **skill** em [`skill/SKILL.md`](skill/SKILL.md): um roteiro para um agente de IA de terminal (que lê skills no formato `SKILL.md`) ligar, calibrar, conferir e equalizar o som por você, pedindo «põe a música em todo lugar», «está com eco», «mais grave na caixinha».

O instalador copia a skill para `~\.pi\agent\skills\unissono` e, se existir a pasta, para `~\.claude\skills\unissono`. Para outro agente, copie `skill/SKILL.md` para a pasta de skills dele. Anotações da sua casa para o agente (aparelhos, preferências) podem ir em `local/CASA.md`, que fica fora do git.

## Como contribuir
- **Testou na sua casa?** Rode `.venv\Scripts\unissono provar` (ou `provar tudo`). Ele grava em `registro/` um relatório **anônimo**: Windows, Python, o resultado do `verificar` e das últimas conferências, **sem** nomes de aparelhos, IP, serial nem MAC (se sobrar algum dado da casa, ele se recusa a gravar). Não toca som. Abra uma *issue* com o relatório e conte o que funcionou e o que não.
- **Achou um problema?** Abra uma *issue* com o sintoma, o que você fez e o relatório do `provar`.
- **Código:** os testes que não tocam som rodam assim, na pasta do projeto:
  ```powershell
  $env:PYTHONPATH = "."
  .venv\Scripts\python testes\teste_base.py
  ```
  (também `teste_configurar`, `teste_provar`, `teste_verificar`, `teste_uso`, `teste_religar`, `teste_volta`, `teste_relogio` e `teste_bipes`, este último mais longo). Os `testes/prova_*.py`, `testes/medir_*.py` e `teste_origem.py` tocam e cortam o som da casa: rode só quando ninguém estiver ouvindo.
- Nunca ponha no repositório o `casa.json`, o `estado.json`, o `eq.json`, o `registro/` ou o `local/`: são da sua casa (o `.gitignore` já os deixa de fora).

## Licença
[MIT](LICENSE). O `svcl` (NirSoft) e o VB-CABLE (VB-Audio) são de terceiros, com as licenças deles, e não vêm neste repositório.
