"""Provar: o relatório anônimo que quem testa o Uníssono devolve (alimenta a matriz «provado / experimental / não
suportado» do README). NÃO toca som e não muda nada: só lê os registros do `conferir` e roda o `verificar` (que só lê).

  python -m som provar [saída|tudo]     (ou: unissono provar ...; sem argumento, tudo)

Grava registro/provar-<data>.json com: a versão do Windows e do Python, o resultado do verificar (só o id e o estado de
cada item, sem os textos) e, para cada saída pedida, o tipo (roku, bluetooth, local), os últimos resultados do
`conferir` (diferença para a TV em ms) e se passou. Sem nome de aparelho, IP, serial, MAC nem caminho do usuário:
as saídas viram «tv», «saida1», «saida2»...; tudo passa ainda pelo verificar.anonimizar e, se algum dado da casa
sobrar no texto, o relatório não é gravado."""
import datetime, glob, json, platform, re, sys
from pathlib import Path
from . import comum

ULTIMOS = 5   # quantos conferir recentes entram
RE_BT = re.compile(r"bluetooth|\bbt\b|a2dp|hands[- ]?free|fones? de ouvido|headphones?|headset", re.I)

def _versao_unissono():
    try:
        m = re.search(r'^version\s*=\s*"([^"]+)"', (comum.RAIZ / "pyproject.toml").read_text(encoding="utf-8"), re.M)
        return m.group(1) if m else None
    except OSError: return None

def _windows():
    v = sys.getwindowsversion() if hasattr(sys, "getwindowsversion") else None
    build = v.build if v else None
    return {"sistema": platform.system(), "versao": platform.version(), "release": platform.release(),
            "edicao": (platform.win32_edition() if hasattr(platform, "win32_edition") else None),
            "windows_11": bool(build and build >= 22000), "arquitetura": platform.machine()}

def tipo_saida(s, tv=None):
    """roku (a TV), bluetooth ou local. Vale o 'tipo' do casa.json (o configurar grava); sem ele, deduz."""
    if s is None: return (tv or {}).get("tipo") or "roku"
    t = str(s.get("tipo") or "").lower()
    if t in ("bluetooth", "local", "roku"): return t
    return "bluetooth" if (s.get("svcl_id") or RE_BT.search(str(s.get("nome", "")))) else "local"

def _conferidos(pasta=None):
    """Os registros do conferir, do mais novo para o mais velho."""
    arqs = sorted(glob.glob(str(Path(pasta or comum.LOG) / "conferir-*.json")), reverse=True)
    out = []
    for a in arqs:
        d = comum.ler_json(a)
        if isinstance(d, dict) and isinstance(d.get("diferenca_para_TV_s"), dict): out.append(d)
    return out

def _segredos(c):
    """Tudo o que identifica a casa: serial, MAC, IP da TV, nomes de aparelhos, ids do svcl, caminhos."""
    t = comum.tv(c) if c else {}
    s = [t.get("serial"), t.get("mac"), c.get("tv_ip"), c.get("origem"), c.get("origem_svcl"), c.get("microfone"),
         c.get("svcl"), c.get("live_canal")]
    for x in c.get("saidas", []): s += [x.get("nome"), x.get("eq"), x.get("svcl_id")]
    return [str(x) for x in s if x and not str(x).startswith("<") and str(x) not in ("TV", "Todas")]

def montar(alvo="tudo", c=None, fatos=None, pasta_registros=None):
    """O relatório (dict), ainda sem gravar. 'fatos' vai ao verificar (para testes, sem ler o sistema)."""
    from . import verificar as v
    c = comum.cfg() if c is None else c
    tvc = comum.tv(c); saidas = c.get("saidas", [])
    rotulos = {"TV": "tv", **{s["nome"]: f"saida{i}" for i, s in enumerate(saidas, 1)}}
    por_nome = {"TV": None, **{s["nome"]: s for s in saidas}}
    if alvo in (None, "", "tudo"): nomes = list(por_nome)
    else:
        achado = next((n for n in por_nome if n.lower() == str(alvo).lower()), None)
        if achado is None: raise SystemExit(f"saída desconhecida: {alvo} (opções: {', '.join(['tudo', *por_nome])})")
        nomes = [achado]
    ok_v, itens, _, _ = v.rodar(c=c, fatos=fatos, falhas=[], pasta=pasta_registros, mostrar=False)
    confs = _conferidos(pasta_registros)[:ULTIMOS]
    res = {}
    for n in nomes:
        hist = []
        for d in confs:
            dif = d["diferenca_para_TV_s"].get(n, "ausente")
            if dif == "ausente": continue
            lim = float(d.get("limite_s") or 0.020)
            hist.append({"quando": str(d.get("quando", ""))[:16], "diferenca_ms": None if dif is None else round(dif * 1000, 1),
                         "limite_ms": round(lim * 1000), "passou": dif is not None and abs(dif) <= lim,
                         "conferir_inteiro_passou": bool(d.get("passou"))})
        ult = hist[0] if hist else None
        res[rotulos[n]] = {"tipo": tipo_saida(por_nome[n], tvc), "referencia": n == "TV",
                           "conferir": hist, "passou": bool(ult and ult["passou"]),
                           "situacao": "sem conferir" if not ult else ("passou" if ult["passou"] else "não passou")}
    return {"quando": datetime.datetime.now().isoformat(timespec="seconds"), "alvo": "tudo" if len(nomes) > 1 else rotulos[nomes[0]],
            "unissono": _versao_unissono(), "windows": _windows(),
            "python": {"versao": platform.python_version(), "implementacao": platform.python_implementation(),
                       "bits": 64 if sys.maxsize > 2 ** 32 else 32},
            "casa": {"tv": tvc.get("tipo"), "saidas_locais": len(saidas),
                     "tipos": sorted({tipo_saida(s) for s in saidas}), "microfone_configurado": bool(c.get("microfone"))},
            "verificar": {"passou": ok_v, "itens": [{"id": i["id"], "estado": i["estado"]} for i in itens]},
            "saidas": res, "passou": bool(res) and all(r["passou"] for r in ([r for k, r in res.items() if k != "tv"] or list(res.values())))}

def sobrou(texto, segredos):
    """Algum dado da casa ainda no texto? (sem diferenciar maiúsculas)"""
    t = texto.lower()
    return [s for s in segredos if len(s) >= 3 and s.lower() in t]

def gerar(alvo="tudo", c=None, fatos=None, pasta=None):
    """Monta, anonimiza, confere e grava registro/provar-<data>.json. Devolve (arquivo, relatório)."""
    from . import verificar as v
    c = comum.cfg() if c is None else c
    rel = montar(alvo, c, fatos, pasta)
    seg = _segredos(c)
    txt = v.anonimizar(json.dumps(rel, ensure_ascii=False, indent=1), seg)
    resto = sobrou(txt, seg)
    if resto: raise SystemExit(f"o relatório ainda tinha {len(resto)} dado(s) da casa: não foi gravado (veja docs/PROBLEMAS-COMUNS.md)")
    pasta = Path(pasta or comum.LOG); pasta.mkdir(parents=True, exist_ok=True)
    base = f"provar-{datetime.datetime.now():%Y%m%d-%H%M%S}"; arq = pasta / f"{base}.json"; i = 1
    while arq.exists(): i += 1; arq = pasta / f"{base}-{i}.json"   # dois no mesmo segundo: nenhum some
    arq.write_text(txt, encoding="utf-8")
    return arq, json.loads(txt)

def principal(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] in (["-h"], ["--help"]): print(__doc__); return 0
    arq, rel = gerar(argv[0] if argv else "tudo")
    print("Uníssono · provar (só lê: não toca som e não muda nada)")
    print(f"Windows {rel['windows']['release']} ({rel['windows']['versao']}), Python {rel['python']['versao']}; "
          f"verificar: {'passou' if rel['verificar']['passou'] else 'NÃO passou'}")
    for k, r in rel["saidas"].items():
        u = r["conferir"][0] if r["conferir"] else None
        print(f"  {k} ({r['tipo']}): {r['situacao']}" + (f", {u['diferenca_ms']} ms em {u['quando']}" if u and not r["referencia"] else ""))
    print("Relatório anônimo (pode mandar):", arq)
    return 0 if rel["passou"] else 1

if __name__ == "__main__":
    sys.exit(principal())
