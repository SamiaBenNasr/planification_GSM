"""Études comparatives : motifs, environnements, densité d'abonnés."""
from __future__ import annotations

import math
from dataclasses import replace

from .hexgrid import valid_patterns
from .params import Params, ENVIRONMENTS
from .radio import compute, sir_db, min_pattern_for_sir, Result


def compare_patterns(p: Params, patterns=(3, 7, 9)) -> list[Result]:
    """Mêmes paramètres radio, motifs différents (tableau §7 du sujet)."""
    return [compute(p, N) for N in patterns]


def compare_environments(p: Params, envs: dict[str, float] | None = None) -> list[dict]:
    """Impact de l'environnement (exposant n) sur R, SIR, motif minimal et nb de sites."""
    rows = []
    for name, n in (envs or ENVIRONMENTS).items():
        q = replace(p, Pathloss_exp=n)
        r = compute(q)
        rows.append({
            "environnement": name, "n": n, "R_km": r.R_km, "surface_km2": r.surface_km2,
            "sites_couverture": r.sites_couverture, "sites_requis": r.sites_requis,
            "SIR_dB_motif_N": r.SIR_dB, "N": r.N,
            "N_min_pour_SIR": min_pattern_for_sir(n, p.SIR_min_dB),
        })
    return rows


def density_study(p: Params, densities=(5, 10, 20, 50, 100, 200, 500)) -> list[dict]:
    """Impact de la densité d'abonnés sur les canaux nécessaires par cellule."""
    rows = []
    for dens in densities:
        q = replace(p, Dst_ab=dens)
        r = compute(q)
        needed = math.ceil(r.actifs_cellule)
        n_cap = p.Nf // needed if needed >= 1 else p.Nf
        compatibles = [N for N in valid_patterns(min(p.Nf, 60))
                       if N <= n_cap and sir_db(N, p.Pathloss_exp) >= p.SIR_min_dB]
        rows.append({
            "Dst_ab": dens, "abonnes_cellule": r.abonnes_cellule,
            "actifs_cellule": r.actifs_cellule, "canaux_necessaires": needed,
            "canaux_disponibles": r.canaux_cellule_min, "capacite_ok": r.capacite_ok,
            "N_max_capacite": n_cap, "motifs_compatibles": compatibles,
            "R_capacite_km": r.R_capacite_km,
        })
    return rows


def diagnose_sir(p: Params, N: int | None = None) -> dict:
    """Diagnostic du critère SIR >= SIR_min pour le motif N et solutions possibles.

    Note : dans ce modèle SIR = (1/6)·(√(3N))^n ne dépend que de N et de n (pas de R).
    """
    r = compute(p, N)
    diag = {"N": r.N, "n": r.n, "SIR_dB": r.SIR_dB, "SIR_min_dB": r.SIR_min_dB,
            "ok": r.SIR_ok, "marge_dB": r.marge_SIR_dB,
            "SIR_cours_dB": r.SIR_cours_dB, "SIR_cours_ok": r.SIR_cours_ok, "R_capacite_km": r.R_capacite_km,
            "capacite_ok": r.capacite_ok}
    if r.SIR_ok:
        return diag
    # n minimal pour que le motif N actuel respecte le seuil
    n_req = (math.log10(6) + p.SIR_min_dB / 10) / math.log10(math.sqrt(3 * r.N))
    diag["n_requis"] = n_req
    diag["environnements_suffisants"] = [k for k, v in ENVIRONMENTS.items() if v >= n_req]
    n_min = min_pattern_for_sir(r.n, p.SIR_min_dB)
    diag["N_min"] = n_min
    if n_min is not None and n_min <= p.Nf:
        r2 = compute(p, n_min)
        diag["N_min_resultat"] = {"SIR_dB": r2.SIR_dB, "canaux": r2.canaux_label,
                                  "D_km": r2.D_km, "capacite_ok": r2.capacite_ok}
    return diag


def diagnostic_lines(d: dict) -> list[str]:
    """Texte (français) du diagnostic, pour terminal / GUI / rapport."""
    note = (f"  Remarque (variante du cours, (q−1)^n au lieu de q^n) : SIR = {d['SIR_cours_dB']:.2f} dB -> "
            f"{'seuil respecté' if d['SIR_cours_ok'] else 'seuil NON respecté'} ; "
            f"estimation plus pessimiste, à citer comme analyse de sensibilité.")
    if d["ok"]:
        return [f"Critère SIR respecté pour N = {d['N']} : {d['SIR_dB']:.2f} dB ≥ {d['SIR_min_dB']:g} dB "
                f"(marge {d['marge_dB']:+.2f} dB).", note]
    L = [f"Critère SIR NON respecté pour N = {d['N']} : {d['SIR_dB']:.2f} dB < {d['SIR_min_dB']:g} dB "
         f"(déficit {-d['marge_dB']:.2f} dB). Solutions possibles :"]
    if d.get("N_min_resultat"):
        m = d["N_min_resultat"]
        L.append(f"  1) Augmenter N : motif minimal N = {d['N_min']} (SIR = {m['SIR_dB']:.2f} dB, "
                 f"D = {m['D_km']:.1f} km, {m['canaux']} canaux/cellule, "
                 f"capacité {'OK' if m['capacite_ok'] else 'insuffisante'}). "
                 f"Contrepartie : moins de canaux par cellule.")
    else:
        L.append("  1) Augmenter N : aucun motif possible avec Nf canaux ne respecte le seuil.")
    envs = d["environnements_suffisants"]
    L.append(f"  2) Changer d'environnement : il faudrait n ≥ {d['n_requis']:.2f} pour garder N = {d['N']}"
             + (f" (environnements concernés : {', '.join(envs)})." if envs
                else " (aucun des environnements standards urbain/suburbain/rural ne suffit)."))
    L.append(f"  3) Réduire R : sans effet sur le SIR (D/R = √(3N) ne dépend pas de R) ; "
             f"utile pour la capacité (R max ≈ {d['R_capacite_km']:.2f} km).")
    L.append("  4) Autres leviers hors modèle : sectorisation, contrôle de puissance, antennes directives.")
    L.append(note)
    return L