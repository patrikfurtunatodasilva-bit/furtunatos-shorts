#!/usr/bin/env python3
"""Furtunatos — renderiza um roteiro longo (JSON) em vídeo 1920x1080 com narração neural, trilha e capítulos.

Uso:
  python3 engine/render_longo.py longos/AAAA-MM-DD-slug.json saida/video.mp4 [pasta_preview] [--sem-voz] [--so-preview]

  --sem-voz     usa silêncio no lugar da voz (teste sem internet)
  --so-preview  gera só os PNGs de prévia e a thumbnail, sem o MP4 (rápido)

Gera também a thumbnail (mesmo nome do vídeo, .png) e um .capitulos.json com os tempos reais de cada capítulo.
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import music  # noqa: E402
import voz  # noqa: E402
from render import (C, clamp, draw_icon, draw_line, draw_logo, eback, eo, font, line_w, prog,  # noqa: E402
                    rgba, wrap)

W, H, FPS = 1920, 1080, 30
X0, X1 = 120, 1800          # margens laterais
CY0, CY1 = 290, 860         # área de conteúdo
CW = X1 - X0
C2 = dict(C, kw=(196, 160, 255), com=(110, 150, 132))
LIMITE_SEG = 595            # teto do vídeo (10 min), com folga
CARD_CAP = 1.6              # duração da vinheta de capítulo
OUTRO = 5.0
PAD_ANTES, PAD_DEPOIS = 0.30, 0.55
ROTULOS = {"diagrama_arquitetura": "ARQUITETURA", "bloco_codigo": "CÓDIGO", "grafico_kpi": "KPI",
           "comparacao_tabela": "COMPARAÇÃO", "card_conceito": "CONCEITO"}


# ---------------------------------------------------------------- desenho seguro
class SafeDraw(ImageDraw.ImageDraw):
    """O Pillow desenha texto com alpha 0 como opaco; aqui tinta invisível é simplesmente ignorada."""

    def text(self, xy, text, fill=None, *args, **kwargs):
        if isinstance(fill, tuple) and len(fill) == 4 and fill[3] <= 0:
            return
        return super().text(xy, text, fill, *args, **kwargs)


def Draw(img):
    return SafeDraw(img, "RGBA")


# ---------------------------------------------------------------- texto
_wrap_cache = {}
_wrap_orig = wrap


def wrap(text, f, maxw):  # noqa: F811 — versão com cache (o mesmo texto é medido a cada quadro)
    k = (text, id(f), int(maxw))
    if k not in _wrap_cache:
        _wrap_cache[k] = _wrap_orig(text, f, maxw)
    return _wrap_cache[k]


def block(d, text, f, y, a=1.0, color=None, align="left", x0=X0, maxw=CW, lh=1.22, style="text",
          stagger=None, t=0.0, start=0.0, slide=24, max_lines=None):
    color = color or C["white"]
    lines = wrap(text, f, maxw)
    if max_lines:
        lines = lines[:max_lines]
    step = int(f.size * lh)
    for i, line in enumerate(lines):
        la, dy = a, 0
        if stagger is not None:
            p = eo(prog(t, start + i * stagger, 0.35)); la = a * p; dy = (1 - p) * slide
        lw = line_w(line, f, f.size * 0.12 if style == "box" else 0)
        x = x0 + (maxw - lw) / 2 if align == "center" else x0
        draw_line(d, line, f, x, y + i * step + dy, la, color, style)
    return len(lines) * step


def block_h(text, f, maxw, lh=1.22):
    return len(wrap(text, f, maxw)) * int(f.size * lh)


def fit_font(name, text, maxw, maxh, start, minimo=20, lh=1.22):
    s = start
    while s > minimo:
        f = font(name, s)
        if block_h(text, f, maxw, lh) <= maxh:
            return f
        s -= 2
    return font(name, minimo)


def plain(text):
    return text.replace("*", "")


# ---------------------------------------------------------------- fundo e moldura
def make_background():
    yy = np.linspace(0, 1, H)[:, None, None]
    top, bot = np.array(C["bg2"], float), np.array(C["bg"], float)
    arr = np.broadcast_to(top * (1 - yy) + bot * yy, (H, W, 3)).copy()
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W - 700, -500, W + 300, 420], fill=(60, 95, 20))
    gd.ellipse([-500, H - 520, 500, H + 380], fill=(10, 70, 50))
    glow = glow.filter(ImageFilter.GaussianBlur(200))
    arr = np.clip(arr + np.asarray(glow, float) / 2, 0, 255).astype("uint8")
    img = Image.fromarray(arr)
    d = Draw(img)
    for gx in range(0, W, 80):
        d.line([(gx, 0), (gx, H)], fill=(255, 255, 255, 6))
    for gy in range(0, H, 80):
        d.line([(0, gy), (W, gy)], fill=(255, 255, 255, 6))
    return img


def draw_header(d, cap_label):
    draw_logo(d, X0, 96, 34)
    d.text((X0 + 54, 64), "FURTUNATOS", font=font("xbold", 27), fill=rgba(C["white"], 0.95))
    if cap_label:
        f = font("semi", 24)
        d.text((X1 - f.getlength(cap_label), 68), cap_label, font=f, fill=rgba(C["muted"], 0.95))


def draw_progress(d, T, total):
    d.rectangle([0, 0, W, 6], fill=(255, 255, 255, 22))
    d.rectangle([0, 0, int(W * T / total), 6], fill=rgba(C["lime"], 1))


def draw_scene_title(d, cena, t, A):
    ev = cena.get("elemento_visual", {})
    tipo = cena.get("tipo_visual", "card_conceito")
    sub = (ev.get("linguagem_ou_subtipo") or "").strip().upper()
    pill = sub if tipo == "bloco_codigo" and sub else ROTULOS.get(tipo, "")
    p = eo(prog(t, 0.05, 0.35))
    f = font("bold", 22)
    if pill:
        pw = f.getlength(pill) + 36
        d.rounded_rectangle([X0, 128, X0 + pw, 166], radius=19, outline=rgba(C["lime"], A * p), width=2)
        d.text((X0 + 18, 135), pill, font=f, fill=rgba(C["lime"], A * p))
    titulo = ev.get("titulo_tela", "")
    if titulo:
        block(d, titulo, font("xbold", 56), 182, A, maxw=CW, stagger=0.08, t=t, start=0.1, max_lines=1)


def draw_destaque(d, texto, t, dur, A):
    if not texto:
        return
    t0 = min(dur * 0.55, max(1.2, dur - 3.5))
    p = eo(prog(t, t0, 0.45))
    if p <= 0:
        return
    f = fit_font("semi", texto, CW - 260, 90, 36, 26, lh=1.25)
    h = block_h(texto, f, CW - 260, 1.25)
    y1 = 1015; y0 = y1 - h - 44
    dy = (1 - p) * 26
    d.rounded_rectangle([X0, y0 + dy, X1, y1 + dy], radius=20, fill=rgba(C["card"], A * p * 0.96),
                        outline=rgba(C["line"], A * p), width=2)
    d.rounded_rectangle([X0, y0 + dy, X0 + 10, y1 + dy], radius=5, fill=rgba(C["lime"], A * p))
    fl = font("black", 22)
    d.text((X0 + 40, y0 + dy + 22 + (h - 30) / 2), "INSIGHT", font=fl, fill=rgba(C["lime"], A * p))
    block(d, texto, f, y0 + dy + 22, A * p, x0=X0 + 200, maxw=CW - 260, lh=1.25)


# ---------------------------------------------------------------- realce de sintaxe
SQL_KW = set("""SELECT FROM WHERE GROUP BY ORDER JOIN LEFT RIGHT INNER OUTER FULL CROSS ON AS AND OR NOT IN IS NULL
CASE WHEN THEN ELSE END WITH OVER PARTITION HAVING LIMIT TOP DISTINCT UNION ALL INSERT INTO VALUES UPDATE SET
DELETE CREATE TABLE VIEW INDEX PRIMARY KEY FOREIGN REFERENCES DESC ASC BETWEEN LIKE EXISTS ROWS RANGE PRECEDING
FOLLOWING CURRENT ROW UNBOUNDED QUALIFY FETCH OFFSET NEXT ONLY ALTER DROP TRUNCATE MERGE USING MATCHED""".split())
DAX_KW = set("VAR RETURN EVALUATE DEFINE MEASURE ORDER BY ASC DESC TRUE FALSE IN NOT AND OR".split())
PY_KW = set("""def return import from as for in if else elif while class with lambda True False None and or not is
try except finally raise yield pass break continue global async await""".split())
M_KW = set("let in each if then else and or not true false null type as try otherwise".split())


def code_spans(line, lang):
    lang = (lang or "").lower()
    if lang == "python":
        com = r"#.*"
    elif lang in ("sql",):
        com = r"--.*"
    elif lang in ("dax",):
        com = r"(?://|--).*"
    elif lang in ("m", "powerquery", "power query"):
        com = r"//.*"
    else:
        com = r"(?:--|//|#).*"
    pat = (rf"(?P<com>{com})|(?P<str>\"[^\"]*\"?|'[^']*'?)|(?P<ref>\[[^\]]*\]?)|"
           r"(?P<fn>[A-Za-z_][A-Za-z0-9_\.]*(?=\s*\())|(?P<word>[A-Za-z_][A-Za-z0-9_\.]*)|"
           r"(?P<num>\d+(?:[\.,]\d+)?)|(?P<ws>\s+)|(?P<oth>.)")
    out = []
    for m in re.finditer(pat, line):
        k = m.lastgroup; txt = m.group(0)
        col = C["white"]
        if k == "com":
            col = C2["com"]
        elif k == "str":
            col = C["str"] if not (lang == "dax" and txt.startswith("'")) else C["ref"]
        elif k == "ref":
            col = C["ref"]
        elif k == "fn":
            col = C2["kw"] if (lang == "sql" and txt.upper() in SQL_KW) else C["fn"]
        elif k == "word":
            up = txt.upper()
            if (lang == "sql" and up in SQL_KW) or (lang == "dax" and up in DAX_KW) or \
               (lang == "python" and txt in PY_KW) or (lang in ("m", "powerquery") and txt in M_KW):
                col = C2["kw"]
            elif lang not in ("sql", "dax", "python", "m", "powerquery") and up in SQL_KW | DAX_KW:
                col = C2["kw"]
        elif k == "num":
            col = C["num"]
        out.append((txt, col))
    return out


# ---------------------------------------------------------------- cenas
def reveal_window(dur):
    return max(1.0, min(dur * 0.5, dur - 2.0))


def sc_codigo(d, ev, t, dur, A):
    linhas = [l.rstrip() for l in ev.get("conteudo_visual", [])] or [""]
    lang = ev.get("linguagem_ou_subtipo", "")
    n = len(linhas)
    y0, y1 = CY0, CY1
    p = eo(prog(t, 0.1, 0.35))
    d.rounded_rectangle([X0, y0, X1, y1], radius=26, fill=rgba((8, 36, 27), A * p), outline=rgba(C["line"], A * p), width=2)
    d.rounded_rectangle([X0, y0, X1, y0 + 58], radius=26, fill=rgba(C["card"], A * p))
    d.rectangle([X0, y0 + 30, X1, y0 + 58], fill=rgba(C["card"], A * p))
    for i, col in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([X0 + 28 + i * 32, y0 + 20, X0 + 46 + i * 32, y0 + 38], fill=rgba(col, A * p * 0.9))
    fl = font("semi", 22)
    lab = (lang or "código").upper()
    d.text((X1 - 30 - fl.getlength(lab), y0 + 16), lab, font=fl, fill=rgba(C["muted"], A * p))
    avail_h = (y1 - y0) - 58 - 50
    maxlen = max(len(l) for l in linhas) or 1
    size = int(min(36, avail_h / (n * 1.5), (CW - 150) / (maxlen * 0.61)))
    size = max(18, size)
    fm = font("mono", size)
    cw = fm.getlength("M"); lh = int(size * 1.5)
    fnum = font("mono", max(16, int(size * 0.8)))
    block_hh = lh * n
    top = y0 + 58 + (avail_h + 50 - block_hh) / 2
    win = reveal_window(dur)
    step = min(0.55, win / max(1, n))
    cursor = None
    for i, line in enumerate(linhas):
        tl = 0.45 + i * step
        if t < tl:
            break
        yy = top + i * lh
        d.text((X0 + 40, yy + (size - fnum.size) * 0.6), f"{i + 1:>2}", font=fnum, fill=rgba(C2["com"], A * 0.8))
        shown = int(len(line) * prog(t, tl, step * 0.85)) if step > 0 else len(line)
        x = X0 + 110; cnt = 0
        for txt, col in code_spans(line, lang):
            if cnt >= shown:
                break
            part = txt[: shown - cnt]
            d.text((x, yy), part, font=fm, fill=rgba(col, A))
            x += cw * len(part); cnt += len(part)
        cursor = (x, yy)
    done = t >= 0.45 + n * step
    if cursor and (not done or int(t * 2) % 2 == 0) and not done:
        d.rectangle([cursor[0] + 2, cursor[1] + 4, cursor[0] + 5, cursor[1] + size + 4], fill=rgba(C["lime"], A))
    return 0.45 + n * step + 0.1


def parse_cell_icon(cell):
    c = cell.strip()
    for sym, ok in (("✓", True), ("✔", True), ("✗", False), ("✘", False), ("❌", False), ("✅", True)):
        if c.startswith(sym):
            return c[len(sym):].strip(), ok
    return c, None


def sc_tabela(d, ev, t, dur, A):
    rows = [[c.strip() for c in l.split("|")] for l in ev.get("conteudo_visual", []) if l.strip()]
    rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c or "-") for c in r)]  # ignora |---|
    if not rows:
        return 0
    nc = max(len(r) for r in rows)
    rows = [r + [""] * (nc - len(r)) for r in rows]
    lens = [max(len(plain(r[i])) for r in rows) for i in range(nc)]
    weights = [min(40, max(8, L)) for L in lens]
    ws = [CW * w / sum(weights) for w in weights]
    xs = [X0 + sum(ws[:i]) for i in range(nc)]
    pad = 26
    size = 36
    while True:
        fh, fc = font("bold", size), font("med", size)
        hs = []
        for j, r in enumerate(rows):
            f = fh if j == 0 else fc
            hs.append(max(block_h(parse_cell_icon(c)[0] or " ", f, ws[i] - 2 * pad - 44, 1.2) for i, c in enumerate(r)) + 34)
        total = sum(hs) + 8 * (len(rows) - 1)
        largura_ok = all(max((fc.getlength(w) for w in parse_cell_icon(c)[0].replace("*", "").split()), default=0)
                         <= ws[i] - 2 * pad - 44 for r in rows for i, c in enumerate(r))
        if (total <= CY1 - CY0 and largura_ok) or size <= 22:
            break
        size -= 2
    y = CY0 + max(0, (CY1 - CY0 - total) / 2)
    win = reveal_window(dur)
    step = min(0.6, win / max(1, len(rows)))
    for j, r in enumerate(rows):
        p = eo(prog(t, 0.3 + j * step, 0.35))
        if p <= 0:
            break
        hh = hs[j]; yy = y + (1 - p) * 20
        head = j == 0
        d.rounded_rectangle([X0, yy, X1, yy + hh], radius=16, fill=rgba(C["card2"] if head else C["card"], A * p))
        for i, c in enumerate(r):
            txt, ok = parse_cell_icon(c)
            f = font("bold" if head or i == 0 else "med", size)
            col = C["lime"] if head else C["white"]
            tx = xs[i] + pad
            if ok is not None:
                draw_icon(d, tx + 16, yy + hh / 2, 16, ok, A * p)
                tx += 44
            th = block_h(txt or " ", f, ws[i] - 2 * pad - (44 if ok is not None else 0), 1.2)
            block(d, txt, f, yy + (hh - th) / 2, A * p, color=col, x0=tx, maxw=ws[i] - 2 * pad - (44 if ok is not None else 0), lh=1.2)
        y += hh + 8
    return 0.3 + len(rows) * step + 0.4


NUM_RE = re.compile(r"-?\d[\d\.,]*")


def to_float(s):
    s = s.strip().rstrip(".,")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse_kpi(line):
    parts = [p.strip() for p in line.split("|")]
    if len(parts) == 1:
        if ":" in line:
            a, b = line.rsplit(":", 1); parts = [a.strip(), b.strip()]
        else:
            parts = [line.strip(), ""]
    label, valtxt = parts[0], parts[1]
    nota = parts[2] if len(parts) > 2 else ""
    hl = label.startswith("*") and label.endswith("*")
    label = plain(label)
    m = NUM_RE.search(valtxt)
    num = to_float(m.group(0)) if m else None
    return {"label": label, "valtxt": valtxt, "nota": nota, "hl": hl, "num": num, "m": m}


def animated_value(k, p):
    if k["num"] is None or p >= 1:
        return k["valtxt"]
    raw = k["m"].group(0).rstrip(".,")
    dec = 0
    mm = re.search(r"[\.,](\d+)$", raw)
    if mm and not re.fullmatch(r"-?\d{1,3}(\.\d{3})+", raw):
        dec = len(mm.group(1))
    v = k["num"] * p
    txt = f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return k["valtxt"][: k["m"].start()] + txt + k["valtxt"][k["m"].start() + len(raw):]


def sc_kpi(d, ev, t, dur, A):
    items = [parse_kpi(l) for l in ev.get("conteudo_visual", []) if l.strip()]
    if not items:
        return 0
    sub = (ev.get("linguagem_ou_subtipo") or "").lower()
    numeric = all(k["num"] is not None for k in items)
    bars = numeric and (len(items) >= 5 or sub in ("barras", "grafico", "gráfico", "bar"))
    anyhl = any(k["hl"] for k in items)
    win = reveal_window(dur)
    if not bars:
        n = len(items); gap = 36
        cwid = (CW - gap * (n - 1)) / n
        ch = 360 if n <= 3 else 330
        y = CY0 + (CY1 - CY0 - ch) / 2
        step = min(0.6, win / n)
        for i, k in enumerate(items):
            p = eback(prog(t, 0.35 + i * step, 0.45)); pa = clamp(p)
            if pa <= 0:
                continue
            x = X0 + i * (cwid + gap)
            hl = k["hl"]
            yy = y + (1 - pa) * 30
            d.rounded_rectangle([x, yy, x + cwid, yy + ch], radius=26,
                                fill=rgba(C["lime"] if hl else C["card"], A * pa),
                                outline=rgba(C["lime"] if (hl or not anyhl) else C["line"], A * pa), width=3)
            colt = C["dark"] if hl else C["muted"]
            fl = fit_font("semi", k["label"], cwid - 70, 80, 32, 22)
            block(d, k["label"], fl, yy + 40, A * pa, color=colt, x0=x + 36, maxw=cwid - 70)
            val = animated_value(k, eo(prog(t, 0.35 + i * step, 1.1)))
            fv = fit_font("black", k["valtxt"] or "-", cwid - 70, 130, 104, 36, lh=1.1)
            block(d, val, fv, yy + ch / 2 - fv.size * 0.55, A * pa, color=C["dark"] if hl else C["lime"],
                  x0=x + 36, maxw=cwid - 70, lh=1.1, max_lines=1)
            if k["nota"]:
                fn = fit_font("med", k["nota"], cwid - 70, 70, 26, 20)
                block(d, k["nota"], fn, yy + ch - 40 - block_h(k["nota"], fn, cwid - 70), A * pa,
                      color=C["dark"] if hl else C["white"], x0=x + 36, maxw=cwid - 70)
        return 0.35 + n * step + 1.1
    # barras verticais
    n = len(items)
    mx = max(k["num"] for k in items) or 1
    base = CY1 - 70; top = CY0 + 50
    slot = CW / n; bw = min(150, slot * 0.6)
    fv, fl = font("bold", 30), font("semi", 26)
    d.line([(X0, base), (X1, base)], fill=rgba(C["line"], A), width=2)
    step = min(0.35, win / n)
    for i, k in enumerate(items):
        p = eo(prog(t, 0.35 + i * step, 0.8))
        cx = X0 + slot * (i + 0.5)
        hgt = (base - top) * max(0, k["num"]) / mx * p
        col = C["lime"] if (k["hl"] or not anyhl) else C["line"]
        if hgt > 2:
            d.rounded_rectangle([cx - bw / 2, base - hgt, cx + bw / 2, base], radius=12, fill=rgba(col, A))
        pa = eo(prog(t, 0.3 + i * step, 0.3))
        val = animated_value(k, p)
        d.text((cx - fv.getlength(val) / 2, base - hgt - 44), val, font=fv, fill=rgba(C["white"], A * pa))
        block(d, k["label"], fl, base + 16, A * pa, color=C["muted"], align="center", x0=cx - slot / 2 + 6,
              maxw=slot - 12, lh=1.15, max_lines=2)
    return 0.35 + n * step + 0.8


def parse_node(txt):
    txt = txt.strip()
    if ":" in txt:
        a, b = txt.split(":", 1)
        if len(a) <= 40:
            return a.strip(), b.strip()
    return txt, ""


def arrow(d, pts, col, w=4, head=16, p=1.0):
    """Polilinha com seta no fim, desenhada até a fração p do comprimento."""
    segs = list(zip(pts[:-1], pts[1:]))
    L = sum(math.dist(a, b) for a, b in segs) or 1
    rem = L * clamp(p)
    last = None
    for a, b in segs:
        sl = math.dist(a, b)
        if rem <= 0:
            break
        k = min(1, rem / sl) if sl else 1
        e = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        d.line([a, e], fill=col, width=w)
        last = (a, e); rem -= sl
    if last and p >= 0.98:
        a, e = last
        ang = math.atan2(e[1] - a[1], e[0] - a[0])
        p1 = (e[0] - head * math.cos(ang - 0.45), e[1] - head * math.sin(ang - 0.45))
        p2 = (e[0] - head * math.cos(ang + 0.45), e[1] - head * math.sin(ang + 0.45))
        d.polygon([e, p1, p2], fill=col)


def draw_node(d, x, y, nw, nh_, name, det, p, A, centro=False):
    pa = clamp(p)
    sc = 0.9 + 0.1 * p
    cx, cy = x + nw / 2, y + nh_ / 2
    bx0, by0 = cx - nw / 2 * sc, cy - nh_ / 2 * sc
    bx1, by1 = cx + nw / 2 * sc, cy + nh_ / 2 * sc
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=22, fill=rgba(C["lime"] if centro else C["card"], A * pa),
                        outline=rgba(C["lime"] if centro else C["line"], A * pa), width=2)
    if not centro:
        d.rounded_rectangle([bx0, by0, bx1, by0 + 10], radius=5, fill=rgba(C["lime"], A * pa))
    fnm = fit_font("bold" if not centro else "black", name, nw - 40, nh_ * 0.45, 34, 20, lh=1.15)
    hn = block_h(name, fnm, nw - 40, 1.15)
    fdt = fit_font("med", det, nw - 40, nh_ * 0.42, 24, 16, lh=1.2) if det else None
    hd = block_h(det, fdt, nw - 40, 1.2) if det else 0
    ty = cy - (hn + (12 + hd if det else 0)) / 2 + 4
    block(d, name, fnm, ty, A * pa, color=C["dark"] if centro else C["white"], align="center", x0=x + 20, maxw=nw - 40, lh=1.15)
    if det:
        block(d, det, fdt, ty + hn + 12, A * pa, color=C["dark"] if centro else C["muted"], align="center",
              x0=x + 20, maxw=nw - 40, lh=1.2)


def sc_estrela(d, ev, t, dur, A, lines):
    nodes = [parse_node(l) for l in lines][:9]
    centro, sats = nodes[0], nodes[1:]
    cx, cy = W / 2, (CY0 + CY1) / 2
    cw_, ch_ = 340, 170
    sw, sh = 290, 130
    rx, ry = 650, (215 if len(lines) <= 5 else 245)
    n = len(sats)
    win = reveal_window(dur)
    step = min(0.6, win / max(1, n + 1))
    pc = eback(prog(t, 0.35, 0.45))
    posições = []
    for i in range(n):
        ang = -math.pi / 2 + 2 * math.pi * (i + 0.5) / n if n > 2 else (math.pi if i == 0 else 0)
        posições.append((cx + rx * math.cos(ang), cy + ry * math.sin(ang)))
    for i, (sx, sy) in enumerate(posições):
        ts = 0.35 + (i + 1) * step
        pl = prog(t, ts + 0.15, 0.4)
        if pl > 0:
            # linha da dimensão (1) para a fato (*), ponta no centro
            vx, vy = cx - sx, cy - sy
            L = math.hypot(vx, vy) or 1
            ux, uy = vx / L, vy / L
            # recorte nas bordas dos cartões
            k1 = min(cw_ / 2 / max(1e-3, abs(ux)), ch_ / 2 / max(1e-3, abs(uy))) + 10
            a1 = (cx - ux * k1, cy - uy * k1)
            a0 = (sx + ux * min(sw / 2 / max(1e-3, abs(ux)), sh / 2 / max(1e-3, abs(uy))) + ux * 8,
                  sy + uy * min(sw / 2 / max(1e-3, abs(ux)), sh / 2 / max(1e-3, abs(uy))) + uy * 8)
            arrow(d, [a0, a1], rgba(C["lime"], A * 0.9), w=3, head=14, p=pl)
            if pl >= 1 and math.dist(a0, a1) > 150:
                fr = font("bold", 22)
                ox, oy = -uy * 18, ux * 18
                d.text((a0[0] + ux * 16 + ox - 6, a0[1] + uy * 16 + oy - 13), "1", font=fr, fill=rgba(C["muted"], A))
                d.text((a1[0] - ux * 30 + ox - 6, a1[1] - uy * 30 + oy - 13), "*", font=fr, fill=rgba(C["muted"], A))
    draw_node(d, cx - cw_ / 2, cy - ch_ / 2, cw_, ch_, centro[0], centro[1], pc, A, centro=True)
    for i, (sx, sy) in enumerate(posições):
        p = eback(prog(t, 0.35 + (i + 1) * step, 0.45))
        if clamp(p) > 0:
            draw_node(d, sx - sw / 2, sy - sh / 2, sw, sh, sats[i][0], sats[i][1], p, A)
    return 0.35 + (n + 1) * step + 0.6


def sc_diagrama(d, ev, t, dur, A):
    lines = [l for l in ev.get("conteudo_visual", []) if l.strip()]
    if not lines:
        return 0
    if (ev.get("linguagem_ou_subtipo") or "").lower() in ("estrela", "star", "star schema") and len(lines) >= 3:
        return sc_estrela(d, ev, t, dur, A, lines)
    if any("->" in l or "→" in l for l in lines):
        rows = [[parse_node(x) for x in re.split(r"->|→", l) if x.strip()] for l in lines][:3]
        snake = False
    else:
        nodes = [parse_node(l) for l in lines][:10]
        if len(nodes) > 5:
            h = math.ceil(len(nodes) / 2); rows = [nodes[:h], nodes[h:]]
        else:
            rows = [nodes]
        snake = True
    nr = len(rows)
    area = CY1 - CY0
    rh = area / nr
    nh = min(230, rh - 70)
    gap = 90
    pos = []
    for ri, row in enumerate(rows):
        k = len(row)
        nw = min(330, (CW - gap * (k - 1)) / k)
        tw = nw * k + gap * (k - 1)
        x = X0 + (CW - tw) / 2
        y = CY0 + rh * ri + (rh - nh) / 2
        pos.append([(x + i * (nw + gap), y, nw, nh) for i in range(k)])
    order = [(ri, i) for ri in range(nr) for i in range(len(rows[ri]))]
    win = reveal_window(dur)
    step = min(0.7, win / len(order))
    for oi, (ri, i) in enumerate(order):
        x, y, nw, nh_ = pos[ri][i]
        p = eback(prog(t, 0.35 + oi * step, 0.45)); pa = clamp(p)
        # seta vinda do nó anterior
        if oi > 0:
            pr, pi = order[oi - 1]
            pa_arrow = prog(t, 0.35 + oi * step - step * 0.45, step * 0.45)
            px, py, pw, ph = pos[pr][pi]
            if pr == ri:
                pts = [(px + pw + 10, py + ph / 2), (x - 12, y + nh_ / 2)]
                arrow(d, pts, rgba(C["lime"], A), p=pa_arrow)
            elif snake:
                midy = (py + ph + y) / 2
                pts = [(px + pw / 2, py + ph + 10), (px + pw / 2, midy), (x + nw / 2, midy), (x + nw / 2, y - 12)]
                arrow(d, pts, rgba(C["lime"], A), p=pa_arrow)
        if pa <= 0:
            continue
        name, det = rows[ri][i]
        draw_node(d, x, y, nw, nh_, name, det, p, A, centro=name.lower().startswith("f") and name[1:2].isupper())
    return 0.35 + len(order) * step + 0.5


def sc_conceito(d, ev, t, dur, A):
    lines = [l.strip() for l in ev.get("conteudo_visual", []) if l.strip()]
    if not lines:
        return 0
    win = reveal_window(dur)
    head, items = lines[0], lines[1:]
    if not items:
        f = fit_font("xbold", head, CW - 200, CY1 - CY0 - 80, 72, 34)
        h = block_h(head, f, CW - 200)
        y = CY0 + (CY1 - CY0 - h) / 2
        p = eo(prog(t, 0.3, 0.5))
        d.rounded_rectangle([X0, y - 50, X1, y + h + 50], radius=28, fill=rgba(C["card"], A * p))
        d.rounded_rectangle([X0, y - 50, X0 + 12, y + h + 50], radius=6, fill=rgba(C["lime"], A * p))
        block(d, head, f, y, A * p, align="center", x0=X0 + 100, maxw=CW - 200, stagger=0.12, t=t, start=0.3)
        return 1.5
    # cabeçalho do conceito
    fh = fit_font("xbold", head, CW - 90, 130, 46, 28)
    hh = block_h(head, fh, CW - 90)
    p0 = eo(prog(t, 0.25, 0.4))
    y = CY0
    d.rounded_rectangle([X0, y, X1, y + hh + 50], radius=24, fill=rgba(C["card2"], A * p0))
    d.rounded_rectangle([X0, y, X0 + 12, y + hh + 50], radius=6, fill=rgba(C["lime"], A * p0))
    block(d, head, fh, y + 25, A * p0, x0=X0 + 50, maxw=CW - 90)
    y += hh + 50 + 28
    n = len(items)
    cols = 2 if n >= 4 else 1
    rows_n = math.ceil(n / cols)
    gapx, gapy = 28, 20
    iw = (CW - gapx * (cols - 1)) / cols
    ih = min(120, (CY1 - y - gapy * (rows_n - 1)) / rows_n)
    fi = font("semi", 34)
    for k, it in enumerate(items):
        txt, ok = parse_cell_icon(it)
        fi = fit_font("semi", txt, iw - 140, ih - 24, 34 if cols == 1 else 30, 20)
        step = min(0.6, win / n)
        p = eo(prog(t, 0.6 + k * step, 0.4))
        if p <= 0:
            continue
        c, r = k % cols, k // cols
        x = X0 + c * (iw + gapx) + (1 - p) * -30
        yy = y + r * (ih + gapy)
        d.rounded_rectangle([x, yy, x + iw, yy + ih], radius=20, fill=rgba(C["card"], A * p))
        if ok is not None:
            draw_icon(d, x + 52, yy + ih / 2, 24, ok, A * p)
        else:
            fb = font("black", 26); lab = f"{k + 1:02d}"
            d.rounded_rectangle([x + 24, yy + ih / 2 - 24, x + 84, yy + ih / 2 + 24], radius=12, fill=rgba(C["lime"], A * p))
            d.text((x + 54 - fb.getlength(lab) / 2, yy + ih / 2 - 16), lab, font=fb, fill=rgba(C["dark"], A * p))
        th = block_h(txt, fi, iw - 140)
        block(d, txt, fi, yy + (ih - th) / 2, A * p, x0=x + 110, maxw=iw - 140)
    return 0.6 + n * min(0.6, win / n) + 0.4


SCENES = {"bloco_codigo": sc_codigo, "comparacao_tabela": sc_tabela, "grafico_kpi": sc_kpi,
          "diagrama_arquitetura": sc_diagrama, "card_conceito": sc_conceito}


def draw_capitulo(d, num, titulo, t, dur, A):
    p = eo(prog(t, 0.0, 0.4))
    f1 = font("bold", 30)
    lab = f"CAPÍTULO {num:02d}"
    sp = 6
    tw = sum(f1.getlength(ch) + sp for ch in lab) - sp
    x = (W - tw) / 2
    for ch in lab:
        d.text((x, 400 + (1 - p) * 20), ch, font=f1, fill=rgba(C["lime"], A * p)); x += f1.getlength(ch) + sp
    lw = 120 * eo(prog(t, 0.15, 0.5))
    d.rectangle([W / 2 - lw, 456, W / 2 + lw, 460], fill=rgba(C["lime"], A))
    f2 = fit_font("black", titulo, 1500, 240, 96, 48, lh=1.12)
    block(d, titulo, f2, 500, A, align="center", x0=(W - 1500) / 2, maxw=1500, lh=1.12, stagger=0.1, t=t, start=0.15, slide=30)


def draw_outro(d, t, dur, A, texto):
    g = prog(t, 0.05, 0.9)
    draw_logo(d, W / 2 - 80, 420, 160, A, grow=g)
    pw = eo(prog(t, 0.45, 0.4))
    f = font("black", 88)
    tw = f.getlength("FURTUNATOS")
    d.text(((W - tw) / 2, 460 + (1 - pw) * 26), "FURTUNATOS", font=f, fill=rgba(C["white"], A * pw))
    f2 = font("med", 30); sub = "BUSINESS INTELLIGENCE"
    d.text(((W - f2.getlength(sub)) / 2, 566), sub, font=f2, fill=rgba(C["lime"], A * pw))
    block(d, texto, font("xbold", 48), 680, A * eo(prog(t, 0.8, 0.4)), align="center", style="box", x0=200, maxw=W - 400)


# ---------------------------------------------------------------- thumbnail
def thumbnail(r, path):
    TW, TH = 1280, 720
    img = make_background().resize((TW, TH))
    d = Draw(img)
    txt = (r.get("thumbnail_texto") or r.get("tema", "")).strip()
    if "*" not in txt:
        ws = txt.split()
        if ws:
            ws[-1] = f"*{ws[-1]}*"
        txt = " ".join(ws)
    # gráfico decorativo à direita
    glow = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([780, 120, 1260, 600], fill=(198, 244, 50, 70))
    img = img.convert("RGBA")
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))
    d = Draw(img)
    hs = [0.35, 0.55, 0.42, 0.75, 1.0]
    for i, hh in enumerate(hs):
        x = 860 + i * 78; h = 380 * hh
        col = C["lime"] if i == len(hs) - 1 else C["line"]
        d.rounded_rectangle([x, 600 - h, x + 56, 600], radius=14, fill=rgba(col, 1))
    d.line([(840, 610), (1240, 610)], fill=rgba(C["muted"], 0.6), width=4)
    # categoria
    cat = (r.get("categoria") or "").split("|")[0].strip().upper()
    if cat:
        f = font("bold", 30); pw = f.getlength(cat) + 44
        d.rounded_rectangle([64, 60, 64 + pw, 112], radius=26, fill=rgba(C["lime"], 1))
        d.text((86, 68), cat, font=f, fill=rgba(C["dark"], 1))
    # texto principal
    maxw = 760
    s = 132
    while s > 60:
        f = font("black", s)
        lines = wrap(txt, f, maxw)
        if len(lines) * s * 1.12 <= 440 and len(lines) <= 3:
            break
        s -= 4
    y = 150 + (440 - len(lines) * int(s * 1.12)) / 2
    for i, line in enumerate(lines):
        draw_line(d, line, f, 64, y + i * int(s * 1.12), 1.0, C["white"], "box")
    draw_logo(d, 64, 668, 40)
    d.text((124, 632), "FURTUNATOS", font=font("xbold", 32), fill=rgba(C["white"], 1))
    img.convert("RGB").save(path, optimize=True)
    return path


# ---------------------------------------------------------------- montagem
def montar_timeline(r, falas):
    segs, caps = [], []
    T = 0.0
    k = 0
    for ci, cap in enumerate(r["capitulos"]):
        caps.append({"numero": cap.get("numero", ci + 1), "titulo": cap["titulo_capitulo"], "inicio": T})
        if ci > 0:
            segs.append({"kind": "cap", "start": T, "dur": CARD_CAP, "cap": ci}); T += CARD_CAP
        for cena in cap["cenas"]:
            audio = falas[k]; k += 1
            dur = PAD_ANTES + len(audio) / voz.SR + PAD_DEPOIS
            segs.append({"kind": "cena", "start": T, "dur": dur, "cap": ci, "cena": cena, "audio": audio}); T += dur
    segs.append({"kind": "outro", "start": T, "dur": OUTRO, "cap": len(r["capitulos"]) - 1}); T += OUTRO
    return segs, caps, T


def fmt_ts(s):
    s = int(s)
    return f"{s // 60:02d}:{s % 60:02d}"


def mixar_audio(segs, total, r, tmp):
    """Narração + trilha com ducking. Retorna o caminho do WAV final."""
    SR = voz.SR
    n = int(total * SR) + SR
    voice = np.zeros(n, dtype=np.float32)
    for s in segs:
        if s["kind"] == "cena":
            st = int((s["start"] + PAD_ANTES) * SR)
            a = s["audio"]; voice[st:st + len(a)] += a[: max(0, n - st)]
    pk = np.max(np.abs(voice)) or 1
    voice = voice / pk * 0.89
    trilha = os.path.join(tmp, "trilha.wav")
    music.generate(total, trilha, seed=sum(ord(ch) for ch in r.get("id", "x")),
                   scene_times=[s["start"] for s in segs if s["kind"] in ("cap", "outro")])
    with wave.open(trilha, "rb") as wf:
        m = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32).reshape(-1, 2) / 32768.0
    m = np.vstack([m, np.zeros((max(0, n - len(m)), 2), np.float32)])[:n]
    # ducking: trilha alta sem voz, baixa com voz
    gain = np.full(n, 0.10, np.float32)
    for s in segs:
        if s["kind"] == "cena":
            a, b = int(s["start"] * SR), int((s["start"] + s["dur"]) * SR)
            gain[a:b] = 0.075
        else:
            a, b = int(s["start"] * SR), int((s["start"] + s["dur"]) * SR)
            gain[a:b] = 0.32
    kern = np.ones(int(0.25 * SR), np.float32) / int(0.25 * SR)
    gain = np.convolve(gain, kern, mode="same")
    mix = m * gain[:, None] + voice[:, None]
    mix = np.clip(mix, -1, 1)
    wav_final = os.path.join(tmp, "final.wav")
    with wave.open(wav_final, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes((mix * 32767).astype(np.int16).tobytes())

    return wav_final


def render(roteiro_path, out_path, preview_dir=None, sem_voz=False, so_preview=False):
    with open(roteiro_path, encoding="utf-8") as fh:
        r = json.load(fh)
    cenas = [c for cap in r["capitulos"] for c in cap["cenas"]]
    for c in cenas:
        if c.get("tipo_visual") not in SCENES:
            raise ValueError(f"tipo_visual desconhecido: {c.get('tipo_visual')}")
    textos = [c["narracao"].strip() for c in cenas]
    tmp = tempfile.mkdtemp()
    nome_voz = r.get("voz", voz.VOZ_PADRAO)
    rate = int(r.get("velocidade_voz", 0))
    falas = voz.sintetizar(textos, os.path.join(tmp, "voz"), nome_voz, rate, sem_voz)
    segs, caps, total = montar_timeline(r, falas)
    if total > LIMITE_SEG:
        narr = sum(len(a) for a in falas) / voz.SR
        excesso = total - (LIMITE_SEG - 3)
        fator = narr / max(1, narr - excesso)
        rate = rate + min(20, math.ceil((fator - 1) * 100) + 1)
        print(f"  vídeo daria {total:.0f}s; acelerando a voz para {rate:+d}%")
        falas = voz.sintetizar(textos, os.path.join(tmp, "voz2"), nome_voz, rate, sem_voz)
        segs, caps, total = montar_timeline(r, falas)
    print(f"  duração final: {fmt_ts(total)} ({total:.1f}s)")

    wav_final = None if so_preview else mixar_audio(segs, total, r, tmp)

    # ---- vídeo
    bg = make_background()
    ncap = len(r["capitulos"])
    outro_txt = r.get("outro_texto", "Inscreva-se para mais dados *sem enrolação*")

    def draw_frame(s, t, A):
        frame = bg.copy()
        d = Draw(frame)
        cap = r["capitulos"][s["cap"]]
        dur = s["dur"]
        if s["kind"] == "cena":
            draw_header(d, f"CAP {s['cap'] + 1}/{ncap} · {cap['titulo_capitulo'].upper()}")
            ev = s["cena"].get("elemento_visual", {})
            draw_scene_title(d, s["cena"], t, A)
            end_anim = SCENES[s["cena"]["tipo_visual"]](d, ev, t, dur, A)
            draw_destaque(d, ev.get("destaque_inferior", ""), t, dur, A)
            t_dest = min(dur * 0.55, max(1.2, dur - 3.5)) + 0.5
            s["static_from"] = max(end_anim or 0, t_dest if ev.get("destaque_inferior") else 0, 1.2)
        elif s["kind"] == "cap":
            draw_capitulo(d, cap.get("numero", s["cap"] + 1), cap["titulo_capitulo"], t, dur, A)
            s["static_from"] = 1.3
        else:
            draw_outro(d, t, dur, A, outro_txt)
            s["static_from"] = 1.6
        return frame

    def alpha(si, t, dur):
        enter = eo(prog(t, 0, 0.35)) if (si > 0 or t > 0) else 1.0
        if si == 0:
            enter = 1.0
        leave = 1 - eo(prog(t, dur - 0.3, 0.3)) if si < len(segs) - 1 else 1.0
        return min(enter, leave)

    prev_pts = [(i, s["start"] + s["dur"] * 0.85) for i, s in enumerate(segs)]
    if preview_dir:
        os.makedirs(preview_dir, exist_ok=True)
        for i, T in prev_pts:
            s = segs[i]
            img = draw_frame(s, T - s["start"], 1.0)
            draw_progress(Draw(img), T, total)
            img.save(os.path.join(preview_dir, f"seg_{i + 1:02d}.png"))
    base = os.path.splitext(out_path)[0]
    if so_preview:
        thumbnail(r, base + ".png")
        return total, caps

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", wav_final, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-tune", "stillimage", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nframes = int(total * FPS)
    lime = np.array(C["lime"], np.uint8)
    cache_si, cache_arr = None, None
    si = 0
    for fi in range(nframes):
        T = fi / FPS
        while si < len(segs) - 1 and T >= segs[si + 1]["start"]:
            si += 1
        s = segs[si]; t = T - s["start"]; dur = s["dur"]
        static = 0.35 <= t < dur - 0.3 and t >= s.get("static_from", 1e9)
        if static and cache_si == si:
            arr = cache_arr
        else:
            img = draw_frame(s, t, alpha(si, t, dur))
            arr = np.asarray(img).copy()
            if static:
                cache_si, cache_arr = si, arr
        # barra de progresso direto no array (rápido)
        top = arr[0:6]
        saved = top.copy()
        top[:] = (top.astype(np.uint16) * 233 // 255 + 22).astype(np.uint8)
        top[:, : int(W * T / total)] = lime
        proc.stdin.write(arr.tobytes())
        arr[0:6] = saved
    proc.stdin.close(); proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg falhou")
    base = os.path.splitext(out_path)[0]
    thumbnail(r, base + ".png")
    with open(base + ".capitulos.json", "w", encoding="utf-8") as fh:
        json.dump({"duracao": total, "capitulos": [dict(c, ts=fmt_ts(c["inicio"])) for c in caps]}, fh,
                  ensure_ascii=False, indent=2)
    return total, caps


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        print(__doc__); sys.exit(1)
    total, caps = render(args[0], args[1], args[2] if len(args) > 2 else None, sem_voz="--sem-voz" in sys.argv,
                         so_preview="--so-preview" in sys.argv)
    for c in caps:
        print(f"  {fmt_ts(c['inicio'])} {c['titulo']}")
    print(f"OK: {args[1]} ({total:.1f}s)")
