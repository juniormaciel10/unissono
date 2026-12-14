"""Checagem: religar com o salvo e acertar a TV, sem agente.
Ao ligar: as saídas locais já tocam com o 'extra' salvo; a TV entra (até 2 tentativas; «tocando» só com o pedido do
som deste PC) e é checada logo que entra, pelo método de 'checagem' abaixo (padrão: a âncora, ~1 min). Logo depois de entrar a
TV ainda anda, então uma segunda checagem, ~2,5 min depois, faz o ajuste fino.
'checagem' no casa.json:
- "ancora" (padrão): mede só a TV e UMA saída local de medida limpa (a 'ancora' do casa.json; sem ela, a primeira
  de tipo "local", em geral os alto-falantes do PC, perto do microfone), 2 x 12 s cada, e desloca TODAS as locais pelo
  mesmo tanto: de uma ligação para outra quem muda é a TV, e as locais andam juntas. ~1 min, sem depender das
  caixinhas, cuja medida isolada é a mais ruidosa;
- "rapida": a rápida em todas (uma passada de 8 s por aparelho);
- "bipes": experimental, sem calar ninguém (na sala já aceitou número errado).
'checagem_min': checagem periódica pelo mesmo método, a cada N minutos (0 desliga). Sem ela: pela âncora, 15, 30 e
depois a cada 60 min; o ritmo da TV aprendido nelas (ppm) faz as locais acompanharem entre uma e outra;
com "rapida" ou "bipes", desligada."""
import time, traceback
from . import comum
AJUSTE_FINO_S = 150
def _log(msg): print(time.strftime("%H:%M:%S"), msg, flush=True)
def _aviso(msg):
    from .servidor import aviso; aviso(msg)
def _metodo():
    try: return comum.cfg().get("checagem", "ancora")
    except (Exception, SystemExit): return "ancora"
def ancora(c):
    locais = c["saidas"]
    nome = c.get("ancora") or next((x["nome"] for x in locais if x.get("tipo") == "local"), None) or locais[0]["nome"]
    return nome if any(x["nome"] == nome for x in locais) else locais[0]["nome"]
def checar_ancora():
    from .calibrar import _mudos, _uma
    c = comum.cfg()
    if not c["saidas"]: return False
    anc = ancora(c); todos = ["TV"] + [x["nome"] for x in c["saidas"]]; res = {}
    try:
        for so in ("TV", anc):
            _mudos([k for k in todos if k != so]); time.sleep(5)
            _log(f"só {so}"); res[so] = _uma()
    finally:
        _mudos([])
    if res.get("TV") is None or res.get(anc) is None: _log(f"checagem: sem medida (TV {res.get('TV')}, {anc} {res.get(anc)})"); return False
    d = res["TV"] - res[anc]
    if abs(d) > 1.0: _log(f"checagem: diferença fora do normal ({d:+.3f} s): nada aplicado"); return False
    from .servidor import deriva
    c = comum.cfg(); dv = deriva(c); agora = time.time()   # dv: o que o servidor já somava às locais pela deriva
    for x in c["saidas"]: x["extra"] = round(max(x.get("extra", 0.0) + dv + d, 0.05 - c["atraso_base"]), 3)
    # Depois de assentar, a TV anda num ritmo constante (ex.: ~20 ms a cada 15 min, em linha reta): a soma das
    # correções no tempo dá esse ritmo, e o servidor passa a acompanhá-lo sozinho entre uma checagem e outra.
    h = list(c.get("hist_ancora") or []); h.append([agora, (h[-1][1] if h else 0.0) + dv + d]); h = h[-10:]
    if len(h) >= 2 and h[-1][0] - h[0][0] >= 600:
        import numpy as np
        ppm = float(np.polyfit([x[0] - h[0][0] for x in h], [x[1] for x in h], 1)[0]) * 1e6
        if abs(ppm) < 300: c["deriva_tv_ppm"] = round(ppm, 1)
    c["hist_ancora"] = h; c["ref_t"] = agora
    comum.salvar(c)
    _log(f"checagem pela {anc}: TV {res['TV']:.3f} s, {anc} {res[anc]:.3f} s; todas as locais {(dv + d) * 1000:+.1f} ms"
         f"; ritmo da TV {c.get('deriva_tv_ppm', 0.0):+.1f} ppm")
    return True
def recomecar_ritmo():
    """A partir daqui a TV já assentou: o histórico do ritmo começa agora."""
    c = comum.cfg(); c["hist_ancora"] = [[time.time(), 0.0]]; c["deriva_tv_ppm"] = 0.0; c["ref_t"] = time.time(); comum.salvar(c)
def checar(periodica=False):
    """Mede e aplica pelo método do casa.json. Devolve True se a TV teve medida."""
    if _metodo() == "ancora": return checar_ancora()
    if _metodo() == "bipes":
        from .calibrar_bipes import calibrar
        rel = calibrar(aplicar=True, piso=not periodica)
        return bool(rel) and any(v is not None for v in rel.values())
    from .calibrar import calibrar
    res = calibrar(rapida=True)
    return bool(res) and res.get("TV") is not None
def ao_ligar(tv, t0):
    time.sleep(6)
    ok = False
    for tentativa in range(2):
        try: ok = bool(tv())
        except Exception as e: _log(f"tv: {e}")
        if ok: break
        time.sleep(10)
    if not ok:
        _aviso("a TV não entrou no som: rode 'som tv' (e veja se a TV está ligada na rede)"); return False
    time.sleep(4)
    if not checar(): _aviso("a checagem ao ligar não mediu a TV: a música está tocando? rode 'som calibrar'")
    _log(f"sincronizado: {time.monotonic() - t0:.0f} s desde o ligar")
    time.sleep(AJUSTE_FINO_S)
    checar(); recomecar_ritmo(); _log(f"ajuste fino: {time.monotonic() - t0:.0f} s desde o ligar")
    return True
def rodar(tv, t0):
    try:
        if not ao_ligar(tv, t0): return
    except Exception:
        _log("checagem ao ligar falhou:\n" + traceback.format_exc()); return
    k = 0
    while True:
        try: c = comum.cfg(); fixo = c.get("checagem_min"); metodo = c.get("checagem", "ancora")
        except (Exception, SystemExit): fixo, metodo = None, "ancora"
        # Pela âncora, sem 'checagem_min': 15, 30 e depois a cada 60 min (o ritmo aprendido segura o meio do caminho).
        minutos = float(fixo) if fixo is not None else ((15, 30, 60)[min(k, 2)] if metodo == "ancora" else 0.0)
        if minutos <= 0: time.sleep(60); continue
        time.sleep(minutos * 60); k += 1
        try: checar(periodica=True); _log("checagem periódica feita")
        except Exception: _log("checagem periódica falhou:\n" + traceback.format_exc())
