"""Comandos de console `unissono` e `som` (apelido), instalados pelo pyproject.toml.

Os dois chamam principal(), que repassa ao mesmo despacho de `python -m som <comando>` (som/__main__.py), num processo
`python -P -m som ...` com o Python deste ambiente. Assim a linha de comando do processo é sempre «-m som ...», e o
`desligar` e o `live parar`, que acham os processos por «-m som ligar», «-m som live ...», continuam achando.
`unissono configurar` também passa por aí: o __main__ manda ao assistente (som/configurar.py)."""
import subprocess, sys

def principal(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        # -P: a pasta atual não entra no sys.path, para nunca rodar outro som/ que esteja nela (a cópia antiga, por exemplo)
        return subprocess.call([sys.executable, "-P", "-m", "som", *args])
    except KeyboardInterrupt:   # Ctrl+C chega aos dois processos; o de dentro já encerrou do jeito dele
        return 130

if __name__ == "__main__":
    sys.exit(principal())
