"""Géométrie hexagonale : motifs de réutilisation et grille de cellules.

Coordonnées axiales (q, r), hexagones « pointe en haut » :
    x = R·√3·(q + r/2)      y = R·1.5·r
Un motif de N cellules est valide si N = i² + i·j + j² (formule du cours).
La coloration (groupe de fréquences) est obtenue en réduisant (q, r) modulo
le réseau engendré par les vecteurs de décalage (i, j) et (-j, i+j) : les
cellules co-canal sont alors exactement à la distance D = R·√(3N).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


def cluster_shifts(N: int) -> tuple[int, int]:
    """Retourne (i, j) tels que N = i² + i·j + j², i >= j >= 0 (ValueError sinon)."""
    for i in range(1, math.isqrt(N) + 1):
        for j in range(0, i + 1):
            if i * i + i * j + j * j == N:
                return i, j
    raise ValueError(f"N={N} n'est pas un motif hexagonal valide (i²+i·j+j²)")


def is_valid_N(N: int) -> bool:
    try:
        cluster_shifts(int(N))
        return True
    except ValueError:
        return False


def valid_patterns(max_N: int = 30) -> list[int]:
    return [n for n in range(1, max_N + 1) if is_valid_N(n)]


def _egcd(a: int, b: int) -> tuple[int, int, int]:
    if b == 0:
        return a, 1, 0
    g, x, y = _egcd(b, a % b)
    return g, y, x - (a // b) * y


def group_index(q: int, r: int, N: int) -> int:
    """Indice de groupe (0..N-1) de la cellule (q, r) pour un motif de N cellules."""
    i, j = cluster_shifts(N)
    g, x, yp = _egcd(i, j)
    y = -yp
    h = x * j + y * (i + j)          # base du réseau : w=(g, h) et (0, N/g)
    k, q0 = divmod(q, g)
    r0 = (r - k * h) % (N // g)
    return q0 + g * r0


@dataclass
class Cell:
    row: int
    col: int
    q: int
    r: int
    x: float          # km
    y: float          # km
    group: int        # 0-based
    channels: list[int] = field(default_factory=list)


def build_grid(rows: int, cols: int, N: int, R_km: float) -> list[Cell]:
    """Grille rows × cols (lignes décalées) de cellules hexagonales de rayon R."""
    cells: list[Cell] = []
    for row in range(rows):
        for col in range(cols):
            q = col - row // 2
            r = row
            x = R_km * math.sqrt(3) * (q + r / 2)
            y = R_km * 1.5 * r
            cells.append(Cell(row, col, q, r, x, y, group_index(q, r, N)))
    return cells


def min_cochannel_distance(cells: list[Cell]) -> float | None:
    """Plus petite distance entre deux cellules du même groupe (None si aucune paire)."""
    best = None
    for a in range(len(cells)):
        for b in range(a + 1, len(cells)):
            if cells[a].group == cells[b].group:
                d = math.hypot(cells[a].x - cells[b].x, cells[a].y - cells[b].y)
                if best is None or d < best:
                    best = d
    return best
