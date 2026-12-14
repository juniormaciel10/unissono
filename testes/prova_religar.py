"""Provas do religar com o salvo na casa, contra o sistema real. Corta e mexe no som: só com permissão.
  1) N ligações: desligar + iniciar, sem calibrar à mão; a checagem ao ligar (pelo método do casa.json, padrão a âncora, + ajuste fino) acerta a TV;
     depois, a conferência completa de controle: todas as saídas a até 20 ms. Registra «sincronizado: N s».
  2) depois da última ligação, M minutos tocando sem recalibrar, com a conferência completa a cada 15 min:
     todas a até 20 ms em todas.
Grava registro/prova-religar-<data>.json. Uso: python testes/prova_religar.py [N] [M]"""
import datetime, json, re, subprocess, sys, time
from som import comum
PY = sys.executable
N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
M = int(sys.argv[2]) if len(sys.argv) > 2 else 60
def som(*a): return subprocess.run([PY, "-m", "som", *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
def log(): return (comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace")
def conferir():
    antes = set(comum.LOG.glob("conferir-*.json")); r = som("conferir")
    novos = sorted(set(comum.LOG.glob("conferir-*.json")) - antes)
    d = json.loads(novos[-1].read_text(encoding="utf-8")) if novos else {}
    dif = {k: (round(v * 1000, 1) if v is not None else None) for k, v in (d.get("diferenca_para_TV_s") or {}).items()}
    return r.returncode == 0, dif
falhas, rel = [], {"ligacoes": [], "uso": []}
def checa(cond, msg):
    print(("ok   " if cond else "FALHA ") + msg, flush=True)
    if not cond: falhas.append(msg)
for i in range(N):
    som("desligar"); time.sleep(3); t0 = time.time(); som("iniciar")
    while time.time() - t0 < 420 and "ajuste fino" not in log() and "falhou" not in log() and "não entrou" not in log():
        time.sleep(3)
    m = re.search(r"sincronizado: (\d+) s", log()); seg = int(m.group(1)) if m else None
    ok, dif = conferir()
    rel["ligacoes"].append({"ligacao": i + 1, "sincronizado_s": seg, "conferir_ms": dif, "passou": ok})
    checa(ok and seg is not None, f"1) ligação {i + 1}: sincronizado em {seg} s; conferência {dif} ms")
inicio = time.time()
for k in range(M // 15):
    time.sleep(max(0, inicio + (k + 1) * 15 * 60 - time.time()))
    ok, dif = conferir()
    rel["uso"].append({"minuto": (k + 1) * 15, "conferir_ms": dif, "passou": ok})
    checa(ok, f"2) {(k + 1) * 15} min tocando sem recalibrar: {dif} ms")
arq = comum.LOG / f"prova-religar-{datetime.datetime.now():%Y%m%d-%H%M}.json"
comum.gravar_json(arq, {"quando": datetime.datetime.now().isoformat(timespec="seconds"), **rel, "falhas": falhas, "passou": not falhas})
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})"); print("registro:", arq)
sys.exit(0 if not falhas else 1)
