"""A origem: o app de música toca numa saída que ninguém ouve (cabo virtual, ou uma saída muda que a máquina já tem),
e o 'ligar' redistribui. Prender o app nela é perigoso se o 'ligar' morrer: o app fica mudo. Por isso há três
devoluções, além da desinstalação:
  1) o próprio 'ligar' devolve ao sair (finally);
  2) um vigia, processo à parte, devolve se o 'ligar' morrer à força;
  3) todo comando confere: rota presa sem o 'ligar' vivo (reinício do PC, vigia morto) é devolvida na hora.
O app é apontado app por app (svcl /SetAppDefault); o aparelho padrão do Windows nunca é mudado."""
import os, subprocess, sys, time
from . import comum
ROTA = comum.LOG / "rota.json"
def _svcl(c, *args):
    return subprocess.run([c["svcl"], *args], capture_output=True, text=True)
def vivo(pid):
    """Pergunta ao Windows direto (o tasklist responde na língua do sistema e quebrava a leitura)."""
    if not pid: return False
    import ctypes
    k = ctypes.windll.kernel32; k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h: return k.GetLastError() == 5   # acesso negado = existe, de outro usuário
    try:
        cod = ctypes.c_ulong(); k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(cod)); return cod.value == 259   # STILL_ACTIVE
    finally: k.CloseHandle(ctypes.c_void_p(h))
def saida_padrao_nome():
    import soundcard as sc
    return sc.default_speaker().name
def checar_origem(c):
    """A origem tem de existir e não pode ser a saída padrão do Windows (o app tocaria direto e daria eco)."""
    import soundcard as sc
    alto = next((a for a in sc.all_speakers() if c["origem"] in a.name), None)
    if alto is None:
        raise SystemExit(f"a origem '{c['origem']}' não está no Windows: confira com 'verificar' (cabo virtual instalado? dongle conectado?)")
    if alto.name == saida_padrao_nome():
        raise SystemExit("a origem é a saída padrão do Windows: escolha outra (o cabo virtual, ou uma saída que ninguém ouve)")
    return alto
def prender(c, pid):
    """Aponta o app de música para a origem e anota quem é o dono da rota (o 'ligar')."""
    apps = [c["app_musica"]] + list(c.get("apps_extra", []))   # ex.: "msedge.exe" para vídeo do navegador
    for app in apps: _svcl(c, "/SetAppDefault", c["origem_svcl"], "all", app)
    comum.gravar_json(ROTA, {"app": c["app_musica"], "apps": apps, "origem": c["origem_svcl"], "pid": pid, "quando": time.time()})
    print("música presa na origem:", c["origem_svcl"], flush=True)
def devolver(c=None, motivo=""):
    """Devolve o app ao aparelho padrão do Windows e apaga a rota."""
    c = c or comum.cfg()
    r = comum.ler_json(ROTA) or {}   # devolve todo app que o 'ligar' prendeu, não só o de música
    for app in dict.fromkeys([c["app_musica"]] + list(c.get("apps_extra", [])) + list(r.get("apps", []))):
        _svcl(c, "/SetAppDefault", "DefaultRenderDevice", "all", app)
    for a in (ROTA, ROTA.with_suffix(".json.bak")):   # a .bak também: a leitura cai nela e acharia uma rota velha
        try: a.unlink()
        except OSError: pass
    print("app de música devolvido ao aparelho padrão" + (f" ({motivo})" if motivo else ""), flush=True)
def conferir_rota(silencioso=False):
    """Rota presa sem o dono vivo: devolve. Chamado no começo de todo comando."""
    r = comum.ler_json(ROTA)
    if not r: return False
    if vivo(r.get("pid")): return False
    try: c = comum.cfg()
    except SystemExit: return False
    devolver(c, "o 'ligar' não estava mais rodando")
    try:
        from .servidor import aviso; aviso("o app de música estava preso na origem sem o 'ligar': devolvido ao aparelho padrão")
    except Exception: pass
    return True
def iniciar_vigia(pid):
    """Processo à parte que devolve o app se o 'ligar' (pid) morrer, mesmo à força."""
    flags = 0x00000008 | 0x00000200 | 0x08000000   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    env = {**os.environ}
    subprocess.Popen([sys.executable, "-m", "som", "vigia", str(pid)], cwd=str(comum.RAIZ), env=env, creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=open(comum.LOG / "vigia.log", "a"), stderr=subprocess.STDOUT, close_fds=True)
def vigia(pid):
    """Espera o 'ligar' morrer; se a rota ainda for dele, devolve."""
    pid = int(pid)
    while vivo(pid): time.sleep(2)
    r = comum.ler_json(ROTA)
    if r and int(r.get("pid", -1)) == pid:   # um 'ligar' novo pode já ter prendido de novo: aí não mexe
        devolver(motivo="o 'ligar' parou")
        try:
            from .servidor import aviso; aviso("o 'ligar' parou: o app de música voltou ao aparelho padrão")
        except Exception: pass
def app_preso():
    """Para provas: o aparelho onde o Windows diz que o app de música toca agora (pelo svcl, numa lista CSV)."""
    import csv, io, tempfile
    c = comum.cfg(); arq = os.path.join(tempfile.gettempdir(), "unissono-svcl.csv")
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Start-Process -Wait '{c['svcl']}' -ArgumentList '/scomma','{arq}'"], capture_output=True)
    b = open(arq, "rb").read(); t = b.decode("utf-16") if b[:2] in (b"\xff\xfe", b"\xfe\xff") else b.decode("utf-8-sig", "replace")
    app = c["app_musica"].lower().replace(".exe", "")
    # o app tem uma linha por aparelho em que já tocou; só a 'Active' diz onde ele toca agora
    linhas = [r for r in csv.DictReader(io.StringIO(t)) if r.get("Type") == "Application" and r.get("Direction") == "Render"
              and app in (r.get("Process Path", "") + r.get("Name", "")).lower()]
    ativa = [r for r in linhas if r.get("Device State") == "Active"]
    return (ativa or linhas or [{}])[0].get("Device Name")
