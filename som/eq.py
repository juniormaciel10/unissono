"""Equalizador por saída (FIR de fase linear, overlap-add com numpy). Curva = soma de filtros RBJ
(peak, lowshelf, highshelf, lowpass, highpass) + ganho geral. Recarrega eq.json quando o arquivo muda."""
import json, os, time, numpy as np
from . import comum
N = 1023
def _resp(f, fs, tipo, fc, g, q):
    A = 10 ** (g / 40); w0 = 2 * np.pi * fc / fs; al = np.sin(w0) / (2 * q); c = np.cos(w0)
    if tipo == "peak":
        b = [1 + al * A, -2 * c, 1 - al * A]; a = [1 + al / A, -2 * c, 1 - al / A]
    elif tipo in ("lowpass", "highpass"):   # cortes de 12 dB/oitava (o ganho não conta); repetir o filtro dá 24 dB/oitava
        s = 1 if tipo == "lowpass" else -1
        b = [(1 - s * c) / 2, s * (1 - s * c), (1 - s * c) / 2]; a = [1 + al, -2 * c, 1 - al]
    else:
        sA = 2 * np.sqrt(A) * al; s = 1 if tipo == "lowshelf" else -1
        b = [A * ((A + 1) - s * (A - 1) * c + sA), s * 2 * A * ((A - 1) - s * (A + 1) * c), A * ((A + 1) - s * (A - 1) * c - sA)]
        a = [(A + 1) + s * (A - 1) * c + sA, -s * 2 * ((A - 1) + s * (A + 1) * c), (A + 1) + s * (A - 1) * c - sA]
    z = np.exp(-1j * 2 * np.pi * f / fs)
    return np.abs((b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z))
# Caixinha pequena (Bluetooth portátil): grave somado (canal geral + aparelho) e ganho alto, mesmo com o limitador,
# fazem o alto-falante estalar e chiar, com risco de dano. A curva dela nunca passa destes tetos.
TETO_GRAVE_PEQUENA_DB = 0.0    # abaixo de 200 Hz: nenhum reforço
TETO_PEQUENA_DB = 3.0          # no resto, contando o ganho
def fir(cfg, fs, pequena=False):
    f = np.fft.rfftfreq(2 * N, 1 / fs); m = np.full(f.shape, 10 ** (cfg.get("ganho_db", 0) / 20))
    for t, fc, g, q in cfg.get("filtros", []): m *= _resp(f, fs, t, fc, g, q)
    if pequena:
        m = np.minimum(m, np.where(f < 200, 10 ** (TETO_GRAVE_PEQUENA_DB / 20), 10 ** (TETO_PEQUENA_DB / 20)))
    h = np.roll(np.fft.irfft(m), N)[: 2 * N - 1] * np.hanning(2 * N - 1)
    return h.astype(np.float32)
class EQ:
    def __init__(self, arq, nome, fs):
        self.arq, self.nome, self.fs, self.mt, self.h, self.cauda, self.mudo = arq, nome, fs, None, None, None, False
        self.limitar, self.g, self.teto = False, 1.0, 0.89
        self.mt_m, self.m_set, self.m_ate = None, set(), 0.0
    def _carregar(self):
        try: mt = os.path.getmtime(self.arq)
        except OSError: return
        if mt == self.mt: return
        self.mt = mt
        try:
            tudo = comum.ler_json(self.arq, {}); cfg = tudo.get(self.nome) or {}
            geral = tudo.get("Todas") or {}   # canal geral: vale para todas as saídas, somado ao de cada uma
            self.mudo = bool(cfg.get("mudo")); self.limitar = bool(cfg.get("limitador", geral.get("limitador", False)))
            # teto do limitador por saída (dBFS): abaixo do ponto em que o aparelho distorce; só baixa, nunca sobe o volume
            self.teto = min(0.89, 10 ** (float(cfg.get("limitador_teto_db", -1.0)) / 20))
            junto = {"ganho_db": (cfg.get("ganho_db", 0) if cfg.get("ligado", True) else 0) + (geral.get("ganho_db", 0) if geral.get("ligado", True) else 0),
                     "filtros": (cfg.get("filtros", []) if cfg.get("ligado", True) else []) + (geral.get("filtros", []) if geral.get("ligado", True) else [])}
            pequena = cfg.get("caixa_pequena")
            if pequena is None:   # sem a marca no eq.json: Bluetooth no casa.json conta como caixinha pequena
                try: pequena = any(x.get("nome") == self.nome and x.get("tipo") == "bluetooth" for x in comum.cfg().get("saidas", []))
                except (Exception, SystemExit): pequena = False
            self.h = fir(junto, self.fs, bool(pequena)) if junto["filtros"] or junto["ganho_db"] or pequena else None
            print("eq", self.nome, "ligado" if self.h is not None else "desligado", flush=True)
        except Exception as e: print("eq erro", self.nome, e, flush=True)
    def _mudo_medicao(self):
        """Calado por uma medição em andamento (registro/mudos.json, que vence sozinho)."""
        try: mt = os.path.getmtime(comum.MUDOS)
        except OSError: return False
        if mt != self.mt_m:
            self.mt_m = mt; m = comum.ler_json(comum.MUDOS, {}) or {}
            self.m_set, self.m_ate = set(m.get("mudos", [])), float(m.get("ate", 0))
        return self.nome in self.m_set and time.time() < self.m_ate
    def aplicar(self, d):
        self._carregar()
        if self.mudo or self._mudo_medicao(): return np.zeros_like(d)
        if self.h is None: return d
        n, L = len(d), len(self.h)
        T = 1 << int(np.ceil(np.log2(n + L - 1)))
        H = np.fft.rfft(self.h, T)
        y = np.fft.irfft(np.fft.rfft(d, T, axis=0) * H[:, None], T, axis=0)[: n + L - 1]
        if self.cauda is not None and self.cauda.shape[1] == d.shape[1]: y[: L - 1] += self.cauda
        self.cauda = y[n:].copy()
        y = y[:n]
        if self.limitar: y = self._limitar(y, self.teto)
        return np.clip(y, -1, 1).astype(np.float32)
    def _limitar(self, y, teto=0.89, solta=0.15):
        """Limitador sem olhar à frente (não muda o atraso): o ganho cai na hora quando o pico passa do teto
        e volta devagar (~150 ms), em rampa dentro do bloco; o resto passa por um corte suave acima de 0,9."""
        pico = float(np.abs(y).max()) if len(y) else 0.0
        alvo = min(1.0, teto / pico) if pico > 0 else 1.0
        volta = self.g + (1.0 - self.g) * min(1.0, len(y) / (self.fs * solta))
        if alvo < self.g: y = y * np.float32(alvo); self.g = alvo   # ataque: o bloco inteiro já no ganho menor
        else:
            novo = min(alvo, volta)
            y = y * np.linspace(self.g, novo, len(y), dtype=np.float32)[:, None]; self.g = novo
        a = np.abs(y); k = 0.9
        return np.where(a > k, np.sign(y) * (k + (1 - k) * np.tanh((a - k) / (1 - k))), y)
