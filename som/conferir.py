"""Teste de volta, SEM aplicar nada: pelos bipes (padrão, ~11 s, experimental) ou, com `completa`, medindo pelo
microfone cada saída sozinha (as outras caladas ~30 s de cada vez); mede também a folga de volume de cada uma. Grava o relatório em registro/conferir-<data>.json e sai com 0 se todas as saídas
ficaram a até 20 ms da referência, ou 1 se não (ou se alguma medida não valeu).
Uso: python -m som conferir [completa]"""
import datetime, json, sys, time
import numpy as np, soundcard as sc
from . import comum
from .calibrar import _mudos, _uma
from .eq import EQ
LIMITE = 0.020
def _folgas(seg=20):
    """Pico de cada saída depois da EQ e do limitador, com a música que está tocando (sem tocar em nada)."""
    c = comum.cfg(); R = comum.TAXA
    o = next(a for a in sc.all_speakers() if c["origem"] in a.name)
    with sc.get_microphone(id=str(o.name), include_loopback=True).recorder(samplerate=R, channels=2) as r:
        x = r.record(numframes=R * seg)
    res = {"origem_pico": round(float(np.abs(x).max()), 3)}
    for n in ["TV"] + [s["nome"] for s in c["saidas"]]:
        e = EQ(comum.EQ, n, R); y = np.concatenate([e.aplicar(x[i:i + 960]) for i in range(0, len(x), 960)])
        p = float(np.abs(y).max()); res[n] = {"pico": round(p, 3), "folga_db": round(-20 * np.log10(max(p, 1e-9)), 1)}
    return res
def conferir(metodo="bipes"):
    """metodo 'bipes' (padrão, ~11 s, ninguém fica mudo; o mesmo critério do calibrar) ou 'completa' (calar um de cada
    vez, 2 x 12 s por aparelho). Bipes sem valor em alguma saída: cai para a completa."""
    c = comum.cfg(); todos = ["TV"] + [s["nome"] for s in c["saidas"]]; med = {}; dif = None
    if metodo == "bipes":
        from .calibrar_bipes import calibrar as bipes
        rb = bipes(aplicar=False)
        if rb and all(v is not None for v in rb.values()):
            dif = {"TV": 0.0, **{k: round(v, 4) for k, v in rb.items()}}; med = {k: None for k in dif}
        else: print("bipes sem valor: conferência completa", flush=True); metodo = "completa"
    if dif is None:
        try:
            for so in todos:
                _mudos([k for k in todos if k != so]); time.sleep(5)
                print("só", so, flush=True); med[so] = _uma()
        finally:
            _mudos([])
        ref = med.get("TV")
        dif = {k: (round(v - ref, 4) if (v is not None and ref is not None) else None) for k, v in med.items()}
    ref = dif.get("TV")
    ok = ref is not None and all(d is not None and abs(d) <= LIMITE for d in dif.values())
    rel = {"quando": datetime.datetime.now().isoformat(timespec="seconds"), "metodo": metodo, "atraso_s": med, "diferenca_para_TV_s": dif,
           "limite_s": LIMITE, "passou": ok, "folgas": _folgas(),
           "extras": {s["nome"]: s.get("extra") for s in c["saidas"]}, "deriva_tv_ppm": c.get("deriva_tv_ppm")}
    arq = comum.LOG / f"conferir-{datetime.datetime.now():%Y%m%d-%H%M}.json"
    arq.write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rel, ensure_ascii=False), flush=True)
    print(("PASSOU" if ok else "NÃO PASSOU"), f"(limite {LIMITE * 1000:.0f} ms); relatório: {arq}", flush=True)
    return ok
if __name__ == "__main__":
    sys.exit(0 if conferir() else 1)
