"""Uso (na pasta do projeto, com o .venv; depois do instalar.ps1, também `unissono <comando>`):
  python -m som configurar [--simular] [--forcar]   até 3 perguntas; grava casa.json e eq.json (nunca troca um casa.json sem --forcar)
  python -m som ligar      servidor + TV no «Som do notebook» (fica rodando; Ctrl+C para)
  python -m som iniciar    o mesmo, em segundo plano e sem janela (é o que o atalho faz)
  python -m som estado     está ligado? desde quando, última conferência e avisos (com o que fazer)
  python -m som atalho     cria na Área de Trabalho «Uníssono» (liga) e «Uníssono - desligar»
  python -m som calibrar [bipes|rapida|completa|arquivo <f>]   sincroniza pelo microfone (com o 'ligar' rodando):
                           bipes = experimental: cada saída bipa por cima da música, ~10 s, ninguém fica mudo (cai para a rápida no que falhar);
                           rapida = uma passada calando um de cada vez, ~31 s; arquivo = gravação do celular feita durante 'som bipes'
  python -m som bipes      só toca os bipes (para o celular gravar; depois 'som calibrar arquivo <gravação>')
  python -m som conferir [bipes]   teste de volta sem aplicar nada (sai 0 se tudo a até 20 ms): calando um de cada
                           vez (~2 min); bipes = experimental, ~11 s, ninguém fica mudo
  python -m som medir      um atraso medido pelo microfone
  python -m som tv         só reabre o «Som do notebook» na TV
  python -m som gravar [min]          grava a origem (para conferir com o celular)
  python -m som comparar <audio>      atraso trecho a trecho da gravação do celular
  python -m som desligar              para tudo, tira os mudos e devolve o app de música ao padrão
  python -m som vigia <pid>           (interno) devolve o app de música se o 'ligar' morrer
  python -m som tipos                 lista os tipos de equalização do canal geral
  python -m som tipo <nome>           põe o tipo no canal geral (vale na hora)
  python -m som live <canal-kick>     som da live que a TV passa no app Kick, na caixinha e no notebook (fica rodando)
  python -m som live parar           para só a live
  python -m som alinhar               acerta a live com a TV pelo microfone
  python -m som verificar             confere se o PC está pronto (só lê: não toca som nem muda nada)
  python -m som provar [saída|tudo]   relatório anônimo (Windows, Python, verificar, últimos conferir) em registro/provar-<data>.json"""
import subprocess, sys, threading, time
from . import comum, roku
def tv():
    c = comum.cfg(); t = comum.tv(c)
    if t["tipo"] != "roku" or not t["serial"] or t["serial"].startswith("<"):   # sem serial, nunca "qualquer Roku da rede"
        return print(f"sem TV Roku no casa.json (tv.tipo {t['tipo']!r}, serial vazio): nada a abrir")
    ip = roku.achar(t["serial"])
    if not ip:
        if t["mac"]: roku.acordar(t["mac"]); time.sleep(20); ip = roku.achar(t["serial"])
        if ip: roku.post(ip, "/keypress/PowerOn"); time.sleep(8)
    if not ip: return print("TV Roku não achada na rede")
    try:   # a interface do servidor e a lista de quem pode pedir o som partem daqui
        c = comum.cfg()
        if c.get("tv_ip") != ip: c["tv_ip"] = ip; comum.salvar(c)
    except (Exception, SystemExit): pass
    # «Tocando» = a Roku diz que toca E pediu o som deste PC depois que mandamos (outro servidor DLNA na rede não engana).
    from .servidor import TV_PEDIU
    inicio = time.time(); diz = roku.tocar_som_do_notebook(ip); pediu = False
    for _ in range(10):
        pediu = (comum.ler_json(TV_PEDIU) or {}).get("quando", 0) >= inicio - 1
        if pediu or not diz: break
        time.sleep(1)
    if diz and pediu: print("Roku", ip, "tocando"); return True
    print("Roku", ip, "NÃO tocou" + (" (a TV toca, mas não pediu o som deste PC: outro servidor?)" if diz else " (ver a tela da TV)"))
    return False
def matar(padrao):
    """Para os processos cuja linha de comando casa com o padrão (menos este e o PowerShell que procura)."""
    import os
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match '" + padrao + "' -and $_.ProcessId -ne "
          + str(os.getpid()) + " -and $_.Name -ne 'powershell.exe' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; $_.Name + ' ' + $_.ProcessId }")
    return " ".join(subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.split())
cmd = sys.argv[1] if len(sys.argv) > 1 else "ligar"
from . import origem
if cmd not in ("ligar", "vigia"): origem.conferir_rota()   # rota presa sem o 'ligar' vivo (PC reiniciado, vigia morto): devolve
if cmd == "ligar":
    import os
    from . import servidor, uso
    uso.travar(); uso.sem_suspensao()   # um 'ligar' só por casa; o PC não dorme enquanto toca
    c0 = comum.cfg(); c0["historico_tv"] = []; c0["hist_ancora"] = []; c0["deriva_tv_ppm"] = 0.0; comum.salvar(c0)   # reiniciar muda o atraso da TV: histórico novo
    import signal
    def _parar(*_): raise KeyboardInterrupt   # Ctrl+Break e fechar o console também passam pelo finally
    for sig in ("SIGBREAK", "SIGTERM"):
        if hasattr(signal, sig): signal.signal(getattr(signal, sig), _parar)
    try: comum.PARAR.unlink()   # pedido velho de parar não vale para este
    except OSError: pass
    origem.checar_origem(c0); origem.prender(c0, os.getpid()); origem.iniciar_vigia(os.getpid())
    try:
        from . import checagem
        threading.Thread(target=checagem.rodar, args=(tv, time.monotonic()), daemon=True).start(); servidor.rodar()
    finally:
        origem.devolver(motivo="o 'ligar' parou")
elif cmd == "iniciar":
    from .uso import iniciar; sys.exit(0 if iniciar() else 1)
elif cmd == "estado":
    from .uso import estado; estado()
elif cmd == "atalho":
    from .uso import atalho; atalho()
elif cmd == "bipes":
    from .calibrar_bipes import tocar, _limpar, _duracao
    c = comum.cfg(); tocar(c); time.sleep(_duracao(c, 1 + len(c["saidas"]))); _limpar()
    print("bipes tocados; plano em registro/bipes-ultimo.json. Agora: som calibrar arquivo <gravação do celular>")
elif cmd == "vigia":
    origem.vigia(sys.argv[2])
elif cmd == "calibrar":
    modo = sys.argv[2] if len(sys.argv) > 2 else "completa"
    if modo == "bipes":
        from .calibrar_bipes import calibrar as cb; cb()
    elif modo == "arquivo":
        if len(sys.argv) < 4: sys.exit("diga o arquivo: som calibrar arquivo <gravação do celular>")
        from .calibrar_bipes import calibrar_arquivo; calibrar_arquivo(sys.argv[3])
    else:
        from .calibrar import calibrar
        if modo == "rapida": calibrar(rapida=True)   # o piso: uma passada, ~31 s
        else: calibrar(); calibrar()
elif cmd == "conferir":
    from .conferir import conferir
    sys.exit(0 if conferir("bipes" if len(sys.argv) > 2 and sys.argv[2] == "bipes" else "completa") else 1)
elif cmd == "verificar":
    from .verificar import verificar; sys.exit(0 if verificar() else 1)
elif cmd == "configurar":
    from .configurar import principal; sys.exit(principal(sys.argv[2:]))
elif cmd == "provar":
    from .provar import principal; sys.exit(principal(sys.argv[2:]))
elif cmd == "medir":
    from .medir import medir; print(medir())
elif cmd == "tv":
    tv()
elif cmd == "gravar":
    from .celular import gravar; gravar(int(sys.argv[2]) if len(sys.argv) > 2 else 10)
elif cmd == "comparar":
    from .celular import comparar; comparar(sys.argv[2])
elif cmd in ("tipos", "tipo"):
    import json
    tipos = json.loads((comum.RAIZ / "eq-tipos.json").read_text(encoding="utf-8")); tipos.pop("_como", None)
    loc = comum.RAIZ / "eq-tipos.local.json"   # perfis desta casa (só no PC)
    if loc.exists(): tipos.update(json.loads(loc.read_text(encoding="utf-8")))
    if cmd == "tipos" or len(sys.argv) < 3:
        atual = json.loads(comum.EQ.read_text(encoding="utf-8")).get("Todas", {}).get("tipo", "?")
        for k, v in tipos.items(): print(("* " if k == atual else "  ") + f"{k:11s} {v['descricao']}")
    else:
        nome = sys.argv[2]
        if nome not in tipos: sys.exit(f"tipo desconhecido: {nome} (veja: python -m som tipos)")
        e = json.loads(comum.EQ.read_text(encoding="utf-8"))
        e["Todas"] = {"tipo": nome, "ganho_db": tipos[nome]["ganho_db"], "filtros": tipos[nome]["filtros"], "_nota": tipos[nome]["descricao"]}
        for ap, v in tipos[nome].get("aparelhos", {}).items():   # perfil completo: também a equalização de cada aparelho
            e.setdefault(ap, {}).update(v)
        comum.gravar_json(comum.EQ, e); print("canal geral:", nome, "-", tipos[nome]["descricao"])
elif cmd == "live" and len(sys.argv) > 2 and sys.argv[2] == "parar":
    print("parados:", matar(r"-m som live (?!parar)|live-video\.net") or "nada rodando", "(o 'ligar' segue)")
elif cmd == "live":
    from .live import tocar
    canal = sys.argv[2] if len(sys.argv) > 2 else comum.cfg().get("live_canal")
    if not canal: sys.exit("diga o canal: som live <canal>")
    tocar(canal)
elif cmd == "alinhar":
    from .live import alinhar; alinhar()
elif cmd == "desligar":
    import json
    e = json.loads(comum.EQ.read_text(encoding="utf-8"))
    for v in e.values():
        if isinstance(v, dict): v["mudo"] = False
    comum.gravar_json(comum.EQ, e); comum.definir_mudos([])
    r = comum.ler_json(origem.ROTA)
    if r and origem.vivo(r.get("pid")):   # primeiro, pede com jeito: o 'ligar' sai sozinho e devolve o app
        comum.PARAR.write_text("1")
        for _ in range(16):
            time.sleep(0.5)
            if not origem.vivo(r.get("pid")): print("o 'ligar' parou sozinho"); break
    print("parados:", matar(r"-m som (ligar|calibrar|live)|live-video\.net") or "nada rodando")
    origem.devolver(motivo="desligado")
else:
    print(__doc__)
