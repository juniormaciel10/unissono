"""Configuração e caminhos comuns.

A casa (o que o usuário configura) fica em casa.json; o que o programa aprende (atrasos, histórico da TV) fica em
estado.json; a equalização em eq.json. Os três ficam só no PC, fora do git, na pasta da casa (por padrão a do projeto;
UNISSONO_CASA muda). Toda gravação é atômica e guarda a versão anterior em <arquivo>.bak."""
import json, os, shutil, tempfile, time
from pathlib import Path
RAIZ = Path(__file__).resolve().parent.parent
CASA_DIR = Path(os.environ.get("UNISSONO_CASA") or RAIZ)
CASA = CASA_DIR / "casa.json"
ESTADO = CASA_DIR / "estado.json"
EQ = CASA_DIR / "eq.json"
ANTIGO = CASA_DIR / "config.json"          # formato antigo (casa e estado juntos); migrado sozinho
LOG = CASA_DIR / "registro"
LOG.mkdir(parents=True, exist_ok=True)
PARAR = LOG / "parar"   # criado pelo 'desligar': o 'ligar' vê e sai pelo caminho limpo
MUDOS = LOG / "mudos.json"
TAXA = 48000
CHAVES_ESTADO = ("historico_tv", "ref_t", "deriva_tv_ppm", "tv_ip", "hist_ancora")
def gravar_json(arq, obj):
    """Grava sem nunca deixar o arquivo pela metade: escreve ao lado, guarda o anterior em .bak e troca de uma vez."""
    arq = Path(arq); txt = json.dumps(obj, ensure_ascii=False, indent=1)
    fd, tmp = tempfile.mkstemp(prefix=arq.name + ".", suffix=".tmp", dir=arq.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f: f.write(txt); f.flush(); os.fsync(f.fileno())
        if arq.exists():
            try: shutil.copyfile(arq, arq.with_suffix(arq.suffix + ".bak"))
            except OSError: pass
        for i in range(20):   # no Windows, a troca falha se outro processo estiver lendo naquele instante
            try: os.replace(tmp, arq); return
            except PermissionError: time.sleep(0.05)
        os.replace(tmp, arq)
    finally:
        if os.path.exists(tmp): os.remove(tmp)
def ler_json(arq, padrao=None):
    """Lê; se o arquivo estiver ilegível, usa a cópia .bak."""
    arq = Path(arq)
    for a in (arq, arq.with_suffix(arq.suffix + ".bak")):
        try: return json.loads(a.read_text(encoding="utf-8"))
        except (OSError, ValueError): continue
    return padrao
def _migrar():
    """config.json (antigo) -> casa.json + estado.json. O antigo fica como config.json.migrado."""
    c = ler_json(ANTIGO)
    if c is None: return
    casa = {k: v for k, v in c.items() if k not in CHAVES_ESTADO}
    casa["tv"] = {"tipo": "roku", "serial": casa.pop("roku_serial", ""), "mac": casa.pop("roku_mac", "")}
    extras = {s["nome"]: s.get("extra", 0.0) for s in casa.get("saidas", [])}
    casa["saidas"] = [{k: v for k, v in s.items() if k != "extra"} for s in casa.get("saidas", [])]
    estado = {"extras": extras, **{k: c[k] for k in CHAVES_ESTADO if k in c}}
    gravar_json(CASA, casa)
    if not ESTADO.exists(): gravar_json(ESTADO, estado)
    os.replace(ANTIGO, ANTIGO.with_suffix(".json.migrado"))
    print("configuração migrada: config.json -> casa.json + estado.json", flush=True)
def cfg():
    """A casa com o estado por cima: cada saída ganha o 'extra' aprendido; historico_tv, ref_t e deriva no topo."""
    if not CASA.exists() and ANTIGO.exists(): _migrar()
    casa = ler_json(CASA)
    if casa is None:
        raise SystemExit("falta casa.json: rode o configurar ou copie casa.exemplo.json para casa.json e preencha "
                         "(a configuração da casa fica só no PC)")
    est = ler_json(ESTADO, {}) or {}
    ex = est.get("extras", {})
    casa["saidas"] = [{**s, "extra": ex.get(s["nome"], s.get("extra", 0.0))} for s in casa.get("saidas", [])]
    for k in CHAVES_ESTADO:
        if k in est: casa[k] = est[k]
    return casa
def salvar(c):
    """Separa de novo: grava o estado sempre e a casa só se o que o usuário configura mudou."""
    est = {"extras": {s["nome"]: s.get("extra", 0.0) for s in c.get("saidas", [])},
           **{k: c[k] for k in CHAVES_ESTADO if k in c}}
    gravar_json(ESTADO, est)
    casa = {k: v for k, v in c.items() if k not in CHAVES_ESTADO}
    casa["saidas"] = [{k: v for k, v in s.items() if k != "extra"} for s in c.get("saidas", [])]
    if casa != ler_json(CASA): gravar_json(CASA, casa)
def tv(c):
    """A TV da casa: {'tipo': 'roku', 'serial': ..., 'mac': ...} (aceita o formato antigo)."""
    t = c.get("tv") or {}
    return {"tipo": t.get("tipo", "roku"), "serial": t.get("serial") or c.get("roku_serial", ""),
            "mac": t.get("mac") or c.get("roku_mac", "")}
def microfone(c):
    """O microfone da casa (parte do nome em 'microfone'); sem isso, o padrão do Windows."""
    import soundcard as sc
    nome = c.get("microfone")
    if nome:
        m = next((m for m in sc.all_microphones() if nome in m.name), None)
        if m is None: raise SystemExit(f"microfone '{nome}' não encontrado: confira com 'verificar'")
        return m
    return sc.default_microphone()
# Mudos de medição: fora do eq.json, num arquivo que vence sozinho. Se a medição morrer no meio, ninguém fica
# calado por mais que a validade (antes, o "mudo" ficava gravado no eq.json até alguém tirar).
def validade_mudo():
    return float(os.environ.get("UNISSONO_MUDO_VALIDADE", "90"))
def definir_mudos(nomes, validade=None):
    if not nomes:   # tira também a .bak: senão o ler_json cai nela e mostra mudos velhos
        for a in (MUDOS, MUDOS.with_suffix(".json.bak")):
            try: a.unlink()
            except OSError: pass
        return
    gravar_json(MUDOS, {"mudos": sorted(nomes), "ate": time.time() + (validade or validade_mudo())})
def ler_mudos():
    m = ler_json(MUDOS)
    if not m or time.time() > m.get("ate", 0): return set()
    return set(m.get("mudos", []))
def ffmpeg():
    f = shutil.which("ffmpeg")
    if not f: raise SystemExit("ffmpeg não encontrado (winget install Gyan.FFmpeg)")
    return f
