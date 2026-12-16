"""
Detecção automática dos painéis do Profit num print da tela.
Acha as linhas que separam as janelas (bordas) e corta a tela em retângulos,
como um app de design faz com "encaixe magnético".
"""
from collections import Counter

import numpy as np
from PIL import Image


def _runs(mask_1d):
    """Lista de (inicio, fim) dos trechos True contínuos."""
    m = np.concatenate([[False], mask_1d, [False]])
    d = np.diff(m.astype(np.int8))
    ini, fim = np.where(d == 1)[0], np.where(d == -1)[0]
    return list(zip(ini, fim))


def _cor_da_borda(arr):
    """Descobre a cor das bordas: a cor que forma as linhas verticais mais longas
    e finas (diferente dos vizinhos dos dois lados, a até 3 px)."""
    h, w, _ = arr.shape
    a = arr.astype(np.int16)
    cont = Counter()
    passo = max(1, w // 900)
    for x in range(3, w - 3, passo):
        col = a[:, x]
        dif_esq = np.abs(col - a[:, x - 1]).sum(1) > 40
        dif_dir = np.abs(col - a[:, x + 3]).sum(1) > 40
        linha = dif_esq | dif_dir
        for i, f in _runs(linha):
            if f - i > h * 0.35:
                trecho = col[i:f]
                cor, n = Counter(map(tuple, trecho)).most_common(1)[0]
                if n > (f - i) * 0.9:
                    cont[cor] += f - i
    if not cont:
        return None
    return np.array(cont.most_common(1)[0][0], dtype=np.int16)


def detectar_paineis(img: Image.Image, tamanho_min: int = 90):
    """Devolve lista de retângulos {x, y, w, h} (coordenadas do print)."""
    arr = np.asarray(img.convert("RGB"))
    h, w, _ = arr.shape
    cor = _cor_da_borda(arr)
    if cor is None:
        return []
    borda = (np.abs(arr.astype(np.int16) - cor).sum(2) <= 18)

    caixas = []

    def cortar(x0, y0, x1, y1, prof):
        sub = borda[y0:y1, x0:x1]
        H, W = sub.shape
        if prof > 6 or H < tamanho_min or W < tamanho_min:
            if H >= tamanho_min and W >= tamanho_min:
                caixas.append((x0, y0, x1, y1))
            return
        # separadores verticais: colunas quase inteiras de borda
        cols = sub.mean(0) > 0.80
        lin = sub.mean(1) > 0.80
        cortes_v = [(i, f) for i, f in _runs(cols)]
        cortes_h = [(i, f) for i, f in _runs(lin)]
        for cortes, vertical in ((cortes_v, True), (cortes_h, False)):
            if not cortes:
                continue
            limite = W if vertical else H
            bordas = [0] + [c for par in cortes for c in par] + [limite]
            pedacos = [(bordas[k], bordas[k + 1]) for k in range(0, len(bordas), 2)]
            pedacos = [(a, b) for a, b in pedacos if b - a >= 8]
            if len(pedacos) > 1 or (pedacos and pedacos[0] != (0, limite)):
                for a, b in pedacos:
                    if vertical:
                        cortar(x0 + a, y0, x0 + b, y1, prof + 1)
                    else:
                        cortar(x0, y0 + a, x1, y0 + b, prof + 1)
                return
        caixas.append((x0, y0, x1, y1))

    cortar(0, 0, w, h, 0)
    out = []
    for x0, y0, x1, y1 in caixas:
        if (x1 - x0) >= tamanho_min and (y1 - y0) >= tamanho_min:
            out.append({"x": int(x0), "y": int(y0), "w": int(x1 - x0), "h": int(y1 - y0)})
    return out


def caixa_no_ponto(caixas, x, y):
    """A menor caixa que contém o ponto (x, y)."""
    dentro = [c for c in caixas if c["x"] <= x < c["x"] + c["w"] and c["y"] <= y < c["y"] + c["h"]]
    return min(dentro, key=lambda c: c["w"] * c["h"]) if dentro else None


def linhas_de_encaixe(caixas):
    """Posições x e y das bordas detectadas, para o encaixe magnético."""
    xs, ys = set(), set()
    for c in caixas:
        xs.update((c["x"], c["x"] + c["w"]))
        ys.update((c["y"], c["y"] + c["h"]))
    return sorted(xs), sorted(ys)
