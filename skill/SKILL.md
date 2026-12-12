---
name: unissono
description: Uníssono — a mesma música ao mesmo tempo, sincronizada e equalizada por aparelho, numa TV de rede (Roku), em caixinhas Bluetooth e nos alto-falantes do PC (Windows), medida pelo microfone. Use quando pedirem música em vários aparelhos juntos, sincronizar, tirar eco ou atraso entre TV e caixinha, equalizar cada aparelho, ou o som de uma live do app da TV nas outras saídas.
---

# Uníssono

Tudo roda na pasta do projeto com `.venv\Scripts\unissono <comando>` (no Git Bash, `.venv/Scripts/unissono`). O `som` é o mesmo comando com o nome antigo.

**Antes de agir:**
- Se existir `local/CASA.md`, leia: são os aparelhos e as preferências desta casa. A configuração fica só no PC: `casa.json` (o que se configura), `estado.json` (o que o programa aprende) e `eq.json`.
- Quando algo falhar, leia `docs/PROBLEMAS-COMUNS.md` antes de tentar outra coisa.
- **Serve para** música numa sala, a partir de um PC com Windows que fica acordado. **Não serve para** vídeo, chamada ou jogo: tudo sai ~1,5–2 s depois, e pausar ou mudar o volume no app de música também. A tabela do que está provado e do que é experimental está no `README.md`.

## Primeira vez
1. `powershell -ExecutionPolicy Bypass -File instalar.ps1`: Python, ffmpeg, `svcl`, firewall, a skill e, com o consentimento do usuário, o cabo virtual (pede administrador). Pode rodar de novo.
2. `unissono configurar`: até 3 perguntas; acha a TV, as saídas, a origem e o microfone e grava o `casa.json`.
3. `unissono verificar`: o PC está pronto? Cada falha sai com a causa e o que fazer.
4. `unissono iniciar` com a música tocando no PC, e depois `unissono calibrar` (a completa, ~6 min). `unissono atalho` põe «Uníssono» (liga) e «Uníssono - desligar» na Área de Trabalho.

## Uso diário
- `unissono iniciar` (ou o atalho): liga em segundo plano. As saídas locais usam a calibração salva; a TV entra em ~30 s e é checada pelos bipes (experimental). O `registro/ligar.log` diz «sincronizado: N s».
- Enquanto toca, uma checagem curta pelos bipes a cada 10 min tenta manter a TV no lugar (experimental; `checagem_min` no `casa.json`; 0 desliga).
- `unissono estado`: ligado desde quando, a última conferência e os avisos, cada um com o que fazer.
- `unissono desligar`: para tudo e devolve o app de música ao aparelho padrão.

## Quando disserem que está fora de sincronia
1. `unissono conferir completa` (~2 min): mede sem aplicar e sai 0 se tudo está a até 20 ms. É o caminho provado. **Avise antes:** cala um aparelho de cada vez. O `unissono conferir` sem nada usa os bipes (~11 s, sem calar ninguém), mas é experimental.
2. Fora: `unissono calibrar` (a completa, ~6 min, provada) ou `unissono calibrar rapida` (~31 s). **Avise antes:** as duas calam um aparelho de cada vez. `unissono calibrar bipes` é experimental; a saída cujo bipe não se ouve bem cai sozinha para a rápida.
3. Sem microfone no PC (experimental): `unissono bipes` enquanto o celular grava, depois `unissono calibrar arquivo <gravação>`.
4. A TV não entrou («NÃO tocou» no registro, ou aviso no `estado`): `unissono tv`.

## Equalização e volume
- `unissono tipos` lista os tipos do canal geral (plano, rap, funk, rock, pop, voz, noite…); `unissono tipo <nome>` aplica na hora.
- Cada aparelho tem a sua curva no `eq.json` (filtros `[tipo, Hz, dB, Q]`; vale ao salvar e não mexe na sincronia). «Mais grave», «mais voz»: 1,5 a 3 dB por vez; somou mais de +3 dB, baixe o `ganho_db` na mesma medida.
- Caixinha pequena não serve de subwoofer: reforço de grave somado (canal geral + aparelho) faz estalar, mesmo com o limitador. Mantenha a soma até ~+5 dB e corte o subgrave nela (lowshelf 55 Hz −8 dB).
- Suba o volume pelas saídas (o `eq.json`, o Windows, a TV), não pelo app de música. O `conferir` mostra a folga de cada saída.

## Live que a TV passa no app dela (experimental)
`unissono live <canal>` toca a mesma live na caixinha e no PC; `unissono alinhar` acerta o atraso pelo microfone (calando um lado de cada vez); `unissono live parar` volta à música.

## Cuidados
- Calibrar com a música tocando e cada saída no volume de uso.
- Reiniciar o `ligar` muda o atraso da TV: se o registro não disser «sincronizado», rode `conferir completa` e, se preciso, `calibrar`.
- Os mudos de uma medição interrompida vencem sozinhos em 90 s; um ajuste errado volta pelo `estado.json.bak`.
- A caixinha que cai volta sozinha quando o Windows a devolve; o atraso dela pode mudar ~30 ms: rode `conferir completa`.
- Caixinha nova que o microfone «não ouve»: confira se o Windows a deixou muda ou em 0%.
- `unissono provar` faz um relatório anônimo (sem nomes, IP, serial nem MAC) para mandar a quem mantém o projeto.
