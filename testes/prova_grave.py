"""Prova de que uma saída aguenta música de grave pesado sem estourar, pela cadeia real do Uníssono.
Uso: prova_grave.py SAIDA [--dur 16]
Toca na origem uma faixa sintética de grave pesado (bumbo 150->45 Hz, baixo 41-73 Hz, caixa e chimbal; pico -0,4 dBFS)
por cima do que já estiver tocando, cala as outras saídas e grava ao mesmo tempo a origem, o que sai para a saída
(loopback) e o microfone. Mede:
- pico do que sai para a saída (dBFS): o limitador tem de segurar abaixo do teto;
- saltos (estalos): o atraso entre a origem (passada pela mesma EQ) e a saída, trecho a trecho, não pode pular;
- distorção + ruído pelo microfone: coerência entre o que sai para a saída e o que o microfone ouve, de 300 a 3000 Hz.
Grava registro/prova-grave-<saida>-<data>.json."""
import argparse, json, threading, time, warnings
import numpy as np, soundcard as sc
from som import comum
from som.eq import EQ
warnings.filterwarnings("ignore")
FS = 48000
ap = argparse.ArgumentParser(); ap.add_argument("saida"); ap.add_argument("--dur", type=float, default=16.0)
a = ap.parse_args(); c = comum.cfg()

def faixa(dur):
    n = int(FS * dur); t = np.arange(n) / FS; y = np.zeros(n); bat = 0.5   # 120 bpm
    rng = np.random.default_rng(1)
    for k in range(int(dur / bat)):
        i = int(k * bat * FS); m = min(n - i, int(0.35 * FS)); tt = np.arange(m) / FS
        fr = 45 + 105 * np.exp(-tt / 0.03); fase = 2 * np.pi * np.cumsum(fr) / FS
        y[i:i + m] += 0.9 * np.sin(fase) * np.exp(-tt / 0.18)                  # bumbo
        if k % 2:                                                                # caixa
            mm = min(n - i, int(0.12 * FS)); y[i:i + mm] += 0.25 * rng.standard_normal(mm) * np.exp(-np.arange(mm) / FS / 0.04)
        for h in (0, int(0.25 * FS)):                                            # chimbal
            j = i + h; mm = min(n - j, int(0.03 * FS))
            if mm > 0: y[j:j + mm] += 0.06 * np.diff(rng.standard_normal(mm + 1)) * np.exp(-np.arange(mm) / FS / 0.01)
    notas = [41.2, 41.2, 55.0, 61.7, 73.4, 61.7, 55.0, 49.0]
    for k in range(int(dur / (2 * bat))):                                        # baixo: dente de serra até o 8º harmônico
        i = int(k * 2 * bat * FS); m = min(n - i, int(2 * bat * FS)); tt = np.arange(m) / FS; f0 = notas[k % len(notas)]
        s = sum(np.sin(2 * np.pi * f0 * h * tt) / h for h in range(1, 9)) * 0.45
        env = np.minimum(1, tt / 0.01) * np.minimum(1, (tt[::-1]) / 0.02); y[i:i + m] += s * env
    return (y / np.abs(y).max() * 10 ** (-0.4 / 20)).astype(np.float32)

def db(v): return round(float(20 * np.log10(v + 1e-12)), 1)

def coerencia(x, y, n=4096):
    """Coerência de Welch (numpy) entre x e y já alinhados; devolve (f, gamma2)."""
    w = np.hanning(n); passo = n // 2; Sxx = Syy = Sxy = 0
    for i in range(0, min(len(x), len(y)) - n, passo):
        X = np.fft.rfft(x[i:i + n] * w); Y = np.fft.rfft(y[i:i + n] * w)
        Sxx = Sxx + np.abs(X) ** 2; Syy = Syy + np.abs(Y) ** 2; Sxy = Sxy + X * np.conj(Y)
    return np.fft.rfftfreq(n, 1 / FS), np.abs(Sxy) ** 2 / (Sxx * Syy + 1e-30)

def atraso(ref, sig, lo, hi):
    """Atraso (amostras) de sig em relação a ref, procurado entre lo e hi, pela correlação cruzada."""
    N = 1 << int(np.ceil(np.log2(len(ref) + len(sig))))
    cc = np.fft.irfft(np.conj(np.fft.rfft(ref, N)) * np.fft.rfft(sig, N), N)
    lags = np.arange(lo, hi); v = cc[lags % N]; k = int(np.argmax(v))
    return int(lags[k]), float(v[k] / (np.linalg.norm(ref) * np.linalg.norm(sig) + 1e-12))

origem = next(s for s in sc.all_speakers() if c["origem"] in s.name)
alto = next(s for s in sc.all_speakers() if a.saida in s.name)
rec_or = sc.get_microphone(id=str(origem.name), include_loopback=True)
rec_sa = sc.get_microphone(id=str(alto.name), include_loopback=True)
mic = comum.microfone(c)
outros = [s["nome"] for s in c["saidas"] if s["nome"] != a.saida] + ["TV"]
dur_rec = a.dur + 3.0; g = {}
def gravar(nome, disp, canais):
    with disp.recorder(samplerate=FS, channels=canais, blocksize=4800) as r: g[nome] = r.record(numframes=int(FS * dur_rec))
comum.definir_mudos(outros, int(dur_rec + 30))
try:
    time.sleep(1.5)
    ts = [threading.Thread(target=gravar, args=(n, d, k)) for n, d, k in (("orig", rec_or, 2), ("said", rec_sa, 2), ("mic", mic, 1))]
    for t in ts: t.start()
    time.sleep(0.5); s = faixa(a.dur); origem.play(np.column_stack([s, s]), samplerate=FS)
    for t in ts: t.join()
finally:
    comum.definir_mudos([])
import os, tempfile; np.savez(os.path.join(tempfile.gettempdir(), "prova_grave_bruto.npz"), **g)
x = g["orig"].mean(axis=1); y = g["said"].mean(axis=1); z = g["mic"][:, 0]
# a mesma EQ da saída, aplicada à origem, em blocos de 20 ms como no 'ligar' (o limitador fica de fora: só mexe no ganho)
eq = EQ(comum.EQ, a.saida, FS); eq._carregar(); eq.limitar = False
xe = np.concatenate([eq.aplicar(x[i:i + FS // 50, None].repeat(2, 1))[:, 0] for i in range(0, len(x) - FS // 50, FS // 50)])
pico = float(np.abs(g["said"]).max())
L0, c0 = atraso(xe[:int(FS * 6)], y[:int(FS * 8)], 0, int(FS * 1.5))   # atraso geral da saída
# trecho a trecho (0,5 s), procurando em +-25 ms do atraso geral
lags = []
for i in range(int(FS * 0.5), len(xe) - int(FS * 1.0) - L0, int(FS * 0.5)):
    ref = xe[i:i + int(FS * 0.5)]
    if np.sqrt(np.mean(ref ** 2)) < 1e-3: continue
    seg = y[i + L0 - 1200:i + L0 + int(FS * 0.5) + 1200]
    l, cc = atraso(ref, seg, 0, 2400); lags.append((round(i / FS, 2), (l - 1200) / FS * 1000, round(cc, 2)))
bons = [l for l in lags if l[2] > 0.6]
saltos = sum(1 for p, q in zip(bons, bons[1:]) if abs(q[1] - p[1]) > 0.5)
# microfone: alinhar ao que sai e medir a coerência
Lm, cm = atraso(y[int(FS * 1):int(FS * 7)], z[int(FS * 1):int(FS * 9)], 0, int(FS * 1.0))
ya = y[int(FS * 1):len(y) - int(FS * 1.5)]; za = z[int(FS * 1) + Lm:int(FS * 1) + Lm + len(ya)]
f, g2 = coerencia(ya, za); b = (f >= 300) & (f <= 3000)
Y = np.abs(np.fft.rfft(ya[: 1 << 18])) ** 2; fy = np.fft.rfftfreq(1 << 18, 1 / FS)
peso = np.interp(f[b], fy, Y)
g2m = float(np.sum(g2[b] * peso) / np.sum(peso))
dist = 100 * np.sqrt(max(1e-9, 1 - g2m) / g2m)
res = {"saida": a.saida, "quando": time.strftime("%Y-%m-%d %H:%M:%S"),
       "faixa": "bumbo 150->45 Hz + baixo 41-73 Hz (8 harmônicos) + caixa + chimbal, pico -0,4 dBFS, por cima da música",
       "pico_saida_dbfs": db(pico), "pico_origem_dbfs": db(float(np.abs(g["orig"]).max())),
       "atraso_saida_s": round(L0 / FS, 3), "correl_geral": round(c0, 2),
       "trechos": len(lags), "trechos_bons": len(bons), "saltos": saltos,
       "desvio_ms": [round(min(l[1] for l in bons), 2), round(max(l[1] for l in bons), 2)] if bons else None,
       "mic_atraso_s": round(Lm / FS, 3), "coerencia_300_3000": round(g2m, 3), "distorcao_mais_ruido_%": round(dist, 1)}
arq = comum.LOG / f"prova-grave-{a.saida}-{time.strftime('%Y%m%d-%H%M%S')}.json"
arq.write_text(json.dumps({**res, "lags": lags}, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1)); print("gravado", arq)
