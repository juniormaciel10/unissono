"""Prova sintética dos bipes (som.bipes), sem tocar som nenhum.
Cada cena: música sintética (bumbo e baixo fortes, caixa, chimbal, acordes, melodia e ruído rosa pulsando), 3 saídas
(TV de referência; notebook com passa-baixa forte; caixinha longe, 15 dB mais baixa), cada uma com a sua EQ, a sua sala
(eco exponencial de 200-400 ms, reflexão cedo) e o seu atraso (TV 1,6-1,8 s; as outras 0,2-0,5 s depois), gravadas por
um gravador com início desconhecido e relógio fora (±200 ppm; uma cena a 44,1 kHz, como um celular).
Critérios: erro de cada saída <= 2 ms (mediana de 3 rodadas), dispersão < 5 ms, ritmo do gravador estimado a 20 ppm;
todas 25 dB abaixo da música (ou sem chirp) = 'sem valor'; nunca número errado (erro > 2 ms) em nível nenhum: uma
saída fraca pode dar número (se certo) ou cair para o piso; o arquivo do celular (wav e m4a, 44,1 kHz, começo
adiantado) dá os mesmos atrasos relativos que a gravação direta.
Rodar: PYTHONPATH=. .venv/Scripts/python.exe testes/teste_bipes.py"""
import sys, time
import numpy as np
from som import bipes

R = 48000
SAIDAS = ["TV", "notebook", "caixinha"]
_ir = {}


def biquad(tipo, f0, q=0.707, db=0.0):
    """Coeficientes RBJ (b, a)."""
    w = 2 * np.pi * f0 / R; c, s = np.cos(w), np.sin(w); al = s / (2 * q); A = 10 ** (db / 40); r = 2 * np.sqrt(A) * al
    if tipo == "lp": b, a = [(1 - c) / 2, 1 - c, (1 - c) / 2], [1 + al, -2 * c, 1 - al]
    elif tipo == "hp": b, a = [(1 + c) / 2, -(1 + c), (1 + c) / 2], [1 + al, -2 * c, 1 - al]
    elif tipo == "peak": b, a = [1 + al * A, -2 * c, 1 - al * A], [1 + al / A, -2 * c, 1 - al / A]
    elif tipo == "lowshelf":
        b = [A * ((A + 1) - (A - 1) * c + r), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - r)]
        a = [(A + 1) + (A - 1) * c + r, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - r]
    else:  # highshelf
        b = [A * ((A + 1) + (A - 1) * c + r), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - r)]
        a = [(A + 1) - (A - 1) * c + r, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - r]
    return np.array(b) / a[0], np.array(a) / a[0]


def resposta(filtros, n=8192):
    """Resposta ao impulso de uma cascata de biquads (IIR de verdade: fase mínima, com o atraso de grupo dele)."""
    h = np.zeros(n); h[0] = 1.0
    for b, a in filtros:
        y = np.zeros(n); x1 = x2 = y1 = y2 = 0.0
        for i in range(n):
            x0 = h[i]; y0 = b[0] * x0 + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
            y[i] = y0; x2, x1, y2, y1 = x1, x0, y1, y0
        h = y
    return h


def conv(x, h):
    N = 1 << int(np.ceil(np.log2(len(x) + len(h))))
    return np.fft.irfft(np.fft.rfft(x, N) * np.fft.rfft(h, N), N)[:len(x)]


def faixa(n, rng, f0, f1):
    X = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / R); X[(f < f0) | (f > f1)] = 0
    return np.fft.irfft(X, n)


def musica(n, t_ini, rng):
    """Trecho sintético com batida e grave forte; valor eficaz 0,1."""
    t = t_ini + np.arange(n) / R; bt = 60 / rng.uniform(90, 130); fase = rng.uniform(0, bt)
    u = t - fase; nb = np.floor(u / bt).astype(int); tb = u - nb * bt
    bumbo = np.sin(2 * np.pi * (45 * tb + 80 * 0.04 * (1 - np.exp(-tb / 0.04)))) * np.exp(-tb / 0.15)
    caixa = (faixa(n, rng, 200, 8000) * 0.5 + np.sin(2 * np.pi * 190 * tb)) * np.exp(-tb / 0.09) * (nb % 2 == 1)
    th = u % (bt / 2); chimbal = faixa(n, rng, 5000, 14000) * np.exp(-th / 0.015)
    fb = np.array([41.2, 55.0, 49.0, 61.7])[(nb // 2) % 4]; ph = 2 * np.pi * np.cumsum(fb) / R
    baixo = sum(np.sin(h * ph) / h for h in range(1, 6)) * (1 - 0.5 * tb / bt)
    acordes = np.zeros(n); grupo = (nb // 4) % 3
    for g, notas in enumerate([(261.6, 329.6, 392.0), (220.0, 261.6, 329.6), (246.9, 293.7, 392.0)]):
        j = grupo == g; tj = t[j]
        for fq in notas:
            acordes[j] += sum(np.sin(2 * np.pi * fq * h * tj + rng.uniform(0, 6)) / h for h in range(1, 7))
    fm = np.array([440, 494, 523, 587, 659, 587, 523, 494])[nb % 8] * (1 + 0.005 * np.sin(2 * np.pi * 5.5 * t))
    pm = 2 * np.pi * np.cumsum(fm) / R; melodia = sum(np.sin(h * pm) / h for h in range(1, 16)) * np.exp(-tb / 0.6)
    X = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / R); X[1:] /= np.sqrt(f[1:]); X[0] = 0
    rosa = np.fft.irfft(X, n); rosa *= (1 - 0.7 * np.exp(-tb / 0.12))   # "sidechain" na batida
    x = (1.0 * bumbo / np.std(bumbo) + 0.6 * baixo / np.std(baixo) + 0.35 * caixa / np.std(caixa)
         + 0.12 * chimbal / np.std(chimbal) + 0.25 * acordes / np.std(acordes) + 0.3 * melodia / np.std(melodia)
         + 0.2 * rosa / np.std(rosa))
    return 0.1 * x / np.std(x)


def sala(rng, t60, dr_db):
    """Som direto (amostra 0), uma reflexão cedo e cauda exponencial (t60) com razão direto/reverberante dr_db."""
    n = int(t60 * 1.2 * R); h = np.zeros(n); h[0] = 1.0
    h[int(rng.uniform(0.002, 0.006) * R)] += rng.choice([-1, 1]) * rng.uniform(0.4, 0.7)
    k = np.arange(n) / R; cauda = rng.standard_normal(n) * np.exp(-6.9 * k / t60) * (k > 0.005)
    return h + cauda * np.sqrt(10 ** (-dr_db / 10) / np.sum(cauda ** 2))


def cena(seed, ppm=None, R_rec=48000, alvo_db=None, depois=(0.2, 0.5), sem_chirp=(), antes=0.0):
    """Monta uma gravação. alvo_db: {saida: dB} do chirp de cada saída sobre a música toda, no microfone.
    antes: segundos a mais de gravação antes dos bipes (o celular começa a gravar antes de o PC tocá-los).
    Devolve (gravação, taxa, eventos, verdade {saida: atraso − atraso da TV}, nível do chirp de cada saída no mic)."""
    rng = np.random.default_rng(seed)
    ppm = rng.uniform(-200, 200) if ppm is None else ppm
    D = {"TV": rng.uniform(1.6, 1.8)}
    for s in SAIDAS[1:]: D[s] = D["TV"] + rng.uniform(*depois)
    G = {"TV": 0.0, "notebook": -3.0, "caixinha": -15.0}   # dB no microfone
    EQ = {"TV": [biquad("lowshelf", 100, db=3), biquad("peak", 3000, q=1.0, db=4)],
          "notebook": [biquad("hp", 250), biquad("lp", 900, q=0.541), biquad("lp", 900, q=1.307)],   # passa-baixa forte
          "caixinha": [biquad("lowshelf", 80, db=6), biquad("highshelf", 5000, db=-6)]}
    SALA = {"TV": (rng.uniform(0.25, 0.35), 3.0), "notebook": (0.2, 6.0), "caixinha": (0.4, -3.0)}
    ev = bipes.plano(SAIDAS, inicio=0.0)
    t_ult = max(e["t"] for e in ev)
    tau0 = -4.0 - antes; n = int((t_ult + 3.0 - tau0) * R); tau = tau0 + np.arange(n) / R
    m = musica(n, tau0, rng)
    # gravador: começa num instante desconhecido antes da 1ª chegada; amostra n no instante t0 + n/(R_rec·(1+ppm))
    t0 = D["TV"] - rng.uniform(0.3, 1.5) - antes; t1 = t_ult + max(D.values()) + 0.8
    tn = t0 + np.arange(int((t1 - t0) * R_rec)) / (R_rec * (1 + ppm * 1e-6))
    mic_m = np.zeros(len(tn)); mic_c = {}; nivel = {}
    for s in SAIDAS:
        if s not in _ir: _ir[s] = resposta(EQ[s])
        h = conv(np.r_[_ir[s], np.zeros(int(0.5 * R))], sala(rng, *SALA[s])) * 10 ** (G[s] / 20)
        c = bipes.som_do_bloco(ev, s, tau0, n, R, nivel=bipes.nivel_para(np.std(m))).astype(float)   # +6 dB
        mic_m += np.interp(tn - D[s], tau, conv(m, h)); mic_c[s] = np.interp(tn - D[s], tau, conv(c, h))
    rms_m = np.std(mic_m)
    for s in SAIDAS:   # nível do chirp no mic = valor eficaz nos 50 ms de cada chegada, sobre a música toda
        idx = [int((e["t"] + D[s] - t0) * R_rec * (1 + ppm * 1e-6)) for e in ev if e["saida"] == s]
        e_c = np.sqrt(np.mean(np.concatenate([mic_c[s][i:i + int(bipes.DUR * R_rec)] for i in idx]) ** 2))
        nivel[s] = 20 * np.log10(e_c / rms_m)
        if alvo_db and s in alvo_db: mic_c[s] *= 10 ** ((alvo_db[s] - nivel[s]) / 20); nivel[s] = alvo_db[s]
        if s in sem_chirp: mic_c[s][:] = 0; nivel[s] = -np.inf
    x = mic_m + sum(mic_c.values()) + rng.standard_normal(len(tn)) * rms_m * 1e-3
    return x.astype(np.float32), R_rec, ev, {s: D[s] - D["TV"] for s in SAIDAS}, nivel, ppm


def linha(seed, r, verdade, nivel, ppm, R_rec):
    partes = [f"cena {seed:2d} {R_rec / 1000:.1f} kHz {ppm:+6.1f} ppm (estimado {r['ppm']:+6.1f})"]
    for s in SAIDAS[1:]:
        i = r["saidas"][s]
        if i["valido"]:
            partes.append(f"{s}: erro {(i['atraso_rel'] - verdade[s]) * 1000:+5.2f} ms disp {i['dispersao'] * 1000:4.2f} ms "
                          f"snr {i['snr_db']:4.1f} dB (chirp {nivel[s]:+5.1f} dB)")
        else: partes.append(f"{s}: SEM VALOR snr {i['snr_db']:4.1f} dB (chirp {nivel[s]:+5.1f} dB) [{i['motivo']}]")
    return " | ".join(partes)


def main():
    t_ini = time.time(); falhas = []
    print("== 0) rede de segurança das faixas: a melhor e a segunda (ambas acima do limite) têm de bater a 2 ms")
    boa = [{"t": 1.0 + k, "snr_db": 25.0, "rodada": k} for k in range(3)]
    for dif, nota2, espera in ((0.0025, 20.0, True), (0.0005, 20.0, False), (0.0025, 10.0, False)):
        r = bipes._conferir_faixas([(25.0, boa), (nota2, [d | {"t": d["t"] - dif} for d in boa])], bipes.LIMITE_DB)
        marcou = all("faixas_ms" in d for d in r); print(f"  diferença {dif * 1000:.1f} ms, 2ª faixa {nota2:.0f} dB: "
                                                          + ("sem valor" if marcou else "vale"))
        if marcou != espera: falhas.append(f"faixas: diferença {dif * 1000:.1f} ms com a 2ª a {nota2:.0f} dB")
    print("== 1) cenas normais: chirp 6 dB acima do valor eficaz da música em cada saída (bipes.nivel_para);")
    print("   no mic: caixinha 15 dB mais baixa, notebook com passa-baixa forte; 'chirp' = nível dele sobre a música toda")
    erros = {s: [] for s in SAIDAS[1:]}; disps = {s: [] for s in SAIDAS[1:]}
    for seed in range(1, 13):
        R_rec = 44100 if seed % 4 == 0 else 48000
        ppm = {1: 200.0, 2: -200.0}.get(seed)
        x, Rr, ev, verd, nivel, ppm = cena(seed, ppm=ppm, R_rec=R_rec, depois=(-0.3, 0.5) if seed % 3 == 0 else (0.2, 0.5))
        r = bipes.medir(x, Rr, ev, "TV"); print(" ", linha(seed, r, verd, nivel, ppm, Rr))
        if abs(r["ppm"] - ppm) > 20: falhas.append(f"cena {seed}: ritmo do gravador {r['ppm']:+.1f} ppm, era {ppm:+.1f}")
        for s in SAIDAS[1:]:
            i = r["saidas"][s]
            if not i["valido"]: falhas.append(f"cena {seed}: {s} sem valor"); continue
            e = (i["atraso_rel"] - verd[s]) * 1000; erros[s].append(e); disps[s].append(i["dispersao"] * 1000)
            if abs(e) > 2: falhas.append(f"cena {seed}: {s} erro {e:+.2f} ms")
            if i["dispersao"] * 1000 >= 5: falhas.append(f"cena {seed}: {s} dispersão {i['dispersao'] * 1000:.2f} ms")
    for s in SAIDAS[1:]:
        if erros[s]:
            print(f"  {s}: |erro| máx {max(map(abs, erros[s])):.2f} ms, médio {np.mean(erros[s]):+.2f} ms; dispersão máx {max(disps[s]):.2f} ms")
    print("== 2) chirp 25 dB abaixo da música (todas as saídas): tem de cair para o piso")
    for seed in range(21, 27):
        x, Rr, ev, verd, nivel, ppm = cena(seed, alvo_db={s: -25.0 for s in SAIDAS})
        r = bipes.medir(x, Rr, ev, "TV"); print(" ", linha(seed, r, verd, nivel, ppm, Rr))
        if any(r["saidas"][s]["valido"] for s in SAIDAS[1:]): falhas.append(f"cena {seed} a -25 dB: deu número")
    print("== 3) só a caixinha 25 dB abaixo: ela cai para o piso ou dá número CERTO; o notebook continua certo")
    for seed in range(31, 35):
        x, Rr, ev, verd, nivel, ppm = cena(seed, alvo_db={"caixinha": -25.0})
        r = bipes.medir(x, Rr, ev, "TV"); print(" ", linha(seed, r, verd, nivel, ppm, Rr))
        cx = r["saidas"]["caixinha"]
        if cx["valido"] and abs(cx["atraso_rel"] - verd["caixinha"]) > 0.002:
            falhas.append(f"cena {seed}: caixinha a -25 dB deu número errado ({(cx['atraso_rel'] - verd['caixinha']) * 1000:+.2f} ms)")
        nb = r["saidas"]["notebook"]
        if not nb["valido"] or abs(nb["atraso_rel"] - verd["notebook"]) > 0.002: falhas.append(f"cena {seed}: notebook errado")
    print("== 4) sem chirp nenhum (só música): tudo sem valor")
    for seed in range(41, 44):
        x, Rr, ev, verd, nivel, ppm = cena(seed, sem_chirp=SAIDAS)
        r = bipes.medir(x, Rr, ev, "TV"); print(" ", linha(seed, r, verd, nivel, ppm, Rr))
        if any(r["saidas"][s]["valido"] for s in SAIDAS[1:]): falhas.append(f"cena {seed} sem chirp: deu número")
    print("== 5) varredura do nível da caixinha no mic: aceita só número certo (erro <= 2 ms)")
    for alvo in (-10, -15, -20, -22, -25, -30, -35):
        acc, errs = 0, []
        for seed in range(100, 106):
            x, Rr, ev, verd, nivel, ppm = cena(seed + 10 * abs(alvo), alvo_db={"caixinha": float(alvo)})
            i = bipes.medir(x, Rr, ev, "TV")["saidas"]["caixinha"]
            if i["valido"]:
                acc += 1; e = (i["atraso_rel"] - verd["caixinha"]) * 1000; errs.append(e)
                if abs(e) > 2: falhas.append(f"varredura {alvo} dB seed {seed}: aceitou erro {e:+.2f} ms")
        print(f"  chirp {alvo:+4d} dB: aceitas {acc}/6" + (f", |erro| máx {max(map(abs, errs)):.2f} ms" if errs else ""))
    print("== 6) celular: a gravação vira arquivo (wav e m4a a 44,1 kHz, -150 ppm, começa 6 s antes dos bipes)")
    arquivo_celular(falhas)
    print(f"({time.time() - t_ini:.0f} s)")
    if falhas: print("FALHOU:", *falhas, sep="\n  "); sys.exit(1)
    print("PASSOU")



def arquivo_celular(falhas):
    """medir_arquivo: os mesmos atrasos relativos que a gravação direta, pelo wav e pelo m4a (compressão AAC)."""
    import shutil, subprocess, tempfile, wave
    from pathlib import Path
    x, Rr, ev, verd, nivel, ppm = cena(51, ppm=-150.0, R_rec=44100, antes=6.0)
    direto = bipes.medir(x, Rr, ev, "TV"); print("  direto:", linha(51, direto, verd, nivel, ppm, Rr))
    pasta = Path(tempfile.mkdtemp(prefix="bipes-")); y = x / np.max(np.abs(x)) * 0.9
    try:
        wav = pasta / "celular.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(Rr); w.writeframes((y * 32767).astype("<i2").tobytes())
        arquivos = [wav]; ff = shutil.which("ffmpeg")
        if ff:
            m4a = pasta / "celular.m4a"
            subprocess.run([ff, "-v", "error", "-y", "-f", "f32le", "-ar", str(Rr), "-ac", "1", "-i", "-", "-c:a", "aac",
                            "-b:a", "96k", str(m4a)], input=y.astype("<f4").tobytes(), check=True)
            arquivos.append(m4a)
        else: falhas.append("celular: sem ffmpeg, m4a não testado")
        for arq in arquivos:
            r = bipes.medir_arquivo(arq, ev, "TV"); print(f"  {arq.suffix}:", linha(51, r, verd, nivel, ppm, Rr))
            for s, (v, motivo) in bipes.atrasos(r).items():
                if s == "TV": continue
                if v is None: falhas.append(f"celular {arq.suffix}: {s} sem valor ({motivo})"); continue
                if abs(v - verd[s]) > 0.002: falhas.append(f"celular {arq.suffix}: {s} erro {(v - verd[s]) * 1000:+.2f} ms")
                d = direto["saidas"][s]["atraso_rel"]
                if d is not None and abs(v - d) > 0.0005:
                    falhas.append(f"celular {arq.suffix}: {s} difere da gravação direta {(v - d) * 1000:+.2f} ms")
        curto = pasta / "curto.wav"   # 1 s de gravação: não cabe o plano, tudo sem valor (sem exceção)
        with wave.open(str(curto), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(Rr); w.writeframes((y[:Rr] * 32767).astype("<i2").tobytes())
        r = bipes.medir_arquivo(curto, ev, "TV"); print("  curto:", bipes.atrasos(r)["notebook"])
        if any(v is not None for v, _ in bipes.atrasos(r).values()): falhas.append("celular: arquivo curto deu número")
        try: bipes.ler_arquivo(pasta / "nao-existe.m4a"); falhas.append("celular: arquivo que não existe não deu erro")
        except FileNotFoundError: pass
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


if __name__ == "__main__":
    main()
