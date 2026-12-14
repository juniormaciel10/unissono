"""Calibração por bipes (experimental): cada saída toca, por cima da música, um bipe diferente num instante combinado; o
microfone grava tudo junto (~10 s, ninguém fica mudo) e o atraso de cada saída sai como DIFERENÇA para a TV na mesma
gravação (som/bipes.py). Saída cujo bipe não se ouve bem (sinal/ruído baixo, rodadas que não batem) cai para o piso:
a calibração rápida de calar um aparelho de cada vez, só para ela.

Celular: 'som bipes' só toca o plano (e o guarda em registro/bipes-ultimo.json); quem grava é o celular, e
'som calibrar arquivo <gravação>' mede pelo arquivo enviado."""
import time
import numpy as np
from . import bipes, comum
from .servidor import BIPES
ULTIMO = comum.LOG / "bipes-ultimo.json"
R = 48000
# Na sala de verdade, a TV e os alto-falantes do PC chegam 3 a 6 ms diferentes conforme a faixa (o próprio aparelho
# atrasa umas frequências mais que outras): com os 2 ms da simulação, a TV caía para o piso quase sempre.
FAIXAS_MAX = 0.008
# Caixinha Bluetooth anda 1-3 ms entre rodadas na sala (ex.: 29,2 / 30,5 / 31,8 ms); a simulação segue com 2 ms.
DISPERSAO_MAX = 0.003
def _rms_origem(c, seg=1.0):
    import soundcard as sc
    o = next(a for a in sc.all_speakers() if c["origem"] in a.name)
    with sc.get_microphone(id=str(o.name), include_loopback=True).recorder(samplerate=R, channels=1) as r:
        x = r.record(numframes=int(R * seg))
    return float(np.sqrt(np.mean(x ** 2)))
def _duracao(c, n):
    return 0.6 + (n * bipes.RODADAS - 1) * bipes.ESPACO + c.get("atraso_base", 1.7) + 0.5 + 1.2
def tocar(c=None, antes=0.6, nivel=None):
    """Grava o plano para o 'ligar' tocar. Devolve os eventos. (O 'ligar' tem de estar rodando.)"""
    c = c or comum.cfg(); saidas = ["TV"] + [s["nome"] for s in c["saidas"]]
    if nivel is None: nivel = bipes.nivel_para(_rms_origem(c))
    ev = bipes.plano(saidas, inicio=time.monotonic() + antes)
    # A TV fica longe do microfone e é a referência de todas: bipe dela 6 dB mais alto (a 0,09 o sinal/ruído
    # dela ficou em 17-21 dB, no limite, e a medida inteira caía para o piso).
    niveis = {"TV": min(2 * nivel, bipes.TETO)}
    plano = {"eventos": ev, "nivel": nivel, "niveis": niveis, "quando": time.time(), "ref": "TV"}
    comum.gravar_json(BIPES, plano); comum.gravar_json(ULTIMO, plano)
    return ev
def _limpar():
    for a in (BIPES, BIPES.with_suffix(".json.bak")):
        try: a.unlink()
        except OSError: pass
def _aplicar(rel, c=None):
    """rel = {saida: atraso em relação à TV (s)}; a saída atrasada tem o 'extra' diminuído na mesma medida."""
    c = c or comum.cfg()
    for s in c["saidas"]:
        a = rel.get(s["nome"])
        if a is None: continue
        if abs(a) > 1.0: print("ignorado (medida fora do normal):", s["nome"], a); continue
        s["extra"] = round(max(s.get("extra", 0.0) - a, 0.05 - c["atraso_base"]), 3)
    comum.salvar(c); print("extras:", {s["nome"]: s["extra"] for s in c["saidas"]}, flush=True)
def _mostrar(res):
    rel = {}
    for nome, (a, motivo) in bipes.atrasos(res).items():
        if nome == "TV": continue
        snr = res["saidas"].get(nome, {}).get("snr_db")
        if a is None: print(f"   {nome}: sem valor ({motivo}) -> piso", flush=True)
        else: print(f"   {nome}: {a * 1000:+.1f} ms em relação à TV (sinal/ruído {snr:.0f} dB)", flush=True)
        rel[nome] = a
    return rel
def calibrar(aplicar=True, piso=True, acima_db=None):
    """Bipes pelo microfone do PC; o que não der valor cai para o piso. Devolve {saida: atraso_rel ou None}."""
    c = comum.cfg(); mic = comum.microfone(c); n = 1 + len(c["saidas"]); dur = _duracao(c, n)
    print(f"bipes: {n} saídas, ~{dur:.0f} s gravando", flush=True)
    nivel = bipes.nivel_para(_rms_origem(c), **({} if acima_db is None else {"acima_db": acima_db}))   # antes de abrir o microfone: parado 1 s, ele perde amostras
    try:
        with mic.recorder(samplerate=R, channels=1, blocksize=1024) as r:
            ev = tocar(c, nivel=nivel); x = r.record(numframes=int(R * dur))[:, 0]
    finally:
        _limpar()
    res = bipes.medir(x, R, ev, "TV", faixas_max=FAIXAS_MAX, dispersao_max=DISPERSAO_MAX)
    rel = _mostrar(res)
    if not aplicar: return rel
    _aplicar({k: v for k, v in rel.items() if v is not None})
    faltam = [k for k, v in rel.items() if v is None]
    if faltam and piso:
        if res["saidas"].get("TV", {}).get("valido") is False or len(faltam) == len(rel):
            print("bipes sem valor: calibração rápida (piso) para todas", flush=True)
        else: print("piso para:", ", ".join(faltam), flush=True)
        from .calibrar import aplicar as aplicar_piso, medir_todos
        piso, t_tv = medir_todos(True)
        aplicar_piso({k: v for k, v in piso.items() if k == "TV" or k in faltam}, t_tv)
    return rel
def calibrar_arquivo(caminho, aplicar=True):
    """A gravação do celular feita enquanto 'som bipes' tocava o plano guardado em registro/bipes-ultimo.json."""
    p = comum.ler_json(ULTIMO)
    if not p: raise SystemExit("não há plano de bipes: rode 'som bipes' enquanto o celular grava")
    res = bipes.medir_arquivo(caminho, p["eventos"], p.get("ref", "TV"), faixas_max=FAIXAS_MAX, dispersao_max=DISPERSAO_MAX)
    print(f"arquivo: {res.get('duracao', 0):.1f} s", flush=True)
    rel = _mostrar(res)
    if aplicar: _aplicar({k: v for k, v in rel.items() if v is not None})
    return rel
