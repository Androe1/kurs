"""Dilay'a bağıran pembiş canavar - 5 saniyelik motion animasyonu.

Görüntü (skia) ve ses (numpy ile sentezlenen çığlık) tamamen kodla üretilir.

Akış (saniye):
  0.0  Pembiş canavar aşağıdan yavaşça yükselir, şüpheli şüpheli etrafa bakar
  1.0  Nefes çeker: şişer, geriye yaslanır (anticipation)
  1.3  "GEL AR-TIK" diye bağırır; ekran sarsılır, her hecede yazı patlar
  2.4  "Dİ-LAAAAY!" - ağzı ekran kadar açılır, vücut gerilir, hız çizgileri
  3.9  Çığlık biter, canavar sendeler, kalpler saçılır
  4.4  Göz kırpar, dilini çıkarır; 4.85'ten sonra kararır

Kullanım:  python dilay_canavar.py            -> output/dilay_canavar.mp4
           python dilay_canavar.py --still 2.6
"""
import argparse
import math
import subprocess
import wave

import imageio_ffmpeg
import numpy as np
import skia

DURATION = 5.0
FPS = 30
DW, DH = 1920, 1080          # tasarım alanı
SR = 48000
FONT = skia.Typeface.MakeFromFile("fonts/Montserrat-Black.ttf")

PINK = (1.0, 0.48, 0.72)
PINK_D = (0.86, 0.22, 0.56)
PINK_L = (1.0, 0.76, 0.88)
DARK = (0.23, 0.05, 0.19)


def clamp01(x):
    return max(0.0, min(1.0, x))


def prog(t, a, b):
    return clamp01((t - a) / (b - a))


def ease_out(x):
    return 1 - (1 - x) ** 3


def ease_io(x):
    return x * x * (3 - 2 * x)


def back_out(x, s=2.2):
    x -= 1
    return x * x * ((s + 1) * x + s) + 1


def col(c, a=1.0):
    return skia.Color4f(c[0], c[1], c[2], a)


def paint(c, a=1.0, style=None, width=0.0):
    p = skia.Paint(AntiAlias=True, Color4f=col(c, a))
    if style == "stroke":
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(width)
        p.setStrokeCap(skia.Paint.kRound_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


# ---------------------------------------------------------------- zamanlama

# (başlangıç, bitiş, ünlü, f0 başı, f0 sonu, ağız açıklığı)
SYL = [
    (1.30, 1.62, "e", 300, 400, 0.60),   # GEL
    (1.68, 1.96, "a", 400, 440, 0.85),   # AR
    (1.98, 2.26, "i", 440, 380, 0.50),   # TIK
    (2.42, 2.74, "i", 470, 540, 0.55),   # Dİ
    (2.80, 3.90, "a", 560, 500, 1.00),   # LAAAY
]
SCREAM_T0, SCREAM_T1 = SYL[0][0], SYL[-1][1]


def _raw_scream(t):
    if t < SCREAM_T0 or t > SCREAM_T1:
        return 0.0
    for t0, t1, _, _, _, lvl in SYL:
        if t0 <= t <= t1:
            k = prog(t, t0, t0 + 0.08)
            if t1 == SCREAM_T1:  # uzun LAAAY: yavaşça kapanır
                return lvl * k * (1 - ease_io(prog(t, 3.55, t1)) * 0.95) + 0.03 * math.sin(t * 50)
            return lvl * k + 0.04 * math.sin(t * 45)
    return 0.12  # heceler arası


def scream(t):
    """0..1 çığlık şiddeti (ağız açıklığı için), hafifçe yumuşatılmış."""
    return sum(_raw_scream(t - d * 0.012) for d in range(5)) / 5


def shake_amount(t):
    if SCREAM_T0 <= t < SCREAM_T1:
        return 1.0 if t > 2.8 else 0.55
    return max(0.0, 1 - (t - SCREAM_T1) * 2.5) * 0.4 if t < SCREAM_T1 + 0.4 else 0.0


# ---------------------------------------------------------------- çizim

def body_path(cx, cy, rx, ry, t, spikes=64):
    path = skia.Path()
    for i in range(spikes * 2):
        a = i / (spikes * 2) * math.tau
        spike = 1.0 if i % 2 == 0 else 0.955
        wob = 1 + 0.012 * math.sin(a * 5 + t * 9) + 0.01 * math.sin(a * 9 - t * 13)
        x = cx + math.cos(a) * rx * spike * wob
        y = cy + math.sin(a) * ry * spike * wob
        (path.moveTo if i == 0 else path.lineTo)(x, y)
    path.close()
    return path


def draw_background(c, t, sc):
    shader = skia.GradientShader.MakeRadial(
        (DW / 2, DH * 0.55), DW * 0.75,
        [skia.Color4f(1.0, 0.72, 0.87, 1), skia.Color4f(0.93, 0.33, 0.66, 1)], None)
    p = skia.Paint(Shader=shader)
    c.drawRect(skia.Rect.MakeXYWH(-200, -200, DW + 400, DH + 400), p)
    # hız çizgileri
    if sc > 0.01:
        rot = t * 0.4
        n = 36
        for i in range(n):
            a = i / n * math.tau + rot + (0.04 if i % 2 else 0)
            w = 0.035 + 0.02 * ((i * 7) % 3)
            r0, r1 = 330 + 60 * sc, 2400
            path = skia.Path()
            cx, cy = DW / 2, DH * 0.6
            path.moveTo(cx + math.cos(a - w) * r0, cy + math.sin(a - w) * r0)
            path.lineTo(cx + math.cos(a) * r1, cy + math.sin(a) * r1)
            path.lineTo(cx + math.cos(a + w) * r0, cy + math.sin(a + w) * r0)
            path.close()
            c.drawPath(path, paint((1, 1, 1), 0.22 * sc))
    # zemin
    c.drawRect(skia.Rect.MakeXYWH(-200, 880, DW + 400, 400), paint(PINK_D, 0.35))
    # süzülen toplar
    for i in range(14):
        x = (i * 211 + 90) % DW
        y = (DH - ((t * (40 + i * 9) + i * 130) % (DH + 200))) + 100
        c.drawCircle(x, y, 10 + (i % 4) * 8, paint((1, 1, 1), 0.18))


def draw_monster(c, t):
    sc = scream(t)
    # --- gövde hareketi
    rise = 1 - ease_out(prog(t, 0.0, 0.9))             # aşağıdan yükselir
    y_off = rise * 520
    bob = math.sin(t * 5) * 6 * (1 - sc)
    inhale = ease_io(prog(t, 1.0, 1.28)) * (1 - prog(t, 1.3, 1.36))
    lean = -7 * inhale + (4 * math.sin(t * 60) * sc) + (math.sin(t * 7) * 6 * prog(t, 3.9, 4.3) * (1 - prog(t, 4.3, 4.5)))
    stretch = 1 + 0.17 * sc + 0.12 * inhale
    squash = 1 - 0.10 * sc - 0.05 * inhale
    if 1.3 <= t < 1.42:  # hızlı sıçrama
        stretch += 0.08
    # sonrası: sendeleme
    after = prog(t, 3.9, 4.3)
    squash += 0.06 * math.sin(after * math.pi * 3) * (1 - after)

    cx, cy = DW / 2, 690 + y_off + bob
    rx, ry = 300 * squash, 270 * stretch
    cy += 270 - ry  # ayaklar yerde kalır

    c.save()
    c.translate(cx, cy + ry * 0.9)
    c.rotate(lean)
    c.translate(-cx, -(cy + ry * 0.9))

    # ayaklar
    for s in (-1, 1):
        c.drawOval(skia.Rect.MakeXYWH(cx + s * 150 - 85, cy + ry * 0.82, 170, 90), paint(PINK_D))
        for k in (-1, 0, 1):
            c.drawCircle(cx + s * 150 + k * 44, cy + ry * 0.82 + 84, 15, paint(PINK_L))

    # boynuzlar
    for s in (-1, 1):
        h = skia.Path()
        h.moveTo(cx + s * 120, cy - ry * 0.86)
        h.quadTo(cx + s * 210, cy - ry * 1.12, cx + s * 175 + math.sin(t * 8) * 4 * sc, cy - ry * 1.3)
        h.quadTo(cx + s * 120, cy - ry * 1.05, cx + s * 40, cy - ry * 0.94)
        h.close()
        c.drawPath(h, paint((1.0, 0.93, 0.78)))

    # gövde
    body = body_path(cx, cy, rx, ry, t)
    shader = skia.GradientShader.MakeRadial(
        (cx - rx * 0.3, cy - ry * 0.4), rx * 1.5,
        [skia.Color4f(1.0, 0.78, 0.9, 1), skia.Color4f(*PINK, 1), skia.Color4f(0.9, 0.28, 0.6, 1)],
        [0, 0.55, 1])
    c.drawPath(body, skia.Paint(AntiAlias=True, Shader=shader))
    c.drawPath(body, paint(PINK_D, 0.9, "stroke", 6))
    c.drawOval(skia.Rect.MakeXYWH(cx - rx * 0.62, cy - ry * 0.72, rx * 0.36, ry * 0.3), paint((1, 1, 1), 0.28))

    # kollar (çığlıkta havaya kalkar) - gövdenin üstüne çizilir
    for s_ in (-1, 1):
        up = min(1.0, sc + inhale * 0.4)
        flail = math.sin(t * 38 + s_) * 9 * sc
        c.save()
        c.translate(cx + s_ * rx * 0.86, cy + ry * 0.2)
        c.scale(s_, 1)
        c.rotate(-(18 + 100 * up) + flail + math.sin(t * 5 + s_) * 4)
        c.drawOval(skia.Rect.MakeXYWH(-30, -34, 170, 68), paint(PINK))
        c.drawOval(skia.Rect.MakeXYWH(-30, -34, 170, 68), paint(PINK_D, 1, "stroke", 5))
        c.drawCircle(145, 0, 44, paint(PINK_L))
        for k in (-1, 0, 1):
            c.drawCircle(172, k * 24, 13, paint(PINK_L))
        c.restore()

    # yanaklar
    for s in (-1, 1):
        c.drawOval(skia.Rect.MakeXYWH(cx + s * rx * 0.62 - 70, cy + ry * 0.05, 140, 80), paint((1, 0.2, 0.5), 0.45))

    # gözler
    blink = 0.0
    for bt in (0.95, 4.35):
        d = abs(t - bt)
        if d < 0.07:
            blink = 1 - d / 0.07
    bulge = 1 + 0.28 * sc
    for s in (-1, 1):
        ex, ey = cx + s * rx * 0.33, cy - ry * 0.3
        er = 82 * bulge
        wink = (s == 1 and t > 4.4)
        lid = 1.0 if (blink or wink) else 0.0
        if lid and not (wink and t > 4.85):
            c.drawArc(skia.Rect.MakeXYWH(ex - er * 0.8, ey - er * 0.3, er * 1.6, er * 0.9), 200, 140, False,
                      paint(DARK, 1, "stroke", 12))
            continue
        c.drawOval(skia.Rect.MakeXYWH(ex - er, ey - er * 1.1, er * 2, er * 2.2), paint((1, 1, 1)))
        c.drawOval(skia.Rect.MakeXYWH(ex - er, ey - er * 1.1, er * 2, er * 2.2), paint(DARK, 0.6, "stroke", 5))
        # bakış: yükselirken sağ-sol, çığlıkta küçük titrek göz bebeği
        if t < 1.1:
            lx = math.sin(t * 5.5) * 26
        else:
            lx = 0
        pr = 38 - 17 * sc
        jx = math.sin(t * 70 + s) * 5 * sc
        jy = math.cos(t * 63) * 5 * sc
        c.drawCircle(ex + lx + jx, ey + 8 + jy, pr, paint(DARK))
        c.drawCircle(ex + lx + jx + 11, ey - 4 + jy, pr * 0.3, paint((1, 1, 1)))
        # kaşlar: şüpheli -> öfkeli -> mutlu
        ang = 14 if t < 1.3 else (-4 if t < 3.9 else -12)
        brow = skia.Path()
        by = ey - er * 1.25 - 25 * sc
        brow.moveTo(ex - s * 70, by + s * ang * -1.2 + 0)
        brow.quadTo(ex, by - 22 - 12 * sc, ex + s * 70, by + 10 + s * ang * -0.4)
        c.drawPath(brow, paint(PINK_D, 1, "stroke", 20))

    # ağız
    mw = 80 + 330 * min(1, sc * 1.15)
    mh = 16 + 270 * sc
    mx, my = cx, cy + ry * 0.12
    if sc > 0.01:
        m = skia.Path()
        m.addOval(skia.Rect.MakeXYWH(mx - mw / 2, my - mh * 0.1, mw, mh))
        c.drawPath(m, paint((0.36, 0.02, 0.2)))
        c.save()
        c.clipPath(m, doAntiAlias=True)
        # dil
        c.drawOval(skia.Rect.MakeXYWH(mx - mw * 0.3, my + mh * 0.5, mw * 0.6, mh * 0.5), paint((1.0, 0.45, 0.62)))
        # üst dişler
        for k in range(-2, 3):
            c.drawRoundRect(skia.Rect.MakeXYWH(mx + k * mw * 0.15 - 20, my - mh * 0.12, 40, 44 + 30 * sc), 10, 10, paint((1, 1, 1)))
        c.restore()
        c.drawOval(skia.Rect.MakeXYWH(mx - mw / 2, my - mh * 0.1, mw, mh), paint(DARK, 1, "stroke", 9))
        # tükürük damlaları
        if sc > 0.6:
            for k in range(5):
                a = (t * 3 + k * 1.3)
                c.drawCircle(mx + (k - 2) * mw * 0.2, my + mh * 0.9 + ((a * 120) % 90), 7, paint((1, 1, 1), 0.7))
    else:
        # mutlu/şüpheli küçük ağız; son kısımda dil çıkar
        m = skia.Path()
        m.moveTo(mx - 60, my + 8)
        m.quadTo(mx, my + (40 if t > 3.9 else 8), mx + 60, my + 8)
        c.drawPath(m, paint(DARK, 1, "stroke", 10))
        if t > 4.4:
            ts = ease_out(prog(t, 4.4, 4.55))
            c.drawOval(skia.Rect.MakeXYWH(mx + 8, my + 18, 54, 70 * ts), paint((1.0, 0.45, 0.62)))
    c.restore()


# (yazı, punto, taban y, harf zamanları)
TEXT_LINES = [
    ("GEL ARTIK", 150, 190, [1.30, 1.38, 1.46, None, 1.68, 1.76, 1.98, 2.06, 2.14]),
    ("DİLAY", 235, 415, [2.42, 2.54, 2.80, 2.88, 2.97]),
]


def draw_text(c, t):
    sc = scream(t)
    for li, (txt, size, base_y, times) in enumerate(TEXT_LINES):
        font = skia.Font(FONT, size)
        widths = [font.measureText(ch) if ch != " " else size * 0.3 for ch in txt]
        gap = 6
        x = (DW - (sum(widths) + gap * (len(txt) - 1))) / 2
        for i, ch in enumerate(txt):
            w = widths[i]
            ts = times[i]
            if ch == " " or t < ts:
                x += w + gap
                continue
            k = back_out(prog(t, ts, ts + 0.26), 3.0)
            pulse = 1 + 0.07 * sc * math.sin(t * 22 + i)
            jit_x = math.sin(t * 55 + i * 2) * 7 * sc
            jit_y = math.cos(t * 47 + i * 3) * 7 * sc
            float_y = math.sin(t * 6 + i * 0.8) * 10 * prog(t, 3.9, 4.3)
            s_ = k * pulse
            stretch_y = 1 + (0.22 * ease_out(prog(t, 2.8, 3.5)) if (li == 1 and i >= 2) else 0)
            c.save()
            c.translate(x + w / 2 + jit_x, base_y + jit_y + float_y)
            c.rotate((i - len(txt) / 2) * 2.5 * sc + math.sin(t * 9 + i) * 2)
            c.scale(s_, s_ * stretch_y)
            tx = -w / 2
            c.drawString(ch, tx + 8, 10, font, paint((0.55, 0.08, 0.38)))
            c.drawString(ch, tx, 0, font, paint((0.8, 0.12, 0.5), 1, "stroke", size * 0.11))
            c.drawString(ch, tx, 0, font, paint((1, 1, 1)))
            c.restore()
            x += w + gap


def draw_rings(c, t):
    for t0, strength in ((1.3, 0.7), (2.8, 1.0)):
        d = t - t0
        if 0 <= d < 0.7:
            k = ease_out(d / 0.7)
            for j in range(3):
                kk = max(0, k - j * 0.08)
                c.drawCircle(DW / 2, 760, 120 + kk * 1500 * strength, paint((1, 1, 1), (1 - k) * 0.7, "stroke", 26 - j * 7))


def draw_hearts(c, t):
    if t < 3.9:
        return
    for i in range(18):
        t0 = 3.9 + i * 0.04
        d = t - t0
        if d < 0:
            continue
        a = i * 2.399
        vx = math.cos(a) * (260 + (i % 5) * 70)
        vy = -520 - (i % 4) * 140
        x = DW / 2 + vx * d * 1.1
        y = 640 + vy * d + 900 * d * d
        r = 24 + (i % 3) * 12
        alpha = 1 - clamp01((d - 1.0) / 0.4)
        h = skia.Path()
        h.moveTo(x, y + r * 0.9)
        h.cubicTo(x - r * 1.8, y - r * 0.4, x - r * 0.6, y - r * 1.6, x, y - r * 0.5)
        h.cubicTo(x + r * 0.6, y - r * 1.6, x + r * 1.8, y - r * 0.4, x, y + r * 0.9)
        c.drawPath(h, paint((1, 1, 1) if i % 2 else (1, 0.35, 0.6), alpha))


def draw_frame(surface, t):
    c = surface.getCanvas()
    c.save()
    c.scale(surface.width() / DW, surface.height() / DH)
    sk = shake_amount(t)
    c.translate(math.sin(t * 91) * 14 * sk, math.cos(t * 83) * 14 * sk)
    c.translate(DW / 2, DH / 2)
    zoom = 1 + 0.04 * scream(t)
    c.scale(zoom, zoom)
    c.translate(-DW / 2, -DH / 2)
    draw_background(c, t, scream(t) if t > 2.8 else 0.0)
    draw_monster(c, t)
    draw_rings(c, t)
    draw_text(c, t)
    draw_hearts(c, t)
    # flaş
    for tf in (1.3, 2.8):
        d = t - tf
        if 0 <= d < 0.12:
            c.drawRect(skia.Rect.MakeXYWH(-100, -100, DW + 200, DH + 200), paint((1, 1, 1), 0.7 * (1 - d / 0.12)))
    # kararma
    fade = prog(t, 4.8, 5.0)
    if fade > 0:
        c.drawRect(skia.Rect.MakeXYWH(-100, -100, DW + 200, DH + 200), paint((0.1, 0.01, 0.08), fade))
    c.restore()


# ---------------------------------------------------------------- ses

def vowel_formants(v):
    return {"i": (300, 2300, 3000), "a": (850, 1300, 2600), "e": (500, 1800, 2600)}[v]


def synth_audio():
    n = int(SR * DURATION)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)
    out = np.zeros(n)

    def env(a, b, att=0.03, rel=0.08):
        e = np.zeros(n)
        i0, i1 = int(a * SR), int(b * SR)
        seg = np.ones(i1 - i0)
        na, nr = int(att * SR), int(rel * SR)
        seg[:na] = np.linspace(0, 1, na)
        seg[-nr:] = np.linspace(1, 0, nr)
        e[i0:i1] = seg
        return e

    # --- çığlık: harmonik kaynak + formant zarfı, hece hece (e - a - i - i - a)
    t_keys, f0_keys, vowels = [], [], []
    for t0, t1, v, fa, fb, lvl in SYL:
        t_keys += [t0, t1 - 0.02]
        f0_keys += [fa, fb]
        vowels += [v, v]
    f0 = np.interp(t, t_keys, f0_keys)
    f0 *= 1 + 0.03 * np.sin(2 * np.pi * 7 * t)
    f0 = f0 * (1 + 0.012 * np.cumsum(rng.standard_normal(n)) / 400)
    phase = 2 * np.pi * np.cumsum(f0) / SR
    F = [np.interp(t, t_keys, [vowel_formants(v)[k] for v in vowels]) for k in range(3)]
    voice = np.zeros(n)
    for h in range(1, 41):
        fh = f0 * h
        amp = np.zeros(n)
        for fk, bw, g in zip(F, (90, 120, 160), (1.0, 0.7, 0.4)):
            amp += g * np.exp(-0.5 * ((fh - fk) / bw) ** 2)
        amp += 0.02 / h
        voice += amp * np.sin(h * phase) * (1 / math.sqrt(h) if h > 1 else 1)
    voice += 0.25 * rng.standard_normal(n) * (np.abs(voice) / (np.abs(voice).max() + 1e-9))
    voice = np.tanh(voice / (np.abs(voice).max() + 1e-9) * 3.2)  # bağırma bozulması
    loud = np.zeros(n)
    for t0, t1, v, fa, fb, lvl in SYL:
        last = t1 == SCREAM_T1
        loud += env(t0, t1, 0.02, 0.35 if last else 0.05) * (0.85 + 0.15 * lvl)
    out += voice * loud * 0.55
    # ünsüzler: G, R, T, D, L için kısa gürültü patlamaları
    for tt, kind in ((1.30, "g"), (1.66, "r"), (1.97, "t"), (2.40, "d"), (2.78, "l")):
        d = np.clip(t - tt, 0, None)
        burst = rng.standard_normal(n) * np.exp(-d * (60 if kind in "gtd" else 30)) * (t >= tt)
        if kind in "tdg":
            burst = np.convolve(burst, np.ones(3) / 3, "same")
        out += burst * 0.22

    # nefes çekme
    breath = rng.standard_normal(n)
    breath = np.convolve(breath, np.ones(12) / 12, "same")
    out += breath * env(0.95, 1.28, 0.25, 0.04) * 0.18

    # vuruş / bas + şok dalgası
    for t0, g in ((1.3, 0.6), (2.8, 1.0)):
        d = np.clip(t - t0, 0, None)
        m = (t >= t0).astype(float)
        out += np.sin(2 * np.pi * (45 + 90 * np.exp(-d * 14)) * d) * np.exp(-d * 6) * m * g * 0.9
        out += rng.standard_normal(n) * np.exp(-d * 18) * m * g * 0.25

    # çığlık sonrası "boing" ve kalpler için pırıltı
    d = np.clip(t - 3.95, 0, None)
    out += np.sin(2 * np.pi * (180 + 160 * np.exp(-d * 9) * np.sin(d * 30)) * d) * np.exp(-d * 4) * (t >= 3.95) * 0.25
    for i, tt in enumerate((4.05, 4.15, 4.25, 4.35)):
        d = np.clip(t - tt, 0, None)
        out += np.sin(2 * np.pi * (880 * 1.26 ** i) * d) * np.exp(-d * 9) * (t >= tt) * 0.12
    # pop (dil çıkarma)
    d = np.clip(t - 4.4, 0, None)
    out += np.sin(2 * np.pi * (500 + 900 * np.exp(-d * 40)) * d) * np.exp(-d * 30) * (t >= 4.4) * 0.35

    # basit yankı
    ir_len = int(0.5 * SR)
    for delay, g in ((0.11, 0.25), (0.23, 0.15), (0.37, 0.08)):
        k = int(delay * SR)
        out[k:] += out[:-k] * g if k < n else 0
    out *= np.clip((DURATION - t) / 0.2, 0, 1)
    out /= np.abs(out).max() * 1.05
    return out


def write_wav(path, mono):
    data = (np.clip(mono, -1, 1) * 32767).astype("<i2")
    stereo = np.repeat(data[:, None], 2, axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(stereo.tobytes())


# ---------------------------------------------------------------- ana

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--still", type=float)
    ap.add_argument("-o", "--output", default="output/dilay_canavar.mp4")
    a = ap.parse_args()
    surface = skia.Surface(a.width, a.height)

    if a.still is not None:
        draw_frame(surface, a.still)
        surface.makeImageSnapshot().save("output/dilay_still.png", skia.kPNG)
        return

    wav = "output/_dilay.wav"
    write_wav(wav, synth_audio())
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{a.width}x{a.height}", "-r", str(a.fps), "-i", "-",
           "-i", wav, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "medium",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", a.output]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(int(DURATION * a.fps)):
        draw_frame(surface, f / a.fps)
        img = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
        proc.stdin.write(np.ascontiguousarray(img).tobytes())
    proc.stdin.close()
    proc.wait()
    import os
    os.remove(wav)


if __name__ == "__main__":
    main()
