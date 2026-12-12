"""Teste da volta automática da saída (som.servidor.tocar_saida) com aparelhos falsos, sem tocar som de verdade."""
import collections, threading, time, numpy as np
from som import servidor
servidor.aviso = lambda m: print("AVISO (teste)", m, flush=True)   # não grava no registro de avisos de verdade
class Player:
    def __init__(s, dono): s.dono = dono; s.currentpadding = 0
    def __enter__(s): s.dono.abertos += 1; return s
    def __exit__(s, *a):
        if s.dono.quebra_no_exit: raise RuntimeError("Error 0x100000001")
    def play(s, d):
        s.dono.tocados += 1
        if s.dono.cair_em and s.dono.tocados == s.dono.cair_em: raise RuntimeError("AUDCLNT_E_DEVICE_INVALIDATED")
class Alto:
    name = "Fones de ouvido (CAIXA-TESTE)"
    def __init__(s): s.abertos = 0; s.tocados = 0; s.cair_em = 50; s.quebra_no_exit = True
    def player(s, **k): return Player(s)
alto = Alto(); presente = {"sim": True}
def lista(): return [alto] if presente["sim"] else []
class EQfalso:
    cauda = None; g = 1.0
    def aplicar(s, d): return d
f = collections.deque(); estado = {"base": 0.0, "extra": {}, "t": 1e12}; voltas = []
th = threading.Thread(target=servidor.tocar_saida, args=("CAIXA-TESTE", f, estado, 48000),
                      kwargs=dict(alto_falantes=lista, ajustes=lambda: (0.0, {}), ao_voltar=voltas.append, eq=EQfalso()), daemon=True)
th.start()
def alimentar(seg):
    fim = time.time() + seg
    while time.time() < fim: f.append((time.monotonic(), np.zeros((960, 2), np.float32))); time.sleep(0.02)
alimentar(1.5)                               # toca até cair (play 50 levanta erro, e o __exit__ também)
print("1) depois da queda: aberturas", alto.abertos)
presente["sim"] = False; alto.cair_em = 0; alimentar(3)   # aparelho some do Windows por 3 s
n_sumido = alto.abertos; print("2) sumido: aberturas", n_sumido, "fila", len(f))
presente["sim"] = True; alimentar(3)                       # volta
print("3) voltou: aberturas", alto.abertos, "tocados", alto.tocados, "ao_voltar", voltas)
ok = alto.abertos >= 2 and voltas == ["CAIXA-TESTE"] and len(f) < 10 and th.is_alive()
print("PASSOU" if ok else "FALHOU")
# A leitura dos ajustes falhando com SystemExit (casa.json apagado) não pode matar a saída
import collections as _c
f2 = _c.deque(); est2 = {"base": 0.0, "extra": {}, "t": 0}; vivo = {"n": 0}
def ajustes_quebrado(): raise SystemExit("falta casa.json")
alto2 = Alto(); alto2.cair_em = 0
th2 = threading.Thread(target=servidor.tocar_saida, args=("CAIXA-TESTE", f2, est2, 48000),
                       kwargs=dict(alto_falantes=lambda: [alto2], ajustes=ajustes_quebrado, eq=EQfalso()), daemon=True)
th2.start()
fim = time.time() + 5
while time.time() < fim: f2.append((time.monotonic(), np.zeros((960, 2), np.float32))); time.sleep(0.02)
ok2 = th2.is_alive() and alto2.tocados > 50
print("sem casa.json a saída continua:", "PASSOU" if ok2 else f"FALHOU (viva={th2.is_alive()}, tocados={alto2.tocados})")
