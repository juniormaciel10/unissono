"""Prova da origem contra o sistema real (usa a casa em UNISSONO_CASA, o svcl e o app de música tocando).
Corta o som: rode só com permissão. Para o 'ligar' de 3 jeitos (à força, pelo 'desligar' e como num reinício do PC) e confere que o app de música volta ao aparelho padrão;
e toca um bipe na origem para conferir que ninguém o ouve direto (só pelo repasse, ~1,5 s depois)."""
import os, subprocess, sys, time
import numpy as np, soundcard as sc
from som import comum, origem
PY = sys.executable; env = {**os.environ}
c = comum.cfg(); falhas = []
def checa(cond, msg):
    print(("ok   " if cond else "FALHA ") + msg, flush=True)
    if not cond: falhas.append(msg)
def pids_ligar():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_Process | ? { $_.CommandLine -match '-m som ligar' -and $_.Name -match 'python' } | % { $_.ProcessId }"],
        capture_output=True, text=True)
    return [int(x) for x in r.stdout.split()]
def pid_dono():
    r = comum.ler_json(origem.ROTA); return int(r["pid"]) if r else None
def ligar():
    p = subprocess.Popen([PY, "-m", "som", "ligar"], env=env, creationflags=0x00000200,
                         stdout=open(comum.LOG / "ligar-teste.log", "w"), stderr=subprocess.STDOUT)
    for _ in range(40):
        time.sleep(0.5)
        if pid_dono(): break
    time.sleep(4); return p
padrao = sc.default_speaker().name
def onde(): return origem.app_preso()
print("aparelho padrão:", padrao, "| app de música:", c["app_musica"])
# 1) morto à força: o vigia devolve
p = ligar(); antes = onde()
checa(antes and c["origem"] in antes, f"ligado: app na origem ({antes})")
subprocess.run(["taskkill", "/F", "/PID", str(pid_dono())], capture_output=True); time.sleep(8)
depois = onde(); checa(depois and c["origem"] not in depois and not origem.ROTA.exists(), f"morto à força: vigia devolveu ({depois})")
# 2) fim limpo ('desligar' pede com jeito): o próprio 'ligar' sai pelo finally e devolve
p = ligar(); time.sleep(1)
r = subprocess.run([PY, "-m", "som", "desligar"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace"); time.sleep(2)
depois = onde(); log = (comum.LOG / "ligar-teste.log").read_text(encoding="utf-8", errors="replace")
checa(depois and c["origem"] not in depois and "pedido de parar" in log and "devolvido" in log and "parou sozinho" in r.stdout,
      f"fim limpo: o próprio ligar devolveu ({depois})")
for q in pids_ligar(): subprocess.run(["taskkill", "/F", "/PID", str(q)], capture_output=True)
# 3) como num reinício do PC: ligar e vigia mortos juntos; o próximo comando devolve
p = ligar(); dono = pid_dono()
subprocess.run(["powershell", "-NoProfile", "-Command",
    "Get-CimInstance Win32_Process | ? { $_.CommandLine -match '-m som (ligar|vigia)' -and $_.Name -match 'python' } | % { Stop-Process -Id $_.ProcessId -Force }"],
    capture_output=True); time.sleep(3)
preso = onde(); checa(preso and c["origem"] in preso, f"sem ligar e sem vigia, o app ficou preso ({preso})")
r = subprocess.run([PY, "-m", "som", "tipos"], env=env, capture_output=True, text=True)
depois = onde(); checa(depois and c["origem"] not in depois and "devolvido" in r.stdout, f"o próximo comando devolveu ({depois})")
# 4) a origem não se ouve direto: bipe só na origem, com o ligar rodando
p = ligar(); R = 16000
t = np.arange(int(0.3 * R)) / R; chirp = (0.5 * np.sin(2 * np.pi * (600 * t + (3000 - 600) / 0.6 * t * t)) * np.hanning(len(t))).astype(np.float32)
alto = next(a for a in sc.all_speakers() if c["origem"] in a.name); mic = comum.microfone(c); rec = {}
import threading
def gravar():
    with mic.recorder(samplerate=R, channels=1) as m: rec["t"] = time.perf_counter(); rec["x"] = m.record(numframes=R * 4)[:, 0]
g = threading.Thread(target=gravar); g.start(); time.sleep(0.5)
with alto.player(samplerate=R, channels=1) as pl: t0 = time.perf_counter(); pl.play(np.concatenate([chirp, np.zeros(R // 2, np.float32)]))
g.join()
x = rec["x"]; cc = np.abs(np.correlate(x, chirp, "valid")); lag = (np.arange(len(cc)) / R) + rec["t"] - t0
ruido = np.median(cc); direto = cc[(lag > -0.05) & (lag < 0.6)].max() / ruido; repasse = cc[(lag > 1.0) & (lag < 2.5)].max() / ruido
checa(repasse > 3 * direto or direto < 6, f"bipe na origem: direto {direto:.1f}x o ruído, pelo repasse {repasse:.1f}x")
for q in pids_ligar(): subprocess.run(["taskkill", "/F", "/PID", str(q)], capture_output=True)
time.sleep(4)
checa(not origem.ROTA.exists(), "no fim, nenhuma rota presa")
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})"); sys.exit(1 if falhas else 0)
