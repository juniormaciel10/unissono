"""Bipes e religar, sem tocar som: o bipe entra no bloco certo da saída certa; «TV tocando» só com o pedido do som deste PC.
Roda com uma casa de mentira numa pasta temporária (UNISSONO_CASA)."""
import io, contextlib, json, os, sys, tempfile, threading, time
casa = tempfile.mkdtemp(prefix="unissono-teste-religar-"); os.environ["UNISSONO_CASA"] = casa
json.dump({"tv": {"tipo": "roku", "serial": "X1234", "mac": ""}, "saidas": [{"nome": "Caixa"}], "origem": "nada",
           "atraso_base": 1.7}, open(os.path.join(casa, "casa.json"), "w", encoding="utf-8"))
import numpy as np
from som import comum, roku, servidor, bipes
falhas = []
def checa(cond, msg):
    print(("ok   " if cond else "FALHA ") + msg, flush=True)
    if not cond: falhas.append(msg)
R = 48000
# 1) bipe no bloco certo
comum.gravar_json(servidor.BIPES, {"eventos": [{"saida": "Caixa", "sinal": 1, "rodada": 0, "t": 10.0},
                                               {"saida": "TV", "sinal": 0, "rodada": 0, "t": 10.7}],
                                   "nivel": 0.1, "niveis": {"TV": 0.2}})
b = servidor.Bipes(); z = np.zeros((960, 2), np.float32)
y = b.somar("Caixa", 9.99, z, R); i = int(np.flatnonzero(np.abs(y[:, 0]) > 1e-6)[0])
checa(abs(i - 480) <= 1 and np.allclose(y[:, 0], y[:, 1]), f"o bipe da caixa começa na amostra {i} (esperado 480), nos dois canais")
s = bipes.sinal(1, R, 0.1); checa(np.allclose(y[480:960, 0], s[:480], atol=1e-6), "é o sinal da caixa, no nível do plano")
checa(not np.any(servidor.Bipes().somar("Caixa", 5.0, z, R)), "bloco longe do bipe: nada somado")
yt = servidor.Bipes().somar("TV", 10.69, z, R); st = bipes.sinal(0, R, 0.2)
checa(np.allclose(yt[480:960, 0], st[:480], atol=1e-6), "a TV leva o sinal dela no nível próprio (6 dB acima)")
servidor.BIPES.unlink(); b2 = servidor.Bipes(); b2.t = 0
checa(not np.any(b2.somar("Caixa", 9.99, z, R)), "sem plano: nada somado")
# 2) «TV tocando» = a Roku diz que toca E pediu o som deste PC
sys.argv = [sys.argv[0], "ajuda"]   # sem comando, o __main__ ligaria: «ajuda» só imprime o uso
with contextlib.redirect_stdout(io.StringIO()): import som.__main__ as _m
roku.achar = lambda serial, tentativas=2: "10.0.0.5"
for diz, pede, esperado, nome in ((True, False, False, "a Roku diz que toca, mas não pediu o som deste PC (outro servidor)"),
                                 (True, True, True, "diz que toca e pediu o som deste PC"),
                                 (False, False, False, "não tocou")):
    try: servidor.TV_PEDIU.unlink()
    except OSError: pass
    def tocar(ip, diz=diz, pede=pede):
        if pede: threading.Timer(0.5, lambda: comum.gravar_json(servidor.TV_PEDIU, {"quando": time.time()})).start()
        return diz
    roku.tocar_som_do_notebook = tocar
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): r = _m.tv()
    checa(bool(r) == esperado, f"{nome}: tv() -> {bool(r)} ({buf.getvalue().strip()})")
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})"); sys.exit(1 if falhas else 0)
