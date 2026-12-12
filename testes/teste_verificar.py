"""Prova do som verificar, sem tocar som e sem ler o sistema: uma casa falsa em que tudo está certo, depois
as 7 falhas provocadas por UNISSONO_FALHA (uma de cada vez e todas juntas). Cada uma tem de sair com a causa certa e a
próxima ação, e uma varredura automática do relatório (texto e JSON) não pode achar IP, MAC nem serial sem máscara.
Uso: python testes/teste_verificar.py   (sai 0 se passou)"""
import json, os, re, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from som import verificar as v

SERIAL, MAC_TV = "SN00TESTE123", "02:00:00:12:34:56"
PY = os.path.normcase(r"C:\Users\fulano\AppData\Local\Programs\Python\Python315\python.exe")
CFG = {"roku_serial": SERIAL, "roku_mac": MAC_TV, "origem": "DONGLE-TESTE", "origem_svcl": "x", "atraso_base": 1.5,
       "saidas": [{"nome": "CAIXA-TESTE", "extra": 0.0}, {"nome": "PC-TESTE", "extra": 0.0}],
       "porta_som": 8790, "porta_dlna": 8791, "svcl": r"C:\Users\fulano\svcl.exe", "app_musica": "Spotify.exe"}
OK = {   # uma casa em que tudo está certo
    "pythons": [PY], "ip_internet": "192.168.0.23",
    "adaptadores": [{"nome": "Wi-Fi", "descricao": "Adaptador Wi-Fi (teste)", "ativo": True, "indice": 12},
                    {"nome": "Ethernet", "descricao": "Realtek PCIe GbE", "ativo": False, "indice": 7}],
    "ips": [{"indice": 12, "ip": "192.168.0.23", "prefixo": 24}, {"indice": 1, "ip": "127.0.0.1", "prefixo": 8}],
    "perfis": [{"indice": 12, "categoria": "Private"}],
    "rota_tv": {"indice": 12, "ip_local": "192.168.0.23", "proximo": "0.0.0.0"},
    "firewall": {"perfis": {"1": {"ativo": True, "bloqueia_tudo": False}, "2": {"ativo": True, "bloqueia_tudo": False},
                            "4": {"ativo": True, "bloqueia_tudo": False}},
                 "regras": [{"protocolo": 6, "portas": "*", "programa": PY, "perfis": 2, "permite": True},
                            {"protocolo": 17, "portas": "*", "programa": PY, "perfis": 2, "permite": True},
                            # bloqueio de sandbox que só vale para um usuário (não conta) e um bloqueio de fora da rede de casa
                            {"protocolo": 256, "portas": "*", "programa": "", "perfis": 2147483647, "permite": False, "so_alguns": True,
                             "remotos": "0.0.0.0-126.255.255.255,128.0.0.0-255.255.255.255"},
                            {"protocolo": 17, "portas": "1900", "programa": "", "perfis": 2, "permite": False, "remotos": "10.0.0.0/255.0.0.0"}]},
    "tv": {"ip": "192.168.0.40", "ecp": True, "rmp": True, "http": None},
    "saidas_windows": ["Alto-falantes (DONGLE-TESTE)", "Fones de ouvido (CAIXA-TESTE)", "Alto-falantes (PC-TESTE)"],
    "saida_padrao": "Alto-falantes (PC-TESTE)",
    "microfones": ["Matriz de Microfones (Realtek Audio)", "Fone de ouvido (CAIXA-TESTE Hands-Free)"],
    "microfone_padrao": "Matriz de Microfones (Realtek Audio)",
    "consentimento": {"maquina": "Allow", "usuario": "Allow", "desktop": "Allow"},
    "origem_sinal": 0.05, "ffmpeg": True, "svcl": True,
    "dlna": [{"ip": "192.168.0.23", "nosso": True, "servidor": "Windows UPnP/1.0 som/1", "nome": "Notebook"}],
}
# falha provocada -> (item que tem de falhar, palavra da causa, palavra da próxima ação, outros itens que podem cair junto)
ESPERADO = {
    "vpn":                ("vpn", "VPN", "Desligue a VPN", {"interface"}),
    "rede_publica":       ("perfil_rede", "Pública", "Privada", {"firewall"}),
    "microfone_negado":   ("microfone_permissao", "área de trabalho", "Permitir que aplicativos da área de trabalho", set()),
    "tv_desligada":       ("tv", "desligada", "Ligue a TV", set()),
    "caixinha_desligada": ("saidas", "desligado", "Bluetooth", set()),
    "origem_sem_sinal":   ("origem_sinal", "pausado", "play", set()),
    "outro_dlna":         ("outro_dlna", "Roku Media Player", "compartilhamento de mídia", set()),
}
IP_CRU = re.compile(r"(?<![\w.])\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?![\w])")
MAC_CRU = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])|(?<![0-9A-Fa-f])[0-9A-Fa-f]{12}(?![0-9A-Fa-f])")
erros = []
def confere(cond, msg):
    if not cond: erros.append(msg)
    return cond
def varrer(nome, t):
    """Varredura de dado pessoal: IP, MAC, serial (inteiro ou o começo) e o nome do usuário no caminho."""
    for m in IP_CRU.findall(t): confere(False, f"{nome}: IP sem máscara: {m}")
    for m in MAC_CRU.findall(t): confere(False, f"{nome}: MAC sem máscara: {m}")
    confere(SERIAL.lower() not in t.lower() and SERIAL[:-3].lower() not in t.lower(), f"{nome}: serial sem máscara")
    confere(MAC_TV.replace(":", "").lower() not in t.lower().replace(":", "").replace("-", ""), f"{nome}: MAC da TV sem máscara")
    confere("fulano" not in t.lower(), f"{nome}: nome do usuário no relatório")
def rodar(falhas, pasta, c=CFG):
    os.environ["UNISSONO_FALHA"] = ",".join(falhas)
    ok, itens, texto, arq = v.rodar(c=c, fatos=OK, pasta=pasta, mostrar=False)
    varrer(f"texto[{','.join(falhas) or 'nenhuma'}]", texto)
    bruto = arq.read_text(encoding="utf-8"); varrer(f"json[{','.join(falhas) or 'nenhuma'}]", bruto)
    json.loads(bruto)
    return ok, {i["id"]: i for i in itens}, texto
with tempfile.TemporaryDirectory() as pasta:
    ok, itens, texto = rodar([], pasta)
    ruins = [k for k, i in itens.items() if i["estado"] in ("falha", "aviso")]
    print("0) casa sem falha:", "passou" if ok else "NÃO passou", "| falha/aviso:", ruins or "nenhum")
    confere(ok and not ruins, f"casa certa deveria passar sem aviso: {ruins}")
    for n, (falha, (alvo, causa, acao, junto)) in enumerate(ESPERADO.items(), 1):
        ok, itens, texto = rodar([falha], pasta)
        i = itens[alvo]; caidos = {k for k, x in itens.items() if x["estado"] == "falha"}
        certo = (confere(not ok, f"{falha}: o verificar devia reprovar")
                 & confere(i["estado"] == "falha", f"{falha}: {alvo} devia falhar, saiu {i['estado']}")
                 & confere(causa.lower() in i["causa"].lower(), f"{falha}: causa sem «{causa}»: {i['causa']}")
                 & confere(acao.lower() in i["acao"].lower(), f"{falha}: ação sem «{acao}»: {i['acao']}")
                 & confere(caidos <= {alvo} | junto, f"{falha}: caíram itens a mais: {caidos - {alvo} - junto}")
                 & confere("Causa provável:" in texto and "Próxima ação:" in texto, f"{falha}: texto sem causa/ação"))
        print(f"{n}) {falha}: {'ok' if certo else 'ERRADO'} -> {alvo}: {i['detalhe']}")
        print(f"     causa: {i['causa']}")
        print(f"     ação:  {i['acao']}")
    ok, itens, texto = rodar(list(ESPERADO), pasta)
    caidos = {k for k, x in itens.items() if x["estado"] == "falha"}
    confere({a for a, *_ in ESPERADO.values()} <= caidos, f"todas juntas: faltou {({a for a, *_ in ESPERADO.values()}) - caidos}")
    print("8) as 7 juntas: falharam", sorted(caidos))
    # o formato do casa.json (tv.serial e tv.mac) também é aceito e mascarado
    casa = {k: x for k, x in CFG.items() if not k.startswith("roku_")} | {"tv": {"tipo": "roku", "serial": SERIAL, "mac": MAC_TV}}
    ok, itens, texto = rodar(["tv_desligada"], pasta, casa)
    confere(itens["tv"]["estado"] == "falha" and SERIAL[-3:] in itens["tv"]["detalhe"], "formato casa.json: TV devia falhar com o serial mascarado")
    print("8b) formato casa.json + tv_desligada:", itens["tv"]["detalhe"])
    # um bloqueio que vale para a TV tem de derrubar o firewall
    fw = {**OK, "firewall": {**OK["firewall"], "regras": OK["firewall"]["regras"] + [{"protocolo": 6, "portas": "8790-8791", "programa": "", "perfis": 7, "permite": False, "remotos": "LocalSubnet"}]}}
    os.environ["UNISSONO_FALHA"] = ""; ok, it, tx, arq = v.rodar(c=CFG, fatos=fw, pasta=pasta, mostrar=False)
    confere(not ok and dict((i["id"], i) for i in it)["firewall"]["estado"] == "falha", "bloqueio na sub-rede devia derrubar o firewall")
    varrer("firewall bloqueado", tx); print("8c) bloqueio das portas na rede local:", dict((i["id"], i) for i in it)["firewall"]["detalhe"])
    # rede Pública com o firewall liberando o Python também nela (acontece em casas reais): aviso, não falha
    pub = {**OK, "perfis": [{"indice": 12, "categoria": "Public"}],
           "firewall": {**OK["firewall"], "regras": [dict(r, perfis=6) if r.get("programa") else r for r in OK["firewall"]["regras"]]}}
    ok, it, tx, arq = v.rodar(c=CFG, fatos=pub, pasta=pasta, mostrar=False); it = {i["id"]: i for i in it}
    confere(ok and it["perfil_rede"]["estado"] == "aviso" and "Privada" in it["perfil_rede"]["acao"], "Pública liberada devia ser aviso")
    varrer("pública liberada", tx); print("8d) Pública com o firewall liberando:", it["perfil_rede"]["estado"], "-", it["perfil_rede"]["detalhe"])
    # varredura também sobre um texto com dados crus de propósito: a máscara tem de pegar
    cru = v.anonimizar(f"tv 192.168.0.40 mac {MAC_TV} serial {SERIAL} pub 8.8.8.8 C:\\Users\\fulano\\x", [SERIAL, MAC_TV])
    antes = len(erros); varrer("máscara direta", cru); print("9) máscara direta:", cru, "->", "ok" if len(erros) == antes else "ERRADO")
    os.environ.pop("UNISSONO_FALHA", None)
    print("varredura de dado pessoal nos 12 relatórios (texto e JSON):",
          "limpa" if not any("sem máscara" in e or "usuário" in e for e in erros) else "ACHOU DADO")
for e in erros: print("ERRO:", e)
print("PASSOU" if not erros else f"FALHOU ({len(erros)} erro(s))")
sys.exit(0 if not erros else 1)
