"""O laço principal: captura o som de origem (um aparelho que ninguém ouve), manda MP3 ao vivo para a TV
(pelo servidor DLNA) e toca nas saídas locais com o atraso da TV mais o ajuste de cada uma, com equalização."""
import collections, os, socket, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np, soundcard as sc
from . import acesso, comum, dlna
from .eq import EQ
clientes, trava = [], threading.Lock()
tv_tocou = [False]   # alguma conexão da TV já durou 20 s (tocou de verdade): a próxima é reconexão
def meu_ip(destino=None):
    """O IP deste PC na interface que leva à TV (a última vista); sem TV conhecida, a da rota padrão."""
    k = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: k.connect((destino or "8.8.8.8", 80)); return k.getsockname()[0]
    finally: k.close()
class Servir(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_HEAD(self):
        if not acesso.permitido(self.client_address[0]): return self.send_error(403)
        self.send_response(200); self.send_header("Content-Type", "audio/mpeg"); self.end_headers()
    def do_GET(self):
        if not acesso.permitido(self.client_address[0]): return self.send_error(403)
        if not self.path.startswith("/som.mp3"): return self.send_error(404)
        self.send_response(200); self.send_header("Content-Type", "audio/mpeg"); self.send_header("Cache-Control", "no-cache")
        self.send_header("transferMode.dlna.org", "Streaming")
        self.send_header("contentFeatures.dlna.org", "DLNA.ORG_PN=MP3;DLNA.ORG_OP=00;DLNA.ORG_FLAGS=01700000000000000000000000000000")
        self.end_headers(); fila = []
        local = self.client_address[0] in acesso.ips_locais()   # o próprio PC (teste, verificar) não conta como TV
        with trava: clientes.append(fila)
        inicio = time.monotonic()
        # Ao abrir, a Roku faz duas ou três conexões curtas antes de tocar: só é «reconectou» depois de ter tocado.
        if not local:   # prova de que a TV pede o som DESTE PC (e não de outro servidor da rede): o 'tv' confere
            try: comum.gravar_json(TV_PEDIU, {"quando": time.time(), "ip": self.client_address[0]})
            except OSError: pass
        if local: print("este PC pediu o som", flush=True)
        elif not tv_tocou[0]: print("TV conectou ao som", flush=True)
        else: aviso("a TV reconectou ao som: o atraso dela pode ter mudado; confira com 'som conferir completa'")
        try:
            while True:
                if fila:
                    with trava: dados = b"".join(fila); fila.clear()
                    self.wfile.write(dados)
                    if not local and not tv_tocou[0] and time.monotonic() - inicio > 20: tv_tocou[0] = True
                else: time.sleep(0.02)
        except Exception: pass
        finally:
            with trava:
                if fila in clientes: clientes.remove(fila)
def deriva(c):
    """A TV toca as amostras num ritmo um pouco diferente do da origem: o atraso dela cresce (ou cai) em linha reta.
    As saídas locais acompanham: ppm medido pelo calibrar, contado desde a última calibração (ref_t)."""
    return c.get("deriva_tv_ppm", 0.0) * 1e-6 * (time.time() - c.get("ref_t", time.time()))
def _ajustes():
    c = comum.cfg(); dv = deriva(c)
    return c["atraso_base"], {s["nome"]: s.get("extra", 0.0) + dv for s in c["saidas"]}
def aviso(msg):
    """Evento que o usuário deve saber (saída caiu ou voltou): vai ao log e a registro/avisos.jsonl."""
    import datetime, json
    agora = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"{agora} AVISO {msg}", flush=True)
    try:
        with open(comum.LOG / "avisos.jsonl", "a", encoding="utf-8") as a: a.write(json.dumps({"quando": agora, "aviso": msg}, ensure_ascii=False) + "\n")
    except OSError: pass
TV_PEDIU = comum.LOG / "tv-pediu.json"   # último pedido do som feito pela TV
BIPES = comum.LOG / "bipes.json"   # plano de bipes da calibração; some quando ela termina
DUCK = 10 ** (-10 / 20)   # quanto a música abaixa enquanto os bipes tocam
FOLGA = 0.03              # s: erro de hora tolerado numa saída local antes de corrigir (para cada lado). 3 ms dava estalos: a leitura da fila do aparelho varia mais que isso e cada correção pulava amostras
class Relogio:
    """Linha do tempo da origem por contagem de amostras, sem deixar a captura perder o ritmo.
    Nos primeiros 10 s, ancora no pedaço que chegou mais cedo. Depois, quando o 'ligar' atrasa a leitura e o
    Windows descarta amostras («data discontinuity»), a contagem fica para trás do relógio de vez. Antes, o buraco só
    era tratado acima de ~1,3 s; abaixo disso, o som da TV chegava mais devagar que o tempo real, o buffer dela
    esvaziava e ela recarregava, saltando 0,3-0,4 s, enquanto as locais não saltavam (eco). Agora: se o MENOR
    atraso da captura na última 'janela' passa de 'minimo', faltam amostras de verdade (o tremor da leitura não
    sustenta um mínimo alto), e o buraco é preenchido com silêncio do mesmo tamanho: a TV e as locais recebem o som
    no ritmo do relógio, e ninguém sai do lugar."""
    def __init__(self, R, janela=1.0, minimo=0.015, ancora_s=10.0):
        self.R, self.janela, self.minimo, self.ancora_s = R, janela, minimo, ancora_s
        self.t0 = self.ini = None; self.k = 0; self.hist = collections.deque(); self.preenchido = 0
    def passo(self, agora, n):
        """Chamado a cada pedaço de n amostras que chega. Devolve (ts do pedaço, amostras de silêncio a pôr antes dele)."""
        buraco = 0
        if self.t0 is None: self.t0 = self.ini = agora
        elif agora - self.ini < self.ancora_s: self.t0 = min(self.t0, agora - self.k / self.R)
        else:
            self.hist.append((agora, agora - (self.t0 + self.k / self.R)))   # mesma conta da âncora (início do pedaço)
            while agora - self.hist[0][0] > self.janela: self.hist.popleft()
            if len(self.hist) * n / self.R >= 0.8 * self.janela:
                m = min(a for _, a in self.hist)
                if m > self.minimo:
                    buraco = int(round(m * self.R)); self.k += buraco; self.preenchido += buraco; self.hist.clear()
        ts = self.t0 + self.k / self.R; self.k += n
        return ts, buraco
class Bipes:
    """Soma o bipe de uma saída ao som dela, depois da EQ, no instante do plano (linha do tempo da origem). Relê o
    plano quando o arquivo muda; sem arquivo, não soma nada. Uma por thread (TV e cada saída local)."""
    def __init__(self): self.mt, self.ev, self.nivel, self.niveis, self.t = None, [], 0.2, {}, 0.0
    def _ler(self):
        agora = time.monotonic()
        if agora - self.t < 0.25: return
        self.t = agora
        try: mt = os.path.getmtime(BIPES)
        except OSError: self.mt, self.ev = None, []; return
        if mt != self.mt:
            self.mt = mt; d = comum.ler_json(BIPES, {}) or {}
            self.ev, self.nivel, self.niveis = d.get("eventos", []), float(d.get("nivel", 0.2)), d.get("niveis", {})
    def somar(self, saida, t_ini, y, R):
        self._ler()
        ts = [e["t"] for e in self.ev]
        if not ts or t_ini > max(ts) + 0.5 or t_ini + len(y) / R < min(ts) - 0.3: return y
        # Enquanto os bipes tocam (~10 s), a música de TODAS as saídas abaixa 10 dB (na mesma linha do tempo, então
        # junto na sala): com duas caixinhas perto do microfone, o bipe da TV ficava abaixo de 17 dB e a referência
        # caía. Ninguém fica mudo.
        y = y * np.float32(DUCK)
        from .bipes import som_do_bloco
        b = som_do_bloco(self.ev, saida, t_ini, len(y), R, float(self.niveis.get(saida, self.nivel)))[:, None]
        # Música alta + bipe passava de 1 e era cortada seco: o bipe da TV saía deformado e as rodadas não batiam.
        # Nesse bloco, a música abaixa o necessário para o bipe caber inteiro, sem corte.
        pb, py = float(np.abs(b).max()), float(np.abs(y).max()) if len(y) else 0.0
        if pb > 0 and py + pb > 0.98: y = y * np.float32(max(0.0, 0.98 - pb) / max(py, 1e-9))
        return np.clip(y + b, -1, 1).astype(np.float32)
def tocar_saida(nome, f, estado, R, alto_falantes=None, ajustes=_ajustes, ao_voltar=None, eq=None):
    """Toca uma saída local no atraso certo. Se o aparelho cai (Bluetooth que desliga, cabo tirado), avisa, joga fora o
    som que chegaria a ele (a linha do tempo continua) e reabre sozinho quando o Windows o devolver, sem reiniciar o
    'ligar': o atraso salvo continua valendo (numa prova, a caixinha reconectada caiu a 5 ms do lugar com o 'extra' salvo)."""
    alto_falantes = alto_falantes or sc.all_speakers
    eq = eq or EQ(comum.EQ, nome, R); caiu = False; bp = Bipes()
    while True:
        try: cx = next((a for a in alto_falantes() if nome in a.name), None)
        except Exception: cx = None
        if cx is None:
            f.clear(); time.sleep(1); continue
        try:
            f.clear(); eq.cauda = None; eq.g = 1.0
            with cx.player(samplerate=R, channels=2, blocksize=1024) as pl:
                print("saída:", cx.name, flush=True)
                if caiu:
                    caiu = False; aviso(f"saída {nome} voltou")
                    if ao_voltar:
                        try: ao_voltar(nome)
                        except (Exception, SystemExit) as e: print("ao voltar:", e, flush=True)
                while True:
                    if not f: time.sleep(0.005); continue
                    if time.monotonic() - estado["t"] > 2:
                        try: estado["base"], estado["extra"] = ajustes()
                        except (Exception, SystemExit): pass   # sem casa.json legível, segue com os últimos ajustes
                        estado["t"] = time.monotonic()
                    t, d = f[0]; alvo = t + estado["base"] + estado["extra"].get(nome, 0.0)
                    # Quando este pedaço vai soar de verdade: agora + o que já está na fila do aparelho. Sem contar a fila,
                    # um 'extra' maior era engolido por ela (as saídas ficavam presas 26-33 ms adiantadas).
                    soa = time.monotonic() + pl.currentpadding / R
                    if soa < alvo - 0.02: time.sleep(min(0.01, alvo - soa - 0.02)); continue
                    f.popleft()
                    erro = soa - alvo   # > 0: atrasado; < 0: adiantado
                    if erro > 0.03: continue   # muito atrasado: descarta o pedaço inteiro
                    y = bp.somar(nome, t, eq.aplicar(d), R)
                    # Correção simétrica, à amostra: antes o adiantado virava silêncio já a 1 ms, mas o atrasado só era
                    # corrigido a 30 ms, então cada saída escorregava para trás até 30 ms e voltava num salto. Com FOLGA igual ao limite
                    # de descarte (30 ms), na prática o atrasado acima de 30 ms é descartado inteiro e o adiantado ganha silêncio.
                    if erro > FOLGA: y = y[int((erro - FOLGA / 2) * R):]   # atrasado: pula as amostras que sobram
                    elif -erro > FOLGA: pl.play(np.zeros((int((-erro - FOLGA / 2) * R), 2), np.float32))   # adiantado: silêncio
                    if len(y): pl.play(y)
        except (Exception, SystemExit) as e:
            if not caiu: caiu = True; aviso(f"saída {nome} caiu ({type(e).__name__}: {e}); reabre sozinha quando o Windows a devolver")
            f.clear(); time.sleep(2)
def rodar():
    c = comum.cfg(); ip = meu_ip(c.get("tv_ip")); R = comum.TAXA
    saidas = [s["nome"] for s in c["saidas"]]; filas = {n: collections.deque() for n in saidas}
    estado = {"base": c["atraso_base"], "extra": {}, "t": 0}
    tem_tv = comum.tv(c)["tipo"] != "nenhuma"   # sem TV, nada de MP3: o ffmpeg sem ninguém ouvindo caiu e levou o 'ligar'
    def capturar():
        if tem_tv:
            ff = subprocess.Popen([comum.ffmpeg(), "-loglevel", "error", "-f", "s16le", "-ar", str(R), "-ac", "2", "-i", "pipe:0",
                                   "-codec:a", "libmp3lame", "-b:a", "192k", "-f", "mp3", "pipe:1"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=0x08000000)
            def saida():
                while True:
                    p = ff.stdout.read(4096)
                    if not p: break
                    with trava:
                        for q in list(clientes): q.append(p)
            threading.Thread(target=saida, daemon=True).start()
        alto = next(a for a in sc.all_speakers() if c["origem"] in a.name)
        def silencio():
            # O loopback do Windows para de entregar amostras quando nada toca (o intervalo entre músicas).
            # Tocando silêncio sem parar na origem, a captura nunca para e a TV e as saídas locais não se desalinham.
            with alto.player(samplerate=R, channels=2, blocksize=1024) as pl:
                z = np.zeros((R // 50, 2), dtype=np.float32)
                while True: pl.play(z)
        threading.Thread(target=silencio, daemon=True).start()
        mic = sc.get_microphone(id=str(alto.name), include_loopback=True); eqtv = EQ(comum.EQ, "TV", R)
        print("origem:", alto.name, flush=True)
        paraTV = collections.deque(); bptv = Bipes()
        def codificar():
            try:
                while True:
                    if not paraTV: time.sleep(0.005); continue
                    t_d, d = paraTV.popleft()
                    ff.stdin.write((np.clip(bptv.somar("TV", t_d, eqtv.aplicar(d), R), -1, 1) * 32767).astype("<i2").tobytes())
            except (Exception, SystemExit) as e:   # o codificador da TV caiu: as locais seguem tocando
                aviso(f"o som da TV parou ({type(e).__name__}: {e}); as outras saídas seguem. Religue para a TV voltar")
                tv_viva[0] = False; paraTV.clear()
        tv_viva = [tem_tv]
        if tem_tv: threading.Thread(target=codificar, daemon=True).start()
        # Relógio por contagem de amostras (não pela hora da captura): a TV toca as amostras no ritmo dela,
        # então as saídas locais seguem a mesma linha do tempo, mesmo com falhas ou ritmo diferente da origem.
        rel = Relogio(R); ultimo_aviso = 0.0
        with mic.recorder(samplerate=R, channels=2, blocksize=4800) as rec:
            while True:
                d = rec.record(numframes=R // 50)
                ts, buraco = rel.passo(time.monotonic(), len(d))
                if buraco:   # amostras perdidas: silêncio do mesmo tamanho, no lugar delas
                    z = np.zeros((buraco, d.shape[1]), np.float32); tz = ts - buraco / R
                    for f in filas.values(): f.append((tz, z))
                    if tv_viva[0]: paraTV.append((tz, z))
                    print(time.strftime("%H:%M:%S"), f"captura perdeu {1000 * buraco / R:.0f} ms: preenchido com silêncio", flush=True)
                    if buraco / R > 0.3 and time.monotonic() - ultimo_aviso > 600:
                        ultimo_aviso = time.monotonic(); aviso(f"a origem perdeu {buraco / R:.2f} s de som (preenchido com silêncio)")
                for f in filas.values(): f.append((ts, d))
                if tv_viva[0]: paraTV.append((ts, d))
    def ao_voltar(nome):   # o Windows costuma devolver a Bluetooth com o volume baixo (visto: 100% -> 67%)
        s = next((s for s in comum.cfg()["saidas"] if s["nome"] == nome), {})
        if s.get("svcl_id"):
            subprocess.run([c["svcl"], "/SetVolume", s["svcl_id"], str(s.get("volume_windows", 100))])
            print("volume do Windows de", nome, "->", s.get("volume_windows", 100), flush=True)
    def tocar(nome):
        tocar_saida(nome, filas[nome], estado, R, ao_voltar=ao_voltar)
    url = f"http://{ip}:{c['porta_som']}/som.mp3"
    # Só na interface da TV (não em todas), e só atendendo a TV e este PC (acesso.permitido).
    threading.Thread(target=ThreadingHTTPServer((ip, c["porta_som"]), Servir).serve_forever, daemon=True).start()
    print("servidor de mídia:", dlna.iniciar(ip, c["porta_dlna"], url), flush=True)
    threading.Thread(target=capturar, daemon=True).start()
    for n in saidas: threading.Thread(target=tocar, args=(n,), daemon=True).start()
    while True:   # 'desligar' pede para parar por um arquivo: assim o 'ligar' sai pelo caminho limpo e devolve o app
        time.sleep(1)
        if comum.PARAR.exists():
            try: comum.PARAR.unlink()
            except OSError: pass
            print("pedido de parar recebido", flush=True); return
