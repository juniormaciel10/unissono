"""Bipes: cada saída toca, por cima da música, um chirp curto DIFERENTE do das outras, num instante combinado
da linha do tempo da origem. O microfone (do PC ou do celular) grava tudo junto, e a medida é a DIFERENÇA entre a chegada
de cada saída e a da referência (a TV) na MESMA gravação. Só diferenças entram na conta, então o início da gravação e o
relógio do gravador não importam (o ritmo dele sai das próprias rodadas). Sinal/ruído baixo numa saída = medida sem
valor: o calibrar cai para o piso (o método de calar um aparelho de cada vez).

Peças:
- sinal(i, R): o chirp da saída i (0 = varredura subindo, 1 = descendo, 2+ = sequência pseudoaleatória), 500 Hz a 4 kHz.
- plano(saidas): o instante de cada chirp na linha do tempo da origem, espaçados ~0,7 s, 3 rodadas.
- som_do_bloco(eventos, saida, t_ini, n, R): o que somar a um bloco de áudio da saída (para o servidor injetar).
- detectar(x, R, eventos): filtro casado (branqueado pela própria gravação) e a chegada de cada chirp com o sinal/ruído.
- medir(x, R, eventos, ref): atraso de cada saída menos o da referência, mediana das rodadas, e a regra de queda.
- atrasos(resultado): {saida: (atraso_rel ou None = cair para o piso, motivo)}.
- ler_arquivo(caminho, R) e medir_arquivo(caminho, eventos, ref): a gravação enviada pelo celular (m4a, ogg, wav...).
Protótipo sintético: testes/teste_bipes.py. Não toca som nenhum."""
import numpy as np

DUR = 0.05                # s, cada chirp
BANDA = (500.0, 4000.0)   # Hz: faixa que toda saída toca (TV, caixinha, alto-falante pequeno)
RAMPA = 0.005             # s, janela de cosseno na entrada e na saída do chirp (sem estalo)
ESPACO = 0.7              # s entre um chirp e o próximo na linha do tempo da origem
RODADAS = 3
NIVEL = 0.2               # valor eficaz (RMS) do chirp, na escala -1..1; todos os sinais têm a mesma energia
ACIMA_DB = 6.0            # o chirp sai 6 dB acima do valor eficaz da música da saída (um bip curto, audível)
TETO = 0.3                # valor eficaz máximo do chirp (pico ~0,45 na varredura; o limitador da saída segura o resto)
LIMITE_DB = 17.0          # sinal/ruído mínimo de uma rodada: pico do filtro casado sobre o ruído logo antes dele
DISPERSAO_MAX = 0.002     # s: rodadas válidas que não batem entre si = medida sem valor (limpas, batem a 0,2 ms)
ZONA = (0.1, 0.25)        # s antes e depois do chirp de outra saída (duração e eco) em que o vazamento dela engana
FAIXAS_MAX = 0.002        # s: a melhor faixa e a segunda (ambas acima do limite) não batem = medida sem valor
_cache = {}


def sinal(i, R, nivel=NIVEL, dur=DUR, banda=BANDA):
    """Chirp da saída de índice i, com janela de cosseno de 5 ms nas pontas e valor eficaz 'nivel'."""
    chave = (i, R, nivel, dur, banda)
    if chave in _cache: return _cache[chave]
    n = int(round(dur * R)); t = np.arange(n) / R; f0, f1 = banda
    if i in (0, 1):   # varredura linear: subindo (0) ou descendo (1)
        if i == 1: f0, f1 = f1, f0
        x = np.sin(2 * np.pi * (f0 * t + (f1 - f0) * t ** 2 / (2 * dur)))
    else:             # sequência pseudoaleatória fixa por saída, limitada à faixa; definida a 48 kHz e levada à taxa R
        n0 = int(round(dur * 48000))   # pelo espectro (o celular pode gravar a 44,1 kHz: o mesmo som, outra taxa)
        X = np.fft.rfft(np.random.default_rng(7919 * i).standard_normal(n0)); f = np.fft.rfftfreq(n0, 1 / 48000)
        X[(f < f0) | (f > f1)] = 0; x = np.fft.irfft(X, n) * n / n0
    m = int(round(RAMPA * R)); w = np.ones(n); r = 0.5 - 0.5 * np.cos(np.pi * np.arange(m) / m)
    w[:m] = r; w[n - m:] = r[::-1]; x = x * w
    x = (nivel * x / np.sqrt(np.mean(x ** 2))).astype(np.float32)
    _cache[chave] = x
    return x


def nivel_para(rms_musica, acima_db=ACIMA_DB, teto=TETO, piso=0.02):
    """Nível (RMS) do chirp para uma música com este valor eficaz na saída: 'acima_db' acima dela, entre piso e teto.
    Abaixo de ~-25 dB da música no microfone o chirp não é achado (a regra de queda manda para o piso)."""
    return float(min(max(rms_musica * 10 ** (acima_db / 20), piso), teto))


def plano(saidas, inicio=0.0, espaco=ESPACO, rodadas=RODADAS):
    """Plano de emissão: em cada rodada, uma saída depois da outra, 'espaco' s entre chirps (cada saída também tem o seu
    sinal, o de índice igual à posição dela em 'saidas'). Devolve a lista de eventos {saida, sinal, rodada, t}, com t
    em segundos na linha do tempo da origem (a mesma da contagem de amostras do servidor)."""
    return [{"saida": s, "sinal": i, "rodada": k, "t": round(inicio + (k * len(saidas) + i) * espaco, 6)}
            for k in range(rodadas) for i, s in enumerate(saidas)]


def som_do_bloco(eventos, saida, t_ini, n, R, nivel=NIVEL):
    """O que somar a um bloco de n amostras da 'saida' que começa no instante t_ini da linha do tempo da origem
    (mono, float32; some o mesmo nos dois canais). Zeros fora dos chirps."""
    out = np.zeros(n, np.float32)
    for e in eventos:
        if e["saida"] != saida: continue
        s = sinal(e["sinal"], R, nivel); i0 = int(round((e["t"] - t_ini) * R))
        a, b = max(i0, 0), min(i0 + len(s), n)
        if a < b: out[a:b] += s[a - i0:b - i0]
    return out


def _psd(x, R, nseg=4096):
    """Espectro médio (Welch) da gravação: a música por baixo, usada para branquear o filtro casado."""
    if len(x) < nseg: x = np.pad(x, (0, nseg - len(x)))
    seg = np.lib.stride_tricks.sliding_window_view(x, nseg)[::nseg // 2]
    return np.fft.rfftfreq(nseg, 1 / R), np.mean(np.abs(np.fft.rfft(seg * np.hanning(nseg), axis=1)) ** 2, axis=0)


def _envelopes(x, R, indices, nivel, banda, nseg=4096):
    """Saída do filtro casado de cada sinal, branqueada pelo espectro da gravação (a música é ruído colorido: tirar a cor
    é o filtro ótimo) e limitada à faixa dos chirps. Devolve o envelope (módulo do sinal analítico) por índice."""
    n = len(x); L = max(len(sinal(i, R, nivel)) for i in indices)
    N = 1 << int(np.ceil(np.log2(n + L)))
    X = np.fft.rfft(x, N); f = np.fft.rfftfreq(N, 1 / R)
    fp, Pp = _psd(x, R, nseg); P = np.interp(f, fp, Pp)
    f0, f1 = banda; m = np.zeros_like(f)
    m[(f >= f0) & (f <= f1)] = 1.0
    sob = (f > 0.8 * f0) & (f < f0); m[sob] = 0.5 - 0.5 * np.cos(np.pi * (f[sob] - 0.8 * f0) / (0.2 * f0))
    des = (f > f1) & (f < 1.15 * f1); m[des] = 0.5 + 0.5 * np.cos(np.pi * (f[des] - f1) / (0.15 * f1))
    na = m > 0; P = np.maximum(P, 1e-3 * np.median(P[na]) + 1e-30); W = m / P
    env = {}
    for i in indices:
        Y = X * np.conj(np.fft.rfft(sinal(i, R, nivel), N)) * W
        Z = np.zeros(N, complex); Z[:N // 2 + 1] = Y; Z[1:N // 2] *= 2   # só as frequências positivas: sinal analítico
        env[i] = np.abs(np.fft.ifft(Z)[:n])
    return env


def _dilatar(v, k):
    """Máximo deslizante de ±k posições."""
    d = v.copy()
    for j in range(1, k + 1): d[j:] = np.maximum(d[j:], v[:-j]); d[:-j] = np.maximum(d[:-j], v[j:])
    return d


def _pico(e, p, R):
    """Ajuste fino do pico (parábola nas 3 amostras em volta), só num máximo local e no máximo meia amostra: na beira
    de uma janela, sobre uma rampa do envelope, a parábola quase reta jogaria o instante para longe."""
    if 0 < p < len(e) - 1:
        y0, y1, y2 = e[p - 1], e[p], e[p + 1]; d = y0 - 2 * y1 + y2
        if d < 0 and y1 >= y0 and y1 >= y2: return (p + min(max(0.5 * (y0 - y2) / d, -0.5), 0.5)) / R
    return p / R


def detectar(x, R, eventos, nivel=NIVEL, banda=BANDA, janela=0.008, antes=0.015, limite_db=LIMITE_DB, faixas_max=FAIXAS_MAX,
             recuo=True):
    """Acha cada chirp na gravação x (mono, taxa R do gravador). Para cada saída e cada faixa (a inteira, as metades e
    os terços): 1) soma o envelope do filtro casado nas posições das 3 rodadas (pente com o espaçamento do plano) e
    pega a posição de soma máxima: as rodadas juntas separam o chirp de um golpe da música; 2) em cada rodada, ajuste
    fino num trecho curto em volta do pente (_refinar). Fica a faixa de melhor sinal/ruído mediano: uma saída com
    passa-baixa forte (alto-falante pequeno, caixa abafada) só tem o começo da faixa, e o resto só traria ruído.
    As saídas são confirmadas da mais forte para a mais fraca, e o pente das seguintes não olha a ZONA em volta das
    chegadas já confirmadas: o chirp forte de uma saída vaza no filtro casado das outras (numa faixa estreita, um
    pedaço de varredura subindo e um descendo são quase o mesmo tom), mais que o chirp fraco delas.
    Devolve {saida: [{rodada, t (s na gravação), snr_db, banda}]} na ordem das rodadas."""
    x = np.asarray(x, float).ravel(); x = x - x.mean()
    por = {}
    for e in eventos: por.setdefault(e["saida"], []).append(e)
    por = {s: sorted(v, key=lambda e: e["t"]) for s, v in por.items()}
    blk = max(1, int(round(R * 0.001))); nb = len(x) // blk; sinais = sorted({e["sinal"] for e in eventos})
    EB = {}
    for fx in _faixas(banda):   # máximo do envelope por ms, por faixa e sinal
        EB[fx] = {i: v[:nb * blk].reshape(nb, blk).max(1) for i, v in _envelopes(x, R, sinais, nivel, fx).items()}
    achadas, pendentes = {}, set(por)
    while pendentes:
        livre = np.ones(nb)
        for l in achadas.values():
            for d in l: livre[max(int((d["t"] - ZONA[0]) * R / blk), 0):max(int((d["t"] + ZONA[1]) * R / blk), 0)] = 0
        melhor = {}
        for s in pendentes:
            evs = por[s]; i_s = evs[0]["sinal"]
            offs = [int(round((ev["t"] - evs[0]["t"]) * R / blk)) for ev in evs]; m = nb - offs[-1]
            if m <= 0: raise ValueError("gravação curta demais para o plano dos bipes")
            for fx, eb in EB.items():
                dil = _dilatar(eb[i_s] * livre, 3)   # tolerância de ±3 ms no pente (ritmo do gravador, ~500 ppm em 6 s)
                tau = int(np.argmax(sum(dil[o:o + m] for o in offs)))
                lista = [_refinar(x, R, i_s, nivel, fx, (tau + o) * blk + blk // 2, janela, antes)
                         | {"rodada": ev["rodada"]} for ev, o in zip(evs, offs)]
                # a faixa é escolhida pelo pico principal, ANTES do recuo: recuar para o som direto (mais fraco que o
                # eco) baixa o sinal/ruído, e uma faixa estreita que não recuasse ganharia ficando no eco
                nota = float(np.median([d["snr_db"] for d in lista])); lista = _recuo_comum(lista, R, limite_db, fx) if recuo else _sem_recuo(lista)
                melhor.setdefault(s, []).append((nota, lista))
            melhor[s].sort(key=lambda c: -c[0])
        s = max(pendentes, key=lambda k: melhor[k][0][0]); pendentes.remove(s)
        achadas[s] = _conferir_faixas(melhor[s], limite_db, faixas_max)
    return {s: achadas[s] for s in por}


def _conferir_faixas(candidatas, limite_db, tolerancia=FAIXAS_MAX):
    """Rede de segurança: a faixa escolhida (a de melhor sinal/ruído) tem de bater com a segunda melhor, se ela também
    passar do limite. Cada faixa tem os seus lóbulos laterais e o seu jeito de confundir eco com som direto; numa faixa
    estreita, um lóbulo antes do pico chegou a ser tomado por som direto nas três rodadas iguais (erro de -2,1 ms que a
    dispersão não pega). Se não batem, cada rodada leva 'faixas_ms' e o medir cai para o
    piso. Devolve a lista de rodadas da melhor faixa."""
    lista = candidatas[0][1]
    outra = next((l for nota, l in candidatas[1:] if nota >= limite_db), None)
    if outra is not None:
        dif = float(np.median([a["t"] - b["t"] for a, b in zip(lista, outra)]))
        if abs(dif) > tolerancia: lista = [d | {"faixas_ms": round(dif * 1000, 2)} for d in lista]
    return lista


def _faixas(banda):
    """A faixa inteira, as duas metades e os três terços (em escala de frequência geométrica)."""
    f0, f1 = banda; out = [banda]
    for k in (2, 3):
        if f1 / f0 >= 2 ** k:
            q = (f1 / f0) ** (1 / k); out += [(f0 * q ** j, f0 * q ** (j + 1)) for j in range(k)]
    return out


def _refinar(x, R, i, nivel, banda, c, janela, antes, trecho=(0.45, 0.25)):
    """Pico principal do chirp i perto da amostra c: o maior até 'janela' s de c. O trecho em volta é branqueado pelo
    espectro DELE: a música é tonal (notas e acordes mudam a cada batida), e o espectro médio da gravação deixava as
    notas do momento vazarem no filtro casado como picos periódicos de poucos ms (erro de -3 a -5 ms).
    Sinal/ruído = pico² sobre a potência do envelope entre 300 e 20 ms antes. Devolve {t (s na gravação), snr_db,
    banda} e, para _recuo_comum, o envelope dos 'antes' s anteriores ao pico, dividido pela altura dele."""
    a = max(c - int(trecho[0] * R), 0); b = min(c + int(trecho[1] * R), len(x))
    e = _envelopes(x[a:b], R, [i], nivel, banda)[i]; c -= a
    jw, ja = int(janela * R), int(antes * R)
    lo_, hi_ = max(c - jw, 0), min(c + jw, len(e))
    if hi_ <= lo_: return {"t": (c + a) / R, "snr_db": -99.0, "banda": banda, "_seg": None}
    p = lo_ + int(np.argmax(e[lo_:hi_])); h = e[p] + 1e-30
    r0, r1 = max(p - int(0.3 * R), 0), max(p - int(0.02 * R), 0)
    ruido = e[r0:r1] if r1 - r0 > int(0.05 * R) else e
    pot = float(np.median(ruido ** 2) / np.log(2)) + 1e-30   # potência equivalente (Rayleigh), robusta a golpes
    s0 = p - ja - 1; seg = e[max(s0, 0):p + 2] / h
    if s0 < 0: seg = np.r_[np.zeros(-s0), seg]
    if len(seg) < ja + 3: seg = np.r_[seg, np.zeros(ja + 3 - len(seg))]
    return {"t": _pico(e, p, R) + a / R, "snr_db": float(10 * np.log10(h ** 2 / pot)), "banda": banda,
            "_seg": seg, "_s0": a + s0, "_ruido": pot / h ** 2}


def _sem_recuo(lista):
    """Fica no pico principal (o mais forte), sem procurar o som direto antes dele: é o que a medida pela música
    (calibrar completo, conferir) mede, e os dois têm de concordar."""
    return [{k: v for k, v in d.items() if k not in ("_seg", "_s0", "_ruido")} for d in lista]


def _recuo_comum(lista, R, limite_db, banda, minimo=0.0005):
    """Recuo para o som direto, decidido com as rodadas JUNTAS: o pico principal pode ser um eco da sala, e o som
    direto chega antes. Os envelopes dos 'antes' s anteriores ao pico principal de cada rodada (divididos pela altura
    dele) são somados, e o recuo vai para o primeiro pico da média com pelo menos metade da altura e sinal/ruído acima
    do limite (com sinal fraco, um pico de ruído antes não conta). Decidido rodada a rodada, um pico anterior perto da
    metade da altura passava numa rodada e não nas outras: as rodadas saíam ~10 ms diferentes e a saída caía para o
    piso sem motivo. Cada rodada vai então ao seu pico local mais perto do escolhido.
    O recuo mínimo é de 2/B s (B = largura da faixa): mais perto que isso estão o lóbulo principal e o primeiro lóbulo
    lateral do envelope, que não são som direto (numa faixa de 500 Hz, o lóbulo a ~2,5 ms antes enganava)."""
    boas = [d for d in lista if d["_seg"] is not None and d["snr_db"] >= limite_db] or \
           [d for d in lista if d["_seg"] is not None]
    j = None
    if boas:
        m = np.mean([d["_seg"] for d in boas], axis=0); ja = len(m) - 3
        lim = 10 ** (limite_db / 10) * float(np.median([d["_ruido"] for d in boas]))
        dmin = max(minimo, 2.0 / (banda[1] - banda[0]))
        for k in range(1, ja + 1 - int(dmin * R)):
            if m[k] >= 0.5 and m[k] ** 2 >= lim and m[k] >= m[k - 1] and m[k] >= m[k + 1]: j = k; break
    out = []
    for d in lista:
        seg, s0, ruido = d.pop("_seg"), d.pop("_s0", 0), d.pop("_ruido", 1.0)
        if j is not None and seg is not None:
            w = max(1, int(round(0.0005 * R))); lo = max(j - w, 1); k = lo + int(np.argmax(seg[lo:j + w + 1]))
            k = min(max(k, 1), len(seg) - 2)
            d = d | {"t": _pico(seg, k, R) + s0 / R, "snr_db": float(10 * np.log10(seg[k] ** 2 / ruido + 1e-30))}
        out.append(d)
    return out


def medir(x, R, eventos, ref, limite_db=LIMITE_DB, dispersao_max=DISPERSAO_MAX, nivel=NIVEL, banda=BANDA,
          faixas_max=FAIXAS_MAX, recuo=True):
    """Atraso de cada saída MENOS o da referência, na mesma gravação. Por rodada:
        rel = (chegada da saída − chegada da referência) / (1 + ε) − (emissão da saída − emissão da referência),
    com ε (ritmo do gravador) da reta comum das chegadas contra as emissões. A medida é a mediana das rodadas válidas.
    Regra de queda: uma rodada só vale com a saída e a referência acima de 'limite_db' (número, ou {saida: dB});
    a saída fica 'sem valor' (atraso_rel None) com menos de 2 rodadas válidas ou com elas espalhadas mais que
    'dispersao_max'. Referência sem valor = todas sem valor (cair para o piso).
    Devolve {ref, ppm, saidas: {saida: {atraso_rel, snr_db, rodadas, snr_rodadas, dispersao, valido, motivo}}}."""
    try:
        det = detectar(x, R, eventos, nivel, banda,
                       limite_db=min(limite_db.values(), default=LIMITE_DB) if isinstance(limite_db, dict) else limite_db,
                       faixas_max=faixas_max, recuo=recuo)
    except ValueError as erro:   # gravação curta demais para o plano: nada a medir
        return {"ref": ref, "ppm": 0.0, "saidas": {s: {"atraso_rel": None, "valido": False, "snr_db": None,
                                                       "snr_rodadas": [], "rodadas": [], "dispersao": None,
                                                       "motivo": f"{erro}: cair para o piso"}
                                                   for s in dict.fromkeys(e["saida"] for e in eventos)}}
    emis = {(e["saida"], e["rodada"]): e["t"] for e in eventos}
    lim = (lambda s: limite_db.get(s, LIMITE_DB)) if isinstance(limite_db, dict) else (lambda s: limite_db)
    ok = {(s, d["rodada"]): d for s, l in det.items() for d in l if d["snr_db"] >= lim(s) and "faixas_ms" not in d}
    # Colisão: um chirp "achado" a menos de ZONA de um chirp válido mais forte de outra saída é vazamento dela (uma TV
    # 30 dB mais alta vaza no filtro casado de uma caixinha fraca, igual em todas as rodadas, e passaria na dispersão).
    ok = {(s, k): d for (s, k), d in ok.items()
          if not any(r != s and -ZONA[0] < d["t"] - d2["t"] < ZONA[1] and d2["snr_db"] >= d["snr_db"]
                     for (r, _), d2 in ok.items())}
    # ritmo do gravador: as chegadas da referência contra as emissões dela, chegada = (1 + ε)·emissão + c
    pts = [(emis[(ref, k)], d["t"]) for (s, k), d in ok.items() if s == ref]
    eps = 0.0
    if len(pts) >= 2:
        te, ta = np.array(pts).T; te, ta = te - te.mean(), ta - ta.mean(); eps = float(te @ ta) / float(te @ te) - 1
    if abs(eps) > 1e-3: eps = 0.0   # mais de 1000 ppm não é relógio de gravador: ignora
    saidas = {}; ref_ok = sum(1 for (s, k) in ok if s == ref) >= 2
    for s, l in det.items():
        snrs = [round(float(d["snr_db"]), 1) for d in l]; info = {"snr_db": round(float(np.median(snrs)), 1),
                                                                  "snr_rodadas": snrs, "rodadas": [], "dispersao": None}
        faixas = next((d["faixas_ms"] for d in l if "faixas_ms" in d), None)
        nao_batem = f"faixas não batem ({faixas:+.1f} ms)" if faixas is not None else None
        if s == ref:
            info.update(atraso_rel=0.0 if ref_ok else None, valido=ref_ok,
                        motivo="referência" if ref_ok else
                        f"referência: {nao_batem or 'sinal/ruído baixo'}: cair para o piso")
            saidas[s] = info; continue
        rel = []
        for d in l:
            k = d["rodada"]
            if (s, k) in ok and (ref, k) in ok:
                rel.append((d["t"] - ok[(ref, k)]["t"]) / (1 + eps) - (emis[(s, k)] - emis[(ref, k)]))
        info["rodadas"] = [round(float(v), 5) for v in rel]
        if not ref_ok: info.update(atraso_rel=None, valido=False, motivo="referência sem valor: cair para o piso")
        elif nao_batem: info.update(atraso_rel=None, valido=False, motivo=f"{nao_batem}: cair para o piso")
        elif len(rel) < 2: info.update(atraso_rel=None, valido=False, motivo=f"sinal/ruído abaixo de {lim(s):.0f} dB: cair para o piso")
        else:
            disp = float(max(rel) - min(rel)); info["dispersao"] = round(disp, 5)
            if disp > dispersao_max: info.update(atraso_rel=None, valido=False, motivo=f"rodadas não batem ({disp * 1000:.1f} ms): cair para o piso")
            else: info.update(atraso_rel=float(np.median(rel)), valido=True, motivo="ok")
        saidas[s] = info
    return {"ref": ref, "ppm": round(eps * 1e6, 1), "saidas": saidas}


def atrasos(resultado):
    """Resumo de medir(): {saida: (atraso_rel em s, ou None = sem valor, cair para o piso; motivo)}."""
    return {s: (i["atraso_rel"], i["motivo"]) for s, i in resultado["saidas"].items()}


def ler_arquivo(caminho, R=48000):
    """Gravação de um arquivo (a do celular: m4a, ogg, mp3, wav...) como mono float32 à taxa R, pelo ffmpeg. A troca de
    taxa não muda o relógio do gravador: o ritmo dele continua a sair das rodadas (ppm). Sem ffmpeg, só wav PCM."""
    import shutil, subprocess
    from pathlib import Path
    caminho = Path(caminho)
    if not caminho.is_file(): raise FileNotFoundError(f"arquivo não encontrado: {caminho}")
    ff = shutil.which("ffmpeg")
    if ff:
        r = subprocess.run([ff, "-v", "error", "-nostdin", "-i", str(caminho), "-vn", "-ac", "1", "-ar", str(R),
                            "-f", "f32le", "-"], capture_output=True)
        if r.returncode != 0 or not r.stdout:
            raise ValueError(f"o ffmpeg não leu {caminho.name}: {r.stderr.decode(errors='replace').strip()[:300]}")
        return np.frombuffer(r.stdout, "<f4").copy()
    if caminho.suffix.lower() != ".wav": raise RuntimeError("ffmpeg não encontrado (winget install Gyan.FFmpeg)")
    import wave
    try:
        with wave.open(str(caminho)) as w:   # sem ffmpeg: wav PCM 16 bits, levado a R por interpolação linear
            if w.getsampwidth() != 2: raise ValueError("sem ffmpeg, só wav PCM de 16 bits")
            Rw, nc = w.getframerate(), w.getnchannels()
            y = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, nc).mean(1) / 32768.0
    except wave.Error as erro: raise ValueError(f"sem ffmpeg, só wav PCM de 16 bits ({erro})") from None
    if Rw != R: y = np.interp(np.arange(int(len(y) * R / Rw)) / R, np.arange(len(y)) / Rw, y)
    return y.astype(np.float32)


def medir_arquivo(caminho, eventos, ref, R=48000, **kw):
    """O celular calibra pelo envio do arquivo: a gravação dele (com os bipes do plano 'eventos' tocados pelo PC) vira
    os atrasos de cada saída MENOS o da referência. Como só entram diferenças na mesma gravação, o celular não precisa
    de relógio comum com o PC nem de começar a gravar num instante certo. Mesmo retorno de medir(), mais 'arquivo' e
    'duracao' (s)."""
    x = ler_arquivo(caminho, R)
    return medir(x, R, eventos, ref, **kw) | {"arquivo": str(caminho), "duracao": round(len(x) / R, 2)}
