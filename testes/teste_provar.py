"""Prova do `som provar`, offline: uma casa falsa numa pasta temporária (UNISSONO_CASA, criada aqui), com dados
pessoais de mentira (serial, MAC, IP, nome do dono no nome dos aparelhos, caminho do usuário), registros falsos do
`conferir` e um verificar alimentado por fatos falsos. Sem som, sem rede e sem PowerShell: o soundcard fica
impossível de importar e socket e subprocess quebram se alguém os chamar. Depois, a varredura de dado pessoal no JSON.
Uso: PYTHONPATH=. python testes/teste_provar.py   (sai 0 se passou)"""
import io, json, os, re, shutil, socket, subprocess, sys, tempfile
from contextlib import redirect_stdout
from pathlib import Path
os.environ["UNISSONO_CASA"] = CASA = tempfile.mkdtemp(prefix="unissono-provar-teste-")   # antes de importar o som
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.modules["soundcard"] = None   # import soundcard -> ImportError: nenhum aparelho de som é aberto
def _proibido(*a, **k): raise AssertionError("o provar tentou rede ou processo: " + repr(a[:1]))
from som import comum, provar, verificar as v
socket.socket = _proibido; subprocess.run = subprocess.Popen = subprocess.call = _proibido   # depois dos imports (o ssl herda de socket)

SERIAL, MAC, IP_TV = "SN00TESTE123", "02:00:00:12:34:56", "192.168.0.40"
CX, PC, ORIG, MIC = "Caixinha JBL de Fulano", "Alto-falantes Beltrano-PC", "DONGLE-SICRANO", "Microfone do Fulano"
CASA_JSON = {"tv": {"tipo": "roku", "serial": SERIAL, "mac": MAC}, "origem": ORIG,
             "origem_svcl": f"{ORIG}\\Device\\Alto-falantes\\Render", "microfone": MIC, "atraso_base": 1.5,
             "saidas": [{"nome": CX, "eq": CX, "svcl_id": f"{CX}\\Device\\Fones\\Render", "volume_windows": 100},
                        {"nome": PC, "eq": PC, "tipo": "local"}],
             "porta_som": 8790, "porta_dlna": 8791, "svcl": r"C:\Users\fulano\ferramentas\svcl.exe", "app_musica": "Spotify.exe"}
comum.gravar_json(comum.CASA, CASA_JSON)
comum.gravar_json(comum.ESTADO, {"extras": {CX: 0.01, PC: -0.02}, "tv_ip": IP_TV, "historico_tv": [], "deriva_tv_ppm": 0.0})
def conferido(arq, quando, dcx, dpc, ok):
    (comum.LOG / arq).write_text(json.dumps({"quando": quando, "atraso_s": {"TV": 1.6, CX: 1.6 + dcx, PC: 1.6 + dpc},
        "diferenca_para_TV_s": {"TV": 0.0, CX: dcx, PC: dpc}, "limite_s": 0.02, "passou": ok,
        "folgas": {"origem_pico": 0.5, CX: {"pico": 0.8}}, "extras": {CX: 0.01, PC: -0.02}, "deriva_tv_ppm": 0.0},
        ensure_ascii=False), encoding="utf-8")
conferido("conferir-20260101-1500.json", "2026-01-01T15:00:00", 0.031, 0.004, False)
conferido("conferir-20260101-1600.json", "2026-01-01T16:00:00", 0.012, -0.0085, True)
(comum.LOG / "conferir-20260101-1700.json").write_text("{quebrado", encoding="utf-8")   # registro ilegível: ignorado

PY = os.path.normcase(r"C:\Users\fulano\AppData\Local\Programs\Python\Python315\python.exe")
FATOS = {"pythons": [PY], "ip_internet": "192.168.0.23",
         "adaptadores": [{"nome": "Wi-Fi da casa do Fulano", "descricao": "Adaptador Wi-Fi (teste)", "ativo": True, "indice": 12}],
         "ips": [{"indice": 12, "ip": "192.168.0.23", "prefixo": 24}], "perfis": [{"indice": 12, "categoria": "Private"}],
         "rota_tv": {"indice": 12, "ip_local": "192.168.0.23", "proximo": "0.0.0.0"},
         "firewall": {"perfis": {b: {"ativo": True, "bloqueia_tudo": False} for b in ("1", "2", "4")},
                      "regras": [{"protocolo": 6, "portas": "*", "programa": PY, "perfis": 2, "permite": True},
                                 {"protocolo": 17, "portas": "*", "programa": PY, "perfis": 2, "permite": True}]},
         "tv": {"ip": IP_TV, "ecp": True, "rmp": True, "http": None},
         "saidas_windows": [f"Alto-falantes ({ORIG})", f"Fones ({CX})", PC], "saida_padrao": PC,
         "microfones": [MIC], "microfone_padrao": MIC, "consentimento": {"maquina": "Allow", "usuario": "Allow", "desktop": "Allow"},
         "origem_sinal": 0.05, "ffmpeg": True, "svcl": True,
         "dlna": [{"ip": "192.168.0.23", "nosso": True, "servidor": "Windows UPnP/1.0 som/1", "nome": "PC do Fulano"}]}
v.coletar = lambda c: FATOS   # o verificar «lê o sistema» daqui

falhas = []
def conferir(cond, texto):
    print(("ok    " if cond else "FALHA ") + texto, flush=True)
    if not cond: falhas.append(texto)
IP_CRU = re.compile(r"(?<![\w.])\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?![\w])")
MAC_CRU = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])|(?<![0-9A-Fa-f])[0-9A-Fa-f]{12}(?![0-9A-Fa-f])")
PESSOAIS = [SERIAL, SERIAL[:-3], MAC, MAC.replace(":", ""), IP_TV, "192.168.0.23", CX, PC, ORIG, MIC, "fulano", "beltrano",
            "sicrano", "JBL", "Users\\", "Users/", "Wi-Fi da casa", os.environ.get("USERNAME", "") or "§", os.environ.get("COMPUTERNAME", "") or "§"]
def varrer(nome, t):
    achados = [m for m in IP_CRU.findall(t)] + [m for m in MAC_CRU.findall(t)] + [p for p in PESSOAIS if len(p) >= 3 and p.lower() in t.lower()]
    conferir(not achados, f"{nome}: nenhum dado pessoal (achados: {achados or 'nenhum'})")

# 1. tudo: a principal() (o que o `som provar` chama) grava o relatório anônimo
buf = io.StringIO()
with redirect_stdout(buf): rc = provar.principal([])
tela = buf.getvalue(); print(tela.rstrip())
arqs = sorted(comum.LOG.glob("provar-*.json"))
conferir(len(arqs) == 1, "1. grava registro/provar-<data>.json")
bruto = arqs[-1].read_text(encoding="utf-8"); rel = json.loads(bruto)
varrer("1. JSON", bruto)
varrer("1. tela (menos a linha com o caminho do próprio relatório, que fica no PC)", "\n".join(l for l in tela.splitlines() if "Relatório anônimo" not in l))
conferir(rel["windows"]["versao"] and rel["python"]["versao"].count(".") == 2, "1. versão do Windows e do Python")
conferir(set(rel["saidas"]) == {"tv", "saida1", "saida2"}, "1. as saídas viram tv, saida1, saida2 (sem nomes)")
conferir([rel["saidas"][k]["tipo"] for k in ("tv", "saida1", "saida2")] == ["roku", "bluetooth", "local"],
         "1. tipos: roku, bluetooth (deduzido pelo svcl_id), local (do casa.json)")
s1 = rel["saidas"]["saida1"]
conferir([h["diferenca_ms"] for h in s1["conferir"]] == [12.0, 31.0] and [h["passou"] for h in s1["conferir"]] == [True, False],
         "1. os últimos conferir da saída, do mais novo ao mais velho, em ms (o ilegível fica de fora)")
conferir(rel["saidas"]["saida2"]["conferir"][0]["diferenca_ms"] == -8.5 and s1["passou"] and rel["saidas"]["saida2"]["passou"],
         "1. passou = o último conferir dentro do limite")
conferir(rel["passou"] is True and rc == 0, "1. tudo passou: rc 0")
ids = {i["id"] for i in rel["verificar"]["itens"]}
conferir(rel["verificar"]["passou"] is True and {"firewall", "tv", "microfone", "origem"} <= ids
         and all(set(i) == {"id", "estado"} for i in rel["verificar"]["itens"]), "1. verificar: só id e estado de cada item (sem os textos)")
conferir(rel["casa"] == {"tv": "roku", "saidas_locais": 2, "tipos": ["bluetooth", "local"], "microfone_configurado": True},
         "1. a casa resumida, sem nomes")

# 2. uma saída só, pelo nome (sem diferenciar maiúsculas); o nome não vai ao relatório
arq, rel = provar.gerar(CX.upper())
varrer("2. JSON", arq.read_text(encoding="utf-8"))
conferir(rel["alvo"] == "saida1" and list(rel["saidas"]) == ["saida1"], "2. provar <saída>: só ela, como saida1")
# 3. a TV sozinha (a referência do conferir)
arq, rel = provar.gerar("TV")
conferir(list(rel["saidas"]) == ["tv"] and rel["saidas"]["tv"]["referencia"] and rel["passou"], "3. provar TV")
# 4. saída desconhecida: para, sem gravar
n = len(list(comum.LOG.glob("provar-*.json")))
try: provar.gerar("nao-existe"); ok = False
except SystemExit as e: ok = "desconhecida" in str(e)
conferir(ok and len(list(comum.LOG.glob("provar-*.json"))) == n, "4. saída desconhecida: SystemExit, nada gravado")
# 5. sem nenhum conferir: «sem conferir», não passou (rc 1)
for a in comum.LOG.glob("conferir-*.json"): a.unlink()
buf = io.StringIO(); antes = set(comum.LOG.glob("provar-*.json"))
with redirect_stdout(buf): rc = provar.principal(["tudo"])
novo = set(comum.LOG.glob("provar-*.json")) - antes
rel = json.loads(novo.pop().read_text(encoding="utf-8")) if len(novo) == 1 else {"passou": None, "saidas": {"saida1": {}}}
conferir(rc == 1 and not rel["passou"] and rel["saidas"]["saida1"]["situacao"] == "sem conferir", "5. sem conferir: não passou (rc 1)")
# 6. se a anonimização deixasse escapar um dado da casa, o relatório não seria gravado
real = v.anonimizar; v.anonimizar = lambda t, seg=(): t + SERIAL
n = len(list(comum.LOG.glob("provar-*.json")))
try: provar.gerar("tudo"); ok = False
except SystemExit as e: ok = "não foi gravado" in str(e)
finally: v.anonimizar = real
conferir(ok and len(list(comum.LOG.glob("provar-*.json"))) == n, "6. dado da casa que escapasse: o relatório não é gravado")
# 7. casa sem TV (o configurar grava tipo «nenhuma»)
comum.gravar_json(comum.CASA, {**CASA_JSON, "tv": {"tipo": "nenhuma", "serial": "", "mac": ""}})
arq, rel = provar.gerar("tudo")
conferir(rel["casa"]["tv"] == "nenhuma" and rel["saidas"]["tv"]["tipo"] == "nenhuma", "7. casa sem TV: tv.tipo «nenhuma» no relatório")
todos = sorted(comum.LOG.glob("provar-*.json"))
conferir(len(todos) == 5, f"8. cada provar grava o seu arquivo, sem sobrescrever (foram {len(todos)})")
for a in todos: varrer(f"8. {a.name}", a.read_text(encoding="utf-8"))

shutil.rmtree(CASA, ignore_errors=True)
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})")
sys.exit(1 if falhas else 0)
