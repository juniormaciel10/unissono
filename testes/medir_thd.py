"""THD de uma saída por frequência e nível, pelo microfone, com as saídas do Uníssono caladas durante a medida.
Uso: medir_thd.py SAIDA [--freqs 50,63,...] [--niveis -24,-18,-12] [--limite 10] [--pela-eq]
Toca um tom de 2 s direto no aparelho; o nível é em dBFS do sinal que sai para ele. Com --pela-eq, o tom passa antes
pela EQ e pelo limitador da saída (o mesmo código do ligar) e o nível é o da música na origem: prova o pior caso.
Para cada frequência, sobe o nível só enquanto a THD ficar abaixo do limite (protege a caixinha).
Grava registro/thd-<saida>-<data>.json."""
import argparse, json, threading, time
import numpy as np, soundcard as sc
from som import comum
FS = 48000
ap = argparse.ArgumentParser()
ap.add_argument("saida"); ap.add_argument("--freqs", default="50,63,80,100,125,160,200,250")
ap.add_argument("--niveis", default="-24,-18,-12"); ap.add_argument("--limite", type=float, default=10.0)
ap.add_argument("--pela-eq", action="store_true")
a = ap.parse_args()
c = comum.cfg()
alto = next(s for s in sc.all_speakers() if a.saida in s.name)
mic = comum.microfone(c)
nomes = [s["nome"] for s in c["saidas"]] + ["TV"]

def gravar_tocando(sinal, dur):
    out = {}
    def rec():
        with mic.recorder(samplerate=FS, channels=1) as r: out["x"] = r.record(numframes=int(FS * dur))[:, 0]
    t = threading.Thread(target=rec); t.start(); time.sleep(0.7)   # 0,6 s de silêncio antes do tom: a sala daquele instante
    if sinal is not None: alto.play(np.column_stack([sinal, sinal]).astype(np.float32), samplerate=FS)
    t.join(); return out["x"]

def espectro(x, i0, dur):
    # janela fixa: o tom começa ~0,7 s depois do início e o Bluetooth atrasa < 0,4 s
    n = int(FS * dur); seg = x[int(FS * i0):int(FS * i0) + n] * np.hanning(n)
    return np.abs(np.fft.rfft(seg)) / (n / 4), np.fft.rfftfreq(n, 1 / FS)

def nivel(X, f, fr, larg=4):
    m = (f > fr - larg) & (f < fr + larg); return float(np.sqrt(np.sum(X[m] ** 2)))

def db(v): return round(20 * np.log10(v + 1e-12), 1)

res = {"saida": a.saida, "quando": time.strftime("%Y-%m-%d %H:%M:%S"), "volume_windows": next(
    (s.get("volume_windows") for s in c["saidas"] if s["nome"] == a.saida), None), "medidas": []}
comum.definir_mudos(nomes, 300)
try:
    time.sleep(1.0)
    for fr in [float(x) for x in a.freqs.split(",")]:
        base = None
        for L in [float(x) for x in a.niveis.split(",")]:
            t = np.arange(int(FS * 2.0)) / FS; amp = 10 ** (L / 20)
            s = amp * np.sin(2 * np.pi * fr * t); r = int(0.03 * FS); jan = np.ones_like(s)
            jan[:r] = np.linspace(0, 1, r); jan[-r:] = np.linspace(1, 0, r); s *= jan
            if a.pela_eq:
                from som.eq import EQ
                eq = EQ(comum.EQ, a.saida, FS); eq._carregar(); eq.mt_m = None; eq.m_set = set()
                eq._mudo_medicao = lambda: False   # a saída está calada para o ligar, não para esta medida
                b = FS // 50; s = np.concatenate([eq.aplicar(np.column_stack([s[i:i + b], s[i:i + b]]).astype(np.float32))[:, 0]
                                                  for i in range(0, len(s), b)] + [np.zeros(len(eq.h) if eq.h is not None else 0, np.float32)])
                m_pico = float(np.abs(s).max())
            x = gravar_tocando(s, 3.2 + (len(s) / FS - 2.0))
            Xs, f2 = espectro(x, 0.05, 0.5); X, f = espectro(x, 1.3, 1.0)
            fund = nivel(X, f, fr); harm = [nivel(X, f, k * fr) for k in range(2, 6)]
            sala = [nivel(Xs, f2, k * fr) for k in range(2, 6)]
            h2 = [max(0.0, h * h - 4 * s_ * s_) for h, s_ in zip(harm, sala)]   # harmônico só conta 6 dB acima da sala
            thd = 100 * np.sqrt(sum(h2)) / (fund + 1e-12)
            rel = [db(np.sqrt(h)) - db(fund) if h > 0 else None for h in h2]
            # distorção = harmônico que cresce mais que o tom quando o nível sobe (o que é do microfone ou da sala não cresce)
            if base is None: base = rel
            subida = max([r_ - b for r_, b in zip(rel, base) if r_ is not None and b is not None] + [0.0])
            novos = sum(1 for r_, b in zip(rel, base) if r_ is not None and b is None and r_ > -30)
            m = {"f": fr, "dbfs": L, "fund_db": db(fund), "harm_rel_db": rel, "sala_db": [db(v) for v in sala],
                 "thd_%": round(float(thd), 1), "harm_abs_db": [db(np.sqrt(h)) if h > 0 else None for h in h2],
                 "pico_saida_dbfs": db(m_pico) if a.pela_eq else L, "subida_db": round(subida, 1), "harm_novos": novos}
            res["medidas"].append(m); print(json.dumps(m, ensure_ascii=False), flush=True)
            if fund < 10 ** (-80 / 20): break    # o aparelho não reproduz essa frequência: não insistir
            if subida > 6 or novos: break        # distorção começou: não subir mais
            time.sleep(0.3)
finally:
    comum.definir_mudos([])
arq = comum.LOG / f"thd-{a.saida}-{time.strftime('%Y%m%d-%H%M%S')}.json"
arq.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8"); print("gravado", arq)
