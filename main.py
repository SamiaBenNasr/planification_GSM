#!/usr/bin/env python3
"""Point d'entrée en ligne de commande.

    python main.py calc    [--params params.json] [--N 7] [--set Dst_ab=50 ...]
    python main.py plan    [--N 7] [--png outputs/plan.png]
    python main.py map     [--N 7] [--clusters 7] [--lat 36.8 --lon 10.18] [--rotation 0]
                                                     # clusters positionnés sur carte / GPS
    python main.py report  [--out outputs] [--patterns 3,4,7,9]   # tous les livrables
    python main.py gui                              # interface web Streamlit
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import fields, replace

from back_end.params import Params, load_params, save_params, ALLOCATIONS
from back_end.analysis import compare_patterns, diagnose_sir, diagnostic_lines
from back_end.radio import compute
from back_end.hexgrid import min_cochannel_distance
from front_end.report import (make_plan, export_plan_png, export_allocation_csv,
                              full_report, comparison_table_md, export_cluster_outputs)


def apply_overrides(p: Params, sets: list[str]) -> Params:
    types = {f.name: f for f in fields(Params)}
    data = p.to_dict()
    for item in sets or []:
        key, _, val = item.partition("=")
        if key not in types:
            sys.exit(f"Paramètre inconnu : {key}")
        if key == "allocation":
            data[key] = val
        elif val.lower() in ("none", "null", ""):
            data[key] = None
        elif key in ("Nf", "N", "grid_rows", "grid_cols", "n_clusters"):
            data[key] = int(float(val))
        else:
            data[key] = float(val)
    return replace(p, **data).validate()


def print_result(p: Params) -> None:
    r = compute(p)
    print(f"--- Motif N = {r.N} ---")
    print(f"P_TX = {r.P_TX_dBm:g} dBm  (min BTS/MS)   G_ant = {r.G_ant_dB:g} dB")
    print(f"MAPL = {r.MAPL_dB:.2f} dB   PL(d0) = {r.PL_d0_dB:.2f} dB   n = {r.n:g}")
    print(f"Rayon de cellule R        = {r.R_km:.3f} km")
    print(f"Distance de réutilisation = {r.D_km:.3f} km  (D/R = {r.D_sur_R:.3f})")
    print(f"SIR obtenu                = {r.SIR_dB:.2f} dB  (seuil {r.SIR_min_dB:g} dB) -> "
          f"{'RESPECTE' if r.SIR_ok else 'NON RESPECTE'}")
    print(f"SIR variante du cours     = {r.SIR_cours_dB:.2f} dB  ((1/6)·(D/R-1)^n, complément)")
    print(f"Surface d'une cellule     = {r.surface_km2:.2f} km²")
    print(f"Abonnés par cellule       = {r.abonnes_cellule:.0f}   (actifs simultanés : {r.actifs_cellule:.0f})")
    print(f"Canaux par cellule        = {r.canaux_label}  (Nf/N = {r.canaux_cellule_exact:.2f})")
    print(f"Capacité                  = {'OK' if r.capacite_ok else 'INSUFFISANTE'}"
          f"  (R max pour la capacité : {r.R_capacite_km:.2f} km)")
    print(f"Sites pour {p.zone_area_km2:g} km² : {r.sites_couverture} (couverture), "
          f"{r.sites_capacite} (capacité) -> {r.sites_requis}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Planification d'un réseau mobile GSM (mini-projet 2)")
    ap.add_argument("command", choices=["calc", "plan", "map", "report", "gui"])
    ap.add_argument("--params", default="params.json", help="fichier de paramètres (défaut : params.json)")
    ap.add_argument("--N", type=int, help="motif cellulaire (remplace N de params.json)")
    ap.add_argument("--set", action="append", metavar="CLE=VALEUR", help="surcharge d'un paramètre")
    ap.add_argument("--save", action="store_true", help="sauvegarde les paramètres surchargés dans --params")
    ap.add_argument("--alloc", choices=ALLOCATIONS, help="stratégie d'allocation")
    ap.add_argument("--clusters", type=int, help="nombre de clusters à positionner (commande map)")
    ap.add_argument("--lat", type=float, help="latitude de l'origine du déploiement (commande map)")
    ap.add_argument("--lon", type=float, help="longitude de l'origine du déploiement (commande map)")
    ap.add_argument("--rotation", type=float, help="rotation du réseau en degrés (commande map)")
    ap.add_argument("--png", default=None, help="fichier PNG de sortie (commande plan)")
    ap.add_argument("--out", default="outputs", help="dossier de sortie (commande report)")
    ap.add_argument("--patterns", default="3,4,7,9",
                    help="motifs comparés, séparés par des virgules (défaut : 3,4,7,9)")
    a = ap.parse_args(argv)

    if a.command == "gui":
        import importlib.util
        import os
        import subprocess
        if importlib.util.find_spec("streamlit") is None:
            sys.exit("Streamlit n'est pas installé : pip install -r requirements.txt")
        app = os.path.join(os.path.dirname(os.path.abspath(__file__)), "front_end", "streamlit_app.py")
        env = dict(os.environ, PARAMS_PATH=os.path.abspath(a.params))
        sys.exit(subprocess.call([sys.executable, "-m", "streamlit", "run", app], env=env))

    patterns = tuple(int(x) for x in a.patterns.split(",") if x.strip())
    p = load_params(a.params)
    sets = list(a.set or [])
    if a.N is not None:
        sets.append(f"N={a.N}")
    if a.alloc:
        sets.append(f"allocation={a.alloc}")
    for opt, key in ((a.clusters, "n_clusters"), (a.lat, "geo_lat"), (a.lon, "geo_lon"),
                     (a.rotation, "geo_rotation_deg")):
        if opt is not None:
            sets.append(f"{key}={opt}")
    p = apply_overrides(p, sets)
    if a.save:
        save_params(p, a.params)
        print(f"Paramètres sauvegardés dans {a.params}")

    if a.command == "calc":
        print_result(p)
        print("\nDiagnostic SIR :")
        print("\n".join(diagnostic_lines(diagnose_sir(p))))
        print(f"\nTableau comparatif (N = {', '.join(map(str, patterns))}) :\n")
        print(comparison_table_md(compare_patterns(p, patterns)))
    elif a.command == "plan":
        png = a.png or f"{a.out}/plan_cellulaire_N{p.N}.png"
        print("PNG :", export_plan_png(p, png))
        print("CSV :", export_allocation_csv(p, png.rsplit('.', 1)[0] + "_allocation.csv"))
        res, cells, _ = make_plan(p)
        print(f"Vérification : D théorique = {res.D_km:.3f} km ; "
              f"distance co-canal minimale dans la grille = {min_cochannel_distance(cells)}")
    elif a.command == "map":
        info = export_cluster_outputs(p, a.out)
        res = info["res"]
        print(f"{len(info['clusters'])} cluster(s) de N = {res.N} cellules ({len(info['cells'])} cellules), "
              f"R = {res.R_km:.2f} km, D = {res.D_km:.2f} km, origine ({p.geo_lat}, {p.geo_lon}), "
              f"rotation {p.geo_rotation_deg:g}°")
        for kind, path in info["files"].items():
            print(f"{kind.upper():8}:", path or "non généré (pip install folium)")
    elif a.command == "report":
        info = full_report(p, a.out, patterns)
        print("Tableau du sujet (N = 3, 7, 9) :\n")
        print(comparison_table_md(info["results"]))
        print("Tableau étendu :\n")
        print(comparison_table_md(info["results_all"]))
        for c in info["checks"]:
            print(f"N={c['N']}: D théorique = {c['D_theorique_km']:.3f} km | "
                  f"D min grille = {c['D_min_grille_km']:.3f} km | "
                  f"écart min canaux d'un groupe = {c['ecart_min_canaux_meme_groupe']}")
        print(f"\nLivrables écrits dans : {info['out_dir']}/")


if __name__ == "__main__":
    main()