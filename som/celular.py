"""Conferência pelo ouvido (experimental): grava a origem enquanto alguém grava com o celular e depois acha, na gravação do celular,
o atraso de cada trecho (o que muda de trecho a trecho é a TV ou uma saída saindo do lugar)."""
import datetime, subprocess, time
import numpy as np, soundcard as sc
from . import comum
R = 16000
ORIG, T0 = comum.LOG / "origem.npy", comum.LOG / "origem.t0"
def gravar(minutos=10):
    alto = next(a for a in sc.all_speakers() if comum.cfg()["origem"] in a.name)
    lb = sc.get_microphone(id=str(alto.name), include_loopback=True); partes = []; t0 = time.time()
    T0.write_text(str(t0)); print("gravando a origem até", datetime.datetime.fromtimestamp(t0 + 60 * minutos).strftime("%H:%M"), flush=True)
    with lb.recorder(samplerate=R, channels=1, blocksize=4800) as rec:
        while time.time() - t0 < 60 * minutos:
            partes.append(rec.record(numframes=R)[:, 0].astype(np.float32))
            if len(partes) % 15 == 0: np.save(ORIG, np.concatenate(partes))
    np.save(ORIG, np.concatenate(partes))
def comparar(arquivo, janela=6, passo=4):
    raw = subprocess.run([comum.ffmpeg(), "-v", "error", "-i", arquivo, "-ac", "1", "-ar", str(R), "-f", "f32le", "-"], capture_output=True).stdout
    c, o, t0 = np.frombuffer(raw, "<f4"), np.load(ORIG), float(T0.read_text())
    def br(x, n):
        X = np.fft.rfft(x - x.mean(), n); return X / (np.abs(X) + 1e-9)
    n = 1 << int(np.ceil(np.log2(len(o) + R * janela))); O = br(o, n); linhas = []
    for a in np.arange(0, len(c) / R - janela, passo):
        cc = np.abs(np.fft.irfft(br(c[int(a * R):int((a + janela) * R)], n) * np.conj(O), n))
        k = int(np.argmax(cc)); L = ((n - k) % n) / R; forca = cc[k] / np.median(cc)
        if forca < 18: continue   # abaixo disso é coincidência (medido: falsos dão 14 a 17)
        linhas.append((datetime.datetime.fromtimestamp(t0 + L).strftime("%H:%M:%S"), a - L, forca))
    if not linhas: return print("a gravação não bate com a origem (gravada fora do horário?)")
    ref = np.median([x[1] for x in linhas])
    for h, rel, f in linhas: print(f"{h}  {1000 * (rel - ref):+5.0f} ms  (força {f:.0f})")
    print("Mais = aquele trecho chegou mais tarde. Variação de uns 20 ms é normal; degraus maiores = alguém saiu do lugar.")
