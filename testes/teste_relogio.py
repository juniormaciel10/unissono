"""Prova do Relogio, sem som: captura simulada em pedaços de 20 ms com tremor na chegada (até 80 ms, às vezes
em rajada) e perdas de 50 ms, 300 ms e 2 s. Passa se:
1) só com tremor (10 min simulados), nada é preenchido;
2) com as perdas, o preenchido soma o perdido (±20 ms cada) e a linha do tempo volta a < 20 ms do relógio em até 2 s;
3) a deriva lenta da origem (-24 ppm, medida num dongle USB) não vira enxurrada de preenchimentos."""
import random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from som.servidor import Relogio
R, n = 48000, 960
falhas = []
def checa(cond, msg):
    print(("ok   " if cond else "FALHA ") + msg, flush=True)
    if not cond: falhas.append(msg)
def simular(seg, perdas=(), ppm=0.0, semente=1):
    """perdas: {segundo: duração}. Devolve (relógio, maior erro depois de assentar, erros ao longo do tempo)."""
    rnd = random.Random(semente); rel = Relogio(R); origem = 0.0; t_real = 0.0; erros = []; perdas = dict(perdas)
    atraso_fila = 0.0
    while t_real < seg:
        # o tempo real anda pelo relógio da origem (com ppm); perdas pulam conteúdo sem entregar
        for s, dur in list(perdas.items()):
            if t_real >= s: origem += dur; t_real += dur; del perdas[s]
        dt = n / R * (1 + ppm * 1e-6); t_real += dt; origem += n / R
        # tremor: atraso de leitura, às vezes uma rajada (vários pedaços chegam juntos depois de um atraso)
        if rnd.random() < 0.02: atraso_fila = rnd.uniform(0.03, 0.08)
        atraso_fila = max(0.0, atraso_fila - 0.01)
        chegada = t_real + 0.005 + atraso_fila + rnd.uniform(0, 0.004)
        ts, buraco = rel.passo(chegada, n)
        # erro: o ts deste pedaço contra a hora real em que ele foi tocado na origem (menos a âncora)
        erros.append((t_real, ts - (t_real - n / R)))
    base = min(e for t, e in erros if t < 10)
    return rel, [(t, e - base) for t, e in erros]
rel, er = simular(600, semente=3)
checa(rel.preenchido == 0, f"só tremor, 10 min: preenchido {1000 * rel.preenchido / R:.0f} ms (esperado 0)")
rel, er = simular(600, ppm=-24, semente=4)
checa(rel.preenchido / R < 0.05, f"deriva -24 ppm, 10 min: preenchido {1000 * rel.preenchido / R:.0f} ms (até ~15 ms por vez, esperado < 50)")
perdas = {60: 0.05, 120: 0.3, 180: 2.0}
rel, er = simular(240, perdas=perdas, semente=5)
total = sum(perdas.values())
checa(abs(rel.preenchido / R - total) < 0.06, f"perdas de 50 ms, 300 ms e 2 s: preenchido {1000 * rel.preenchido / R:.0f} ms de {1000 * total:.0f}")
for s in perdas:
    depois = [abs(e) for t, e in er if s + perdas[s] + 2.5 < t < s + 50]
    checa(max(depois) < 0.02, f"depois da perda em {s} s, a linha do tempo fica a {1000 * max(depois):.1f} ms do relógio (< 20)")
print("PASSOU" if not falhas else f"FALHOU ({len(falhas)})")
sys.exit(1 if falhas else 0)
