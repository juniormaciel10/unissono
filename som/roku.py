"""TV Roku pela rede (ECP, porta 8060): achar pelo serial, ligar, abrir o Roku Media Player e tocar «Som do notebook»."""
import re, socket, time, urllib.request
MSEARCH = b'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: roku:ecp\r\n\r\n'
def achar(serial, tentativas=2):
    """IP da Roku com este serial, ou None. Serial vazio (casa sem TV) nunca acha nada: b"" estaria em qualquer resposta."""
    serial = (serial or "").strip()
    if not serial or serial.startswith("<"): return None
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(3)
    for _ in range(tentativas):
        s.sendto(MSEARCH, ("239.255.255.250", 1900))
        try:
            while True:
                d, a = s.recvfrom(2048)
                if serial.encode() in d: return a[0]
        except socket.timeout:
            pass
    return None
def acordar(mac):
    p = b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    for _ in range(3): s.sendto(p, ("255.255.255.255", 9))
def post(ip, caminho):
    return urllib.request.urlopen(urllib.request.Request(f"http://{ip}:8060{caminho}", data=b"", method="POST"), timeout=8).status
def player(ip):
    x = urllib.request.urlopen(f"http://{ip}:8060/query/media-player", timeout=5).read().decode()
    st = re.search(r'state="(\w+)"', x); pos = re.search(r"<position>(\d+)", x)
    return (st.group(1) if st else "?"), (int(pos.group(1)) / 1000 if pos else None)
def tocar_som_do_notebook(ip):
    """Roku Media Player (2213) só toca o que acha num servidor DLNA: entra em tipo de mídia, servidor e faixa."""
    post(ip, "/keypress/Home"); time.sleep(3)
    post(ip, "/launch/2213"); time.sleep(8)
    for _ in range(3):
        post(ip, "/keypress/Select"); time.sleep(6)
        if player(ip)[0] in ("play", "buffer"): return True
    return player(ip)[0] in ("play", "buffer")
