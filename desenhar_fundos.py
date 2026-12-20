"""Desenha os discos de vinil usados como fundo: python desenhar_fundos.py

Preto é transparente no ventilador, então nem o vinil "clássico" pode ser preto de verdade. Os sulcos são
largos de propósito: cada braço tem só 112 LEDs.
"""
import os

import numpy as np
from PIL import Image

LADO, FINAL = 1344, 672
PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fundos")


def suave(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def misturar(base, cor, peso):
    return base + (np.array(cor, float) - base) * peso[..., None]


def disco(galactico):
    eixo = (np.arange(LADO) + 0.5) / LADO * 2 - 1
    x, y = np.meshgrid(eixo, eixo)
    r, t = np.hypot(x, y), np.arctan2(y, x)
    if galactico:
        # nebulosa em espiral: manchas largas, para o giro aparecer mesmo com o meio coberto
        a = 0.5 + 0.5 * np.sin(2 * t + 5 * r + 0.9 * np.sin(3 * t - 4 * r))
        b = 0.5 + 0.5 * np.sin(3 * t - 6 * r + 1.1 * np.sin(2 * t + 7 * r) + 2)
        c = 0.5 + 0.5 * np.sin(t + 3 * r + 1.3 * np.sin(4 * t + 3 * r) + 4)
        im = np.zeros((LADO, LADO, 3)) + (52, 16, 150)
        im = misturar(im, (235, 30, 190), suave(a, 0.45, 1.0))
        im = misturar(im, (20, 150, 255), suave(b, 0.5, 1.0) * 0.95)
        im = misturar(im, (255, 120, 60), suave(c, 0.8, 1.0) * suave(a, 0.3, 0.8) * 0.8)
        fundo_sulco = 0.45
    else:
        # quase liso, com três riscos de luz que giram junto
        im = np.zeros((LADO, LADO, 3)) + (62, 66, 84)
        for ang, larg in ((0.4, 0.16), (2.3, 0.10), (4.4, 0.22)):
            d = np.abs((t - ang + np.pi) % (2 * np.pi) - np.pi)
            im = misturar(im, (170, 178, 205), np.exp(-(d / larg) ** 2) * 0.75)
        fundo_sulco = 0.30
    sulco = 0.5 + 0.5 * np.cos(2 * np.pi * r * 24)
    im *= (fundo_sulco + (1 - fundo_sulco) * sulco)[..., None]
    for faixa in (0.52, 0.68, 0.83):            # separação entre as músicas
        im *= (1 - 0.8 * np.exp(-((r - faixa) / 0.008) ** 2))[..., None]
    if galactico:
        sorte = np.random.default_rng(33)
        for _ in range(85):
            rr, tt, tam = np.sqrt(sorte.uniform(0.36 ** 2, 0.97 ** 2)), sorte.uniform(0, 2 * np.pi), sorte.uniform(0.005, 0.013)
            d2 = (x - rr * np.cos(tt)) ** 2 + (y - rr * np.sin(tt)) ** 2
            im = misturar(im, (255, 250, 235), np.exp(-d2 / tam ** 2))
    # borda iluminada e rótulo
    aro = np.exp(-((r - 0.975) / 0.012) ** 2)
    im = misturar(im, (120, 240, 255) if galactico else (205, 212, 235), aro)
    dentro = 1 - suave(r, 0.318, 0.326)
    cor = np.zeros_like(im) + ((255, 190, 40) if galactico else (225, 40, 45))
    gomos = suave(np.cos(5 * t + (6 * r if galactico else 0)), -0.15, 0.15)
    cor = misturar(cor, (255, 70, 130) if galactico else (250, 225, 170), gomos * (r > 0.11))
    cor = misturar(cor, (40, 10, 80), np.exp(-((r - 0.3) / 0.007) ** 2))
    cor *= suave(r, 0.028, 0.036)[..., None]
    im = im * (1 - dentro[..., None]) + cor * dentro[..., None]
    im *= (1 - suave(r, 0.995, 1.0))[..., None]
    return Image.fromarray(np.clip(im, 0, 255).astype(np.uint8)).resize((FINAL, FINAL), Image.LANCZOS)


for nome, g in (("vinil_galactico", True), ("vinil_classico", False)):
    disco(g).save(os.path.join(PASTA, nome + ".jpg"), quality=92, subsampling=0)
