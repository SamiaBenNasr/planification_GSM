"""Export des résultats : tableaux CSV / Markdown, allocation par cellule, figures PNG."""
from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

from back_end.allocation import allocate_channels, assign_cells, min_intra_group_spacing
from back_end.analysis import (compare_patterns, compare_environments, density_study,
                               diagnose_sir, diagnostic_lines)
from back_end.geo import build_clusters
from back_end.hexgrid import build_grid, min_cochannel_distance
from back_end.params import Params
from back_end.radio import compute, Result
from .geo_map import (build_cluster_gps_figure, export_cells_gps_csv, export_cluster_geojson,
                      export_cluster_map_html)
from .plot import build_plan_figure, build_environment_figure, build_density_figure


def make_plan(p: Params, N: int | None = None):
    """Calcule + génère la grille + alloue les canaux. Retourne (res, cells, groups)."""
    q = replace(p, N=N if N is not None else p.N)
    res = compute(q)
    cells = build_grid(q.grid_rows, q.grid_cols, q.N, res.R_km)
    groups = allocate_channels(q.Nf, q.N, q.allocation)
    assign_cells(cells, groups)
    return res, cells, groups


def make_cluster_plan(p: Params, N: int | None = None, n_clusters: int | None = None):
    """Placement automatique de plusieurs clusters + GPS. Retourne (res, cells, clusters, groups)."""
    q = replace(p, N=N if N is not None else p.N,
                n_clusters=n_clusters if n_clusters is not None else p.n_clusters)
    res = compute(q)
    cells, clusters = build_clusters(q.n_clusters, q.N, res.R_km, q.geo_lat, q.geo_lon, q.geo_rotation_deg)
    groups = allocate_channels(q.Nf, q.N, q.allocation)
    assign_cells(cells, groups)
    return res, cells, clusters, groups


def export_cluster_outputs(p: Params, out_dir: str | Path, N: int | None = None,
                           n_clusters: int | None = None) -> dict:
    """Écrit la carte des clusters : PNG (GPS fictif, hors ligne), HTML (fond OpenStreetMap,
    si folium est installé), GeoJSON et CSV des coordonnées GPS des BTS."""
    q = replace(p, N=N if N is not None else p.N,
                n_clusters=n_clusters if n_clusters is not None else p.n_clusters)
    res, cells, clusters, groups = make_cluster_plan(q)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    tag = f"N{q.N}_{q.n_clusters}clusters"
    files = {}
    fig = build_cluster_gps_figure(cells, clusters, groups, q, res)
    files["png"] = out / f"carte_clusters_{tag}.png"
    fig.savefig(files["png"], dpi=150)
    files["geojson"] = export_cluster_geojson(cells, clusters, q, res, out / f"carte_clusters_{tag}.geojson")
    files["csv"] = export_cells_gps_csv(cells, out / f"carte_clusters_{tag}_gps.csv")
    try:
        files["html"] = export_cluster_map_html(cells, clusters, groups, q, res, out / f"carte_clusters_{tag}.html")
    except RuntimeError:                                   # folium absent : les autres sorties restent valides
        files["html"] = None
    return {"files": {k: (str(v) if v else None) for k, v in files.items()}, "res": res,
            "cells": cells, "clusters": clusters}


def export_plan_png(p: Params, path: str | Path, N: int | None = None) -> Path:
    q = replace(p, N=N if N is not None else p.N)
    res, cells, groups = make_plan(q)
    fig = build_plan_figure(cells, groups, q, res)
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    return path


def export_allocation_csv(p: Params, path: str | Path, N: int | None = None) -> Path:
    """Une ligne par cellule : position, groupe, liste exacte des canaux assignés."""
    res, cells, _ = make_plan(p, N)
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["ligne", "colonne", "x_km", "y_km", "groupe", "nb_canaux", "canaux"])
        for c in cells:
            w.writerow([c.row, c.col, f"{c.x:.3f}", f"{c.y:.3f}", c.group + 1,
                        len(c.channels), " ".join(map(str, c.channels))])
    return path


def comparison_table_md(results: list[Result]) -> str:
    head = ("| Motif (N) | R (km) | D (km) | SIR (dB) | SIR ≥ seuil | Canaux / cellule "
            "| Abonnés / cellule | Actifs / cellule | Capacité OK | SIR variante cours (dB) |\n"
            "|---|---|---|---|---|---|---|---|---|---|\n")
    rows = "".join(
        f"| {r.N} | {r.R_km:.2f} | {r.D_km:.2f} | {r.SIR_dB:.2f} | {'oui' if r.SIR_ok else 'NON'} "
        f"| {r.canaux_label} | {r.abonnes_cellule:.0f} | {r.actifs_cellule:.0f} "
        f"| {'oui' if r.capacite_ok else 'NON'} | {r.SIR_cours_dB:.2f} |\n" for r in results)
    return head + rows


def _write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), delimiter=";")
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})


OFFICIAL_PATTERNS = (3, 7, 9)          # tableau demandé par le sujet
EXTENDED_PATTERNS = (3, 4, 7, 9)       # option d'amélioration : N = 3, 4, 7, 9


def full_report(p: Params, out_dir: str | Path = "outputs", patterns=EXTENDED_PATTERNS) -> dict:
    """Génère tous les livrables utiles au PowerPoint dans out_dir.

    tableau_comparatif.*          : N = 3, 7, 9 (sujet)
    tableau_comparatif_etendu.*   : tous les motifs de `patterns` (par défaut 3, 4, 7, 9)
    """
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    results_all = compare_patterns(p, patterns)
    results = [r for r in results_all if r.N in OFFICIAL_PATTERNS] or results_all
    (out / "tableau_comparatif_etendu.md").write_text(comparison_table_md(results_all), encoding="utf-8")
    _write_csv(out / "tableau_comparatif_etendu.csv", [r.to_dict() for r in results_all])

    diag_lines: list[str] = []
    for N in patterns:
        diag_lines += [f"=== N = {N} ==="] + diagnostic_lines(diagnose_sir(p, N)) + [""]
    (out / "diagnostic_sir.txt").write_text("\n".join(diag_lines), encoding="utf-8")

    (out / "tableau_comparatif.md").write_text(comparison_table_md(results), encoding="utf-8")
    _write_csv(out / "tableau_comparatif.csv", [r.to_dict() for r in results])

    plan_files, checks = [], []
    for N in patterns:
        plan_files.append(str(export_plan_png(p, out / f"plan_cellulaire_N{N}.png", N)))
        export_allocation_csv(p, out / f"allocation_N{N}.csv", N)
        res, cells, groups = make_plan(p, N)
        dmin = min_cochannel_distance(cells)
        checks.append({"N": N, "D_theorique_km": res.D_km, "D_min_grille_km": dmin,
                       "ecart_min_canaux_meme_groupe": min_intra_group_spacing(groups)})

    envs = compare_environments(p)
    _write_csv(out / "etude_environnement.csv", envs)
    build_environment_figure(envs).savefig(out / "etude_environnement.png", dpi=150)

    dens = density_study(p)
    _write_csv(out / "etude_densite.csv",
               [{**r, "motifs_compatibles": " ".join(map(str, r["motifs_compatibles"]))} for r in dens])
    base = compute(p).canaux_cellule_min
    build_density_figure(dens, base, p.N).savefig(out / "etude_densite.png", dpi=150)

    geo_files = {}
    for N in patterns:
        geo_files[N] = export_cluster_outputs(p, out, N)["files"]

    summary = {"parametres": p.to_dict(), "cartes_clusters": {str(N): f for N, f in geo_files.items()}, "motifs": [r.to_dict() for r in results_all],
               "diagnostic_sir": {N: diagnose_sir(p, N) for N in patterns},
               "verifications_grille": checks, "environnements": envs, "densite": dens}
    (out / "resultats.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"results": results, "results_all": results_all, "plans": plan_files, "checks": checks, "out_dir": str(out)}