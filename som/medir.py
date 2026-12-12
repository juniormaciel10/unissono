"""Ouve pelo microfone e devolve o atraso (s) do som que chega, em relação à origem. Picos fortes = aparelhos."""
import threading, time
import numpy as np, soundcard as sc
from . import comum
def medir(seg=12, R=16000, janela=(-0.5, 8), peso=None, detalhe=False):
    """peso: função das frequências (Hz) -> peso de cada faixa (ex.: a curva da EQ do aparelho medido), para a
    correlação ouvir só onde o aparelho toca. detalhe=True devolve também o 2º maior pico longe do 1º (ambiguidade)."""
    c = comum.cfg()
    orig = next(a for a in sc.all_speakers() if c["origem"] in a.name)
    lb = sc.get_microphone(id=str(orig.name), include_loopback=True)
    mic = comum.microfone(c)
    res = {}
    def gravar(nome, dev):
        with dev.recorder(samplerate=R, channels=1, blocksize=512) as rec:
            res[nome + "_t"] = time.perf_counter(); res[nome] = rec.record(numframes=R * seg)[:, 0]
    ts = [threading.Thread(target=gravar, args=a) for a in (("src", lb), ("mic", mic))]
    [t.start() for t in ts]; [t.join() for t in ts]
    src, m = res["src"], res["mic"]; desloc = res["mic_t"] - res["src_t"]
    if float(np.sqrt((src ** 2).mean())) < 1e-4:   # nada tocando na origem (app fechado ou pausado): medida sem valor
        print("   origem em silêncio: a música está tocando?", flush=True); return 0.0, 0.0, 1.0
    def br(x):
        X = np.fft.rfft(x - x.mean(), 2 * len(x)); return X / (np.abs(X) + 1e-9)
    X = br(m) * np.conj(br(src)); n = len(src)
    if peso is not None: X = X * peso(np.fft.rfftfreq(2 * n, 1 / R))
    cc = np.fft.irfft(X)
    v = np.abs(np.concatenate([cc[:n], cc[-n:]])); e = np.concatenate([np.arange(n), np.arange(-n, 0)]) / R + desloc
    ok = (e > janela[0]) & (e < janela[1]); v, e = v[ok], e[ok]; i = int(np.argmax(v)); ruido = float(np.median(v))
    if detalhe:
        longe = np.abs(e - e[i]) > 0.03
        return float(e[i]), float(v[i]), ruido, float(v[longe].max()) if longe.any() else 0.0
    return float(e[i]), float(v[i]), ruido
if __name__ == "__main__":
    a, f, r = medir(); print(f"atraso {a:.3f} s (força {f:.3f}, ruído {r:.4f})")
