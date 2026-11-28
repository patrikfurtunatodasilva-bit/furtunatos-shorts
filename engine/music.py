"""Gera uma trilha lo-fi original (sem direitos autorais) por síntese, com whooshes nas trocas de cena."""
import wave
import numpy as np

SR = 44100

# progressões (graus em semitons a partir da tônica) — escolhidas pelo seed para variar entre vídeos
PROGRESSIONS = [
    [[0, 3, 7, 10], [-4, 0, 3, 7], [-9, -5, -2, 3], [-2, 2, 5, 9]],   # Am7 Fmaj7 C G (relativo)
    [[0, 4, 7, 11], [-3, 0, 4, 7], [2, 5, 9, 12], [-5, -1, 2, 5]],    # Cmaj7 Am7 Dm7 G7
    [[0, 3, 7, 10], [5, 8, 12, 15], [-2, 2, 5, 9], [-4, 0, 3, 7]],    # i iv bVII bVI
]


def _midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def _env(n, a, r):
    e = np.ones(n)
    a = max(1, int(a * SR)); r = max(1, int(r * SR))
    e[:a] = np.linspace(0, 1, a)
    e[-r:] *= np.linspace(1, 0, r)
    return e


def _add(buf, sig, start):
    s = int(start * SR)
    if s >= len(buf):
        return
    e = min(len(buf), s + len(sig))
    buf[s:e] += sig[: e - s]


def generate(duration, path, seed=0, scene_times=(), bpm=None):
    rng = np.random.default_rng(seed)
    bpm = bpm or int(rng.choice([84, 88, 92, 96]))
    beat = 60 / bpm
    root = int(rng.choice([57, 55, 60, 53]))  # A3 G3 C4 F3
    prog = PROGRESSIONS[seed % len(PROGRESSIONS)]
    total = int((duration + 0.5) * SR)
    L = np.zeros(total); R = np.zeros(total)
    t_bar = beat * 4
    nbars = int(duration / t_bar) + 2

    for b in range(nbars):
        chord = prog[b % len(prog)]
        t0 = b * t_bar
        # pad
        n = int(t_bar * SR)
        tt = np.arange(n) / SR
        pad = np.zeros(n)
        for k, iv in enumerate(chord):
            f = _midi(root + iv)
            pad += np.sin(2 * np.pi * f * tt + k) * 0.5 + np.sin(2 * np.pi * f * 1.003 * tt) * 0.3
            pad += 0.08 * np.sin(2 * np.pi * f * 2 * tt)
        pad *= _env(n, 0.6, 0.6) * 0.035
        _add(L, pad, t0); _add(R, pad * 0.9, t0)
        # baixo
        for bt in (0, 2):
            nb = int(beat * 1.6 * SR); tb = np.arange(nb) / SR
            f = _midi(root + chord[0] - 24)
            bass = np.sin(2 * np.pi * f * tb) * np.exp(-tb * 2.5) * 0.16
            _add(L, bass, t0 + bt * beat); _add(R, bass, t0 + bt * beat)
        # arpejo
        pattern = rng.permutation([0, 1, 2, 3, 2, 1, 3, 0])
        for i in range(8):
            if rng.random() < 0.25:
                continue
            np_ = int(beat * 0.9 * SR); tp = np.arange(np_) / SR
            f = _midi(root + 12 + chord[pattern[i]])
            pl = (np.sin(2 * np.pi * f * tp) + 0.3 * np.sin(4 * np.pi * f * tp)) * np.exp(-tp * 6) * 0.05
            pan = 0.5 + 0.35 * np.sin(i)
            _add(L, pl * (1 - pan) * 2, t0 + i * beat / 2); _add(R, pl * pan * 2, t0 + i * beat / 2)
        # bateria
        for i in range(4):
            nk = int(0.35 * SR); tk = np.arange(nk) / SR
            freq = 45 + 75 * np.exp(-tk * 30)
            kick = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-tk * 9) * (0.32 if i % 2 == 0 else 0.2)
            _add(L, kick, t0 + i * beat); _add(R, kick, t0 + i * beat)
            nh = int(0.06 * SR)
            hat = np.diff(rng.standard_normal(nh + 1)) * np.exp(-np.arange(nh) / SR * 60) * 0.025
            _add(L, hat, t0 + i * beat + beat / 2); _add(R, hat * 0.8, t0 + i * beat + beat / 2)
            if i in (1, 3):
                ns = int(0.18 * SR); ts = np.arange(ns) / SR
                snare = (np.diff(rng.standard_normal(ns + 1)) * 0.6 + np.sin(2 * np.pi * 190 * ts)) * np.exp(-ts * 22) * 0.06
                _add(L, snare, t0 + i * beat); _add(R, snare, t0 + i * beat)

    # whoosh nas trocas de cena
    for st in scene_times:
        nw = int(0.45 * SR); tw = np.arange(nw) / SR
        noise = np.convolve(rng.standard_normal(nw), np.ones(12) / 12, mode="same")
        envw = np.sin(np.pi * np.clip(tw / 0.45, 0, 1)) ** 2
        w = noise * envw * 0.12
        _add(L, w, max(0, st - 0.25)); _add(R, w[::-1] * 0.0 + w, max(0, st - 0.25))

    mix = np.stack([L, R], axis=1)[: int(duration * SR)]
    fade = int(0.8 * SR)
    mix[:int(0.3 * SR)] *= np.linspace(0, 1, int(0.3 * SR))[:, None]
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    peak = np.max(np.abs(mix)) or 1
    mix = mix / peak * 0.7
    data = (mix * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes(data.tobytes())
    return path
