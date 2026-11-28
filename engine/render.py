#!/usr/bin/env python3
"""Furtunatos Shorts — renderiza um roteiro JSON em um vídeo vertical 1080x1920 (MP4).

Uso: python3 engine/render.py roteiros/AAAA-MM-DD-tema.json saida/AAAA-MM-DD-tema.mp4
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import music  # noqa: E402

W, H, FPS = 1080, 1920, 30
C = {
    "bg": (6, 28, 21), "bg2": (12, 50, 37), "lime": (198, 244, 50), "white": (243, 250, 246),
    "muted": (148, 182, 166), "card": (15, 56, 42), "card2": (22, 76, 57), "line": (38, 92, 70),
    "red": (255, 110, 110), "dark": (6, 28, 21), "fn": (198, 244, 50), "str": (255, 196, 110),
    "ref": (130, 205, 255), "num": (255, 150, 200),
}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FD = os.path.join(ROOT, "fonts") + "/"
FONTS = {
    "black": FD + "Inter-Black.otf", "xbold": FD + "Inter-ExtraBold.otf", "bold": FD + "Inter-Bold.otf",
    "semi": FD + "Inter-SemiBold.otf", "med": FD + "Inter-Medium.otf", "reg": FD + "Inter-Regular.otf",
    "mono": FD + "DejaVuSansMono-Bold.ttf",
}
_fc = {}


def font(name, size):
    k = (name, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FONTS[name], size)
    return _fc[k]


class SafeDraw(ImageDraw.ImageDraw):
    """O Pillow desenha texto com alpha 0 como opaco; aqui tinta invisível é simplesmente ignorada."""

    def text(self, xy, text, fill=None, *args, **kwargs):
        if isinstance(fill, tuple) and len(fill) == 4 and fill[3] <= 0:
            return
        return super().text(xy, text, fill, *args, **kwargs)


# ---------- utilidades de animação ----------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def eo(t):
    t = clamp(t); return 1 - (1 - t) ** 3


def eback(t):
    t = clamp(t); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def prog(t, start, dur):
    return clamp((t - start) / dur) if dur > 0 else float(t >= start)


def rgba(col, a):
    return (*col, int(255 * clamp(a)))


# ---------- texto rico: *palavra* = destaque ----------
def tokens(text):
    """Cada palavra vira uma lista de segmentos (texto, destaque). *x* liga/desliga o destaque."""
    out, hl = [], False
    for w in text.split(" "):
        if not w:
            continue
        segs = []
        for part in re.split(r"(\*)", w):
            if part == "*":
                hl = not hl; continue
            if part:
                segs.append((part, hl))
        if segs:
            out.append(segs)
    return out


def word_w(word, f):
    return sum(f.getlength(t) for t, _ in word)


def line_w(line, f, extra=0):
    return sum(word_w(w, f) for w in line) + (f.getlength(" ") + extra) * (len(line) - 1)


def wrap(text, f, maxw):
    lines, cur = [], []
    for tok in tokens(text):
        if cur and line_w(cur + [tok], f, f.size * 0.12) > maxw:
            lines.append(cur); cur = [tok]
        else:
            cur.append(tok)
    if cur:
        lines.append(cur)
    return lines


def draw_line(d, line, f, x, y, a, color, style="text", hl_color=None):
    """Desenha uma linha de palavras começando em x (topo em y). Destaques contíguos viram uma caixa só."""
    hl_color = hl_color or C["lime"]
    sp = f.getlength(" ") + (f.size * 0.12 if style == "box" else 0)
    asc, desc = f.getmetrics()
    pad = int(f.size * 0.13)
    # 1) posições
    items, cx = [], x
    for word in line:
        for k, (txt, hl) in enumerate(word):
            tw = f.getlength(txt)
            items.append((cx, tw, txt, hl, k == 0))
            cx += tw
        cx += sp
    # 2) caixas (mescla segmentos destacados vizinhos)
    if style == "box":
        runs, cur = [], None
        for ix, tw, txt, hl, first in items:
            if hl:
                if cur is None:
                    cur = [ix, ix + tw]
                else:
                    cur[1] = ix + tw
            elif cur is not None:
                runs.append(cur); cur = None
        if cur is not None:
            runs.append(cur)
        for x0, x1 in runs:
            d.rounded_rectangle([x0 - pad, y + int(asc * 0.14), x1 + pad, y + asc + int(desc * 0.5)],
                                radius=int(f.size * 0.14), fill=rgba(hl_color, a))
    # 3) texto
    for ix, tw, txt, hl, first in items:
        col = (C["dark"] if style == "box" else hl_color) if hl else color
        d.text((ix, y), txt, font=f, fill=rgba(col, a))


def draw_block(d, text, f, y, a=1.0, color=None, style="text", align="center", x0=80, maxw=900,
               lh=1.18, stagger=None, t=0.0, start=0.0, slide=40):
    """Bloco de texto com quebra automática. Retorna a altura usada."""
    color = color or C["white"]
    lines = wrap(text, f, maxw)
    step = int(f.size * lh)
    for i, line in enumerate(lines):
        la = a; dy = 0
        if stagger is not None:
            p = eo(prog(t, start + i * stagger, 0.35))
            la = a * p; dy = (1 - p) * slide
        lw = line_w(line, f, f.size * 0.12 if style == "box" else 0)
        x = (W - lw) / 2 if align == "center" else x0
        draw_line(d, line, f, x, y + i * step + dy, la, color, style)
    return len(lines) * step


def text_height(text, f, maxw=900, lh=1.18):
    return len(wrap(text, f, maxw)) * int(f.size * lh)


# ---------- elementos de marca ----------
def draw_logo(d, x, y, s, a=1.0, grow=1.0):
    """Símbolo de barras crescentes. (x,y) = canto inferior esquerdo, s = altura total."""
    bw = s * 0.2; gap = s * 0.09
    for i, h in enumerate([0.38, 0.6, 0.8, 1.0]):
        hh = s * h * eo(clamp(grow * 1.6 - i * 0.2))
        if hh < 2:
            continue
        bx = x + i * (bw + gap)
        d.rounded_rectangle([bx, y - hh, bx + bw, y], radius=bw * 0.35, fill=rgba(C["lime"], a))


def make_background():
    img = Image.new("RGB", (W, H))
    top, bot = C["bg2"], C["bg"]
    px = img.load()
    for yy in range(H):
        k = yy / H
        col = tuple(int(top[i] * (1 - k) + bot[i] * k) for i in range(3))
        for xx in range(W):
            px[xx, yy] = col
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W - 520, -320, W + 380, 520], fill=(60, 95, 20))
    gd.ellipse([-420, H - 760, 420, H + 120], fill=(10, 70, 50))
    glow = glow.filter(ImageFilter.GaussianBlur(170))
    img = Image.fromarray(__import__("numpy").clip(
        __import__("numpy").asarray(img, dtype="int16") + __import__("numpy").asarray(glow, dtype="int16") // 2,
        0, 255).astype("uint8"))
    d = ImageDraw.Draw(img, "RGBA")
    for gx in range(0, W, 90):
        d.line([(gx, 0), (gx, H)], fill=(255, 255, 255, 7))
    for gy in range(0, H, 90):
        d.line([(0, gy), (W, gy)], fill=(255, 255, 255, 7))
    return img


def draw_chrome(d, T, total, tag):
    # barra de progresso
    d.rectangle([0, 0, W, 9], fill=(255, 255, 255, 25))
    d.rectangle([0, 0, int(W * T / total), 9], fill=rgba(C["lime"], 1))
    # marca + tag (fora das áreas cobertas pela interface do Shorts)
    draw_logo(d, 80, 212, 46)
    d.text((152, 170), "FURTUNATOS", font=font("xbold", 34), fill=rgba(C["white"], 0.95))
    if tag:
        f = font("bold", 26)
        tw = f.getlength(tag.upper())
        x1 = W - 80 - tw - 44
        d.rounded_rectangle([x1, 168, W - 80, 216], radius=24, outline=rgba(C["lime"], 0.9), width=3)
        d.text((x1 + 22, 176), tag.upper(), font=f, fill=rgba(C["lime"], 1))


# ---------- cenas ----------
def scene_hook(d, s, t, dur, A, oy):
    y = 700 + oy
    if s.get("tag"):
        f = font("bold", 40)
        tw = f.getlength(s["tag"])
        p = eo(prog(t, 0, 0.3))
        d.text(((W - tw) / 2, y - 110), s["tag"], font=f, fill=rgba(C["muted"], A * p))
    f = font("black", s.get("tamanho", 108))
    h = draw_block(d, s["texto"], f, y, A, style="box", stagger=0.14, t=t, start=0.05, lh=1.2)
    if s.get("sub"):
        draw_block(d, s["sub"], font("semi", 46), y + h + 50, A * eo(prog(t, 0.5, 0.4)), color=C["muted"])


def syntax_spans(formula):
    spans = []
    for m in re.finditer(r'("[^"]*"?)|([A-ZÇÃÕÁÉÍÓÚ][A-ZÇÃÕÁÉÍÓÚ0-9\.]*(?=\())|(\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)|(\[[^\]]*\]?)|(\d+[\.,]?\d*)|(.)', formula):
        txt = m.group(0)
        if m.group(1): col = C["str"]
        elif m.group(2): col = C["fn"]
        elif m.group(3) or m.group(4): col = C["ref"]
        elif m.group(5): col = C["num"]
        else: col = C["white"]
        spans.append((txt, col))
    return spans


def wrap_formula(formula, maxchars):
    """Quebra a fórmula depois de ';' ou ',' quando passa do limite."""
    lines, cur = [], ""
    parts = re.split(r"(?<=[;,])\s*", formula)
    for p in parts:
        if cur and len(cur) + len(p) > maxchars:
            lines.append(cur); cur = "  " + p
        else:
            cur += p
    if cur:
        lines.append(cur)
    return lines


def scene_formula(d, s, t, dur, A, oy):
    y = 470 + oy
    if s.get("titulo"):
        y += draw_block(d, s["titulo"], font("xbold", 64), y, A, stagger=0.1, t=t) + 50
    fm = font("mono", s.get("tamanho", 46))
    cw = fm.getlength("M")
    maxchars = int(820 / cw)
    lines = wrap_formula(s["formula"], maxchars)
    lh = int(fm.size * 1.5)
    card_h = lh * len(lines) + 120
    p_card = eo(prog(t, 0.1, 0.35))
    d.rounded_rectangle([80, y, W - 80, y + card_h], radius=28, fill=rgba(C["card"], A * p_card),
                        outline=rgba(C["line"], A * p_card), width=3)
    for i, col in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([112 + i * 34, y + 26, 132 + i * 34, y + 46], fill=rgba(col, A * p_card * 0.9))
    d.text((W - 80 - 32 - font("med", 26).getlength("fx"), y + 20), "fx", font=font("med", 26), fill=rgba(C["muted"], A * p_card))
    total_chars = sum(len(l) for l in lines)
    type_dur = s.get("digitacao", min(2.2, 0.035 * total_chars + 0.4))
    shown = int(total_chars * prog(t, 0.45, type_dur))
    count = 0
    cursor_pos = None
    for i, line in enumerate(lines):
        x = 120; yy = y + 80 + i * lh
        for txt, col in syntax_spans(line):
            for ch in txt:
                if count >= shown:
                    break
                d.text((x, yy), ch, font=fm, fill=rgba(col, A))
                x += cw; count += 1
        if count <= shown:
            cursor_pos = (x, yy)
        if count >= shown and cursor_pos is None:
            cursor_pos = (x, yy)
    if cursor_pos and (int(t * 2.5) % 2 == 0 or shown < total_chars):
        d.rectangle([cursor_pos[0] + 2, cursor_pos[1] + 4, cursor_pos[0] + 6, cursor_pos[1] + fm.size + 6], fill=rgba(C["lime"], A))
    y += card_h + 50
    t_after = 0.45 + type_dur + 0.15
    for k, item in enumerate(s.get("explica", [])):
        p = eo(prog(t, t_after + k * 0.45, 0.35))
        if p <= 0:
            continue
        f1 = font("mono", 36); f2 = font("semi", 38)
        k_w = f1.getlength(item[0]) + 40
        yy = y + (1 - p) * 30
        d.rounded_rectangle([80, yy, 80 + k_w, yy + 64], radius=16, fill=rgba(C["lime"], A * p))
        d.text((100, yy + 12), item[0], font=f1, fill=rgba(C["dark"], A * p))
        hh = draw_block(d, item[1], f2, yy + 10, A * p, align="left", x0=80 + k_w + 24, maxw=W - 80 - (80 + k_w + 24))
        y += max(84, hh + 24)
    if s.get("legenda"):
        draw_block(d, s["legenda"], font("semi", 44), y + 30, A * eo(prog(t, t_after, 0.4)), color=C["muted"])


def scene_tabela(d, s, t, dur, A, oy):
    y = 400 + oy
    if s.get("titulo"):
        y += draw_block(d, s["titulo"], font("xbold", 60), y, A, stagger=0.1, t=t) + 44
    cols, rows = s["colunas"], s["linhas"]
    n = len(cols)
    widths = s.get("larguras") or [1] * n
    tw = W - 160
    ws = [tw * w / sum(widths) for w in widths]
    xs = [80 + sum(ws[:i]) for i in range(n)]
    rh = 100
    fh, fc = font("bold", 38), font("med", 42)
    p0 = eo(prog(t, 0.15, 0.3))
    d.rounded_rectangle([80, y, W - 80, y + rh], radius=18, fill=rgba(C["card2"], A * p0))
    for i, c in enumerate(cols):
        d.text((xs[i] + 24, y + 28), c, font=fh, fill=rgba(C["lime"], A * p0))
    busca = s.get("busca")  # {"coluna": i, "linha": j, "retorno": k, "resultado": "..."}
    t_scan = 0.3 + 0.12 * len(rows) + 0.2
    scan_dur = 0.25 * (busca["linha"] + 1) if busca else 0
    for j, r in enumerate(rows):
        p = eo(prog(t, 0.3 + j * 0.12, 0.3))
        yy = y + rh * (j + 1) + 8 * (j + 1)
        bg = C["card"]
        d.rounded_rectangle([80, yy + (1 - p) * 30, W - 80, yy + rh + (1 - p) * 30], radius=18, fill=rgba(bg, A * p))
        matched = busca and j == busca["linha"] and t >= t_scan + scan_dur
        for i, c in enumerate(r):
            col = C["white"]
            if matched and i == busca["retorno"]:
                col = C["dark"]
                pm = eback(prog(t, t_scan + scan_dur + 0.25, 0.35))
                if pm > 0:
                    pad = 8 * pm
                    d.rounded_rectangle([xs[i] + 8 - pad, yy + 10 - pad / 2, xs[i] + ws[i] - 8 + pad, yy + rh - 10 + pad / 2],
                                        radius=14, fill=rgba(C["lime"], A))
                else:
                    col = C["white"]
            d.text((xs[i] + 24, yy + 26 + (1 - p) * 30), str(c), font=fc, fill=rgba(col, A * p))
        if matched:
            d.rounded_rectangle([80, yy, W - 80, yy + rh], radius=18, outline=rgba(C["lime"], A), width=4)
    if busca:
        # scanner percorrendo a coluna de busca
        ps = prog(t, t_scan, scan_dur)
        if 0 < ps < 1 or (ps >= 1 and t < t_scan + scan_dur + 0.25):
            jj = min(busca["linha"], int(ps * (busca["linha"] + 1)))
            yy = y + rh * (jj + 1) + 8 * (jj + 1)
            i = busca["coluna"]
            d.rounded_rectangle([xs[i] + 6, yy + 6, xs[i] + ws[i] - 6, yy + rh - 6], radius=14, outline=rgba(C["ref"], A), width=4)
        # selo da busca
        pb = eo(prog(t, t_scan - 0.2, 0.3))
        yb = y + (rh + 8) * (len(rows) + 1) + 40
        lbl = s.get("rotulo_busca", "Buscando")
        f = font("semi", 38)
        txt = f"{lbl}: "
        d.text((80, yb), txt, font=f, fill=rgba(C["muted"], A * pb))
        d.text((80 + f.getlength(txt), yb), str(busca.get("valor", "")), font=font("bold", 38), fill=rgba(C["ref"], A * pb))
        pr = eback(prog(t, t_scan + scan_dur + 0.5, 0.4))
        if pr > 0 and busca.get("resultado"):
            yr = yb + 80
            f2 = font("black", 64)
            label = busca["resultado"]
            lw = f2.getlength(label)
            sc = 0.85 + 0.15 * pr
            d.rounded_rectangle([80, yr, 80 + (lw + 60) * sc, yr + 100 * sc], radius=24, fill=rgba(C["lime"], A * clamp(pr)))
            d.text((110, yr + 14), label, font=font("black", int(64 * sc)), fill=rgba(C["dark"], A * clamp(pr)))
    if s.get("legenda"):
        yl = y + (rh + 8) * (len(rows) + 1) + 40 + (200 if busca else 0)
        draw_block(d, s["legenda"], font("semi", 46), yl, A * eo(prog(t, t_scan + scan_dur + 0.9, 0.4)), color=C["muted"])


def draw_icon(d, x, y, r, ok, a):
    col = C["lime"] if ok else C["red"]
    d.ellipse([x - r, y - r, x + r, y + r], fill=rgba(col, a))
    w = max(5, int(r * 0.22))
    if ok:
        d.line([(x - r * 0.45, y + r * 0.02), (x - r * 0.1, y + r * 0.38), (x + r * 0.5, y - r * 0.35)], fill=rgba(C["dark"], a), width=w, joint="curve")
    else:
        k = r * 0.38
        d.line([(x - k, y - k), (x + k, y + k)], fill=rgba(C["dark"], a), width=w)
        d.line([(x - k, y + k), (x + k, y - k)], fill=rgba(C["dark"], a), width=w)


def scene_lista(d, s, t, dur, A, oy):
    y = 520 + oy
    if s.get("titulo"):
        y += draw_block(d, s["titulo"], font("xbold", 66), y, A, stagger=0.1, t=t, style="box") + 60
    f = font("semi", 48)
    gap = s.get("intervalo", 0.5)
    for k, it in enumerate(s["itens"]):
        p = eo(prog(t, 0.45 + k * gap, 0.35))
        if p <= 0:
            continue
        x = 80 + (1 - p) * -40
        hh = text_height(it["texto"], f, maxw=760)
        card_h = max(120, hh + 52)
        d.rounded_rectangle([x, y, W - 80, y + card_h], radius=24, fill=rgba(C["card"], A * p))
        pi = eback(prog(t, 0.55 + k * gap, 0.35))
        draw_icon(d, x + 70, y + card_h / 2, 32 * clamp(pi, 0, 1.2), it.get("ok", True), A * p)
        draw_block(d, it["texto"], f, y + (card_h - hh) / 2 + 2, A * p, align="left", x0=x + 130, maxw=760)
        y += card_h + 26


def fmt_num(v, s):
    dec = s.get("decimais", 0)
    txt = f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s.get("prefixo", "") + txt + s.get("sufixo", "")


def scene_grafico(d, s, t, dur, A, oy):
    y = 440 + oy
    if s.get("titulo"):
        y += draw_block(d, s["titulo"], font("xbold", 62), y, A, stagger=0.1, t=t) + 70
    bars = s["barras"]
    mx = max(b["valor"] for b in bars) or 1
    fl, fv = font("semi", 38), font("bold", 38)
    bh = 78
    maxw = W - 160 - 40
    for k, b in enumerate(bars):
        p = eo(prog(t, 0.4 + k * 0.18, 0.9))
        pa = eo(prog(t, 0.3 + k * 0.18, 0.3))
        d.text((80, y), b["rotulo"], font=fl, fill=rgba(C["white"], A * pa))
        yb = y + 56
        d.rounded_rectangle([80, yb, W - 80, yb + bh], radius=18, fill=rgba(C["card"], A * pa))
        w = maxw * b["valor"] / mx * p
        destaque = s.get("destaque") == k
        if w > 4:
            d.rounded_rectangle([80, yb, 80 + 40 + w, yb + bh], radius=18,
                                fill=rgba(C["lime"] if destaque or s.get("destaque") is None else C["line"], A))
        val = fmt_num(b["valor"] * p, s)
        vw = fv.getlength(val)
        tx = 80 + 40 + w - vw - 24
        incol = C["dark"] if (destaque or s.get("destaque") is None) else C["white"]
        if tx < 100:
            tx = 80 + 40 + w + 20; incol = C["white"]
        d.text((tx, yb + 18), val, font=fv, fill=rgba(incol, A * pa))
        y += 56 + bh + 40
    if s.get("legenda"):
        draw_block(d, s["legenda"], font("semi", 44), y + 30, A * eo(prog(t, 0.6 + len(bars) * 0.18 + 0.6, 0.4)), color=C["muted"])


def scene_cta(d, s, t, dur, A, oy):
    g = prog(t, 0.05, 0.9)
    draw_logo(d, W / 2 - 115, 760 + oy, 230, A, grow=g)
    pw = eo(prog(t, 0.45, 0.4))
    f = font("black", 92)
    tw = f.getlength("FURTUNATOS")
    d.text(((W - tw) / 2, 800 + oy + (1 - pw) * 30), "FURTUNATOS", font=f, fill=rgba(C["white"], A * pw))
    f2 = font("med", 34)
    sub = "BUSINESS INTELLIGENCE"
    d.text(((W - f2.getlength(sub)) / 2, 912 + oy), sub, font=f2, fill=rgba(C["lime"], A * pw))
    if s.get("texto"):
        draw_block(d, s["texto"], font("xbold", 60), 1040 + oy, A * eo(prog(t, 0.8, 0.4)), style="box")
    if s.get("sub"):
        draw_block(d, s["sub"], font("semi", 42), 1230 + oy, A * eo(prog(t, 1.1, 0.4)), color=C["muted"])


SCENES = {"hook": scene_hook, "formula": scene_formula, "tabela": scene_tabela,
          "lista": scene_lista, "grafico": scene_grafico, "cta": scene_cta}


# ---------- montagem ----------
def render(roteiro_path, out_path, preview_dir=None):
    with open(roteiro_path, encoding="utf-8") as fh:
        r = json.load(fh)
    scenes = r["cenas"]
    for s in scenes:
        if s["tipo"] not in SCENES:
            raise ValueError(f"Tipo de cena desconhecido: {s['tipo']}")
    starts, acc = [], 0.0
    for s in scenes:
        starts.append(acc); acc += float(s.get("dur", 4))
    total = acc
    nframes = int(total * FPS)
    bg = make_background()
    tmp = tempfile.mkdtemp()
    wav = os.path.join(tmp, "trilha.wav")
    seed = sum(ord(ch) for ch in r.get("id", "x"))
    music.generate(total, wav, seed=seed, scene_times=starts[1:])
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    preview_frames = set()
    if preview_dir:
        os.makedirs(preview_dir, exist_ok=True)
        for st, s in zip(starts, scenes):
            preview_frames.add(int((st + float(s.get("dur", 4)) * 0.8) * FPS))
    tag = r.get("tag", "")
    for fi in range(nframes):
        T = fi / FPS
        idx = max(i for i, st in enumerate(starts) if st <= T)
        s = scenes[idx]; dur = float(s.get("dur", 4)); t = T - starts[idx]
        enter = eo(prog(t, 0, 0.3)) if idx > 0 else 1.0
        leave = 1 - eo(prog(t, dur - 0.28, 0.28)) if idx < len(scenes) - 1 else 1.0
        A = min(enter, leave)
        oy = (1 - enter) * 70 - (1 - leave) * 70
        frame = bg.copy()
        d = SafeDraw(frame, "RGBA")
        draw_chrome(d, T, total, tag)
        SCENES[s["tipo"]](d, s, t, dur, A, oy)
        proc.stdin.write(frame.tobytes())
        if fi in preview_frames:
            frame.save(os.path.join(preview_dir, f"cena_{idx + 1:02d}.png"))
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg falhou")
    return total


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    prev = sys.argv[3] if len(sys.argv) > 3 else None
    dur = render(sys.argv[1], sys.argv[2], prev)
    print(f"OK: {sys.argv[2]} ({dur:.1f}s)")
