"""Uso diário, sem tocar som: quem pode pedir o som, a trava de um 'ligar' só e o 'estado' com os avisos.
Roda com uma casa de mentira numa pasta temporária (UNISSONO_CASA)."""
import json, os, subprocess, sys, tempfile, time
casa = tempfile.mkdtemp(prefix="unissono-teste-uso-"); os.environ["UNISSONO_CASA"] = casa
json.dump({"tv": {"tipo": "roku", "serial": "X1234", "mac": ""}, "saidas": [], "origem": "nada", "atraso_base": 1.7},
          open(os.path.join(casa, "casa.json"), "w", encoding="utf-8"))
from som import acesso, comum, uso, origem
falhas = []
def checa(cond, msg):
    print(("ok   " if cond else "FALHA ") + msg, flush=True)
    if not cond: falhas.append(msg)
# 1) acesso
serial_de = {"192.168.77.10": "X1234", "192.168.77.20": "OUTRO"}.get
checa(acesso.permitido("127.0.0.1", "X1234", serial_de), "o próprio PC (127.0.0.1) pode")
checa(all(acesso.permitido(i, "X1234", serial_de) for i in acesso.ips_locais()), "os IPs deste PC podem")
checa(acesso.permitido("192.168.77.10", "X1234", serial_de), "a TV (serial certo) pode")
checa(not acesso.permitido("192.168.77.20", "X1234", serial_de), "outra Roku (serial diferente) é recusada")
checa(not acesso.permitido("192.168.77.30", "X1234", serial_de), "um aparelho qualquer é recusado")
checa(not acesso.permitido("192.168.77.30", "X1234", serial_de), "de novo recusado (pelo cache)")
av = (comum.LOG / "avisos.jsonl").read_text(encoding="utf-8")
checa(av.count("192.168.77.30") == 1 and "recusado" in av, "a recusa vira um aviso só por aparelho")
checa(not acesso.permitido("10.255.255.1", "X1234"), "endereço que não responde (ECP de verdade, 2 s) é recusado")
# 2) trava: um segundo 'ligar' na mesma casa sai com aviso
seg = subprocess.Popen([sys.executable, "-c", "from som import uso; uso.travar(); import time; print('preso', flush=True); time.sleep(20)"],
                       env={**os.environ}, stdout=subprocess.PIPE, text=True)
seg.stdout.readline()
try: uso.travar(); checa(False, "segundo 'ligar' deveria ser barrado")
except SystemExit as e: checa("já está ligado" in str(e), f"segundo 'ligar' barrado ({e})")
seg.kill(); seg.wait(); time.sleep(0.5)
try: uso.travar(); checa(True, "com o primeiro morto, a trava fica livre")
except SystemExit as e: checa(False, f"a trava ficou presa depois do primeiro morrer ({e})")
# 3) estado: avisos desde que ligou e a sugestão de conferir
comum.gravar_json(origem.ROTA, {"app": "x", "origem": "y", "pid": os.getpid(), "quando": time.time() - 5})
from som.servidor import aviso
aviso("a TV reconectou ao som: o atraso dela pode ter mudado; confira com 'som conferir'")
aviso("a origem perdeu 2.10 s de som: relógio reancorado; confira com 'som conferir'")
aviso("saída CAIXA-TESTE caiu (teste); reabre sozinha quando o Windows a devolver")
import io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf): uso.estado()
s = buf.getvalue(); print(s)
checa("LIGADO" in s and "reconectou" in s and "reancorado" in s and "caiu" in s and "som conferir" in s,
      "o 'estado' mostra os 3 eventos e sugere a conferência")
origem.ROTA.unlink()
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})"); sys.exit(1 if falhas else 0)
