"""Prova do cabo virtual (VB-CABLE) como origem, numa casa que já toca com outra origem. Um comando só.

Corta e marca o som (reinicia o 'ligar', a prova da origem cala e devolve o app, os bipes tocam): rode só com o
usuário avisado. Passos:
  0. (com --instalar) instalar.ps1 -CaboVirtual -SemPerguntas: pede o clique de administrador do usuário (UAC);
  1. acha o cabo nas saídas do Windows (sem ele, para e diz o que fazer);
  2. guarda o casa.json em casa.json.antes-cabo-<data> e troca a origem para o cabo (nome e id do svcl);
  3. som verificar (só informa); testes/teste_origem.py (o app vai ao cabo e volta; o bipe na origem ninguém ouve);
  4. som desligar + som iniciar; espera a checagem ao ligar («sincronizado: N s» no registro);
  5. som conferir (bipes) e som conferir completa (controle): as duas a até 20 ms.
Se qualquer passo falhar: volta o casa.json de antes, religa e sai 1. Passou: fica com o cabo e sai 0.
Uso (na pasta do projeto): .venv/Scripts/python.exe testes/prova_cabo.py [--instalar]"""
import os, shutil, subprocess, sys, time, datetime
from pathlib import Path
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from som import comum
PY = sys.executable; ENV = {**os.environ, "PYTHONPATH": str(RAIZ)}


def som(*args, prazo=900):
    print(">> som", *args, flush=True)
    return subprocess.run([PY, "-m", "som", *args], cwd=str(RAIZ), env=ENV, timeout=prazo).returncode


def achar_cabo():
    from som import configurar
    saidas, _, _ = configurar.descobrir_audio(achar_pnp=None)
    cabos = [s for s in saidas if s["cabo"] and not s.get("padrao")]
    return cabos[0] if cabos else None


def esperar_sincronizado(prazo=180):
    """A checagem ao ligar escreve «sincronizado: N s»; «a TV não entrou» é falha."""
    log = comum.LOG / "ligar.log"; fim = time.time() + prazo
    while time.time() < fim:
        texto = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        if "sincronizado:" in texto: return True
        if "Traceback" in texto or "checagem ao ligar falhou" in texto: break
        time.sleep(3)
    avisos = comum.LOG / "avisos.jsonl"
    if avisos.exists(): print("últimos avisos:", *avisos.read_text(encoding="utf-8").splitlines()[-3:], sep="\n  ")
    return False


def main():
    if "--instalar" in sys.argv:
        print("instalando o cabo virtual: aceite o pedido de administrador do Windows", flush=True)
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(RAIZ / "instalar.ps1"),
                            "-CaboVirtual", "-SemPerguntas"], cwd=str(RAIZ))
        if r.returncode != 0: print("o instalador não terminou bem (código", r.returncode, "): nada foi trocado"); return 1
    cabo = achar_cabo()
    if not cabo:
        print("o cabo virtual não aparece nas saídas do Windows. Rode com --instalar (pede administrador);"
              " se o instalador pediu reinício, reinicie o PC e rode de novo sem --instalar. Nada foi trocado."); return 2
    from som.configurar import svcl_id
    casa = comum.ler_json(comum.CASA)
    if not casa: print("sem casa.json: rode 'unissono configurar' antes"); return 2
    copia = comum.CASA.with_name(f"casa.json.antes-cabo-{datetime.datetime.now():%Y%m%d-%H%M%S}")
    shutil.copy2(comum.CASA, copia); print("casa.json guardado em", copia, flush=True)
    novo = {**casa, "origem": cabo["nome"], "origem_svcl": svcl_id(cabo["nome"])}
    print("origem:", casa.get("origem"), "->", novo["origem"], "| svcl:", novo["origem_svcl"], flush=True)
    som("desligar"); comum.gravar_json(comum.CASA, novo)
    passos = []
    def passo(nome, ok): print(("ok    " if ok else "FALHA ") + nome, flush=True); passos.append((nome, ok)); return ok
    # o verificar só informa (VPN ou rede Pública dão aviso sem impedir o som); quem decide são os passos de baixo
    print("verificar:", "sem falhas" if som("verificar") == 0 else "com avisos (veja acima)", flush=True)
    ok = passo("teste_origem (app vai ao cabo e volta; ninguém ouve a origem)",
                      subprocess.run([PY, "-u", str(RAIZ / "testes" / "teste_origem.py")], cwd=str(RAIZ), env=ENV,
                                     timeout=900).returncode == 0)
    if ok:
        som("desligar"); ok = passo("iniciar", som("iniciar") == 0)
    ok = ok and passo("sincronizado ao ligar", esperar_sincronizado())
    ok = ok and passo("conferir pelos bipes <= 20 ms", som("conferir") == 0)
    ok = ok and passo("conferir completa <= 20 ms (avise: cala um aparelho de cada vez)", som("conferir", "completa") == 0)
    if ok:
        print("\nPASSOU: a casa fica com o cabo virtual como origem. A cópia de antes:", copia); return 0
    print("\nFALHOU: voltando o casa.json de antes e religando", flush=True)
    som("desligar"); shutil.copy2(copia, comum.CASA); som("iniciar")
    print("casa.json de volta (origem", casa.get("origem") + "); recalibre com 'som calibrar bipes' quando a TV entrar.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
