"""Prova da calibração rápida: em N ligações, a calibração rápida (o piso) mede a diferença de cada saída para a TV a até
±10 ms da completa. Em cada ligação: rápida, completa, rápida (a média das duas rápidas cancela a deriva da TV no
meio). Não aplica nada. Corta o som a cada ligação: rode só com permissão. Grava registro/piso-<data>.json.
Uso: python testes/prova_piso.py [N]"""
import datetime, json, subprocess, sys, time
from som import comum
from som.calibrar import medir_todos
PY = sys.executable; N = int(sys.argv[1]) if len(sys.argv) > 1 else 5; LIM = 0.010
def som(*a): return subprocess.run([PY, "-m", "som", *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
def difs(res): return {k: (res["TV"] - v) if (v is not None and res.get("TV") is not None) else None for k, v in res.items() if k != "TV"}
lig, falhas = [], []
for i in range(N):
    som("desligar"); time.sleep(3); som("iniciar")
    t = time.time()
    while time.time() - t < 90:
        time.sleep(3)
        if "Roku" in (comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace"): break
    if "NÃO tocou" in (comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace"): som("tv")
    time.sleep(15)
    t1 = time.time(); r1, _ = medir_todos(True); dur_r = time.time() - t1
    t2 = time.time(); c1, _ = medir_todos(False); dur_c = time.time() - t2
    r2, _ = medir_todos(True)
    dr1, dc, dr2 = difs(r1), difs(c1), difs(r2); erro = {}
    for k in dc:
        rs = [d[k] for d in (dr1, dr2) if d.get(k) is not None]
        erro[k] = round((sum(rs) / len(rs) - dc[k]) * 1000, 1) if rs and dc[k] is not None else None
        if erro[k] is None or abs(erro[k]) > LIM * 1000: falhas.append(f"ligação {i + 1}, {k}: {erro[k]} ms")
    lig.append({"ligacao": i + 1, "rapida_1": dr1, "completa": dc, "rapida_2": dr2, "erro_ms": erro,
                "duracao_rapida_s": round(dur_r, 1), "duracao_completa_passada_s": round(dur_c, 1)})
    print(i + 1, "erro (ms):", erro, f"| rápida {dur_r:.0f} s, completa (1 passada) {dur_c:.0f} s", flush=True)
saida = {"quando": datetime.datetime.now().isoformat(timespec="seconds"), "limite_ms": LIM * 1000, "ligacoes": lig,
         "passou": not falhas, "falhas": falhas}
arq = comum.LOG / f"piso-{datetime.datetime.now():%Y%m%d-%H%M}.json"; comum.gravar_json(arq, saida)
print("PASSOU" if not falhas else f"FALHOU: {falhas}"); print("registro:", arq)
sys.exit(0 if not falhas else 1)
