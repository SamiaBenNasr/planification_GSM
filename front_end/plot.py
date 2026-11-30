"""Visualisation matplotlib (Figure objet : indépendant du backend, utilisable dans Tkinter)."""
from __future__ import annotations

import math

from matplotlib import colormaps
from matplotlib.figure import Figure
from matplotlib.patches import RegularPolygon, Patch, Circle

from back_end.allocation import format_channels
from back_end.hexgrid import Cell
from back_end.params import Params
from back_end.radio import Result


def group_colors(N: int) -> list:
    if N <= 10:
        cmap = colormaps["tab10"]
        return [cmap(i) for i in range(N)]
    if N <= 20:
        cmap = colormaps["tab20"]
        return [cmap(i) for i in range(N)]
    cmap = colormaps["hsv"]
    return [cmap(i / N) for i in range(N)]


def build_plan_figure(cells: list[Cell], groups: list[list[int]], p: Params, res: Result) -> Figure:
    """Plan cellulaire hexagonal légendé (couleur = groupe de fréquences)."""
    R, N = res.R_km, res.N
    fig = Figure(figsize=(12.5, 8.5), dpi=100)
    ax = fig.add_subplot(111)
    colors = group_colors(N)
    fs = max(5, 10 - max(p.grid_rows, p.grid_cols) // 3)

    ref = next((c for c in cells if c.row == p.grid_rows // 2 and c.col == p.grid_cols // 2), cells[0])
    cochannel = {id(c) for c in cells if c.group == ref.group and c is not ref
                 and abs(math.hypot(c.x - ref.x, c.y - ref.y) - res.D_km) < 1e-6 * max(1.0, res.D_km)}

    for c in cells:
        is_co = id(c) in cochannel or c is ref
        ax.add_patch(RegularPolygon(
            (c.x, c.y), numVertices=6, radius=R, orientation=0,
            facecolor=colors[c.group], alpha=0.85,
            edgecolor="red" if is_co else "black", linewidth=2.6 if is_co else 0.8,
            zorder=3 if is_co else 2))
        ax.text(c.x, c.y + 0.12 * R, f"G{c.group + 1}", ha="center", va="center",
                fontsize=fs, fontweight="bold", zorder=5)
        ax.text(c.x, c.y - 0.28 * R, f"{len(c.channels)} can.", ha="center", va="center",
                fontsize=max(4, fs - 3), zorder=5)

    # Cercle de rayon D autour de la cellule de référence
    ax.add_patch(Circle((ref.x, ref.y), res.D_km, fill=False, linestyle="--",
                        edgecolor="red", linewidth=1.2, zorder=4))
    ax.annotate(f"D = {res.D_km:.1f} km", (ref.x + res.D_km * 0.71, ref.y + res.D_km * 0.71),
                color="red", fontsize=9, zorder=6)

    xs = [c.x for c in cells]; ys = [c.y for c in cells]
    ax.set_xlim(min(xs) - 1.2 * R, max(xs) + 1.2 * R)
    ax.set_ylim(min(ys) - 1.2 * R, max(ys) + 1.2 * R)
    ax.set_aspect("equal")
    ax.set_xlabel("x (km)"); ax.set_ylabel("y (km)")
    statut = "respecté" if res.SIR_ok else "NON respecté"
    ax.set_title(f"Plan cellulaire {p.grid_rows}×{p.grid_cols} — N = {N}, R = {res.R_km:.2f} km, "
                 f"D = {res.D_km:.2f} km, SIR = {res.SIR_dB:.1f} dB "
                 f"(seuil {res.SIR_min_dB:g} dB : {statut})", fontsize=11)

    handles = [Patch(facecolor=colors[g], edgecolor="black",
                     label=f"Groupe {g + 1} — {len(groups[g])} canaux : {format_channels(groups[g])}")
               for g in range(N)]
    handles.append(Patch(facecolor="white", edgecolor="red", linewidth=2,
                         label="Cellules co-canal (même groupe)\nà distance D de la cellule centrale"))
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8,
              title=f"Allocation {p.allocation} — Nf = {p.Nf} canaux", title_fontsize=9)
    fig.subplots_adjust(left=0.07, right=0.66, top=0.93, bottom=0.08)
    return fig


def build_environment_figure(rows: list[dict]) -> Figure:
    fig = Figure(figsize=(10, 4.2), dpi=100)
    a1, a2 = fig.add_subplot(121), fig.add_subplot(122)
    names = [r["environnement"] for r in rows]
    a1.bar(names, [r["R_km"] for r in rows], color=["#d62728", "#ff7f0e", "#2ca02c"][:len(rows)])
    a1.set_ylabel("Rayon de cellule R (km)"); a1.set_title("Rayon selon l'environnement")
    for i, r in enumerate(rows):
        a1.text(i, r["R_km"], f"n={r['n']:g}\n{r['R_km']:.1f} km", ha="center", va="bottom", fontsize=8)
    a2.bar(names, [r["sites_couverture"] for r in rows], color="#1f77b4")
    a2.set_ylabel("Sites nécessaires (couverture seule)")
    a2.set_title("Nombre de sites pour la zone")
    for i, r in enumerate(rows):
        a2.text(i, r["sites_couverture"], str(r["sites_couverture"]), ha="center", va="bottom", fontsize=9)
    fig.tight_layout()
    return fig


def build_density_figure(rows: list[dict], canaux_dispo: int, N: int) -> Figure:
    fig = Figure(figsize=(7.5, 4.5), dpi=100)
    ax = fig.add_subplot(111)
    d = [r["Dst_ab"] for r in rows]
    ax.plot(d, [r["canaux_necessaires"] for r in rows], "o-", label="Canaux nécessaires / cellule")
    ax.axhline(canaux_dispo, color="red", linestyle="--", label=f"Canaux disponibles (N={N}) : {canaux_dispo}")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("Densité d'abonnés (ab./km²)"); ax.set_ylabel("Canaux par cellule")
    ax.set_title("Impact de la densité d'abonnés sur les canaux nécessaires")
    ax.grid(True, which="both", alpha=0.3); ax.legend()
    fig.tight_layout()
    return fig
