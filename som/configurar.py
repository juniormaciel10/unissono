"""Assistente de configuração (até 3 perguntas), sem tocar som.

Descobre as saídas e os microfones do Windows, marca os Bluetooth, acha as TVs Roku pela rede (SSDP), propõe a origem
(o cabo virtual, se existir; senão uma saída que ninguém ouve; nunca a saída padrão) e o microfone (nunca o viva-voz de
uma caixinha Bluetooth), e escreve casa.json e eq.json (na pasta da casa: a do projeto, ou UNISSONO_CASA) a partir de
casa.exemplo.json e eq.exemplo.json. O que o programa aprende (atrasos) fica no estado.json, que o configurar não toca.

  unissono configurar [--simular] [--sem-perguntas] [--forcar] [--sem-tv]
  (ou: python -m som configurar ...)

  --simular        só mostra o que escreveria; não grava nada
  --sem-perguntas  aceita as propostas (também quando não há teclado: entrada redirecionada)
  --forcar         substitui um casa.json que já existe (a cópia fica em casa.json.anterior)
  --sem-tv         não procura TV na rede

O eq.json que já existe não é apagado: só ganha as saídas novas (a equalização feita à mão fica)."""
import argparse, datetime, json, os, re, shutil, socket, subprocess, sys, tempfile, urllib.request
from pathlib import Path

from . import comum
RAIZ = comum.RAIZ   # onde estão os exemplos e ferramentas\svcl.exe; a casa fica em comum.CASA_DIR
MAX_PERGUNTAS = 3
RE_VIVA_VOZ = re.compile(r"hands[- ]?free|viva[- ]?voz|\bhfp\b", re.I)   # o perfil de chamada do Bluetooth
RE_BT = re.compile(r"bluetooth|\bbt\b|a2dp", re.I)
RE_CABO = re.compile(r"vb-audio|cable input|virtual cable", re.I)
RE_CABO_MIC = re.compile(r"vb-audio|cable output|virtual cable|stereo mix|mixagem est", re.I)
RE_ALTO = re.compile(r"alto-falante|speaker|altavoz|haut-parleur", re.I)          # os alto-falantes do próprio PC
RE_TELA = re.compile(r"hdmi|displayport|display|monitor|nvidia|intel|amd high def", re.I)   # som do monitor/TV por cabo: some quando a tela dorme
RAIZ_PNP = "{00000000-0000-0000-ffff-ffffffffffff}"   # ContainerId do próprio PC: o que é de dentro dele (e não Bluetooth)
RESERVADOS = {"TV", "Todas"}   # chaves do eq.json que não são saídas locais
SEM_TV = {"tipo": "nenhuma", "serial": "", "mac": ""}   # sem TV: o roku.achar e o 'tv' recusam serial vazio (não pegam qualquer Roku)

# ---------------------------------------------------------------- descoberta

def _partes(nome):
    """'Alto-falantes (Placa de Som X)' -> ('Alto-falantes', 'Placa de Som X'): o soundcard junta o nome do ponto
    e o do aparelho assim; o svcl os separa (Device Name / Name)."""
    i = nome.find(" (")
    if i > 0 and nome.endswith(")"): return nome[:i], nome[i + 2:-1]
    return nome, ""

def svcl_id(nome, direcao="Render"):
    """Id de linha de comando do svcl: '<aparelho>\\Device\\<ponto>\\Render' (conferido com o /scomma)."""
    ponto, aparelho = _partes(nome)
    return f"{aparelho}\\Device\\{ponto}\\{direcao}" if aparelho else nome

def _ler_pnp_uma():
    """Marca os pontos de áudio pelo ContainerId (só leitura, ~5 s): Bluetooth = o mesmo de um aparelho BTHENUM/BTHLE;
    interno = o do próprio PC. O do próprio PC fica fora do Bluetooth: os serviços do rádio BT dele têm esse mesmo
    ContainerId, e sem isso os alto-falantes e o microfone do notebook passavam por Bluetooth.
    Devolve {id: {"bt", "interno"}}, ou None se o PowerShell falhar (aí vale só o nome)."""
    ps = r"""$ErrorActionPreference = 'SilentlyContinue'
$raiz = '""" + RAIZ_PNP + r"""'
# A leitura em lote às vezes volta sem um pedaço dos aparelhos, calada: pede de novo só os que faltaram.
function Cid($ids) {
  $r = @{}
  for ($k = 0; $k -lt 4; $k++) {
    $falta = @($ids | Where-Object { -not $r.ContainsKey($_) })
    if (-not $falta.Count) { break }
    Get-PnpDeviceProperty -InstanceId $falta -KeyName DEVPKEY_Device_ContainerId | ForEach-Object { if ($_.Data) { $r[$_.InstanceId] = "$($_.Data)".ToLower() } }
  }
  return $r
}
$b = @(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match '^(BTHENUM|BTHLE|BTHLEDEVICE)\\' } | ForEach-Object InstanceId)
$bt = @{}
if ($b.Count) { (Cid $b).Values | ForEach-Object { if ($_ -and $_ -ne $raiz) { $bt[$_] = 1 } } }
$a = @(Get-PnpDevice -Class AudioEndpoint -PresentOnly | ForEach-Object InstanceId)
$ca = if ($a.Count) { Cid $a } else { @{} }
$s = @(foreach ($i in $ca.Keys) { $c = $ca[$i]
  [pscustomobject]@{ id = ($i -replace '^SWD\\MMDEVAPI\\', ''); bt = [bool]$bt[$c]; interno = ($c -eq $raiz) } })
ConvertTo-Json -InputObject $s -Compress"""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        lista = json.loads(r.stdout.decode("utf-8", "ignore").strip() or "[]")
        if isinstance(lista, dict): lista = [lista]
        if r.returncode != 0 or not lista: return None   # leitura vazia é falha, não «nada é Bluetooth»
        return {str(x["id"]).lower(): {"bt": bool(x.get("bt")), "interno": bool(x.get("interno"))} for x in lista}
    except Exception:
        return None

def ler_pnp(tentativas=3, ler_uma=None):
    """Lê o PnP mais de uma vez e junta: no Windows, a leitura em lote às vezes volta sem alguns aparelhos (5 de 7, por
    exemplo), e um alto-falante interno sem a marca «interno» virava candidato a origem. As marcas só somam
    (bt/interno = visto em alguma leitura). Para quando duas leituras seguidas trazem todos os aparelhos já vistos."""
    ler_uma = ler_uma or _ler_pnp_uma
    juntos, tamanhos = None, []
    for _ in range(tentativas):
        r = ler_uma()
        if r is None: continue
        juntos = juntos if juntos is not None else {}
        for k, v in r.items():
            j = juntos.setdefault(k, {"bt": False, "interno": False})
            j["bt"] |= v["bt"]; j["interno"] |= v["interno"]
        tamanhos.append(len(r))
        if len(tamanhos) >= 2 and tamanhos[-1] == tamanhos[-2] == len(juntos): break
    return juntos

def _aparelho(dev, padrao_id, pnp):
    nome, ident = str(dev.name), str(getattr(dev, "id", ""))
    marca = (pnp or {}).get(ident.lower(), {})
    viva = bool(RE_VIVA_VOZ.search(nome))
    return {"nome": nome, "id": ident, "bt": bool(marca.get("bt")) or viva or bool(RE_BT.search(nome)), "viva_voz": viva,
            "interno": bool(marca.get("interno")), "padrao": bool(padrao_id) and ident == padrao_id}

def descobrir_audio(sc=None, achar_pnp=ler_pnp):
    """Saídas e microfones do Windows (sem abrir nenhum): listas de dicionários com as marcas, e se a leitura do PnP
    (Bluetooth / interno) deu certo."""
    if sc is None: import soundcard as sc
    pnp = achar_pnp() if achar_pnp else None
    def _padrao(f):
        try: d = f(); return str(getattr(d, "id", "")) if d else ""
        except Exception: return ""
    sp, mp = _padrao(sc.default_speaker), _padrao(sc.default_microphone)
    saidas = [_aparelho(d, sp, pnp) for d in sc.all_speakers()]
    for s in saidas: s["cabo"] = bool(RE_CABO.search(s["nome"]))
    mics = [_aparelho(d, mp, pnp) for d in sc.all_microphones()]
    for m in mics: m["virtual"] = bool(RE_CABO_MIC.search(m["nome"]))
    return saidas, mics, pnp is not None

SSDP = b'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: roku:ecp\r\n\r\n'

def ler_ssdp(texto, ip_origem):
    """Resposta SSDP de uma Roku -> (ip, serial). Serial vem do USN 'uuid:roku:ecp:<serial>'."""
    cab = {}
    for linha in texto.split("\r\n")[1:]:
        if ":" in linha: k, v = linha.split(":", 1); cab[k.strip().lower()] = v.strip()
    m = re.search(r"roku:ecp:([A-Za-z0-9]+)", cab.get("usn", ""))
    if not m: return None
    loc = re.match(r"https?://([0-9.]+)", cab.get("location", ""))
    return (loc.group(1) if loc else ip_origem), m.group(1)

def ler_device_info(xml):
    """/query/device-info -> nome, modelo, serial e o MAC da ligação em uso (para o Wake-on-LAN)."""
    def tag(t):
        m = re.search(rf"<{t}>([^<]*)</{t}>", xml); return m.group(1).strip() if m else ""
    rede = tag("network-type")
    mac = tag("ethernet-mac") if rede == "ethernet" else tag("wifi-mac")
    return {"serial": tag("serial-number"), "nome": tag("user-device-name") or tag("friendly-device-name") or tag("model-name"),
            "modelo": tag("friendly-model-name") or tag("model-name"), "mac": mac or tag("wifi-mac") or tag("ethernet-mac")}

def descobrir_rokus(espera=3.0):
    """TVs Roku da rede (só leitura: M-SEARCH e GET /query/device-info; nada é apertado na TV)."""
    achadas = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(espera)
    try:
        for _ in range(2):
            s.sendto(SSDP, ("239.255.255.250", 1900))
            try:
                while True:
                    d, a = s.recvfrom(2048); r = ler_ssdp(d.decode("utf-8", "ignore"), a[0])
                    if r: achadas[r[1]] = r[0]
            except (socket.timeout, OSError): pass
    finally: s.close()
    tvs = []
    for serial, ip in achadas.items():
        info = {"serial": serial, "nome": "", "modelo": "", "mac": ""}
        try:
            xml = urllib.request.urlopen(f"http://{ip}:8060/query/device-info", timeout=4).read().decode("utf-8", "ignore")
            info.update({k: v for k, v in ler_device_info(xml).items() if v})
        except Exception: pass
        info["ip"] = ip; tvs.append(info)
    return tvs

# ---------------------------------------------------------------- propostas

def propor_saidas(saidas):
    """Saídas locais que tocam: a padrão do Windows (é a que alguém ouve), as caixinhas Bluetooth (sem o viva-voz) e
    os alto-falantes do próprio PC."""
    return [s for s in saidas if not s["cabo"] and not s["viva_voz"]
            and (s["padrao"] or s["bt"] or (s["interno"] and RE_ALTO.search(s["nome"])))]

def candidatas_origem(saidas, escolhidas):
    """Origem: o cabo virtual primeiro; senão uma saída que ninguém ouve, na ordem: dongle/USB e outras de fora,
    depois som de monitor/HDMI (some quando a tela dorme), por último as de dentro do PC.
    Nunca a padrão do Windows, uma saída escolhida para tocar, nem Bluetooth."""
    usadas = {s["nome"] for s in escolhidas}
    livres = [s for s in saidas if s["nome"] not in usadas and not s["padrao"] and not s["viva_voz"]]
    cabo = [s for s in livres if s["cabo"]]
    resto = [s for s in livres if not s["cabo"] and not s["bt"]]
    return cabo + sorted(resto, key=lambda s: 2 if s["interno"] else (1 if RE_TELA.search(s["nome"]) else 0))

def candidatos_microfone(mics):
    """Microfone que ouve a sala: nunca viva-voz Bluetooth nem entrada virtual; o padrão do Windows primeiro."""
    ok = [m for m in mics if not m["bt"] and not m["viva_voz"] and not m["virtual"]]
    return sorted(ok, key=lambda m: not m["padrao"])

def nome_curto(nome, todos):
    """Parte do nome que só casa com este aparelho (o código acha a saída por 'parte in nome')."""
    ponto, aparelho = _partes(nome)
    for c in (aparelho, nome):
        if c and c not in RESERVADOS and sum(c in t for t in todos) == 1: return c
    return nome

# ---------------------------------------------------------------- perguntas

class Perguntas:
    """No máximo MAX_PERGUNTAS. Sem teclado (ou --sem-perguntas), fica com a proposta."""
    def __init__(self, entrada, mostrar, interativo):
        self.entrada, self.mostrar, self.interativo, self.feitas = entrada, mostrar, interativo, 0
    def escolher(self, titulo, opcoes, marcadas, varias, sempre=False):
        """opcoes: rótulos; marcadas: índices propostos. Devolve os índices escolhidos. Com uma opção só, não pergunta
        (a não ser com sempre=True, quando a proposta precisa da confirmação de quem está na sala)."""
        if not self.interativo or not opcoes or self.feitas >= MAX_PERGUNTAS: return list(marcadas)
        if not varias and len(opcoes) == 1 and not sempre: return list(marcadas)
        self.feitas += 1
        self.mostrar(f"\n{self.feitas}. {titulo}")
        for i, o in enumerate(opcoes, 1): self.mostrar(f"  {'*' if i - 1 in marcadas else ' '} {i}) {o}")
        dica = "números separados por vírgula" if varias else "um número"
        for _ in range(3):
            r = (self.entrada(f"  Enter aceita os marcados com *, ou {dica}: ") or "").strip()
            if not r: return list(marcadas)
            try:
                ix = [int(x) - 1 for x in re.split(r"[,\s]+", r) if x]
                if ix and all(0 <= i < len(opcoes) for i in ix) and (varias or len(ix) == 1): return sorted(set(ix))
            except ValueError: pass
            self.mostrar("  resposta não entendida")
        return list(marcadas)

def _rotulo(a):
    marcas = [m for m, v in (("padrão", a.get("padrao")), ("cabo virtual", a.get("cabo")), ("Bluetooth", a.get("bt")),
                             ("viva-voz", a.get("viva_voz"))) if v]
    return a["nome"] + (f"  [{', '.join(marcas)}]" if marcas else "")

# ---------------------------------------------------------------- arquivos

def gravar_atomico(caminho, texto):
    """Grava num temporário ao lado, força ao disco e troca de uma vez: o arquivo nunca fica pela metade.
    Se já existia, a versão anterior fica em <nome>.anterior."""
    caminho = Path(caminho)
    if caminho.exists(): shutil.copy2(caminho, caminho.with_name(caminho.name + ".anterior"))
    fd, tmp = tempfile.mkstemp(prefix=caminho.name + ".", suffix=".tmp", dir=str(caminho.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, caminho)
    except BaseException:
        try: os.unlink(tmp)
        except OSError: pass
        raise

def montar_casa(exemplo, tv, locais, origem, mic, todas_saidas, todos_mics, raiz):
    """O casa.json no formato de hoje: tv = {tipo, serial, mac}; sem os campos aprendidos (esses vão para o estado.json)."""
    c = {k: v for k, v in exemplo.items() if k not in comum.CHAVES_ESTADO and k not in ("roku_serial", "roku_mac")}
    c["_como"] = (f"Gerado pelo 'unissono configurar' em {datetime.date.today().isoformat()} (fica só neste PC, fora do git). "
                  "O que o calibrar aprende (atrasos) vai para o estado.json.")
    nomes = [s["nome"] for s in todas_saidas]
    c["tv"] = {"tipo": "roku", "serial": tv["serial"], "mac": tv.get("mac", "")} if tv else dict(SEM_TV)
    c["origem"] = nome_curto(origem["nome"], nomes)
    c["origem_svcl"] = svcl_id(origem["nome"])
    if mic: c["microfone"] = nome_curto(mic["nome"], [m["nome"] for m in todos_mics])
    else: c.pop("microfone", None)   # sem a linha, o microfone padrão do Windows (comum.microfone)
    saidas = []
    for s in locais:
        n = nome_curto(s["nome"], nomes); item = {"nome": n, "eq": n, "tipo": "bluetooth" if s["bt"] else "local"}
        if s["bt"]: item.update({"svcl_id": svcl_id(s["nome"]), "volume_windows": 100})   # o Windows baixa a BT ao reconectar
        saidas.append(item)
    c["saidas"] = saidas
    c["svcl"] = (Path(raiz) / "ferramentas" / "svcl.exe").as_posix()
    return c

def montar_eq(exemplo, atual, nomes_saidas, pequenas=()):
    """Parte do eq.json que já existe (não perde ajuste feito à mão) e acrescenta só o que falta. 'pequenas': as
    saídas Bluetooth, marcadas «caixa_pequena» (sem reforço de grave e com teto de ganho)."""
    e = dict(atual) if atual else {"_como": exemplo.get("_como", "")}
    for k in ("Todas", "TV"):
        if k not in e and k in exemplo: e[k] = exemplo[k]
    for n in nomes_saidas:
        if n not in e: e[n] = {"ganho_db": 0, "filtros": [], "limitador": True}
        if n in pequenas: e[n].setdefault("caixa_pequena", True)
    return e

# ---------------------------------------------------------------- o assistente

def executar(argv=None, sc=None, achar_pnp=ler_pnp, achar_tvs=descobrir_rokus, entrada=input, mostrar=print,
             raiz=None, interativo=None, exemplos=None):
    """raiz: a pasta da casa (padrão comum.CASA_DIR); exemplos: onde estão casa.exemplo.json e eq.exemplo.json
    (padrão: a própria raiz, se os tiver; senão a pasta do projeto)."""
    ap = argparse.ArgumentParser(prog="unissono configurar", description=__doc__.split("\n")[0])
    ap.add_argument("--simular", action="store_true"); ap.add_argument("--sem-perguntas", action="store_true")
    ap.add_argument("--forcar", action="store_true"); ap.add_argument("--sem-tv", action="store_true")
    a = ap.parse_args(argv)
    raiz = Path(raiz) if raiz else comum.CASA_DIR
    if exemplos is None: exemplos = raiz if (raiz / "casa.exemplo.json").exists() else RAIZ
    exemplos = Path(exemplos)
    arq_cfg, arq_eq, antigo = raiz / "casa.json", raiz / "eq.json", raiz / "config.json"
    if interativo is None: interativo = sys.stdin is not None and sys.stdin.isatty()
    p = Perguntas(entrada, mostrar, interativo and not a.sem_perguntas)

    if arq_cfg.exists() and not a.forcar and not a.simular:
        mostrar("já existe casa.json: nada mudou. Para refazer: unissono configurar --forcar (a atual fica em casa.json.anterior)")
        return 1
    if antigo.exists() and not arq_cfg.exists() and not a.forcar and not a.simular:
        mostrar("já existe config.json (o formato de antes; o próximo comando o migra para casa.json sozinho): nada mudou. "
                "Para refazer mesmo assim: unissono configurar --forcar")
        return 1

    mostrar("procurando as saídas e os microfones do Windows (nada toca)...")
    saidas, mics, pnp_ok = descobrir_audio(sc, achar_pnp)
    tvs = [] if a.sem_tv or not achar_tvs else achar_tvs()
    mostrar(f"  {len(saidas)} saída(s), {len(mics)} microfone(s), {len(tvs)} TV(s) Roku")

    # 1. quem toca: TVs + saídas locais (sem o cabo virtual nem o viva-voz)
    tocaveis = [s for s in saidas if not s["cabo"] and not s["viva_voz"]]
    opcoes = [f"TV Roku: {t.get('nome') or 'Roku'} ({t.get('modelo') or 'modelo ?'}, {t['ip']})" for t in tvs] + [_rotulo(s) for s in tocaveis]
    propostas = propor_saidas(saidas)
    marcadas = ([0] if tvs else []) + [len(tvs) + tocaveis.index(s) for s in propostas]
    ix = p.escolher("Quais aparelhos tocam juntos?", opcoes, marcadas, varias=True)
    tvs_esc = [tvs[i] for i in ix if i < len(tvs)]
    if len(tvs_esc) > 1:
        mostrar("  por enquanto só uma TV de rede por vez: fica a primeira marcada"); tvs_esc = tvs_esc[:1]
    tv = tvs_esc[0] if tvs_esc else None
    locais = [tocaveis[i - len(tvs)] for i in ix if i >= len(tvs)]

    # 2. origem: de onde o app de música toca (ninguém ouve; nunca a padrão)
    cands = candidatas_origem(saidas, locais)
    if not cands:
        mostrar("\nsem origem possível: não há cabo virtual nem saída livre que ninguém ouça (a padrão do Windows nunca serve).\n"
                "Próximo passo: rode o instalar.ps1 e aceite o cabo virtual (VB-Cable), ou ligue um dongle/fone USB sem nada nele.\n"
                "Nada foi gravado.")
        return 2
    duvida = not pnp_ok and not cands[0]["cabo"]   # sem o PnP, uma caixinha sem «Bluetooth» no nome pareceria livre
    if duvida:
        mostrar("\natenção: não deu para ler quais aparelhos são Bluetooth; confira que a origem não é uma caixinha ou um fone.")
        if not p.interativo:
            mostrar("Sem perguntar, não escolho a origem às cegas. Rode sem --sem-perguntas, ou instale o cabo virtual. Nada foi gravado.")
            return 2
    io = p.escolher("De onde o app de música vai tocar (a origem, que ninguém ouve)?", [_rotulo(s) for s in cands], [0],
                    varias=False, sempre=duvida)
    origem = cands[io[0]]

    # 3. microfone (nunca o viva-voz de uma caixinha Bluetooth)
    mc = candidatos_microfone(mics)
    mic = None
    if mc:
        im = p.escolher("Qual microfone ouve a sala?", [_rotulo(m) for m in mc], [0], varias=False); mic = mc[im[0]]

    exemplo_cfg = json.loads((exemplos / "casa.exemplo.json").read_text(encoding="utf-8"))
    exemplo_eq = json.loads((exemplos / "eq.exemplo.json").read_text(encoding="utf-8"))
    cfg = montar_casa(exemplo_cfg, tv, locais, origem, mic, saidas, mics, RAIZ)
    atual_eq = json.loads(arq_eq.read_text(encoding="utf-8")) if arq_eq.exists() else None
    eq = montar_eq(exemplo_eq, atual_eq, [s["nome"] for s in cfg["saidas"]], [s["nome"] for s in cfg["saidas"] if s.get("tipo") == "bluetooth"])
    t_cfg, t_eq = json.dumps(cfg, ensure_ascii=False, indent=1), json.dumps(eq, ensure_ascii=False, indent=1)

    mostrar(f"\norigem: {origem['nome']}" + ("" if origem["cabo"] else "  (saída comum: confira que ninguém a ouve)"))
    mostrar(f"microfone: {mic['nome'] if mic else 'NENHUM (o calibrar precisa de um; ligue um microfone USB)'}")
    mostrar(f"TV: {tv['nome'] or tv['serial'] if tv else 'nenhuma (ligada? mesma rede? VPN desligada?)'}")
    mostrar("saídas locais: " + (", ".join(s["nome"] for s in cfg["saidas"]) or "nenhuma"))
    if a.simular:
        mostrar(f"\n[simular] escreveria {arq_cfg}:\n{t_cfg}\n\n[simular] escreveria {arq_eq}:\n{t_eq}")
        if arq_cfg.exists(): mostrar("[simular] casa.json já existe: sem --forcar nada seria trocado")
        return 0
    gravar_atomico(arq_cfg, t_cfg)
    if t_eq != (json.dumps(atual_eq, ensure_ascii=False, indent=1) if atual_eq is not None else None): gravar_atomico(arq_eq, t_eq)
    mostrar(f"\ngravados {arq_cfg.name} e {arq_eq.name}. Próximo: unissono iniciar (liga em segundo plano) e, com a música tocando, unissono calibrar.")
    if not Path(cfg["svcl"]).exists(): mostrar("aviso: falta ferramentas/svcl.exe (o instalar.ps1 baixa, com o hash conferido)")
    return 0

def principal(argv=None):
    return executar(sys.argv[1:] if argv is None else argv)

if __name__ == "__main__":
    sys.exit(principal())
