"""Provas dos bipes na casa, contra o sistema real. Corta e mexe no som: só com permissão.
  1) em N ligações, a medida completa (calar um de cada vez, 2 x 12 s) e logo depois os bipes, sem aplicar: por saída,
     a diferença para a TV concorda a ±5 ms (a completa tem ruído próprio de ~±10 ms);
  2) uma saída desalinhada de propósito (+80 ms): os bipes a trazem de volta (conferido por bipes a ±10 ms; a completa
     é registrada e aceita até ±20 ms, por medir o pico principal e não o som direto);
  3) cinco calibrações por bipes seguidas, sem aplicar: dispersão de cada saída < 5 ms.
Grava registro/prova-bipes-<data>.json. Uso: python testes/prova_bipes.py [N]"""
import datetime, subprocess, sys, time
from som import comum
from som import calibrar_bipes as cb
from som.calibrar import medir_todos
PY = sys.executable; N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
def som(*a): return subprocess.run([PY, "-m", "som", *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
def religar():
    som("desligar"); time.sleep(3); som("iniciar"); t = time.time()
    while time.time() - t < 90:
        time.sleep(3)
        if "Roku" in (comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace"): break
    if "NÃO tocou" in (comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace"): som("tv")
    time.sleep(15)
def completa():
    res, _ = medir_todos(False)
    return {k: (v - res["TV"]) if (v is not None and res.get("TV") is not None) else None for k, v in res.items() if k != "TV"}
falhas, rel = [], {"p1": [], "p2": None, "p3": []}
def checa(cond, msg):
    print(("ok   " if cond else "FALHA ") + msg, flush=True)
    if not cond: falhas.append(msg)
# 1)
for i in range(N):
    religar(); c = completa(); b = cb.calibrar(aplicar=False)
    dif = {k: round((b[k] - c[k]) * 1000, 1) if (b.get(k) is not None and c.get(k) is not None) else None for k in c}
    rel["p1"].append({"ligacao": i + 1, "completa_ms": {k: v and round(v * 1000, 1) for k, v in c.items()},
                      "bipes_ms": {k: v and round(v * 1000, 1) for k, v in b.items()}, "dif_ms": dif})
    checa(all(v is not None and abs(v) <= 5 for v in dif.values()), f"1) ligação {i + 1}: bipes − completa {dif} ms")
# 3)
serie = [cb.calibrar(aplicar=False) for _ in range(5)]
for k in serie[0]:
    v = [s[k] for s in serie if s.get(k) is not None]
    d = round((max(v) - min(v)) * 1000, 1) if len(v) >= 4 else None
    rel["p3"].append({"saida": k, "valores_ms": [round(x * 1000, 1) for x in v], "dispersao_ms": d})
    checa(d is not None and d < 5, f"3) {k}: 5 bipes seguidos, dispersão {d} ms ({len(v)} com valor)")
# 2) desalinha a primeira saída local +80 ms, bipes aplicam, a completa confere
cfg = comum.cfg(); alvo = cfg["saidas"][0]["nome"]
cb.calibrar(aplicar=True)   # primeiro alinha tudo
cfg = comum.cfg(); cfg["saidas"][0]["extra"] = round(cfg["saidas"][0]["extra"] + 0.08, 3); comum.salvar(cfg); time.sleep(3)
antes = completa(); cb.calibrar(aplicar=True); time.sleep(3); depois = completa(); conf = cb.calibrar(aplicar=False)
ms = lambda d: {k: v and round(v * 1000, 1) for k, v in d.items()}
rel["p2"] = {"saida": alvo, "antes_completa_ms": ms(antes), "depois_completa_ms": ms(depois), "depois_bipes_ms": ms(conf)}
checa(antes.get(alvo) is not None and antes[alvo] > 0.05, f"2) {alvo} desalinhada: completa mede {ms(antes)[alvo]} ms")
checa(all(v is not None and abs(v) <= 0.010 for v in conf.values()), f"2) depois dos bipes, conferido por bipes: {ms(conf)} ms")
checa(all(v is not None and abs(v) <= 0.020 for v in depois.values()), f"2) e pela completa: {ms(depois)} ms")
arq = comum.LOG / f"prova-bipes-{datetime.datetime.now():%Y%m%d-%H%M}.json"
comum.gravar_json(arq, {"quando": datetime.datetime.now().isoformat(timespec="seconds"), **rel, "falhas": falhas, "passou": not falhas})
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})"); print("registro:", arq)
sys.exit(0 if not falhas else 1)
