"""Verificar: confere se o PC está pronto para o Uníssono, SEM tocar som e SEM mudar nada no sistema.
Só lê: rede e VPN, perfil da rede e firewall do Windows, a TV Roku (SSDP e consultas do ECP), o microfone e a permissão
dele, a origem e as saídas do config, o ffmpeg e o svcl, e outro servidor de mídia (DLNA) na rede.
Cada falha sai com o que está errado, a causa provável e a próxima ação. O relatório (na tela e em
registro/verificar-<data>.json) não leva dado pessoal: IP, MAC e serial saem mascarados.

Uso: python -m som verificar   (sai 0 se não houver falha; aviso não reprova)

Para testes, UNISSONO_FALHA=vpn,rede_publica,microfone_negado,tv_desligada,caixinha_desligada,origem_sem_sinal,outro_dlna
simula as falhas por cima do que foi lido (nada é mudado de verdade)."""
import copy, datetime, ipaddress, json, os, re, shutil, socket, subprocess, sys, threading, time, urllib.request
from pathlib import Path
from . import comum

FALHAS_SIMULADAS = ("vpn", "rede_publica", "microfone_negado", "tv_desligada", "caixinha_desligada", "origem_sem_sinal", "outro_dlna")
VPN = ("wireguard", "tailscale", "cloudflare", "warp", "openvpn", "tap-windows", "tap-", "wintun", "zerotier", "nordlynx",
       "nordvpn", "protonvpn", "expressvpn", "surfshark", "mullvad", "windscribe", "hamachi", "anyconnect", "globalprotect",
       "pangp", "fortinet", "forticlient", "pulse secure", "sonicwall", "vpn")
VIVA_VOZ = ("hands-free", "handsfree", "hands free", "headset", "viva-voz", "viva voz", "hfp", "ag audio", "conjunto de fone")
PERFIL_BIT = {"DomainAuthenticated": 1, "Private": 2, "Public": 4}
PERFIL_PT = {"DomainAuthenticated": "Domínio", "Private": "Privada", "Public": "Pública"}
CONSENTIMENTO = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
MS_SERVER = "urn:schemas-upnp-org:device:MediaServer:1"

# ---------------------------------------------------------------- máscaras (nada de dado pessoal no relatório)
IP_RE = re.compile(r"(?<![\w.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\w]|\.\d)")
MAC_RE = re.compile(r"(?<![0-9A-Fa-f:-])(?:[0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})(?![0-9A-Fa-f:-])")
def mascarar_ip(ip):
    """10.0.0.23 -> 10.0.x.x (rede privada: só a faixa); endereço público -> x.x.x.x."""
    try: a = ipaddress.ip_address(str(ip))
    except ValueError: return "x.x.x.x"
    p = str(a).split(".")
    return f"{p[0]}.{p[1]}.x.x" if a.is_private else "x.x.x.x"
def mascarar_mac(mac):
    m = re.sub(r"[^0-9A-Fa-f]", "", str(mac))
    return "xx:xx:xx:xx:xx:" + (m[-2:].upper() if len(m) >= 2 else "xx")
def mascarar_serial(s):
    s = str(s or ""); return ("*" * max(len(s) - 3, 3)) + s[-3:] if s else "?"
_COMUNS = {"Microfone", "Microfones", "Ouvido", "Som", "Áudio", "Audio", "Alta", "Definição", "Fone", "Fones", "Linha",
           "Entrada", "Saída", "Rede", "Mídia", "Microphone"}
def anon_nome(n):
    """Nome de aparelho do Windows pode trazer o nome do dono («AirPods de Fulano», «Fulano's Buds»): tira o dono."""
    n = re.sub(r"\b[\w.-]+'s\b", "…'s", str(n))
    return re.sub(r"\b(de|do|da)\s+([A-ZÀ-Ý][\w-]*)", lambda m: m.group(0) if m.group(2) in _COMUNS else m.group(1) + " …", n)
def anonimizar(texto, segredos=()):
    """Última passada sobre todo o relatório: MAC, IP, serial e MAC do config, nome do usuário e do PC."""
    t = MAC_RE.sub(lambda m: mascarar_mac(m.group(0)), texto)
    t = IP_RE.sub(lambda m: mascarar_ip(m.group(0)), t)
    for s in segredos:
        s = str(s or "")
        if len(s) < 4 or s.startswith("<"): continue
        t = re.sub(re.escape(s), mascarar_serial(s), t, flags=re.I)
        if len(s) > 6: t = re.sub(re.escape(s[:-3]), "*" * (len(s) - 3), t, flags=re.I)   # nem o começo do serial
    t = re.sub(r"([A-Za-z]:(?:\\\\|\\|/)Users(?:\\\\|\\|/))[^\\/\s\"]+", r"\1…", t, flags=re.I)
    for v in ("USERNAME", "COMPUTERNAME"):
        s = os.environ.get(v, "")
        if len(s) >= 3: t = re.sub(r"\b" + re.escape(s) + r"\b", "<" + ("usuário" if v == "USERNAME" else "pc") + ">", t, flags=re.I)
    return t

# ---------------------------------------------------------------- leitura do sistema (só leitura)
def _vale(v):
    return bool(v) and not str(v).startswith("<")
PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$tv = '__TV__'
$r = [ordered]@{}
$r.adaptadores = @(Get-NetAdapter | ForEach-Object { [ordered]@{ nome = $_.Name; descricao = $_.InterfaceDescription; ativo = ("$($_.Status)" -eq 'Up'); indice = [int]$_.ifIndex } })
$r.ips = @(Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object { [ordered]@{ indice = [int]$_.InterfaceIndex; ip = "$($_.IPAddress)"; prefixo = [int]$_.PrefixLength } })
$r.perfis = @(Get-NetConnectionProfile | ForEach-Object { [ordered]@{ indice = [int]$_.InterfaceIndex; categoria = "$($_.NetworkCategory)" } })
$r.rota_tv = $null
if ($tv) {
  $fr = @(Find-NetRoute -RemoteIPAddress $tv)
  $src = $fr | Where-Object { $_.IPAddress } | Select-Object -First 1
  $rt = $fr | Where-Object { $_.NextHop } | Select-Object -First 1
  if ($rt) { $r.rota_tv = [ordered]@{ indice = [int]$rt.InterfaceIndex; ip_local = "$($src.IPAddress)"; proximo = "$($rt.NextHop)" } }
}
try {
  $fw = New-Object -ComObject HNetCfg.FwPolicy2
  $p = [ordered]@{}
  foreach ($b in 1, 2, 4) { $p["$b"] = [ordered]@{ ativo = [bool]$fw.FirewallEnabled($b); bloqueia_tudo = [bool]$fw.BlockAllInboundTraffic($b) } }
  $regras = @($fw.Rules | Where-Object { $_.Direction -eq 1 -and $_.Enabled -and -not $_.serviceName } | ForEach-Object {
    [ordered]@{ protocolo = [int]$_.Protocol; portas = "$($_.LocalPorts)"; programa = "$($_.ApplicationName)"; perfis = [int]$_.Profiles; permite = ($_.Action -eq 1);
                remotos = "$($_.RemoteAddresses)"; so_alguns = [bool]($_.LocalUserAuthorizedList -or $_.LocalUserOwner -or $_.LocalAppPackageId) } })
  $r.firewall = [ordered]@{ perfis = $p; regras = $regras }
} catch { $r.firewall = $null }
$r | ConvertTo-Json -Depth 5 -Compress
"""
def _powershell(tv_ip):
    tv = str(ipaddress.ip_address(tv_ip)) if tv_ip else ""   # só um IP de verdade entra no script
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS.replace("__TV__", tv)],
                       capture_output=True, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    d = json.loads(p.stdout.decode("utf-8", "replace").strip() or "{}")
    for k in ("adaptadores", "ips", "perfis"):   # o ConvertTo-Json devolve objeto solto quando a lista tem um item
        if isinstance(d.get(k), dict): d[k] = [d[k]]
    if d.get("firewall") and isinstance(d["firewall"].get("regras"), dict): d["firewall"]["regras"] = [d["firewall"]["regras"]]
    return d
def _ip_internet():
    """O IP que o servidor de mídia anuncia (servidor.meu_ip: a interface da rota para a internet). Não manda pacote."""
    try:
        k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); k.connect(("8.8.8.8", 80)); ip = k.getsockname()[0]; k.close(); return ip
    except OSError: return None
def _ecp(ip):
    """Consultas só de leitura ao controle de rede da Roku (porta 8060)."""
    r = {"ecp": False, "rmp": None, "http": None}
    try: urllib.request.urlopen(f"http://{ip}:8060/query/device-info", timeout=4).read(); r["ecp"] = True
    except urllib.error.HTTPError as e: r["http"] = e.code; return r
    except Exception: return r
    try: r["rmp"] = 'id="2213"' in urllib.request.urlopen(f"http://{ip}:8060/query/apps", timeout=4).read().decode("utf-8", "ignore")
    except Exception: pass
    return r
def _buscar_dlna(seg=3.0):
    """Pergunta por SSDP quem é servidor de mídia (MediaServer) na rede; devolve um por aparelho."""
    from . import dlna
    msg = (f'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: {MS_SERVER}\r\n\r\n').encode()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(0.3)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    achados, fim, enviado = {}, time.time() + seg, 0
    while time.time() < fim:
        if enviado < 2 and time.time() > fim - seg + enviado: s.sendto(msg, ("239.255.255.250", 1900)); enviado += 1
        try: d, a = s.recvfrom(4096)
        except (socket.timeout, OSError): continue
        h = {}
        for l in d.decode("utf-8", "ignore").split("\r\n")[1:]:
            if ":" in l: k, v = l.split(":", 1); h[k.strip().lower()] = v.strip()
        udn = h.get("usn", "").split("::")[0] or a[0]
        if udn not in achados:
            achados[udn] = {"ip": a[0], "nosso": udn == dlna.UDN, "servidor": h.get("server", ""), "nome": "", "local": h.get("location", "")}
    s.close()
    for v in achados.values():
        if v["nosso"] or not v["local"].startswith("http"): continue
        try:
            x = urllib.request.urlopen(v["local"], timeout=2).read(65536).decode("utf-8", "ignore")
            m = re.search(r"<friendlyName>(.*?)</friendlyName>", x, re.S); v["nome"] = m.group(1).strip() if m else ""
        except Exception: pass
    for v in achados.values(): v.pop("local", None)
    return list(achados.values())
def _consentimento():
    import winreg
    def ler(raiz, caminho):
        try:
            with winreg.OpenKey(raiz, caminho) as k: return str(winreg.QueryValueEx(k, "Value")[0])
        except OSError: return None
    return {"maquina": ler(winreg.HKEY_LOCAL_MACHINE, CONSENTIMENTO), "usuario": ler(winreg.HKEY_CURRENT_USER, CONSENTIMENTO),
            "desktop": ler(winreg.HKEY_CURRENT_USER, CONSENTIMENTO + r"\NonPackaged")}
def _sinal_origem(nome, seg=1.0):
    """Ouve a origem pelo loopback (escuta passiva, não toca nada). None se não deu para abrir; 0 se nada chegou."""
    import numpy as np, soundcard as sc
    res = {}
    def gravar():
        try:
            alto = next((a for a in sc.all_speakers() if nome in a.name), None)
            if alto is None: return
            with sc.get_microphone(id=str(alto.name), include_loopback=True).recorder(samplerate=comum.TAXA, channels=2) as r:
                x = r.record(numframes=int(comum.TAXA * seg)); res["rms"] = float(np.sqrt((x ** 2).mean()))
        except Exception as e: res["erro"] = type(e).__name__
    t = threading.Thread(target=gravar, daemon=True); t.start(); t.join(seg + 4)
    if "rms" in res: return res["rms"]
    return 0.0 if t.is_alive() else None   # o loopback não entrega nada quando nada toca: conta como sem som
def _pythons():
    ps = {sys.executable, getattr(sys, "_base_executable", sys.executable)}
    return sorted({os.path.normcase(os.path.realpath(p)) for p in ps if p})
def coletar(c):
    """Lê tudo o que o verificar precisa. Cada leitura que falhar vira None (o item sai como aviso, não quebra)."""
    try: import soundcard   # noqa: F401 -- importar na thread principal: importado só numa thread, o COM do Windows
    except Exception: pass   # morre com ela e a thread principal recebe 0x800401F0 (CO_E_NOTINITIALIZED) ao listar
    f = {"pythons": _pythons(), "ip_internet": _ip_internet(), "tv": {"ip": None, "ecp": None, "rmp": None, "http": None}}
    tarefas = {}
    def em_paralelo(nome, fn, *a):
        def rodar():
            try: tarefas[nome] = fn(*a)
            except Exception: tarefas[nome] = None
        t = threading.Thread(target=rodar, daemon=True); t.start(); return t
    ts = [em_paralelo("dlna", _buscar_dlna)]
    if _vale(_tvc(c)["serial"]) and _tvc(c)["tipo"] == "roku":
        from . import roku
        ts.append(em_paralelo("tv_ip", roku.achar, _tvc(c)["serial"]))
    if _vale(c.get("origem")): ts.append(em_paralelo("origem_sinal", _sinal_origem, c["origem"]))
    for t in ts: t.join(30)
    f["dlna"] = tarefas.get("dlna"); f["origem_sinal"] = tarefas.get("origem_sinal")
    f["tv"]["ip"] = tarefas.get("tv_ip")
    if f["tv"]["ip"]: f["tv"].update(_ecp(f["tv"]["ip"]))
    try: f.update(_powershell(f["tv"]["ip"]))
    except Exception: pass
    try:
        import soundcard as sc
        f["saidas_windows"] = [a.name for a in sc.all_speakers()]
        try: f["saida_padrao"] = sc.default_speaker().name
        except Exception: f["saida_padrao"] = None
        f["microfones"] = [m.name for m in sc.all_microphones()]
        try: f["microfone_padrao"] = sc.default_microphone().name
        except Exception: f["microfone_padrao"] = None
    except Exception: pass
    try: f["consentimento"] = _consentimento()
    except Exception: f["consentimento"] = None
    f["ffmpeg"] = bool(shutil.which("ffmpeg"))
    f["svcl"] = bool(_vale(c.get("svcl")) and Path(c["svcl"]).is_file())
    return f

# ---------------------------------------------------------------- falhas simuladas (só para os testes)
def falhas_do_ambiente():
    return [x.strip() for x in os.environ.get("UNISSONO_FALHA", "").split(",") if x.strip()]
def injetar(f, falhas, c):
    """Simula as falhas por cima do que foi lido, como se o sistema estivesse assim. Não muda nada de verdade."""
    f = copy.deepcopy(f)
    if "vpn" in falhas:   # uma VPN de túnel inteiro: a internet (e o anúncio do servidor) sai por ela
        f.setdefault("adaptadores", []).append({"nome": "Túnel VPN (simulado)", "descricao": "WireGuard Tunnel", "ativo": True, "indice": 9901})
        f.setdefault("ips", []).append({"indice": 9901, "ip": "10.64.0.2", "prefixo": 32})
        f.setdefault("perfis", []).append({"indice": 9901, "categoria": "Public"})
        f["ip_internet"] = "10.64.0.2"
    if "rede_publica" in falhas:
        idx = _indice_rede(f)
        perfis = [p for p in f.get("perfis") or [] if p.get("indice") != idx]
        f["perfis"] = perfis + [{"indice": idx, "categoria": "Public"}]
    if "microfone_negado" in falhas:
        f["consentimento"] = dict(f.get("consentimento") or {}, desktop="Deny")
    if "tv_desligada" in falhas:
        f["tv"] = {"ip": None, "ecp": None, "rmp": None, "http": None}; f["rota_tv"] = None
    if "caixinha_desligada" in falhas and c.get("saidas"):
        nome = c["saidas"][0]["nome"]
        f["saidas_windows"] = [n for n in f.get("saidas_windows") or [] if nome not in n]
    if "origem_sem_sinal" in falhas:
        f["origem_sinal"] = 0.0
    if "outro_dlna" in falhas:
        f["dlna"] = list(f.get("dlna") or []) + [{"ip": "10.0.0.77", "nosso": False, "servidor": "Linux/5.10 UPnP/1.0 MiniDLNA/1.3.0", "nome": "Servidor de mídia (simulado)"}]
    return f

# ---------------------------------------------------------------- avaliação
# Versões antigas usavam config.json em vez de casa.json (e roku_serial/roku_mac por tv.serial/tv.mac): o verificar aceita os dois.
ARQ = "casa.json" if hasattr(comum, "CASA") else "config.json"
EXEMPLO = "casa.exemplo.json" if hasattr(comum, "CASA") else "config.exemplo.json"
def _tvc(c):
    t = c.get("tv") if isinstance(c.get("tv"), dict) else {}
    return {"tipo": t.get("tipo", "roku"), "serial": t.get("serial") or c.get("roku_serial", ""), "mac": t.get("mac") or c.get("roku_mac", "")}
def _item(id_, titulo, estado, detalhe="", causa="", acao=""):
    arq = lambda x: x.replace("config.exemplo.json", EXEMPLO).replace("config.json", ARQ)
    return {"id": id_, "titulo": titulo, "estado": estado, "detalhe": arq(detalhe), "causa": arq(causa), "acao": arq(acao)}
def _e_vpn(a):
    t = f"{a.get('nome', '')} {a.get('descricao', '')}".lower()
    return any(p in t for p in VPN)
def _adaptador(f, idx):
    return next((a for a in f.get("adaptadores") or [] if a.get("indice") == idx), None)
def _indice_do_ip(f, ip):
    return next((i.get("indice") for i in f.get("ips") or [] if i.get("ip") == ip), None)
def _indice_rede(f):
    """A interface que importa: a da rota até a TV; sem TV, a que o servidor usaria (rota da internet)."""
    if f.get("rota_tv"): return f["rota_tv"].get("indice")
    return _indice_do_ip(f, f.get("ip_internet"))
def _rede_de(f, idx):
    i = next((i for i in f.get("ips") or [] if i.get("indice") == idx and not str(i.get("ip", "")).startswith("169.254.")), None)
    if not i: return None
    try: return ipaddress.ip_network(f"{i['ip']}/{i['prefixo']}", strict=False)
    except ValueError: return None
def _nome_if(f, idx):
    a = _adaptador(f, idx); return anon_nome(a["nome"]) if a else "?"
ACAO_VPN = ("Desligue a VPN enquanto usa o Uníssono, ou ative nela a opção de liberar a rede local (LAN), e rode "
            "`som verificar` de novo.")
def _interface(f, c):
    tvip, rota, ipnet = f["tv"].get("ip"), f.get("rota_tv"), f.get("ip_internet")
    if tvip and rota:
        idx = rota.get("indice"); a = _adaptador(f, idx) or {}; nome = _nome_if(f, idx); rede = _rede_de(f, idx)
        if _e_vpn(a):
            return _item("interface", "Rede: caminho até a TV", "falha", f"o caminho do PC até a TV passa pela VPN ({nome})",
                         "Uma VPN ligada está levando o tráfego da rede local; a TV não consegue falar com o PC por ela.", ACAO_VPN)
        if rede is None or ipaddress.ip_address(tvip) not in rede:
            return _item("interface", "Rede: caminho até a TV", "falha",
                         f"a TV ({mascarar_ip(tvip)}) não está na mesma sub-rede da interface {nome}",
                         "O PC e a TV estão em redes diferentes (Wi-Fi de convidados, outra faixa do roteador ou um repetidor que "
                         "separa as redes). A descoberta da TV e o servidor de mídia não atravessam o roteador.",
                         "Ligue o PC na mesma rede (o mesmo Wi-Fi ou o mesmo roteador) em que a TV está e rode `som verificar` de novo.")
        if ipnet and ipnet != rota.get("ip_local"):
            j = _indice_do_ip(f, ipnet); aj = _adaptador(f, j) or {}
            return _item("interface", "Rede: caminho até a TV", "falha",
                         f"o servidor de mídia vai se anunciar em {mascarar_ip(ipnet)} ({_nome_if(f, j)}), que não é a interface da TV ({nome})",
                         ("Uma VPN" if _e_vpn(aj) else "Outro adaptador (cabo, outro Wi-Fi ou VPN)") +
                         " leva a internet do PC; o Uníssono se anuncia nessa interface e a TV não o alcança.",
                         ACAO_VPN if _e_vpn(aj) else "Deixe ativa só a rede em que a TV está (desligue o outro adaptador ou a VPN) e rode `som verificar` de novo.")
        return _item("interface", "Rede: caminho até a TV", "ok", f"a TV ({mascarar_ip(tvip)}) está na mesma sub-rede da interface {nome} ({mascarar_ip(rede.network_address)}/{rede.prefixlen})")
    if ipnet:
        j = _indice_do_ip(f, ipnet); aj = _adaptador(f, j) or {}
        if _e_vpn(aj):
            return _item("interface", "Rede: caminho até a TV", "falha", f"a interface principal do PC é a VPN ({_nome_if(f, j)})",
                         "Uma VPN ligada leva todo o tráfego do PC; o Uníssono se anunciaria nela e a TV não o alcança.", ACAO_VPN)
        rede = _rede_de(f, j)
        return _item("interface", "Rede: caminho até a TV", "pulado",
                     f"sem a TV na rede, a sub-rede não foi comparada; a interface principal é {_nome_if(f, j)}" +
                     (f" ({mascarar_ip(rede.network_address)}/{rede.prefixlen})" if rede else ""))
    return _item("interface", "Rede: caminho até a TV", "falha", "o PC não tem rota para a internet nem para a TV",
                 "O PC está sem rede (Wi-Fi desligado ou cabo solto).", "Conecte o PC ao Wi-Fi (ou cabo) da casa e rode `som verificar` de novo.")
def _vpn(f, c):
    if f.get("adaptadores") is None:
        return _item("vpn", "VPN", "aviso", "não deu para ler os adaptadores de rede", "O PowerShell não respondeu.", "Rode `som verificar` de novo.")
    ativas = [a for a in f["adaptadores"] if a.get("ativo") and _e_vpn(a)]
    if not ativas: return _item("vpn", "VPN", "ok", "nenhuma VPN ligada")
    nomes = ", ".join(sorted({anon_nome(a.get("descricao") or a.get("nome")) for a in ativas}))
    idx_vpn = {a.get("indice") for a in ativas}
    leva = _indice_do_ip(f, f.get("ip_internet")) in idx_vpn or (f.get("rota_tv") or {}).get("indice") in idx_vpn
    if leva:
        return _item("vpn", "VPN", "falha", f"VPN ligada levando o tráfego do PC: {nomes}",
                     "Com a VPN ligada, a busca pela TV e o endereço do servidor de mídia saem por ela, e a TV não acha o PC.", ACAO_VPN)
    return _item("vpn", "VPN", "aviso", f"VPN ligada: {nomes}; por enquanto a rede local continua fora dela",
                 "Algumas VPNs fecham a rede local quando reconectam.", "Se a TV sumir no meio do uso, desligue a VPN.")
def _perfil(f, c):
    idx = _indice_rede(f)
    cat = next((p.get("categoria") for p in f.get("perfis") or [] if p.get("indice") == idx), None)
    if cat is None:
        return _item("perfil_rede", "Perfil da rede do Windows", "aviso", "não deu para ler o perfil da rede (Pública ou Privada)",
                     "O PC está sem rede ou o PowerShell não respondeu.", "Confira em Configurações > Rede e Internet se a rede da casa está como Privada.")
    if cat == "Public" and _firewall(f, c)["estado"] == "ok":
        return _item("perfil_rede", "Perfil da rede do Windows", "aviso", f"a rede {_nome_if(f, idx)} está como Pública, mas o firewall libera o Uníssono nela",
                     "Funciona porque o firewall deixa o Python receber conexões também em redes Públicas, o que vale em qualquer "
                     "Wi-Fi público por onde o PC passar.",
                     f"Se é a rede da sua casa, marque como Privada: Configurações > Rede e Internet > {_nome_if(f, idx)} > "
                     "Propriedades > Tipo de perfil de rede: Privada.")
    if cat == "Public":
        return _item("perfil_rede", "Perfil da rede do Windows", "falha", f"a rede {_nome_if(f, idx)} está como Pública",
                     "Numa rede Pública o Windows esconde o PC dos outros aparelhos e barra as conexões de entrada; a TV não acha "
                     "nem abre o servidor de mídia.",
                     f"Se é a rede da sua casa: Configurações > Rede e Internet > {_nome_if(f, idx)} > Propriedades > Tipo de perfil de "
                     "rede: Privada. Depois rode `som verificar` de novo. Em rede de outra pessoa ou pública, não use o Uníssono.")
    return _item("perfil_rede", "Perfil da rede do Windows", "ok", f"a rede {_nome_if(f, idx)} está como {PERFIL_PT.get(cat, cat)}")
def _portas(l, porta):
    l = (l or "*").strip()
    if l in ("*", ""): return True
    for p in l.split(","):
        p = p.strip()
        if "-" in p:
            a, _, b = p.partition("-")
            if a.isdigit() and b.isdigit() and int(a) <= porta <= int(b): return True
        elif p.isdigit() and int(p) == porta: return True
    return False
def _remoto(ra, alvo):
    """A regra vale para pedidos vindos do alvo (a TV)? '*' e LocalSubnet sim; faixas e sub-redes, conferindo."""
    ra = (ra or "*").strip()
    if ra in ("*", "") or not alvo: return True
    a = ipaddress.ip_address(alvo)
    for p in ra.split(","):
        p = p.strip()
        if p.lower() == "localsubnet": return True
        try:
            if "-" in p:
                x, y = (ipaddress.ip_address(q) for q in p.split("-", 1))
                if x.version == y.version == a.version and x <= a <= y: return True
            elif a in ipaddress.ip_network(p, strict=False): return True
        except (ValueError, TypeError): continue
    return False
def _firewall(f, c):
    fw = f.get("firewall"); idx = _indice_rede(f)
    cat = next((p.get("categoria") for p in f.get("perfis") or [] if p.get("indice") == idx), None) or "Public"
    bit = PERFIL_BIT.get(cat, 4); perfil = PERFIL_PT.get(cat, cat)
    if not fw:
        return _item("firewall", "Firewall do Windows", "aviso", "não deu para ler as regras do firewall",
                     "O PowerShell não respondeu, ou outro programa de firewall cuida da rede.",
                     "Confira se o Python (ou as portas do Uníssono) pode receber conexões na rede da casa.")
    pf = (fw.get("perfis") or {}).get(str(bit), {})
    if pf and not pf.get("ativo"):
        return _item("firewall", "Firewall do Windows", "ok", f"firewall desligado no perfil {perfil}")
    if pf.get("bloqueia_tudo"):
        return _item("firewall", "Firewall do Windows", "falha", f"o firewall bloqueia todas as conexões de entrada no perfil {perfil}",
                     "Está marcada a opção «Bloquear todas as conexões de entrada»; a TV não consegue abrir o som.",
                     "Segurança do Windows > Firewall e proteção de rede > a rede ativa > desmarque «Bloqueia todas as conexões de entrada».")
    pythons = set(f.get("pythons") or [])
    alvo = (f.get("tv") or {}).get("ip") or (f.get("rota_tv") or {}).get("ip_local") or f.get("ip_internet")
    def vale(r, porta, proto):
        if r.get("so_alguns") or not _remoto(r.get("remotos"), alvo): return False
        prog = os.path.normcase(r.get("programa") or "")
        if prog and prog not in pythons: return False
        if not (int(r.get("perfis") or 0) & bit): return False
        if int(r.get("protocolo") or 256) not in (256, proto): return False
        return _portas(r.get("portas"), porta)
    precisa = []
    for porta, proto, nome in ((c.get("porta_som"), 6, "TCP"), (c.get("porta_dlna"), 6, "TCP"), (1900, 17, "UDP")):
        if not porta: continue
        rs = [r for r in fw.get("regras") or [] if vale(r, int(porta), proto)]
        if any(not r.get("permite") for r in rs): precisa.append((int(porta), nome, "bloqueada"))
        elif not rs: precisa.append((int(porta), nome, "sem regra"))
    if not precisa:
        return _item("firewall", "Firewall do Windows", "ok", f"as portas do Uníssono podem receber conexões no perfil {perfil}")
    bloq = [p for p in precisa if p[2] == "bloqueada"]
    lista = ", ".join(f"{p}/{n}" for p, n, _ in precisa)
    tcp = ",".join(str(p) for p, n, _ in precisa if n == "TCP"); udp = ",".join(str(p) for p, n, _ in precisa if n == "UDP")
    cmd = "; ".join(x for x in (
        f"New-NetFirewallRule -DisplayName 'Unissono TCP' -Direction Inbound -Protocol TCP -LocalPort {tcp} -Profile Private -Action Allow" if tcp else "",
        f"New-NetFirewallRule -DisplayName 'Unissono UDP' -Direction Inbound -Protocol UDP -LocalPort {udp} -Profile Private -Action Allow" if udp else "") if x)
    causa = (f"Uma regra do firewall bloqueia o Python nesta rede (perfil {perfil}); costuma ficar assim quando o aviso do Windows "
             "foi cancelado na primeira vez." if bloq else
             f"O firewall não tem regra que deixe a TV entrar nessas portas no perfil {perfil}.")
    acao = ("Segurança do Windows > Firewall e proteção de rede > Permitir um aplicativo pelo firewall: libere o Python na rede "
            "Privada (e apague a regra que bloqueia). " if bloq else "") + \
           f"Ou, num PowerShell como administrador: {cmd}" + (" (com a rede como Privada)." if cat == "Public" else ".")
    return _item("firewall", "Firewall do Windows", "falha", f"conexões de entrada fechadas em {lista} (perfil {perfil})", causa, acao)
def _tv(f, c):
    tc = _tvc(c)
    if tc["tipo"] != "roku":
        return _item("tv", "TV na rede", "pulado", f"TV do tipo «{tc['tipo']}»: por enquanto o verificar só confere TV Roku")
    if not _vale(tc["serial"]):
        return _item("tv", "TV Roku na rede", "pulado", "sem TV Roku no config (serial vazio)")
    sr = mascarar_serial(tc["serial"]); t = f.get("tv") or {}
    if not t.get("ip"):
        return _item("tv", "TV Roku na rede", "falha", f"a TV Roku (serial {sr}) não respondeu na rede",
                     "A TV está desligada (ou em espera profunda), está noutra rede, ou o controle pela rede está desligado nela.",
                     "Ligue a TV pelo controle e confira que ela está no mesmo Wi-Fi do PC. Na Roku: Configurações > Sistema > "
                     "Configurações avançadas do sistema > Controle por aplicativos móveis > Acesso à rede: Ativado. Depois rode "
                     "`som verificar` de novo.")
    ip = mascarar_ip(t["ip"])
    if not t.get("ecp"):
        return _item("tv", "TV Roku na rede", "falha", f"a TV ({ip}) foi achada, mas não aceita comandos pela rede" + (f" (HTTP {t['http']})" if t.get("http") else ""),
                     "O controle por aplicativos da Roku está desligado ou limitado.",
                     "Na Roku: Configurações > Sistema > Configurações avançadas do sistema > Controle por aplicativos móveis > "
                     "Acesso à rede: Ativado.")
    if t.get("rmp") is False:
        return _item("tv", "TV Roku na rede", "falha", f"a TV ({ip}) não tem o Roku Media Player",
                     "O Uníssono toca na Roku pelo app Roku Media Player, que não está instalado.",
                     "Na TV: Home > Loja de canais (Streaming Channels) > procure «Roku Media Player» > Adicionar.")
    return _item("tv", "TV Roku na rede", "ok", f"TV achada pelo serial {sr} em {ip}" + ("; Roku Media Player instalado" if t.get("rmp") else ""))
def _mic_permissao(f, c):
    k = f.get("consentimento")
    if k is None:
        return _item("microfone_permissao", "Microfone: permissão", "aviso", "não deu para ler a permissão do microfone",
                     "O registro do Windows não respondeu.", "Confira em Configurações > Privacidade e segurança > Microfone.")
    caminho = "Configurações > Privacidade e segurança > Microfone"
    if (k.get("maquina") or "Allow") == "Deny":
        return _item("microfone_permissao", "Microfone: permissão", "falha", "o acesso ao microfone está desligado neste PC",
                     "O Windows não deixa nenhum programa usar o microfone; a calibração mede pelo microfone.",
                     f"{caminho}: ligue «Acesso ao microfone» (pode pedir administrador).")
    if (k.get("usuario") or "Allow") == "Deny":
        return _item("microfone_permissao", "Microfone: permissão", "falha", "os aplicativos não têm permissão de usar o microfone",
                     "O Windows não deixa os aplicativos usarem o microfone; a calibração mede pelo microfone.",
                     f"{caminho}: ligue «Permitir que os aplicativos acessem o microfone» e «Permitir que aplicativos da área de trabalho acessem o microfone».")
    if (k.get("desktop") or "Allow") == "Deny":
        return _item("microfone_permissao", "Microfone: permissão", "falha", "os aplicativos da área de trabalho não têm permissão de usar o microfone",
                     "O Windows não deixa programas da área de trabalho (como o Python do Uníssono) usarem o microfone; a "
                     "calibração ouviria só silêncio.",
                     f"{caminho}: ligue «Permitir que aplicativos da área de trabalho acessem o microfone».")
    return _item("microfone_permissao", "Microfone: permissão", "ok", "os programas da área de trabalho podem usar o microfone")
def _viva_voz(n):
    return any(p in str(n).lower() for p in VIVA_VOZ)
def _mic(f, c):
    lista = f.get("microfones")
    if lista is None:
        return _item("microfone", "Microfone", "aviso", "não deu para listar os microfones", "O áudio do Windows não respondeu.", "Rode `som verificar` de novo.")
    if not lista:
        return _item("microfone", "Microfone", "falha", "nenhum microfone ligado ao PC",
                     "O Uníssono acerta o atraso de cada aparelho ouvindo pelo microfone; sem ele não calibra.",
                     "Ligue um microfone (o do notebook, uma webcam ou um microfone USB) e confira em Configurações > Sistema > Som > Entrada.")
    pref = c.get("microfone") if _vale(c.get("microfone")) else None
    nome = next((m for m in lista if pref in m), None) if pref else f.get("microfone_padrao")
    if pref and not nome:
        return _item("microfone", "Microfone", "falha", f"o microfone do config («{anon_nome(pref)}») não aparece no Windows",
                     "Ele foi desligado, trocado de porta ou renomeado.", "Ligue o microfone ou corrija «microfone» no config.json.")
    if not nome:
        return _item("microfone", "Microfone", "falha", "o Windows não tem microfone padrão", "Nenhum microfone escolhido como padrão.",
                     "Configurações > Sistema > Som > Entrada: escolha o microfone do PC.")
    if _viva_voz(nome):
        outros = [m for m in lista if not _viva_voz(m)]
        return _item("microfone", "Microfone", "falha", f"o microfone escolhido é o viva-voz de um aparelho Bluetooth ({anon_nome(nome)})",
                     "O viva-voz (Hands-Free) mede mal e põe a caixinha ou o fone no modo de chamada: som mono e baixo.",
                     ("Configurações > Sistema > Som > Entrada: escolha o microfone do próprio PC" if outros else
                      "Ligue um microfone que não seja Bluetooth (o do notebook, uma webcam ou um USB)") +
                     (" (ou ponha o nome dele em «microfone» no config.json)." if outros else "."))
    return _item("microfone", "Microfone", "ok", f"microfone: {anon_nome(nome)}")
def _origem(f, c):
    if not _vale(c.get("origem")):
        return _item("origem", "Origem (a saída que ninguém ouve)", "falha", "o config não diz qual é a origem",
                     "Falta «origem» no config.json.", "Ponha em «origem» parte do nome de uma saída do Windows que ninguém ouve.")
    if f.get("saidas_windows") is None:
        return _item("origem", "Origem (a saída que ninguém ouve)", "aviso", "não deu para listar as saídas de som", "O áudio do Windows não respondeu.", "Rode `som verificar` de novo.")
    o = c["origem"]; ach = [n for n in f["saidas_windows"] if o in n]
    if not ach:
        return _item("origem", "Origem (a saída que ninguém ouve)", "falha", f"a origem do config («{anon_nome(o)}») não aparece no Windows",
                     "O aparelho da origem foi tirado, desligado ou desativado no Windows.",
                     "Reconecte o aparelho da origem (ou escolha outra saída que ninguém ouve e corrija «origem» no config.json).")
    if f.get("saida_padrao") and o in f["saida_padrao"]:
        return _item("origem", "Origem (a saída que ninguém ouve)", "falha", f"a origem ({anon_nome(ach[0])}) é a saída padrão do Windows",
                     "Tudo o que o PC toca (avisos, vídeos) iria junto para todos os aparelhos, e o app de música perde a saída dele.",
                     "Configurações > Sistema > Som > Saída: escolha o aparelho que você ouve (não a origem).")
    return _item("origem", "Origem (a saída que ninguém ouve)", "ok", f"origem presente e fora do padrão do Windows: {anon_nome(ach[0])}")
def _origem_sinal(f, c):
    if not _vale(c.get("origem")): return _item("origem_sinal", "Origem com som", "pulado", "sem origem no config")
    r = f.get("origem_sinal")
    if r is None:
        return _item("origem_sinal", "Origem com som", "aviso", "não deu para ouvir a origem", "A origem não abriu para escuta.",
                     "Confira a origem e rode `som verificar` de novo.")
    if r < 1e-4:
        return _item("origem_sinal", "Origem com som", "falha", "nada está tocando na origem",
                     "O app de música está pausado, fechado ou tocando noutra saída (não na origem).",
                     "Dê play no app de música. Se já estiver tocando, aponte o app para a origem: Configurações > Sistema > Som > "
                     "Mixer de volume > o app > Saída (o `som ligar` faz isso sozinho).")
    return _item("origem_sinal", "Origem com som", "ok", "há som chegando na origem")
def _saidas(f, c):
    ss = [s for s in c.get("saidas") or [] if _vale(s.get("nome"))]
    if not ss: return _item("saidas", "Saídas do config", "falha", "o config não tem saídas locais", "Falta «saidas» no config.json.", "Copie o exemplo de config.exemplo.json.")
    if f.get("saidas_windows") is None:
        return _item("saidas", "Saídas do config", "aviso", "não deu para listar as saídas de som", "O áudio do Windows não respondeu.", "Rode `som verificar` de novo.")
    faltam = [s["nome"] for s in ss if not any(s["nome"] in n for n in f["saidas_windows"])]
    if faltam:
        return _item("saidas", "Saídas do config", "falha", "não aparecem no Windows: " + ", ".join(anon_nome(n) for n in faltam),
                     "O aparelho está desligado, sem bateria, longe do PC ou desconectado do Bluetooth.",
                     "Ligue o aparelho e conecte em Configurações > Bluetooth e dispositivos (Start-Process ms-settings:bluetooth). "
                     "Com o `som ligar` rodando, ele volta a tocar sozinho quando o Windows o devolver.")
    return _item("saidas", "Saídas do config", "ok", "presentes: " + ", ".join(anon_nome(s["nome"]) for s in ss))
def _ffmpeg(f, c):
    if f.get("ffmpeg"): return _item("ffmpeg", "ffmpeg", "ok", "ffmpeg achado no PATH")
    return _item("ffmpeg", "ffmpeg", "falha", "o ffmpeg não está no PATH", "O ffmpeg (que faz o MP3 para a TV) não foi instalado, ou o terminal foi aberto antes da instalação.",
                 "Instale com `winget install Gyan.FFmpeg` e abra um terminal novo.")
def _svcl(f, c):
    if f.get("svcl"): return _item("svcl", "svcl", "ok", "svcl achado no caminho do config")
    return _item("svcl", "svcl", "falha", "o svcl.exe não está no caminho do config",
                 "O svcl (NirSoft SoundVolumeCommandLine) prende o app de música na origem e devolve o volume da caixinha; falta baixar ou o caminho no config está errado.",
                 "Baixe o SoundVolumeCommandLine da NirSoft, descompacte e ponha o caminho completo do svcl.exe em «svcl» no config.json.")
def _outro_dlna(f, c):
    d = f.get("dlna")
    if d is None:
        return _item("outro_dlna", "Outro servidor de mídia (DLNA)", "aviso", "não deu para procurar servidores de mídia na rede",
                     "A busca na rede (SSDP) não abriu.", "Rode `som verificar` de novo.")
    outros = [x for x in d if not x.get("nosso")]
    if not outros: return _item("outro_dlna", "Outro servidor de mídia (DLNA)", "ok", "nenhum outro servidor de mídia na rede")
    meu = {i.get("ip") for i in f.get("ips") or []}
    desc = "; ".join(f"{anon_nome(x.get('nome') or x.get('servidor') or 'sem nome')} em {mascarar_ip(x.get('ip'))}" +
                     (" (este PC)" if x.get("ip") in meu else "") for x in outros)
    neste = any(x.get("ip") in meu for x in outros)
    return _item("outro_dlna", "Outro servidor de mídia (DLNA)", "falha", f"há outro servidor de mídia na rede: {desc}",
                 "O Roku Media Player lista os servidores da rede e a abertura automática pode entrar no outro em vez do "
                 "«Som do notebook» (a TV fica tocando outra coisa ou nada).",
                 ("Neste PC: desligue o «Streaming de mídia» do Windows (Painel de Controle > Opções de streaming de mídia) ou o "
                  "outro programa de mídia (Plex, Kodi, Jellyfin). " if neste else
                  "Desligue o compartilhamento de mídia do outro aparelho (Plex, Jellyfin, NAS, roteador ou outro PC). ") +
                 "Se não der, depois do `som ligar` confira na TV se ela abriu «Som do notebook» e, se não, use `som tv` ou escolha pelo controle.")
VERIFICACOES = (_interface, _vpn, _perfil, _firewall, _tv, _mic_permissao, _mic, _origem, _origem_sinal, _saidas, _ffmpeg, _svcl, _outro_dlna)
def avaliar(f, c):
    itens = []
    if not c:
        itens.append(_item("config", "Configuração", "falha", "falta o config.json", "A casa ainda não foi configurada neste PC.",
                           "Rode `som configurar` (até 3 perguntas), ou copie config.exemplo.json para config.json e preencha "
                           "(fica só no PC, fora do git)."))
    for v in VERIFICACOES:
        try: itens.append(v(f, c))
        except Exception as e:
            itens.append(_item(v.__name__.strip("_"), v.__name__.strip("_"), "aviso", f"a conferência quebrou ({type(e).__name__})",
                               "Erro no verificar.", "Rode `som verificar` de novo; se repetir, veja docs/PROBLEMAS-COMUNS.md."))
    return itens

# ---------------------------------------------------------------- relatório
MARCA = {"ok": "[ok]   ", "aviso": "[aviso]", "falha": "[FALHA]", "pulado": "[--]   "}
def texto(itens, simuladas=()):
    linhas = ["Uníssono · verificar (só lê: não toca som e não muda nada)"]
    if simuladas: linhas.append("FALHAS SIMULADAS (teste): " + ", ".join(simuladas))
    for i in itens:
        linhas.append(f"{MARCA.get(i['estado'], i['estado'])} {i['titulo']}: {i['detalhe']}")
        if i["estado"] in ("falha", "aviso"):
            if i["causa"]: linhas.append(f"         Causa provável: {i['causa']}")
            if i["acao"]: linhas.append(f"         Próxima ação: {i['acao']}")
    nf = sum(i["estado"] == "falha" for i in itens); na = sum(i["estado"] == "aviso" for i in itens)
    linhas.append("Tudo pronto." if nf == 0 and na == 0 else f"{nf} falha(s), {na} aviso(s).")
    return "\n".join(linhas)
def rodar(c=None, fatos=None, falhas=None, pasta=None, mostrar=True):
    """Devolve (passou, itens, texto, arquivo do relatório)."""
    if c is None:
        try: c = comum.cfg()
        except SystemExit: c = {}
    falhas = falhas_do_ambiente() if falhas is None else list(falhas)
    desconhecidas = [x for x in falhas if x not in FALHAS_SIMULADAS]
    f = coletar(c) if fatos is None else fatos
    f = injetar(f, falhas, c)
    itens = avaliar(f, c)
    segredos = [_tvc(c)["serial"], _tvc(c)["mac"]]
    t = anonimizar(texto(itens, falhas) + (f"\n(falhas simuladas desconhecidas, ignoradas: {', '.join(desconhecidas)})" if desconhecidas else ""), segredos)
    agora = datetime.datetime.now()
    ok = not any(i["estado"] == "falha" for i in itens)
    rel = {"quando": agora.isoformat(timespec="seconds"), "passou": ok, "falhas_simuladas": falhas, "itens": itens, "texto": t}
    pasta = Path(pasta) if pasta else comum.LOG; pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / f"verificar-{agora:%Y%m%d-%H%M%S}.json"
    arq.write_text(anonimizar(json.dumps(rel, ensure_ascii=False, indent=1), segredos), encoding="utf-8")
    if mostrar: print(t + f"\nRelatório: {arq}", flush=True)
    return ok, itens, t, arq
def verificar():
    return rodar()[0]
if __name__ == "__main__":
    sys.exit(0 if verificar() else 1)
