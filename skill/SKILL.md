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
- `unissono iniciar` (ou o atalho): liga em segundo plano. As saídas locais usam a calibração salva; a TV entra e é checada pela âncora: mede só a TV e uma saída de medida limpa (a `ancora` do `casa.json`; sem ela, a primeira de tipo `local`, em geral os alto-falantes do PC), ~1 min, calando as outras enquanto mede, e desloca todas as saídas locais juntas. Um ajuste fino vem ~2,5 min depois. O `registro/ligar.log` diz «sincronizado: N s» e «ajuste fino».
- Checagem periódica pela âncora: aos 15 e 30 min e depois a cada 60 min (~1 min cada, calando as outras saídas). O ritmo da TV aprendido nelas faz as locais acompanharem entre uma e outra. `checagem_min` no `casa.json` fixa o intervalo (0 desliga); `checagem: "rapida"` mede todas pela rápida; `checagem: "bipes"` usa os bipes (experimental, sem calar ninguém).
- Sem TV: `"tv": {"tipo": "nenhuma"}` no `casa.json`; só as saídas locais tocam.
- Vídeo do navegador junto: `"apps_extra": ["msedge.exe"]` no `casa.json` prende e devolve esse app com o de música. O vídeo fica ~1,5–2 s fora de sincronia com o som; avise.
- `unissono estado`: ligado desde quando, a última conferência e os avisos, cada um com o que fazer.
- `unissono desligar`: para tudo e devolve o app de música ao aparelho padrão.

## Quando disserem que está fora de sincronia
**Avise antes:** `conferir`, `calibrar rapida` e `calibrar` calam um aparelho de cada vez.
1. `unissono conferir` (~2 min): mede sem aplicar e sai 0 se tudo está a até 20 ms da TV.
2. Fora: `unissono calibrar rapida` (~31 s); se não bastar, `unissono calibrar` (completa, ~6 min).
3. Experimental, sem calar ninguém: `unissono conferir bipes` e `unissono calibrar bipes` (com muitas saídas perto do microfone já deram número errado; confira com `conferir`).
4. Sem microfone no PC (experimental): `unissono bipes` enquanto o celular grava, depois `unissono calibrar arquivo <gravação>`.
5. A TV não entrou («NÃO tocou» no registro, ou aviso no `estado`): `unissono tv`.

## Equalização e volume
- **Padrão: EQ plana, de fábrica** (sem filtros, ganhos em 0 ou negativos). Só equalize se o usuário pedir; nunca reforce o grave numa caixinha. Para equilibrar, baixe o volume da saída mais alta e sincronize.
- `unissono tipos` lista os tipos do canal geral (plano, rap, funk, rock, pop, voz, noite…); `unissono tipo <nome>` aplica na hora.
- Cada aparelho tem a sua curva no `eq.json` (filtros `[tipo, Hz, dB, Q]`; vale ao salvar e não mexe na sincronia). «Mais grave», «mais voz»: 1,5 a 3 dB por vez; somou mais de +3 dB, baixe o `ganho_db` na mesma medida.
- Suba o volume pelas saídas (o `eq.json`, o Windows, a TV), não pelo app de música. O `conferir` mostra a folga de cada saída.
- **Caixinha pequena (Bluetooth portátil) não é subwoofer.** Nunca some reforço de grave nela (nem pelo canal geral) nem suba o ganho acima de 0 dB: estala, chia e pode estragar, mesmo com o limitador. O código já trava (`"caixa_pequena": true` no eq.json: nada de reforço abaixo de 200 Hz, no máximo +3 dB no resto). O grave vai para a TV ou para uma caixa grande. Estalou ou chiou: cale a saída (`"mudo": true`) e baixe o ganho antes de qualquer outra coisa.
- **Pediram a caixinha «de subwoofer» sem estourar: cortar, nunca somar.** Meça antes com `testes/medir_thd.py <saída>`, com o usuário avisado, porque cala as saídas e toca tons. Ache a frequência mais baixa em que ela fica limpa (THD abaixo de ~10%) e corte o que vem abaixo com `["highpass", f, 0, 0.707]` repetido 3 vezes (36 dB/oitava). Ligue `"limitador": true` com `"limitador_teto_db"` no nível em que a THD ainda fica baixa. Ele só baixa o volume, nunca sobe. Se a frequência limpa ficar acima de ~150 Hz, a caixinha não faz grave de sub: um passa-baixa ali deixaria só o que ela estoura. Use só o passa-alta e diga isso ao usuário. Prove com `testes/prova_grave.py <saída>`: o pico na saída tem de ficar abaixo do teto, com 0 saltos. Não teste enquanto o usuário escuta música.

## Live que a TV passa no app dela (experimental)
`unissono live <canal>` toca a mesma live na caixinha e no PC; `unissono alinhar` acerta o atraso pelo microfone (calando um lado de cada vez); `unissono live parar` volta à música.

## Cuidados
- Calibrar com a música tocando e cada saída no volume de uso.
- Reiniciar muda o atraso da TV: a checagem ao ligar já cuida; se o registro não disser «sincronizado», rode `conferir`.
- Os mudos de uma medição interrompida vencem sozinhos em 90 s; um ajuste errado volta pelo `estado.json.bak`.
- A caixinha que cai volta sozinha quando o Windows a devolve; o atraso dela pode mudar ~30 ms: rode `conferir`.
- Caixinha nova que o microfone «não ouve»: confira se o Windows a deixou muda ou em 0%.
- `unissono provar` faz um relatório anônimo (sem nomes, IP, serial nem MAC) para mandar a quem mantém o projeto.
