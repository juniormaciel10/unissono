"""Teste do assistente (som.configurar) e do comando (som.cli) com aparelhos falsos: nada toca, nada vai à rede,
e os arquivos são gravados em pastas temporárias (nunca no casa.json de verdade: sem UNISSONO_CASA, o teste cria uma).
Uso: PYTHONPATH=. python testes/teste_configurar.py   (sai 0 se passou)"""
import io, json, os, runpy, shutil, sys, tempfile
from contextlib import redirect_stdout
from pathlib import Path
# antes de importar o som: a casa do teste é sempre uma pasta temporária nova (nunca a casa de verdade, nem a do ambiente)
os.environ["UNISSONO_CASA"] = CASA_TESTE = tempfile.mkdtemp(prefix="unissono-casa-teste-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from som import configurar as cf, cli, comum, roku

RAIZ = Path(__file__).resolve().parent.parent
falhas = []
def conferir(cond, texto):
    print(("ok    " if cond else "FALHA ") + texto, flush=True)
    if not cond: falhas.append(texto)

class Ap:
    def __init__(s, nome, ident): s.name, s.id = nome, ident

class SC:
    """O soundcard falso: listas de aparelhos e os padrões do Windows."""
    def __init__(s, saidas, mics, padrao_saida, padrao_mic):
        s._s = [Ap(n, f"{{0.0.0.00000000}}.{{s{i}}}") for i, n in enumerate(saidas)]
        s._m = [Ap(n, f"{{0.0.1.00000000}}.{{m{i}}}") for i, n in enumerate(mics)]
        s._ps, s._pm = padrao_saida, padrao_mic
    def all_speakers(s): return s._s
    def all_microphones(s): return s._m
    def default_speaker(s): return next(a for a in s._s if a.name == s._ps)
    def default_microphone(s): return next(a for a in s._m if a.name == s._pm)
    def pnp(s, bt=("JBL",), interno=("Realtek",)):
        """O que o PnP diria: Bluetooth pelo ContainerId da caixinha; interno pelo ContainerId do próprio PC."""
        return lambda: {a.id.lower(): {"bt": any(p in a.name for p in bt), "interno": any(p in a.name for p in interno)}
                        for a in s._s + s._m}

PC = "Alto-falantes (Realtek(R) Audio)"
CX = "Fones de ouvido (JBL Caixa BT)"
CX_HF = "Fone de ouvido (JBL Caixa BT Hands-Free)"
CABO = "CABLE Input (VB-Audio Virtual Cable)"
HDMI = "LG TV (Áudio de Alta Definição Intel)"
DONGLE = "Alto-falantes (USB Audio Device)"
MIC = "Microfone (Realtek(R) Audio)"
MIC_HF = "Fone de ouvido (JBL Caixa BT Hands-Free)"
MIC_CABO = "CABLE Output (VB-Audio Virtual Cable)"
TV = {"ip": "192.0.2.10", "serial": "X00000000001", "nome": "Sala", "modelo": "Roku TV", "mac": "00:00:5e:00:53:01"}

pastas = []
def pasta():
    d = Path(tempfile.mkdtemp(prefix="unissono-teste-")); pastas.append(d)
    for n in ("casa.exemplo.json", "eq.exemplo.json"): shutil.copy(RAIZ / n, d / n)
    return d

def rodar(sc, argv, tvs=(TV,), respostas=None, d=None, pnp=None):
    d = d or pasta(); perguntas, saida = [], []
    fila = list(respostas or [])
    def entrada(t): perguntas.append(t); return fila.pop(0) if fila else ""
    rc = cf.executar(argv, sc=sc, achar_pnp=pnp or sc.pnp(), achar_tvs=lambda: list(tvs), entrada=entrada,
                     mostrar=saida.append, raiz=d, interativo=respostas is not None)
    return rc, d, perguntas, "\n".join(saida)

def ler(d, n): return json.loads((d / n).read_text(encoding="utf-8"))

# 1. Casa com cabo virtual: TV + PC + caixinha; origem = cabo; microfone = o do PC (nunca o viva-voz)
sc1 = SC([PC, CX, CX_HF, CABO, HDMI], [MIC_HF, MIC, MIC_CABO], PC, MIC_HF)
rc, d, perg, txt = rodar(sc1, ["--sem-perguntas"])
c, e = ler(d, "casa.json"), ler(d, "eq.json")
conferir(rc == 0, "1. grava sem perguntar (rc 0)")
conferir(perg == [], "1. --sem-perguntas não pergunta nada")
conferir(c["origem"] in CABO and c["origem"] not in PC, "1. origem = cabo virtual")
conferir(c["origem_svcl"] == "VB-Audio Virtual Cable\\Device\\CABLE Input\\Render", "1. id do svcl da origem no formato do /scomma")
conferir(c["microfone"] and c["microfone"] in MIC and c["microfone"] not in MIC_HF, "1. microfone = o do PC, não o viva-voz Bluetooth (que era o padrão)")
nomes = [s["nome"] for s in c["saidas"]]
conferir(len(nomes) == 2 and any(n in PC for n in nomes) and any(n in CX and n not in CX_HF for n in nomes), "1. saídas = PC e a caixinha (A2DP), sem o viva-voz, o cabo e a HDMI")
conferir(all(sum(n in a.name for a in sc1.all_speakers()) == 1 for n in nomes + [c["origem"]]), "1. cada nome casa com um aparelho só")
cx = next(s for s in c["saidas"] if s["nome"] in CX)
conferir(cx.get("svcl_id") == "JBL Caixa BT\\Device\\Fones de ouvido\\Render" and cx.get("volume_windows") == 100, "1. a Bluetooth ganha svcl_id e volume_windows")
conferir(cx.get("tipo") == "bluetooth" and next(s for s in c["saidas"] if s["nome"] in PC).get("tipo") == "local", "1. cada saída diz o tipo (bluetooth/local)")
conferir(c["tv"] == {"tipo": "roku", "serial": TV["serial"], "mac": TV["mac"]}, "1. a TV Roku achada entra como tv = {tipo, serial, mac}")
conferir("roku_serial" not in c and "roku_mac" not in c, "1. sem os campos do formato antigo (roku_serial, roku_mac)")
conferir(not any(k in c for k in comum.CHAVES_ESTADO) and all("extra" not in s for s in c["saidas"]), "1. nada do que se aprende (extra, histórico) no casa.json")
conferir('"<' not in json.dumps(c, ensure_ascii=False), "1. nenhum <...> do exemplo sobra")
conferir(c["porta_som"] == 8790 and c["app_musica"] == "Spotify.exe", "1. o resto vem do casa.exemplo.json")
conferir(set(e) >= {"Todas", "TV", *nomes} and all(e[n]["limitador"] for n in nomes), "1. eq.json com Todas, TV e cada saída (com limitador)")

# 2. Sem cabo: origem = uma saída que ninguém ouve (nunca a padrão, nunca Bluetooth)
sc2 = SC([HDMI, PC, CX], [MIC], PC, MIC)
rc, d, _, _ = rodar(sc2, ["--sem-perguntas"])
c = ler(d, "casa.json")
conferir(rc == 0 and c["origem"] in HDMI, "2. sem cabo: origem = a saída livre (HDMI)")
conferir(c["origem"] not in PC and c["origem"] not in CX, "2. a origem não é a padrão nem a Bluetooth")

# 3. A padrão é a única saída livre: não há origem; nada é gravado
sc3 = SC([PC, CX], [MIC], PC, MIC)
rc, d, _, txt = rodar(sc3, ["--sem-perguntas"])
conferir(rc == 2 and not (d / "casa.json").exists() and "cabo virtual" in txt, "3. sem origem possível: rc 2, nada gravado, manda instalar o cabo")

# 4. Mesmo se o cabo for a padrão do Windows, ele não vira origem
sc4 = SC([CABO, PC, DONGLE], [MIC], CABO, MIC)
rc, d, _, _ = rodar(sc4, ["--sem-perguntas"])
c = ler(d, "casa.json")
conferir(rc == 0 and c["origem"] not in CABO, "4. a saída padrão nunca é a origem, nem sendo o cabo")

# 5. --simular não grava nada e mostra o que gravaria
rc, d, _, txt = rodar(sc1, ["--simular", "--sem-perguntas"])
conferir(rc == 0 and not (d / "casa.json").exists() and not (d / "eq.json").exists() and "[simular] escreveria" in txt, "5. --simular não grava")

# 6. Já existe casa.json: sem --forcar não troca; com --forcar troca e guarda a anterior; o eq.json manual fica
d = pasta()
(d / "casa.json").write_text('{"meu": 1}', encoding="utf-8")
(d / "eq.json").write_text(json.dumps({"Todas": {"tipo": "rap", "ganho_db": -3, "filtros": [["lowshelf", 60, 3, 0.7]]}}), encoding="utf-8")
rc, _, _, _ = rodar(sc1, ["--sem-perguntas"], d=d)
conferir(rc == 1 and ler(d, "casa.json") == {"meu": 1}, "6. sem --forcar o casa.json que existe fica")
rc, _, _, _ = rodar(sc1, ["--sem-perguntas", "--forcar"], d=d)
e = ler(d, "eq.json")
conferir(rc == 0 and ler(d, "casa.json.anterior") == {"meu": 1} and "origem" in ler(d, "casa.json"), "6. com --forcar troca e guarda casa.json.anterior")
conferir(e["Todas"]["tipo"] == "rap" and "TV" in e and len(e) == 4, "6. eq.json: o ajuste manual fica, só entram as saídas novas")
conferir(not [f for f in os.listdir(d) if f.endswith(".tmp")], "6. nenhum temporário sobra (gravação atômica)")
# 6b. Só o config.json antigo (ainda não migrado): também não é trocado sem --forcar
d = pasta(); (d / "config.json").write_text('{"antigo": 1}', encoding="utf-8")
rc, _, _, txt = rodar(sc1, ["--sem-perguntas"], d=d)
conferir(rc == 1 and ler(d, "config.json") == {"antigo": 1} and not (d / "casa.json").exists(), "6b. config.json antigo sem --forcar: nada muda")

# 7. Interativo: no máximo 3 perguntas, mesmo com 2 TVs, várias origens e vários microfones; as respostas valem
TV2 = dict(TV, ip="192.0.2.11", serial="X00000000002", nome="Quarto")
sc7 = SC([PC, CX, HDMI, DONGLE, CABO], [MIC, "Microfone (USB Mic)", MIC_HF], PC, MIC)
rc, d, perg, txt = rodar(sc7, [], tvs=(TV, TV2), respostas=["2,3", "2", "2"])
c = ler(d, "casa.json")
conferir(rc == 0 and len(perg) <= 3, f"7. no máximo 3 perguntas (foram {len(perg)})")
conferir(c["tv"]["serial"] == TV2["serial"], "7. a TV escolhida (a 2ª) vale")
conferir([s["nome"] for s in c["saidas"]] == ["Realtek(R) Audio"], "7. só a saída escolhida toca")
conferir(c["origem"] in HDMI or c["origem"] in DONGLE, "7. a origem escolhida (a 2ª opção) não é o cabo nem a padrão")
conferir(c["microfone"] == "USB Mic", "7. o microfone escolhido vale")
rc, d, perg, _ = rodar(sc7, [], tvs=(TV, TV2), respostas=["x", "99", "", "", ""])
conferir(rc == 0 and len([p for p in perg]) <= 3 * 3, "7. resposta errada repete a pergunta e depois fica com a proposta")
conferir(ler(d, "casa.json")["origem"] in CABO, "7. Enter aceita a proposta (o cabo)")

# 8. Sem a leitura do PnP (PowerShell falhou): o viva-voz ainda sai pelo nome
rc, d, _, _ = rodar(sc1, ["--sem-perguntas"], pnp=lambda: None)
c = ler(d, "casa.json")
conferir(rc == 0 and c["microfone"] in MIC and all("Hands-Free" not in s["nome"] for s in c["saidas"]), "8. sem PnP, o viva-voz continua fora pelo nome")

# 8b. Uma casa típica: a padrão é a caixinha Bluetooth; os alto-falantes do PC (internos) também tocam; a origem
# é o dongle USB, não o som do monitor (HDMI some quando a tela dorme); o microfone interno não passa por Bluetooth
sc8 = SC([PC, CX, HDMI, DONGLE], [MIC, MIC_HF], CX, MIC)
rc, d, _, _ = rodar(sc8, ["--sem-perguntas"], tvs=())
c = ler(d, "casa.json")
nomes = [s["nome"] for s in c["saidas"]]
conferir(rc == 0 and len(nomes) == 2 and any(n in PC for n in nomes) and any(n in CX for n in nomes), "8b. saídas = a caixinha (padrão) e os alto-falantes internos")
conferir(c["origem"] in DONGLE, "8b. origem = o dongle USB antes do som do monitor")
conferir(c["microfone"] in MIC, "8b. microfone = o interno")
conferir(c["tv"] == {"tipo": "nenhuma", "serial": "", "mac": ""} and "TV" in ler(d, "eq.json"), "8b. sem TV achada: tv.tipo «nenhuma» e serial vazio")

# 8c. Sem PnP e sem cabo: a caixinha cujo nome não diz Bluetooth não pode virar a origem às cegas
sc8c = SC([PC, CX, DONGLE], [MIC], PC, MIC)
rc, d, _, txt = rodar(sc8c, ["--sem-perguntas"], pnp=lambda: None)
conferir(rc == 2 and not (d / "casa.json").exists(), "8c. sem PnP, sem cabo e sem perguntas: não grava (rc 2)")
rc, d, perg, txt = rodar(sc8c, [], pnp=lambda: None, respostas=["", "2", ""])
conferir(rc == 0 and ler(d, "casa.json")["origem"] in DONGLE and len(perg) <= 3, "8c. sem PnP, com perguntas: a origem é confirmada por quem está na sala")

# 9. SSDP e device-info da Roku
r = cf.ler_ssdp("HTTP/1.1 200 OK\r\nCache-Control: max-age=3600\r\nST: roku:ecp\r\nLOCATION: http://192.0.2.10:8060/\r\nUSN: uuid:roku:ecp:X00000000001\r\n\r\n", "192.0.2.99")
conferir(r == ("192.0.2.10", "X00000000001"), "9. resposta SSDP -> (ip, serial)")
conferir(cf.ler_ssdp("HTTP/1.1 200 OK\r\nST: upnp:rootdevice\r\nUSN: uuid:abc\r\n\r\n", "192.0.2.5") is None, "9. outro aparelho UPnP é ignorado")
info = cf.ler_device_info("<device-info><serial-number>X1</serial-number><user-device-name>Sala</user-device-name>"
                          "<friendly-model-name>Roku TV</friendly-model-name><wifi-mac>aa:bb</wifi-mac><ethernet-mac>cc:dd</ethernet-mac>"
                          "<network-type>ethernet</network-type></device-info>")
conferir(info == {"serial": "X1", "nome": "Sala", "modelo": "Roku TV", "mac": "cc:dd"}, "9. device-info: MAC da ligação em uso")

# 10. O comando (som.cli) repassa ao mesmo despacho de python -m som
rc = cli.principal(["ajuda"])   # comando desconhecido: o __main__ mostra o uso e sai 0, sem tocar nada
conferir(rc == 0, "10. cli.principal(['ajuda']) roda python -m som e sai 0")
rc = cli.principal(["configurar", "--ajuda-inexistente"])
conferir(rc == 2, "10. cli.principal(['configurar', ...]) chega ao assistente pelo 'python -m som configurar' (argparse recusa a opção: rc 2)")
vistos, real = [], cli.subprocess.call
cli.subprocess.call = lambda a: vistos.append(a) or 0   # só olha a linha de comando, sem abrir o 'ligar'
try: cli.principal(["ligar"]); cli.principal([]); cli.principal(["configurar", "--simular"])
finally: cli.subprocess.call = real
conferir(vistos == [[sys.executable, "-P", "-m", "som", "ligar"], [sys.executable, "-P", "-m", "som"],
                    [sys.executable, "-P", "-m", "som", "configurar", "--simular"]],
         "10. 'unissono ligar' abre '-m som ligar' (o desligar e o live parar acham o processo); configurar também por '-m som'")

# 11. Sem TV, ninguém procura «qualquer Roku»: o roku.achar recusa serial vazio sem abrir a rede
real_sock = roku.socket.socket
def _sem_rede(*a, **k): raise AssertionError("abriu a rede")
roku.socket.socket = _sem_rede
try: ok = roku.achar("") is None and roku.achar(None) is None and roku.achar("  ") is None and roku.achar("<serial da TV>") is None
except AssertionError: ok = False
finally: roku.socket.socket = real_sock
conferir(ok, "11. roku.achar('') / None / '<...>' -> None, sem nenhum socket")

# 12. A casa gravada na pasta da casa (UNISSONO_CASA) é lida pelo comum; sem TV, 'python -m som tv' não procura nada
casa = comum.CASA_DIR
assert str(casa) == CASA_TESTE and not (casa / "casa.json").exists()
rc, _, _, _ = rodar(sc8, ["--sem-perguntas"], tvs=(), d=casa)
c = comum.cfg()
conferir(rc == 0 and comum.tv(c) == {"tipo": "nenhuma", "serial": "", "mac": ""} and c["saidas"][0]["extra"] == 0.0,
         "12. comum.cfg() lê o casa.json do configurar (tv sem Roku; extra vem do estado, 0 sem ele)")
chamadas = []
reais = {k: getattr(roku, k) for k in ("achar", "acordar", "post", "tocar_som_do_notebook")}
for k in reais: setattr(roku, k, lambda *a, _k=k, **kw: chamadas.append(_k))   # se o 'tv' tentasse a rede, ficaria anotado
argv, sys.argv = sys.argv, ["som", "tv"]; buf = io.StringIO()
try:
    with redirect_stdout(buf): runpy.run_module("som", run_name="__main__")
except SystemExit: pass
finally:
    sys.argv = argv
    for k, v in reais.items(): setattr(roku, k, v)
conferir(chamadas == [] and "sem TV Roku" in buf.getvalue(), f"12. 'som tv' sem TV: não procura nem aperta nada ({chamadas or 'nenhuma chamada'})")

# 13. PnP que às vezes volta pela metade: as leituras se juntam e o interno não vira origem
cheio = {"a": {"bt": False, "interno": True}, "b": {"bt": True, "interno": False}, "c": {"bt": False, "interno": False}}
leituras = iter([{"b": cheio["b"], "c": cheio["c"]}, dict(cheio), {"a": {"bt": False, "interno": False}, **{k: cheio[k] for k in "bc"}}, dict(cheio), dict(cheio)])
contadas = []
def uma(): contadas.append(1); return next(leituras)
conferir(cf.ler_pnp(ler_uma=uma) == cheio and len(contadas) <= 4, f"13. leituras parciais do PnP se juntam ({len(contadas)} leituras)")
conferir(cf.ler_pnp(ler_uma=lambda: None) is None, "13. PnP que nunca responde: None (vale só o nome)")

for d in pastas + [Path(CASA_TESTE)]: shutil.rmtree(d, ignore_errors=True)
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})")
sys.exit(1 if falhas else 0)
