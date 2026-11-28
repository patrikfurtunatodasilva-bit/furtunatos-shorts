"""Narração com voz neural (Microsoft Edge TTS, via pacote edge-tts).

sintetizar(textos, pasta, ...) -> lista de arrays numpy (mono, 44.1 kHz, float32 em [-1, 1]).
Com sem_voz=True gera silêncio com a duração estimada (só para testes locais sem internet).
"""
import asyncio
import os
import subprocess
import time
import wave

import numpy as np

SR = 44100
VOZ_PADRAO = "pt-BR-AntonioNeural"
SEG_POR_PALAVRA = 0.40  # estimativa usada no modo sem voz


def _ler_wav(path):
    with wave.open(path, "rb") as wf:
        n = wf.getnframes()
        data = np.frombuffer(wf.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    return data


def _para_wav(mp3, wav):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ac", "1", "-ar", str(SR),
                    "-af", "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                           "silenceremove=start_periods=1:start_threshold=-50dB,areverse",
                    wav], check=True)


async def _baixar(texto, voz, rate, path):
    import edge_tts
    com = edge_tts.Communicate(texto, voz, rate=rate)
    await com.save(path)


def _uma(texto, voz, rate, mp3, tentativas=4):
    erro = None
    for k in range(tentativas):
        try:
            asyncio.run(_baixar(texto, voz, rate, mp3))
            if os.path.getsize(mp3) > 1000:
                return
            erro = RuntimeError("áudio vazio")
        except Exception as e:  # rede instável: tenta de novo
            erro = e
        time.sleep(2 + 3 * k)
    raise RuntimeError(f"Falha ao gerar a narração: {erro}")


def sintetizar(textos, pasta, voz=VOZ_PADRAO, rate_pct=0, sem_voz=False):
    os.makedirs(pasta, exist_ok=True)
    rate = f"{'+' if rate_pct >= 0 else ''}{int(rate_pct)}%"
    saida = []
    for i, txt in enumerate(textos):
        if sem_voz:
            dur = len(txt.split()) * SEG_POR_PALAVRA / (1 + rate_pct / 100)
            saida.append(np.zeros(int(dur * SR), dtype=np.float32))
            continue
        mp3 = os.path.join(pasta, f"n{i:03d}.mp3")
        wav = os.path.join(pasta, f"n{i:03d}.wav")
        _uma(txt, voz, rate, mp3)
        _para_wav(mp3, wav)
        saida.append(_ler_wav(wav))
    return saida
