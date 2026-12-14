"""Prova da base, numa casa de teste em pasta temporária, sem tocar som:
1) migração do config.json antigo para casa.json + estado.json, sem perder nada;
2) matar o processo 20 vezes no meio de gravar estado, eq e mudos: os arquivos continuam válidos;
3) os mudos de medição vencem sozinhos (nenhuma saída fica calada depois da validade);
4) nenhum nome de aparelho de uma casa no código."""
import json, os, random, re, subprocess, sys, tempfile, time
from pathlib import Path
RAIZ = Path(__file__).resolve().parent.parent
PY = sys.executable
falhas = []
def checa(cond, msg):
    print(("ok   " if cond else "FALHA ") + msg, flush=True)
    if not cond: falhas.append(msg)
def rodar(casa, codigo, env_extra=None):
    env = {**os.environ, "UNISSONO_CASA": str(casa), "PYTHONPATH": str(RAIZ), **(env_extra or {})}
    return subprocess.run([PY, "-c", codigo], env=env, capture_output=True, text=True, timeout=60)
# 1) migração
d1 = Path(tempfile.mkdtemp(prefix="unissono-casa-"))
antigo = {"roku_serial": "SERIAL123", "roku_mac": "00:11:22:33:44:55", "origem": "ORIGEM", "origem_svcl": "x", "atraso_base": 1.5,
          "saidas": [{"nome": "CAIXINHA", "eq": "CAIXINHA", "extra": -0.2, "svcl_id": "y", "volume_windows": 100},
                     {"nome": "PC", "eq": "PC", "extra": 0.05}],
          "porta_som": 8790, "porta_dlna": 8791, "svcl": "svcl.exe", "app_musica": "App.exe",
          "historico_tv": [[1.0, 1.6]], "ref_t": 5.0, "deriva_tv_ppm": 12.5}
(d1 / "config.json").write_text(json.dumps(antigo), encoding="utf-8")
r = rodar(d1, "from som import comum; import json; print(json.dumps(comum.cfg()))")
c = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {}
checa(r.returncode == 0 and (d1 / "casa.json").exists() and (d1 / "estado.json").exists() and (d1 / "config.json.migrado").exists(),
      "migração cria casa.json e estado.json e guarda o antigo")
checa(c.get("tv", {}).get("serial") == "SERIAL123" and [s["extra"] for s in c.get("saidas", [])] == [-0.2, 0.05]
      and c.get("deriva_tv_ppm") == 12.5 and c.get("historico_tv") == [[1.0, 1.6]], "migração não perde TV, extras nem deriva")
casa = json.loads((d1 / "casa.json").read_text(encoding="utf-8")); est = json.loads((d1 / "estado.json").read_text(encoding="utf-8"))
checa("extra" not in json.dumps(casa["saidas"]) and "historico_tv" not in casa and est["extras"] == {"CAIXINHA": -0.2, "PC": 0.05},
      "o aprendido fica só no estado.json")
# 2) matar 20 vezes no meio da gravação
(d1 / "eq.json").write_text(json.dumps({"Todas": {"ganho_db": -6, "filtros": []}, "CAIXINHA": {"ganho_db": 0, "filtros": []}}), encoding="utf-8")
escritor = ("from som import comum; import random, time\n"
            "while True:\n"
            "    c = comum.cfg()\n"
            "    for s in c['saidas']: s['extra'] = round(random.uniform(-0.5, 0.5), 3)\n"
            "    c['historico_tv'] = [[time.time(), random.random()] for _ in range(200)]\n"
            "    comum.salvar(c)\n"
            "    e = comum.ler_json(comum.EQ); e['Todas']['filtros'] = [['peak', 100, random.random(), 1.0]] * 300; comum.gravar_json(comum.EQ, e)\n"
            "    comum.definir_mudos(['TV', 'CAIXINHA'])\n")
env = {**os.environ, "UNISSONO_CASA": str(d1), "PYTHONPATH": str(RAIZ), "UNISSONO_MUDO_VALIDADE": "2"}
quebrados = 0; detalhes = []; presos = [0]
def legivel(arq):
    """JSON válido? Só conta como quebrado o conteúdo inválido. Arquivo preso por outro programa
    (antivírus ou indexador do Windows abrindo o arquivo recém-trocado) é tentado de novo."""
    for _ in range(40):
        try: json.loads(arq.read_text(encoding="utf-8")); return True
        except PermissionError: presos[0] += 1; time.sleep(0.05)
        except Exception as e: detalhes.append(f"{arq.name}: {type(e).__name__} {e}"[:160]); return False
    detalhes.append(f"{arq.name}: preso por outro programa por 2 s"); return False
for i in range(20):
    p = subprocess.Popen([PY, "-c", escritor], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(random.uniform(0.4, 1.2)); p.kill(); p.wait()
    for nome in ("casa.json", "estado.json", "eq.json"):
        if not legivel(d1 / nome): quebrados += 1
    if (d1 / "registro" / "mudos.json").exists():
        if not legivel(d1 / "registro" / "mudos.json"): quebrados += 1
    sobra = [f.name for f in d1.iterdir() if f.suffix == ".tmp"]
checa(quebrados == 0, f"20 mortes no meio da gravação: {quebrados} arquivo(s) quebrado(s) {detalhes} (leituras presas e repetidas: {presos[0]})")
# 3) mudos vencem sozinhos
time.sleep(2.5)
r = rodar(d1, "from som import comum; from som.eq import EQ; e = EQ(comum.EQ, 'CAIXINHA', 48000); "
              "import numpy as np; print(sorted(comum.ler_mudos()), float(abs(e.aplicar(np.ones((960, 2), np.float32))).max()))")
ult = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
checa(r.returncode == 0 and ult.startswith("[]") and not ult.endswith(" 0.0"),
      f"depois da validade, ninguém fica calado ({r.stdout.strip() or r.stderr.strip()[-200:]})")
r = rodar(d1, "from som import comum; from som.eq import EQ; import numpy as np; comum.definir_mudos(['CAIXINHA'], 30); "
              "e = EQ(comum.EQ, 'CAIXINHA', 48000); print(float(abs(e.aplicar(np.ones((960, 2), np.float32))).max())); comum.definir_mudos([])")
checa(r.returncode == 0 and r.stdout.strip().splitlines()[-1] == "0.0", "durante a validade, a saída fica calada")
# 4) nenhum nome de aparelho de uma casa no código
nomes = ["Realtek", "Microphone Array", "AMD Audio", "192.168."]   # nomes de aparelho e rede que não podem estar fixos no código
achados = [f"{f.name}: {n}" for f in (RAIZ / "som").glob("*.py") for n in nomes if n in f.read_text(encoding="utf-8")]
checa(not achados, f"código sem nome de aparelho de uma casa {achados}")
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})")
sys.exit(1 if falhas else 0)
