# Como o Uníssono funciona

Um resumo técnico para quem quer entender ou mexer no código. Para usar, o [README](../README.md) basta.

![Esquema](esquema.svg)

## A ideia
A TV de rede é sempre o aparelho mais lento: entre receber o som e tocá-lo, ela guarda um buffer de ~1,5–2 s que não dá para diminuir. Em vez de apressar a TV, o Uníssono **atrasa todo o resto** para cair junto com ela. O microfone do PC mede quanto cada aparelho está atrás ou à frente, e o programa ajusta.

## O caminho do som
1. **Origem.** O app de música toca numa saída do Windows que ninguém ouve (um dongle USB sem fone, a saída de um monitor, ou o cabo virtual VB-CABLE). O `ligar` prende o app nessa saída pelo `svcl` (NirSoft) e devolve ao aparelho padrão quando para. Um processo «vigia» devolve o app mesmo se o `ligar` morrer.
2. **Captura.** O som da origem é lido por loopback (WASAPI, pela biblioteca `soundcard`). Para o loopback não parar entre músicas, o servidor toca silêncio contínuo na origem.
3. **TV.** O som vira MP3 ao vivo (ffmpeg, 192 kbps) servido em `http://<PC>:<porta_som>/som.mp3`. Um servidor de mídia UPnP/DLNA mínimo (`som/dlna.py`) anuncia um único item, «Som do notebook». O `som/roku.py` usa o controle de rede da Roku (ECP, porta 8060) para ligar a TV, abrir o Roku Media Player (app 2213) e escolher esse item. A TV só é considerada «tocando» quando ela de fato pede o `/som.mp3`. Sem TV (`"tv": {"tipo": "nenhuma"}`), o ffmpeg nem abre; se o codificador da TV cair, ele avisa e as saídas locais seguem tocando.
4. **Saídas locais.** Cada caixinha Bluetooth ou alto-falante do PC tem a sua thread. Cada pedaço de som carrega o instante em que entrou na linha do tempo da origem (pela contagem de amostras, não pelo relógio de chegada) e é tocado em `instante + atraso_base + extra[saída]`. A hora em que o pedaço vai soar de verdade é «agora + o que já está na fila do aparelho» (`currentpadding`). A correção só age fora de uma folga de **30 ms** para cada lado: adiantado mais que isso, entra silêncio na medida; atrasado mais que isso, o pedaço é descartado. A leitura da fila varia mais que alguns ms, e com uma folga de 3 ms a saída corrigia toda hora, pulando amostras: cada pulo era um estalo.
5. **Equalização.** Cada saída (e a TV) passa por um FIR de fase linear (1023 coeficientes, overlap-add) montado a partir de filtros RBJ (`peak`, `lowshelf`, `highshelf`, e os cortes `lowpass`/`highpass` de 12 dB/oitava) e de um ganho geral, mais o canal geral «Todas». Como é de fase linear, mudar a EQ não muda o atraso. Depois da EQ, um limitador opcional (sem olhar à frente; volta em ~150 ms; corte suave acima de 0,9; teto por saída em `limitador_teto_db`, padrão −1 dBFS, que só baixa) evita cortar o sinal. Na caixinha pequena (`caixa_pequena`, ou saída `bluetooth` sem a marca), a curva final é limitada: nada acima de 0 dB abaixo de 200 Hz e no máximo +3 dB no resto (`TETO_GRAVE_PEQUENA_DB`, `TETO_PEQUENA_DB` em `som/eq.py`). O `eq.json` é relido quando muda.

## Robustez
- **Âncora pelo mínimo.** Nos primeiros 10 s, o relógio fica no pedaço que chegou mais cedo, para que um atraso por acaso na primeira chegada não mude o alinhamento de uma ligação para outra.
- **Captura que perde amostras** (*experimental*, `servidor.Relogio`). Quando o `ligar` demora a ler a origem, o Windows descarta amostras e a contagem fica para trás do relógio de vez. Antes, só uma perda acima de ~1,3 s era tratada; abaixo disso, o som chegava à TV mais devagar que o tempo real, o buffer dela esvaziava e ela recarregava, saltando 0,3–0,4 s, enquanto as locais não saltavam (eco). Agora, se o **menor** atraso da captura em 1 s passa de 15 ms, faltam amostras de verdade (o tremor da leitura não sustenta um mínimo alto), e o buraco é preenchido com silêncio do mesmo tamanho, na TV e nas locais. Provado em simulação (`testes/teste_relogio.py`: só tremor, 0 ms preenchidos; perdas de 50 ms, 300 ms e 2 s preenchidas por inteiro, com a linha do tempo a poucos ms do relógio depois); ainda sem a prova de 1 h tocando.
- **Outros apps.** `apps_extra` no `casa.json` prende outros apps (ex.: o navegador) na origem junto com o de música; a rota gravada guarda todos, e o `desligar` e o vigia devolvem todos.
- **Aparelho que cai.** Se uma saída some (Bluetooth sem bateria), o som dela é descartado e ela reabre sozinha quando o Windows a devolve, com o volume do Windows restaurado.
- **Gravações atômicas** com `.bak` para `casa.json`, `estado.json` e `eq.json`. Os mudos de medição ficam num arquivo que vence sozinho em 90 s.
- **Acesso.** Os servidores só atendem o próprio PC e a TV cujo serial está no `casa.json`.

## As medidas
- **Completa** (`calibrar`, `conferir`; o caminho provado): cala todos menos um aparelho, grava 12 s do microfone e da origem ao mesmo tempo e acha o atraso pelo pico da correlação cruzada com branqueamento de fase (GCC-PHAT). Duas medidas por aparelho; pares que divergem mais de 0,15 s são descartados; origem em silêncio invalida a medida. O `calibrar` roda tudo duas vezes.
- **Rápida** (`calibrar rapida`): o mesmo, uma passada de 8 s por aparelho (~31 s). Tem ruído de ~±10–15 ms. Se o 2º pico da correlação passa de 0,6 do 1º, a medida é descartada (pode ter pego um reflexo).
- **Aplicar:** uma saída sem medida boa segue o deslocamento comum (a mediana) das que mediram, em vez de ficar onde estava. A deriva da TV só é calculada com 15 min de histórico, para o «assentar» do começo não virar ritmo.
- **Âncora** (*experimental*; a checagem ao ligar e a periódica, `som/checagem.py`): mede só a TV e uma saída de medida limpa (`ancora` no `casa.json`; sem ela, a primeira de tipo `local`), 2 × 12 s cada, calando as outras, e desloca todas as locais pelo mesmo tanto. Roda ao ligar, ~2,5 min depois (ajuste fino) e aos 15, 30 e depois a cada 60 min. A soma das correções no tempo dá o ritmo da TV (ppm, guardado no `estado.json`), que o servidor aplica às locais entre uma checagem e outra.
- **Bipes** (experimental: `calibrar bipes`, `conferir bipes`, `checagem: "bipes"`): cada saída toca, por cima da música, um chirp curto diferente num instante combinado; o microfone grava tudo junto, e o atraso de cada saída sai como **diferença** para a TV na mesma gravação. Sem calar ninguém, ~11 s. A medida procura o som direto (o primeiro pico estável antes do maior), confere três rodadas e várias faixas de frequência entre si e, se não baterem, cai para a rápida. Enquanto os bipes tocam, a música de todas as saídas abaixa 10 dB (ninguém fica mudo), e o bloco abaixa o necessário para o bipe caber sem corte. Os bipes medem o som direto e a completa o pico principal; com a TV longe do microfone, os dois podem diferir ~10 ms; com muitas saídas perto do microfone, já aceitaram número errado.
- **Celular** (experimental): `bipes` toca o plano de bipes enquanto o celular grava; `calibrar arquivo <gravação>` mede a partir do arquivo.

## Os arquivos
| Arquivo | O que guarda | No git? |
|---|---|---|
| `casa.json` | TV (serial, MAC), origem, microfone, saídas, portas | não (exemplo: `casa.exemplo.json`) |
| `estado.json` | o que a calibração aprende (atraso de cada saída, histórico e ritmo da TV) | não |
| `eq.json` | a equalização de cada saída | não (exemplo: `eq.exemplo.json`) |
| `eq-tipos.json` | os tipos do canal geral (`unissono tipos`) | sim |
| `eq-tipos.local.json` | perfis próprios da casa, somados aos tipos | não |
| `registro/` | `ligar.log`, avisos, conferências, relatórios do `provar` | não |
| `local/` | anotações da casa para o agente (`local/CASA.md`) | não |

## O código
| Módulo | Faz |
|---|---|
| `som/__main__.py` | os comandos |
| `som/servidor.py` | captura, MP3, saídas locais com atraso |
| `som/dlna.py`, `som/roku.py` | o servidor de mídia e o controle da Roku |
| `som/eq.py` | equalização e limitador |
| `som/medir.py`, `som/calibrar.py`, `som/conferir.py` | medida pela música |
| `som/checagem.py` | religar com o salvo e a checagem pela âncora (ao ligar e periódica) |
| `som/bipes.py`, `som/calibrar_bipes.py` | medida por bipes (experimental) |
| `som/origem.py` | prender e devolver o app de música; o vigia |
| `som/configurar.py`, `som/verificar.py`, `som/provar.py` | o assistente, o diagnóstico e o relatório anônimo |
| `som/uso.py` | `iniciar`, `estado`, `atalho` |
| `som/live.py`, `som/celular.py` | live e conferência pelo celular (experimentais) |
| `instalar.ps1` | instalador e desinstalador |
| `testes/medir_thd.py`, `testes/prova_grave.py` | distorção por frequência e prova de grave pesado de uma saída (tocam tons: só sem ninguém ouvindo) |
