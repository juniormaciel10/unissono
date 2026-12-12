"""Em N ligações seguidas (desligar, ligar, esperar a TV, conferir, sem recalibrar), quanto o
atraso absoluto das saídas locais varia (a âncora das saídas locais deve ficar a até 20 ms).
Corta o som a cada ligação: rode só com permissão. Grava registro/ligacoes-<data>.json.
Uso: python testes/medir_ligacoes.py [N]"""
import datetime, glob, json, os, subprocess, sys, time
from som import comum
PY = sys.executable; N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
def som(*a, **k): return subprocess.run([PY, "-m", "som", *a], capture_output=True, text=True, encoding="utf-8", errors="replace", **k)
res = []
for i in range(N):
    som("desligar"); time.sleep(3)
    som("iniciar")
    t = time.time()
    while time.time() - t < 90:   # a TV entra sozinha; se não entrar, um 'som tv'
        time.sleep(3)
        if "Roku" in (comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace"): break
    if "NÃO tocou" in (comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace"): som("tv")
    time.sleep(15)
    antes = set(glob.glob(str(comum.LOG / "conferir-*.json")))
    r = som("conferir")
    novo = sorted(set(glob.glob(str(comum.LOG / "conferir-*.json"))) - antes)
    d = comum.ler_json(novo[-1]) if novo else {}
    res.append({"ligacao": i + 1, "atraso_s": d.get("atraso_s"), "diferenca_para_TV_s": d.get("diferenca_para_TV_s"), "passou": d.get("passou")})
    print(i + 1, d.get("atraso_s"), d.get("diferenca_para_TV_s"), flush=True)
def faixa(nome, chave="atraso_s"):
    v = [r[chave][nome] for r in res if r.get(chave) and nome in r[chave]]
    return (max(v) - min(v)) if len(v) > 1 else None
nomes = sorted({k for r in res if r.get("atraso_s") for k in r["atraso_s"]})
resumo = {n: {"variacao_absoluta_ms": round(faixa(n) * 1000, 1) if faixa(n) is not None else None,
              "variacao_para_TV_ms": round(faixa(n, "diferenca_para_TV_s") * 1000, 1) if faixa(n, "diferenca_para_TV_s") is not None else None}
          for n in nomes}
locais = [v["variacao_absoluta_ms"] for n, v in resumo.items() if n != "TV" and v["variacao_absoluta_ms"] is not None]
veredito = ("variação local > 20 ms: a âncora não segura" if locais and max(locais) > 20 else "dentro de 20 ms")
saida = {"quando": datetime.datetime.now().isoformat(timespec="seconds"), "ligacoes": res, "resumo": resumo, "veredito": veredito}
arq = comum.LOG / f"ligacoes-{datetime.datetime.now():%Y%m%d-%H%M}.json"; comum.gravar_json(arq, saida)
print(json.dumps(resumo, ensure_ascii=False)); print(veredito); print("registro:", arq)
