"""Provas dos bipes na casa, contra o sistema real. Corta e mexe no som: só com permissão.
  1) em N ligações, com a TV assentada: bipes, a completa (calar um de cada vez, 2 x 12 s; a TV antes e depois das
     locais) e bipes de novo, sem aplicar: por saída, a média dos bipes e a completa concordam a ±5 ms;
  2) uma saída desalinhada de propósito (+80 ms): os bipes a trazem de volta (conferido por bipes a ±10 ms; a completa
     é registrada e aceita até ±20 ms, por medir o pico principal e não o som direto);
  3) cinco calibrações por bipes seguidas, sem aplicar: dispersão de cada saída < 5 ms.
Grava registro/prova-bipes-<data>.json. Uso: python testes/prova_bipes.py [N]"""
import datetime, os, subprocess, sys, time
from som import comum
from som import calibrar_bipes as cb
from som.calibrar import _mudos, _uma
PY = sys.executable; N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
# Logo depois de ligar, a TV ainda anda dezenas de ms: medir antes disso compara momentos diferentes.
ASSENTAR = float(os.environ.get("UNISSONO_ASSENTAR", 150))
def som(*a): return subprocess.run([PY, "-m", "som", *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
def log(): return (comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace")
def religar():
    som("desligar"); time.sleep(3); som("iniciar"); t = time.time()
    while time.time() - t < 150:   # o 'ligar' escreve «sincronizado» depois da checagem ao ligar
        time.sleep(3)
        if "sincronizado:" in log() or "não entrou" in log(): break
    if "sincronizado:" not in log(): som("tv")
    print(f"esperando a TV assentar ({ASSENTAR:.0f} s)", flush=True); time.sleep(ASSENTAR)
def completa():
    """Cada aparelho sozinho (2 x 12 s), com a TV medida antes E depois das locais: a referência é a média das duas,
    e o quanto a TV andou no meio fica registrado. Devolve ({saida: atraso - TV}, quanto a TV andou em s)."""
    c = comum.cfg(); locais = [s["nome"] for s in c["saidas"]]; todos = ["TV"] + locais; res = {}
    try:
        for so in ["TV"] + locais + ["TV2"]:
            nome = "TV" if so == "TV2" else so
            _mudos([k for k in todos if k != nome]); time.sleep(5)
            print("só", so, flush=True); res[so] = _uma()
    finally:
        _mudos([])
    tv = [v for v in (res.get("TV"), res.get("TV2")) if v is not None]
    if not tv: return {k: None for k in locais}, None
    ref = sum(tv) / len(tv); andou = (res["TV2"] - res["TV"]) if len(tv) == 2 else None
    print("TV andou", andou and round(andou * 1000, 1), "ms durante a completa", flush=True)
    return {k: (res[k] - ref) if res.get(k) is not None else None for k in locais}, andou
falhas, rel = [], {"p1": [], "p2": None, "p3": [], "assentar_s": ASSENTAR}
def checa(cond, msg):
    print(("ok   " if cond else "FALHA ") + msg, flush=True)
    if not cond: falhas.append(msg)
def media(a, b):
    return {k: ((a[k] + b[k]) / 2 if a.get(k) is not None and b.get(k) is not None else None) for k in a}
ms = lambda d: {k: (round(v * 1000, 1) if v is not None else None) for k, v in d.items()}
# 1) bipes antes e depois da completa (a média fica no mesmo instante que ela)
for i in range(N):
    religar(); b1 = cb.calibrar(aplicar=False); c, andou = completa(); b2 = cb.calibrar(aplicar=False); b = media(b1, b2)
    dif = {k: round((b[k] - c[k]) * 1000, 1) if (b.get(k) is not None and c.get(k) is not None) else None for k in c}
    rel["p1"].append({"ligacao": i + 1, "completa_ms": ms(c), "bipes_antes_ms": ms(b1), "bipes_depois_ms": ms(b2),
                      "tv_andou_ms": andou and round(andou * 1000, 1), "dif_ms": dif})
    checa(all(v is not None and abs(v) <= 5 for v in dif.values()), f"1) ligação {i + 1}: bipes − completa {dif} ms (TV andou {andou and round(andou * 1000, 1)} ms)")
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
antes, _ = completa(); cb.calibrar(aplicar=True); time.sleep(3); depois, _ = completa(); conf = cb.calibrar(aplicar=False)
rel["p2"] = {"saida": alvo, "antes_completa_ms": ms(antes), "depois_completa_ms": ms(depois), "depois_bipes_ms": ms(conf)}
checa(antes.get(alvo) is not None and antes[alvo] > 0.05, f"2) {alvo} desalinhada: completa mede {ms(antes)[alvo]} ms")
checa(all(v is not None and abs(v) <= 0.010 for v in conf.values()), f"2) depois dos bipes, conferido por bipes: {ms(conf)} ms")
checa(all(v is not None and abs(v) <= 0.020 for v in depois.values()), f"2) e pela completa: {ms(depois)} ms")
arq = comum.LOG / f"prova-bipes-{datetime.datetime.now():%Y%m%d-%H%M}.json"
comum.gravar_json(arq, {"quando": datetime.datetime.now().isoformat(timespec="seconds"), **rel, "falhas": falhas, "passou": not falhas})
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})"); print("registro:", arq)
sys.exit(0 if not falhas else 1)
