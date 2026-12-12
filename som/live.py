"""Som de uma live que a TV está passando no app dela (Kick), tocado também na caixinha e no notebook.
A TV fica com o som dela. Este processo baixa a mesma live, toca o áudio na origem (que o 'ligar' captura
e manda às saídas locais) com um atraso ajustável, para a caixinha e o notebook caírem junto com a TV.
  python -m som live <canal-kick>     toca (fica rodando)
  python -m som alinhar               mede a TV pelo microfone e acerta o atraso (com o 'live' rodando)
O atraso fica em registro/live-atraso.txt (segundos; vale na hora: + atrasa a caixinha e o notebook)."""
import json, subprocess, threading, time, urllib.request
import numpy as np, soundcard as sc
from . import comum
R = comum.TAXA
ARQ = comum.LOG / "live-atraso.txt"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
def url_kick(canal):
    req = urllib.request.Request(f"https://kick.com/api/v2/channels/{canal}", headers={"User-Agent": UA, "Accept": "application/json"})
    d = json.loads(urllib.request.urlopen(req, timeout=15).read())
    if not (d.get("livestream") or {}).get("is_live"): raise SystemExit(f"{canal} não está ao vivo")
    return d["playback_url"]
def atraso():
    try: return float(ARQ.read_text().strip())
    except Exception: return 0.0
def tocar(canal):
    c = comum.cfg(); alto = next(a for a in sc.all_speakers() if c["origem"] in a.name)
    buf = np.zeros((R * 120, 2), np.float32); N = len(buf); est = {"n": 0}
    def ler():
        while True:
            url = url_kick(canal)
            p = subprocess.Popen([comum.ffmpeg(), "-loglevel", "error", "-i", url, "-vn", "-ac", "2", "-ar", str(R), "-f", "f32le", "pipe:1"],
                                 stdout=subprocess.PIPE)
            print("live aberta:", canal, flush=True)
            while True:
                b = p.stdout.read(4096 * 8)
                if not b: break
                x = np.frombuffer(b[: len(b) // 8 * 8], np.float32).reshape(-1, 2); n = est["n"]
                i = np.arange(n, n + len(x)) % N; buf[i] = x; est["n"] = n + len(x)
            print("live caiu; reabrindo (realinhe depois)", flush=True); time.sleep(2)
    threading.Thread(target=ler, daemon=True).start()
    while est["n"] < R * 3: time.sleep(0.2)
    a = atraso(); pos = est["n"] - int((1.0 + a) * R)   # 1 s de folga fixa + o atraso ajustável
    print(f"tocando na origem ({alto.name}), atraso {a:.3f} s", flush=True)
    with alto.player(samplerate=R, channels=2, blocksize=1024) as pl:
        while True:
            a2 = atraso()
            if abs(a2 - a) > 1e-4: pos -= int((a2 - a) * R); print(f"atraso {a:.3f} -> {a2:.3f} s", flush=True); a = a2
            n = est["n"]; bloco = 2400
            if pos + bloco > n or pos < n - N + R:   # sem dado (rede) ou longe demais: silêncio, mantendo a linha do tempo
                pl.play(np.zeros((bloco, 2), np.float32))
            else:
                pl.play(buf[np.arange(pos, pos + bloco) % N])
            pos += bloco
def _duas(nome):
    from .medir import medir
    vals = []
    for _ in range(2):
        t, f, r = medir(seg=25, janela=(-15, 22)); print(f"   {nome} em {t:.3f} s (força {f:.3f}, ruído {r:.4f})", flush=True)
        if f > 8 * r: vals.append(t)
    return sum(vals) / 2 if len(vals) == 2 and abs(vals[0] - vals[1]) < 0.15 else None
def alinhar():
    """Mede pelo microfone a TV sozinha (caixinha e notebook calados) e depois a caixinha e o notebook sozinhos
    (TV no mudo pelo ECP, ~55 s cada parte) e acerta o atraso da live para os dois caírem juntos."""
    from .calibrar import _mudos
    from . import roku
    c = comum.cfg(); locais = [s["nome"] for s in c["saidas"]]; ip = roku.achar(comum.tv(c)["serial"])
    try:
        _mudos(locais + ["TV"]); time.sleep(3); tv = _duas("TV")
    finally:
        _mudos([])
    if tv is None: return print("medida da TV sem valor; nada mudou")
    try:
        roku.post(ip, "/keypress/VolumeMute"); time.sleep(2); loc = _duas("caixinha+notebook")
    finally:
        roku.post(ip, "/keypress/VolumeMute")
    if loc is None: return print("medida da caixinha e do notebook sem valor; nada mudou")
    a = atraso() + (tv - loc)   # TV atrás das locais (tv > loc): a origem toca mais tarde
    ARQ.write_text(f"{a:.3f}"); print(f"TV {tv:.3f} s, locais {loc:.3f} s: atraso da live -> {a:.3f} s", flush=True)
