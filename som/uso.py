"""Uso diário: o 'ligar' em segundo plano (um só por vez), o PC sem dormir enquanto toca, o atalho de um clique
e o 'estado' (está ligado? o que aconteceu desde que ligou?)."""
import ctypes, datetime, glob, json, os, subprocess, sys, time
from . import comum
TRAVA = comum.LOG / "ligar.trava"
_fd = None
def travar():
    """Um 'ligar' só por casa. A trava é do sistema (msvcrt.locking): some sozinha se o processo morrer."""
    global _fd
    import msvcrt
    _fd = open(TRAVA, "a+")
    try: msvcrt.locking(_fd.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        _fd.close(); _fd = None
        r = comum.ler_json(comum.LOG / "rota.json") or {}
        raise SystemExit(f"o Uníssono já está ligado (processo {r.get('pid', '?')}); para parar: som desligar")
def sem_suspensao():
    """Enquanto o 'ligar' roda, o Windows não suspende o PC (a tela pode apagar)."""
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    try: ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    except Exception: pass
def _python(janela):
    """pythonw.exe (sem janela) só para o atalho; o 'ligar' roda no python.exe com CREATE_NO_WINDOW, porque é ele que
    recebe conexões da TV e o firewall pode tratar os dois de jeito diferente (há PCs com o pythonw bloqueado)."""
    p = os.path.join(os.path.dirname(sys.executable), "python.exe" if janela else "pythonw.exe")
    return p if os.path.exists(p) else sys.executable
def iniciar(esperar=40):
    """Liga em segundo plano, sem janela, com o registro em registro/ligar.log. Volta quando a música está presa na
    origem e o servidor no ar (ou avisa se não subiu)."""
    from . import origem
    r = comum.ler_json(origem.ROTA)
    if r and origem.vivo(r.get("pid")):
        print(f"já está ligado (processo {r['pid']})"); return True
    log = open(comum.LOG / "ligar.log", "w", encoding="utf-8")
    flags = 0x00000008 | 0x00000200 | 0x08000000   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    subprocess.Popen([_python(True), "-m", "som", "ligar"], cwd=str(comum.RAIZ), env=env, creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, close_fds=True)
    t = time.time()
    while time.time() - t < esperar:
        time.sleep(1)
        texto = (comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace")
        if "servidor de mídia" in texto and origem.ROTA.exists():
            print("ligado em segundo plano; a TV entra em ~30 s. Registro:", comum.LOG / "ligar.log"); return True
        if "Traceback" in texto or "SystemExit" in texto or "já está ligado" in texto:
            break
    print("o 'ligar' não subiu; veja o registro:", comum.LOG / "ligar.log")
    print("\n".join((comum.LOG / "ligar.log").read_text(encoding="utf-8", errors="replace").splitlines()[-8:]))
    return False
def atalho(pasta=None):
    """Cria na Área de Trabalho «Uníssono» (liga) e «Uníssono - desligar», sem janela de console."""
    pasta = pasta or os.path.join(os.environ["USERPROFILE"], "Desktop")
    py = _python(False); feitos = []
    for nome, arg in (("Uníssono", "iniciar"), ("Uníssono - desligar", "desligar")):
        lnk = os.path.join(pasta, nome + ".lnk")
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); $s.TargetPath=$env:ALVO; "
              "$s.Arguments=$env:ARGS; $s.WorkingDirectory=$env:PASTA; $s.WindowStyle=7; $s.Save()")
        env = {**os.environ, "LNK": lnk, "ALVO": py, "ARGS": f"-m som {arg}", "PASTA": str(comum.RAIZ)}
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, check=True, capture_output=True)
        feitos.append(lnk)
    for f in feitos: print("atalho:", f)
    return feitos
def estado():
    """Está ligado? Desde quando, a TV, a última conferência e os avisos desde que ligou (com o que fazer)."""
    from . import origem
    r = comum.ler_json(origem.ROTA); vivo = bool(r and origem.vivo(r.get("pid")))
    desde = r.get("quando") if r else None
    print("Uníssono:", "LIGADO" if vivo else "desligado",
          f"desde {datetime.datetime.fromtimestamp(desde):%d/%m %H:%M}" if vivo and desde else "")
    try: c = comum.cfg()
    except SystemExit as e: print(e); return vivo
    if c.get("tv_ip"): print("TV (última vista):", c["tv_ip"])
    confs = sorted(glob.glob(str(comum.LOG / "conferir-*.json")))
    if confs:
        d = comum.ler_json(confs[-1]) or {}
        dif = ", ".join(f"{k} " + ("sem medida" if v is None else f"{v * 1000:+.0f} ms") for k, v in (d.get("diferenca_para_TV_s") or {}).items() if k != "TV")
        print(f"última conferência: {d.get('quando', '?')} {'PASSOU' if d.get('passou') else 'NÃO PASSOU'} ({dif})")
    avisos = []
    try:
        for l in (comum.LOG / "avisos.jsonl").read_text(encoding="utf-8").splitlines():
            try: a = json.loads(l)
            except ValueError: continue
            q = datetime.datetime.fromisoformat(a["quando"]).timestamp()
            if desde is None or q >= desde - 1: avisos.append(a)
    except OSError: pass
    if avisos:
        print(f"avisos desde que ligou ({len(avisos)}):")
        for a in avisos[-15:]: print(f"  {a['quando'][11:]}  {a['aviso']}")
        if any(p in a["aviso"] for a in avisos for p in ("reancorado", "reconectou", "voltou")):
            print("sugestão: rode 'som conferir completa' (mede cada saída; se passar de 20 ms, 'som calibrar')")
    else: print("nenhum aviso desde que ligou")
    return vivo
