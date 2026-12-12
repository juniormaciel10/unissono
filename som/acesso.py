"""Quem pode falar com os servidores do 'ligar' (o som ao vivo e o DLNA): só o próprio PC e a TV da casa.
A TV é reconhecida pelo serial (a Roku diz o dela em /query/device-info), então troca de IP não a tranca de fora.
Qualquer outro aparelho da rede é recusado (403), com um aviso só uma vez por endereço."""
import socket, threading, time, urllib.request
_cache, _trava, _avisados = {}, threading.Lock(), set()
def ips_locais():
    ips = {"127.0.0.1"}
    try: ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError: pass
    return ips
def _e_a_tv(ip, serial):
    if not serial: return False
    try:
        x = urllib.request.urlopen(f"http://{ip}:8060/query/device-info", timeout=2).read().decode("utf-8", "ignore")
        return f"<serial-number>{serial}</serial-number>" in x
    except Exception:
        return False
def permitido(ip, serial=None, ler_serial=None):
    """True para o próprio PC e para a TV da casa. 'ler_serial' (para testes) devolve o serial da TV."""
    if ip in ips_locais(): return True
    agora = time.time()
    with _trava:
        v = _cache.get(ip)
        if v and agora < v[1]: return v[0]
    if serial is None:
        from . import comum
        try: serial = comum.tv(comum.cfg())["serial"]
        except (Exception, SystemExit): serial = ""
    ok = (ler_serial(ip) == serial) if ler_serial else _e_a_tv(ip, serial)
    with _trava: _cache[ip] = (ok, agora + (3600 if ok else 60))
    if not ok and ip not in _avisados:
        _avisados.add(ip)
        try:
            from .servidor import aviso; aviso(f"aparelho {ip} pediu o som e foi recusado (só a TV da casa e este PC podem)")
        except Exception: pass
    return ok
