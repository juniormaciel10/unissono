"""Sincroniza tudo pela TV: deixa um aparelho tocando de cada vez (os outros mudos), mede pelo microfone e corrige o
'extra' de cada saída local (estado.json).

Dois jeitos:
- rápida (o piso): uma passada, 2 s de espera depois do mudo e uma medida de 8 s por aparelho (~35 s com 3).
  A correlação ouve só as faixas que o aparelho toca, pela curva da EQ dele (a caixinha que só faz grave não se mede
  pela voz). Medida sem valor ou ambígua: aquela saída fica como estava.
- completa: o método antigo, duas medidas de 12 s por aparelho, 5 s de espera, rodado 2 vezes (~6 min)."""
import time
import numpy as np
from . import comum
from .medir import medir
def _mudos(quem):
    """Cala as saídas da lista enquanto mede (registro/mudos.json, que vence sozinho se a medição morrer)."""
    comum.definir_mudos(list(quem))
def _uma():
    vals = []
    for _ in range(2):
        a, f, r = medir()
        print(f"   {a:.3f} s (força {f:.3f}, ruído {r:.4f})", flush=True)
        if f > 5 * r: vals.append(a)
    if len(vals) == 2 and abs(vals[0] - vals[1]) > 0.15:   # as duas não batem: medida sem valor (ex.: 2,97 e 2,57)
        print("   medidas não batem; descartadas", flush=True); return None
    return sum(vals) / len(vals) if vals else None
def curva(nome):
    """Peso por frequência = a curva de amplitude da EQ do aparelho (com o canal geral), normalizada no pico."""
    from .eq import _resp
    tudo = comum.ler_json(comum.EQ, {}) or {}
    filtros = []
    for k in (nome, "Todas"):
        v = tudo.get(k) or {}
        if v.get("ligado", True): filtros += v.get("filtros", [])
    def peso(f):
        f = np.maximum(f, 1.0); m = np.ones_like(f)
        for t, fc, g, q in filtros: m = m * _resp(f, 16000, t, fc, g, q)
        return m / max(float(m.max()), 1e-9)
    return peso
def _rapida(so):
    # Sem peso pela EQ: estreitar a faixa (a caixinha só no grave) alarga o pico e cria picos
    # vizinhos quase da mesma altura; a correlação de faixa inteira dá um pico limpo até para a caixinha.
    a, f, r, outro = medir(seg=8, detalhe=True)
    print(f"   {a:.3f} s (força {f:.3f}, ruído {r:.4f}, 2º pico {outro / max(f, 1e-9):.2f})", flush=True)
    if f < 5 * r: print("   sinal fraco: sem valor", flush=True); return None
    # 2º pico acima de 0,6 do 1º: a medida pode pegar um reflexo (uma caixinha com 0,6-0,75 deu 38 ms de erro)
    if outro > 0.6 * f: print("   dois picos parecidos: sem valor", flush=True); return None
    return a
def medir_todos(rapida=True):
    """Mede cada aparelho sozinho e devolve {nome: atraso (s) ou None} e a hora da medida da TV. Não aplica nada."""
    c = comum.cfg(); todos = ["TV"] + [s["nome"] for s in c["saidas"]]; res = {}; t_tv = time.time()
    try:
        for so in todos:
            _mudos([k for k in todos if k != so]); time.sleep(2 if rapida else 5)
            print("só", so, flush=True); res[so] = _rapida(so) if rapida else _uma()
            if so == "TV": t_tv = time.time()
    finally:
        _mudos([])
    print(res, flush=True)
    return res, t_tv
def aplicar(res, t_tv):
    """Corrige os 'extras' pela diferença de cada saída para a TV e atualiza o histórico e a deriva da TV."""
    if not res.get("TV"): print("TV sem medida: nada aplicado"); return
    c = comum.cfg(); from .servidor import deriva
    dv = deriva(c)   # o que o servidor somava às saídas na hora da medida
    h = [x for x in c.get("historico_tv", []) if t_tv - x[0] < 1800]
    if h and abs(res["TV"] - h[-1][1]) > 0.3:   # a TV saltou (rebuffer): não é deriva; recomeça o histórico
        print("a TV saltou", round(res["TV"] - h[-1][1], 3), "s; deriva zerada", flush=True); h = []; c["deriva_tv_ppm"] = 0.0
    h = h + [[t_tv, res["TV"]]]; c["historico_tv"] = h[-8:]
    # Deriva só com 15 min de histórico: logo depois de ligar a TV anda 15-20 ms e para; duas medidas a 3 min
    # davam ~370 ppm, e as saídas locais passavam a andar 22 ms por minuto.
    if len(h) >= 2 and h[-1][0] - h[0][0] > 900:
        a = np.polyfit([x[0] - h[0][0] for x in h], [x[1] for x in h], 1)[0] * 1e6
        if abs(a) < 2000: c["deriva_tv_ppm"] = round(float(a), 1); print("deriva da TV:", c["deriva_tv_ppm"], "ppm")
    c["ref_t"] = time.time()
    ds = {s["nome"]: (res["TV"] - res[s["nome"]] if res.get(s["nome"]) else None) for s in c["saidas"]}
    boas = sorted(d for d in ds.values() if d is not None and abs(d) <= 1.0)
    comum_d = boas[len(boas) // 2] if boas else None
    for s in c["saidas"]:
        d = ds[s["nome"]]
        if d is None or abs(d) > 1.0:
            # Sem medida boa: de uma ligação para outra quem muda é a TV, e as locais andam juntas; a saída segue
            # o deslocamento comum das que mediram, em vez de ficar onde estava.
            if comum_d is None: print("ignorado (medida fora do normal):", s["nome"], d); continue
            print("sem medida boa:", s["nome"], "segue o deslocamento das outras", round(comum_d * 1000, 1), "ms"); d = comum_d
        s["extra"] = round(max(s.get("extra", 0.0) + dv + d, 0.05 - c["atraso_base"]), 3)
    comum.salvar(c); print("extras:", {s["nome"]: s["extra"] for s in c["saidas"]})
def calibrar(rapida=False):
    res, t_tv = medir_todos(rapida); aplicar(res, t_tv)
    return res
if __name__ == "__main__":
    calibrar()
