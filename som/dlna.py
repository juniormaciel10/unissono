"""Servidor de mídia UPnP/DLNA mínimo: um item, «Som do notebook», apontando para o MP3 ao vivo."""
import socket, threading, time, uuid
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from . import acesso
UDN = "uuid:" + str(uuid.uuid5(uuid.NAMESPACE_DNS, "som-do-notebook"))
TIPOS = ["upnp:rootdevice", UDN, "urn:schemas-upnp-org:device:MediaServer:1",
         "urn:schemas-upnp-org:service:ContentDirectory:1", "urn:schemas-upnp-org:service:ConnectionManager:1"]
NS = 'xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/"'
SCPD = '<?xml version="1.0"?><scpd xmlns="urn:schemas-upnp-org:service-1-0"><specVersion><major>1</major><minor>0</minor></specVersion><actionList/><serviceStateTable/></scpd>'
def _usn(t): return UDN if t == UDN else f"{UDN}::{t}"
def _env(acao, svc, corpo):
    return (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{acao}Response xmlns:u="urn:schemas-upnp-org:service:{svc}:1">{corpo}</u:{acao}Response></s:Body></s:Envelope>').encode()
def iniciar(ip, porta, url_som):
    loc = f"http://{ip}:{porta}/desc.xml"
    desc = (f'<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><specVersion><major>1</major><minor>0</minor></specVersion>'
            f'<device><deviceType>urn:schemas-upnp-org:device:MediaServer:1</deviceType><friendlyName>Notebook</friendlyName>'
            f'<manufacturer>som-sincronizado</manufacturer><modelName>Som do notebook</modelName><UDN>{UDN}</UDN><serviceList>'
            f'<service><serviceType>urn:schemas-upnp-org:service:ContentDirectory:1</serviceType><serviceId>urn:upnp-org:serviceId:ContentDirectory</serviceId>'
            f'<SCPDURL>/cd.xml</SCPDURL><controlURL>/cd</controlURL><eventSubURL>/ev</eventSubURL></service>'
            f'<service><serviceType>urn:schemas-upnp-org:service:ConnectionManager:1</serviceType><serviceId>urn:upnp-org:serviceId:ConnectionManager</serviceId>'
            f'<SCPDURL>/cm.xml</SCPDURL><controlURL>/cm</controlURL><eventSubURL>/ev</eventSubURL></service></serviceList></device></root>').encode()
    item = (f'<item id="1" parentID="0" restricted="1"><dc:title>Som do notebook</dc:title><upnp:class>object.item.audioItem.musicTrack</upnp:class>'
            f'<res protocolInfo="http-get:*:audio/mpeg:DLNA.ORG_PN=MP3;DLNA.ORG_OP=00;DLNA.ORG_FLAGS=01700000000000000000000000000000">{url_som}</res></item>')
    raiz = '<container id="0" parentID="-1" restricted="1" childCount="1"><dc:title>Notebook</dc:title><upnp:class>object.container.storageFolder</upnp:class></container>'
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _m(self, b):
            self.send_response(200); self.send_header("Content-Type", 'text/xml; charset="utf-8"'); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if not acesso.permitido(self.client_address[0]): return self.send_error(403)
            if self.path.startswith("/desc"): self._m(desc)
            elif self.path.endswith(".xml"): self._m(SCPD.encode())
            else: self.send_error(404)
        def do_SUBSCRIBE(self):
            if not acesso.permitido(self.client_address[0]): return self.send_error(403)
            self.send_response(200); self.send_header("SID", "uuid:1"); self.send_header("TIMEOUT", "Second-1800"); self.end_headers()
        def do_POST(self):
            if not acesso.permitido(self.client_address[0]): return self.send_error(403)
            corpo = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8", "ignore")
            acao = self.headers.get("SOAPACTION", "").strip('"').split("#")[-1]
            if self.path == "/cm":
                return self._m(_env(acao, "ConnectionManager", "<Source>http-get:*:audio/mpeg:*</Source><Sink></Sink>" if acao == "GetProtocolInfo" else ""))
            if acao == "Browse":
                oid = corpo.split("<ObjectID>")[1].split("</ObjectID>")[0] if "<ObjectID>" in corpo else "0"
                didl = (raiz if oid == "0" else item) if "BrowseMetadata" in corpo else (item if oid == "0" else "")
                n = 1 if didl else 0
                return self._m(_env(acao, "ContentDirectory", f"<Result>{escape(f'<DIDL-Lite {NS}>{didl}</DIDL-Lite>')}</Result>"
                                    f"<NumberReturned>{n}</NumberReturned><TotalMatches>{n}</TotalMatches><UpdateID>1</UpdateID>"))
            extra = {"GetSystemUpdateID": "<Id>1</Id>", "GetSortCapabilities": "<SortCaps></SortCaps>", "GetSearchCapabilities": "<SearchCaps></SearchCaps>"}
            self._m(_env(acao, "ContentDirectory", extra.get(acao, "")))
    def ssdp():
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); sk.bind(("", 1900))
        sk.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton("239.255.255.250") + socket.inet_aton(ip))
        while True:
            d, a = sk.recvfrom(2048); t = d.decode("utf-8", "ignore")
            if not t.startswith("M-SEARCH"): continue
            st = next((l.split(":", 1)[1].strip() for l in t.split("\r\n") if l.lower().startswith("st:")), "")
            for tp in TIPOS:
                if st in ("ssdp:all", tp):
                    sk.sendto((f"HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\nEXT:\r\nLOCATION: {loc}\r\nSERVER: Windows UPnP/1.0 som/1\r\n"
                               f"ST: {tp}\r\nUSN: {_usn(tp)}\r\n\r\n").encode(), a)
    def anunciar():
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); sk.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
        while True:
            for tp in TIPOS:
                sk.sendto((f"NOTIFY * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nCACHE-CONTROL: max-age=1800\r\nLOCATION: {loc}\r\nNT: {tp}\r\n"
                           f"NTS: ssdp:alive\r\nSERVER: Windows UPnP/1.0 som/1\r\nUSN: {_usn(tp)}\r\n\r\n").encode(), ("239.255.255.250", 1900))
            time.sleep(30)
    threading.Thread(target=ThreadingHTTPServer((ip, porta), H).serve_forever, daemon=True).start()
    threading.Thread(target=ssdp, daemon=True).start(); threading.Thread(target=anunciar, daemon=True).start()
    return loc
