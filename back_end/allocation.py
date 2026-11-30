"""Allocation des Nf canaux aux N groupes de fréquences (§4.5)."""
from __future__ import annotations

from .hexgrid import Cell


def allocate_channels(Nf: int, N: int, strategy: str = "entrelacee") -> list[list[int]]:
    """Retourne N listes de canaux (numérotés 1..Nf).

    - contigue   : blocs consécutifs (groupe 1 = [1..], groupe 2 = suite, ...)
    - entrelacee : round-robin (canal c -> groupe (c-1) mod N)
    Les Nf mod N canaux restants vont aux premiers groupes (aucun canal perdu).
    """
    if N < 1 or Nf < N:
        raise ValueError("Il faut Nf >= N >= 1")
    groups: list[list[int]] = [[] for _ in range(N)]
    if strategy == "entrelacee":
        for c in range(1, Nf + 1):
            groups[(c - 1) % N].append(c)
    elif strategy == "contigue":
        base, rem = divmod(Nf, N)
        c = 1
        for g in range(N):
            size = base + (1 if g < rem else 0)
            groups[g] = list(range(c, c + size))
            c += size
    else:
        raise ValueError("strategy doit être 'contigue' ou 'entrelacee'")
    return groups


def assign_cells(cells: list[Cell], groups: list[list[int]]) -> None:
    """Associe à chaque cellule la liste exacte des canaux de son groupe."""
    for c in cells:
        c.channels = list(groups[c.group])


def min_intra_group_spacing(groups: list[list[int]]) -> int | None:
    """Plus petit écart entre deux canaux d'un même groupe (1 = canaux adjacents)."""
    best = None
    for g in groups:
        for a, b in zip(g, g[1:]):
            d = b - a
            if best is None or d < best:
                best = d
    return best


def format_channels(chs: list[int], max_items: int = 4) -> str:
    """Affichage compact : '1–41' si contigus, sinon '1, 4, 7, … (41)'."""
    if not chs:
        return "—"
    if chs[-1] - chs[0] + 1 == len(chs):
        return f"{chs[0]}–{chs[-1]}"
    head = ", ".join(str(c) for c in chs[:max_items])
    return f"{head}, … ({len(chs)})"
