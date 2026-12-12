"""Checagem (experimental): religar com o salvo e manter a TV no lugar, sem agente.
Ao ligar: as saídas locais já tocam com o 'extra' salvo; a TV entra (até 2 tentativas) e, assim que pede o som, é
checada junto com as locais pelos bipes (~11 s). Se os bipes não derem valor, a rápida (calar um de cada vez, ~31 s).
Depois, a cada 'checagem_min' minutos do casa.json (padrão 10; 0 desliga), uma checagem por bipes mais baixos
corrige o quanto a TV andou; se não der valor, fica como está (sem calar ninguém)."""
import time, traceback
from . import comum
def _log(msg): print(time.strftime("%H:%M:%S"), msg, flush=True)
def _aviso(msg):
    from .servidor import aviso; aviso(msg)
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
    from .calibrar_bipes import calibrar
    rel = calibrar(aplicar=True)
    if rel and all(v is None for v in rel.values()): _log("checagem pelos bipes sem valor: usada a rápida")
    _log(f"sincronizado: {time.monotonic() - t0:.0f} s desde o ligar")
    return True
def periodica():
    from .calibrar_bipes import calibrar
    rel = calibrar(aplicar=True, piso=False, acima_db=0.0)
    # O que deu valor já foi aplicado (é relativo à TV); o que não deu fica como está, sem calar ninguém.
    if not rel or all(v is None for v in rel.values()): _log("checagem periódica sem valor: fica como está"); return
    _log("checagem periódica: " + ", ".join(f"{k} " + ("sem valor (fica)" if v is None else f"{v * 1000:+.0f} ms")
                                             for k, v in rel.items()))
def rodar(tv, t0):
    try:
        if not ao_ligar(tv, t0): return
    except Exception:
        _log("checagem ao ligar falhou:\n" + traceback.format_exc()); return
    while True:
        try: minutos = float(comum.cfg().get("checagem_min", 10))
        except (Exception, SystemExit): minutos = 10.0
        if minutos <= 0: time.sleep(60); continue
        time.sleep(minutos * 60)
        try: periodica()
        except Exception: _log("checagem periódica falhou:\n" + traceback.format_exc())
