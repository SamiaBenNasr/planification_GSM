"""Interface Streamlit : modifier / sauvegarder params.json, calculer, visualiser, exporter.

Lancement : python main.py gui        (ou : streamlit run front_end/streamlit_app.py)
"""
from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from back_end.allocation import format_channels, min_intra_group_spacing
from back_end.analysis import (compare_environments, compare_patterns, density_study,
                               diagnose_sir, diagnostic_lines)
from back_end.hexgrid import valid_patterns
from back_end.params import (ALLOCATIONS, ENVIRONMENTS, Params, load_params, params_from_dict,
                             save_params)
from front_end.geo_map import (build_cluster_gps_figure, build_cluster_map, cells_gps_rows,
                               cluster_geojson)
from front_end.plot import build_density_figure, build_environment_figure, build_plan_figure
from front_end.report import comparison_table_md, make_cluster_plan, make_plan  # noqa: F401

PARAMS_PATH = Path(os.environ.get("PARAMS_PATH", ROOT / "params.json"))
INT_FIELDS = ("Nf", "grid_rows", "grid_cols", "n_clusters")
FLOAT_FIELDS = ("P_BTS_dBm", "P_MS_dBm", "P_sens_dBm", "f_port_MHz", "SIR_min_dB", "Dst_ab",
                "T_act", "Pathloss_exp", "d0_km", "G_ant", "zone_area_km2", "geo_lat", "geo_lon",
                "geo_rotation_deg")

st.set_page_config(page_title="Planification réseau mobile GSM", layout="wide")


def init_state() -> None:
    if "initialised" in st.session_state:
        return
    try:
        p = load_params(PARAMS_PATH)
    except Exception:
        p = Params()
    for k in INT_FIELDS + ("N",):
        st.session_state[k] = int(getattr(p, k))
    for k in FLOAT_FIELDS:
        st.session_state[k] = float(getattr(p, k))
    st.session_state["PL_imposed"] = p.PL_d0_dB is not None
    st.session_state["PL_d0_dB"] = float(p.PL_d0_dB) if p.PL_d0_dB is not None else 90.0
    st.session_state["allocation"] = p.allocation
    st.session_state["env"] = "(personnalisé)"
    st.session_state["initialised"] = True


def on_env_change() -> None:
    env = st.session_state["env"]
    if env in ENVIRONMENTS:
        st.session_state["Pathloss_exp"] = float(ENVIRONMENTS[env])


def sidebar_form() -> Params:
    sb = st.sidebar
    sb.header("Paramètres")
    sb.subheader("Puissances")
    sb.number_input("Puissance BTS (dBm)", key="P_BTS_dBm", step=1.0)
    sb.number_input("Puissance mobile (dBm)", key="P_MS_dBm", step=1.0)
    sb.number_input("Sensibilité (dBm)", key="P_sens_dBm", step=1.0)
    sb.subheader("Radio")
    sb.number_input("Nombre de canaux Nf", key="Nf", min_value=1, step=1)
    sb.number_input("Fréquence porteuse (MHz)", key="f_port_MHz", min_value=1.0, step=10.0)
    sb.subheader("Motif et interférence")
    sb.selectbox("Motif N", [n for n in valid_patterns(30) if n > 1], key="N")
    sb.number_input("SIR minimal (dB)", key="SIR_min_dB", step=0.5)
    sb.subheader("Trafic")
    sb.number_input("Densité d'abonnés (ab./km²)", key="Dst_ab", min_value=0.0, step=1.0)
    sb.number_input("Taux d'activité T_act", key="T_act", min_value=0.01, max_value=1.0, step=0.01)
    sb.subheader("Propagation")
    sb.selectbox("Environnement (préremplit n)", ["(personnalisé)"] + list(ENVIRONMENTS),
                 key="env", on_change=on_env_change)
    sb.number_input("Exposant n", key="Pathloss_exp", min_value=0.5, step=0.1)
    sb.number_input("Distance de référence d0 (km)", key="d0_km", min_value=0.001, step=0.1)
    sb.number_input("Gain d'antenne forfaitaire (dB)", key="G_ant", step=0.5)
    sb.checkbox("Imposer PL(d0) (sinon espace libre)", key="PL_imposed")
    if st.session_state["PL_imposed"]:
        sb.number_input("PL(d0) (dB)", key="PL_d0_dB", step=0.5)
    sb.subheader("Plan et allocation")
    sb.selectbox("Allocation des canaux", list(ALLOCATIONS), key="allocation")
    sb.number_input("Lignes de la grille", key="grid_rows", min_value=1, max_value=20, step=1)
    sb.number_input("Colonnes de la grille", key="grid_cols", min_value=1, max_value=20, step=1)
    sb.number_input("Zone à couvrir (km²)", key="zone_area_km2", min_value=1.0, step=100.0)
    sb.subheader("Carte des clusters")
    sb.number_input("Nombre de clusters", key="n_clusters", min_value=1, max_value=61, step=1)
    sb.number_input("Latitude de l'origine (°)", key="geo_lat", min_value=-85.0, max_value=85.0,
                    step=0.01, format="%.4f")
    sb.number_input("Longitude de l'origine (°)", key="geo_lon", min_value=-180.0, max_value=180.0,
                    step=0.01, format="%.4f")
    sb.number_input("Rotation du réseau (°)", key="geo_rotation_deg", min_value=-180.0, max_value=180.0,
                    step=5.0)

    data = {k: st.session_state[k] for k in INT_FIELDS + FLOAT_FIELDS + ("N", "allocation")}
    data["PL_d0_dB"] = st.session_state["PL_d0_dB"] if st.session_state["PL_imposed"] else None
    try:
        p = params_from_dict(data)
    except ValueError as exc:
        st.error(f"Paramètres invalides : {exc}")
        st.stop()

    if sb.button("💾 Sauvegarder dans params.json"):
        save_params(p, PARAMS_PATH)
        sb.success(f"Sauvegardé : {PARAMS_PATH.name}")
    return p


def show_html(html: str, height: int) -> None:
    """Affiche une page HTML (st.iframe sur Streamlit récent, components.html sinon)."""
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:
        components.html(html, height=height)


def fig_to_png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    return buf.getvalue()


def main() -> None:
    init_state()
    p = sidebar_form()
    st.title("Planification d'un réseau mobile GSM")
    res, cells, groups = make_plan(p)

    c = st.columns(6)
    c[0].metric("Rayon R", f"{res.R_km:.2f} km")
    c[1].metric("Distance D", f"{res.D_km:.2f} km", f"D/R = {res.D_sur_R:.2f}", delta_color="off")
    c[2].metric("SIR", f"{res.SIR_dB:.2f} dB", f"{res.marge_SIR_dB:+.2f} dB vs seuil",
                delta_color="normal" if res.SIR_ok else "inverse")
    c[3].metric("Canaux / cellule", res.canaux_label)
    c[4].metric("Abonnés / cellule", f"{res.abonnes_cellule:.0f}")
    c[5].metric("Actifs simultanés", f"{res.actifs_cellule:.0f}",
                "capacité OK" if res.capacite_ok else "capacité insuffisante",
                delta_color="normal" if res.capacite_ok else "inverse")
    st.caption(f"P_TX = {res.P_TX_dBm:g} dBm · MAPL = {res.MAPL_dB:.2f} dB · PL(d0) = {res.PL_d0_dB:.2f} dB · "
               f"surface cellule = {res.surface_km2:.2f} km² · sites pour {p.zone_area_km2:g} km² : "
               f"{res.sites_couverture} (couverture) / {res.sites_capacite} (capacité)")

    t_plan, t_map, t_cmp, t_diag, t_env, t_dens, t_alloc = st.tabs(
        ["Plan cellulaire", "Carte & clusters", "Comparaison des motifs", "Diagnostic SIR", "Environnement",
         "Densité d'abonnés", "Allocation des canaux"])

    with t_plan:
        fig = build_plan_figure(cells, groups, p, res)
        st.pyplot(fig)
        st.download_button("⬇️ Exporter le plan en PNG", fig_to_png(fig),
                           file_name=f"plan_cellulaire_N{p.N}.png", mime="image/png")

    with t_map:
        _, gcells, gclusters, ggroups = make_cluster_plan(p)
        st.write(f"**{len(gclusters)} cluster(s)** de N = {p.N} cellules ({len(gcells)} cellules) positionnés "
                 f"automatiquement autour de ({p.geo_lat:.4f}°, {p.geo_lon:.4f}°) — "
                 f"deux clusters voisins sont distants de D = {res.D_km:.2f} km.")
        mode = st.radio("Fond", ["Carte réelle (OpenStreetMap, Internet requis)",
                                 "Coordonnées GPS fictives (hors ligne)"], horizontal=True)
        if mode.startswith("Carte réelle"):
            try:
                gmap = build_cluster_map(gcells, gclusters, ggroups, p, res)
                gmap_html = gmap.get_root().render()
                show_html(gmap_html, 680)
                st.download_button("⬇️ Exporter la carte (HTML)", gmap_html.encode("utf-8"),
                                   file_name=f"carte_clusters_N{p.N}_{p.n_clusters}clusters.html",
                                   mime="text/html")
            except RuntimeError as exc:
                st.warning(f"{exc} — utilisez le mode « Coordonnées GPS fictives ».")
        else:
            gfig = build_cluster_gps_figure(gcells, gclusters, ggroups, p, res)
            st.pyplot(gfig)
            st.download_button("⬇️ Exporter la carte (PNG)", fig_to_png(gfig),
                               file_name=f"carte_clusters_N{p.N}_{p.n_clusters}clusters.png", mime="image/png")
        gdf = pd.DataFrame(cells_gps_rows(gcells))
        st.dataframe(gdf, hide_index=True)
        c1, c2 = st.columns(2)
        c1.download_button("⬇️ Coordonnées GPS des BTS (CSV)", gdf.to_csv(sep=";", index=False).encode("utf-8"),
                           file_name=f"cellules_gps_N{p.N}.csv", mime="text/csv")
        c2.download_button("⬇️ GeoJSON (QGIS, geojson.io)",
                           json.dumps(cluster_geojson(gcells, gclusters, p, res), ensure_ascii=False).encode("utf-8"),
                           file_name=f"clusters_N{p.N}.geojson", mime="application/geo+json")

    with t_cmp:
        choices = st.multiselect("Motifs à comparer", [n for n in valid_patterns(30) if n > 1 and n <= p.Nf],
                                 default=[n for n in (3, 4, 7, 9) if n <= p.Nf])
        if choices:
            rows = compare_patterns(p, tuple(choices))
            df = pd.DataFrame([{
                "Motif (N)": r.N, "R (km)": round(r.R_km, 2), "D (km)": round(r.D_km, 2),
                "SIR (dB)": round(r.SIR_dB, 2), "SIR ≥ seuil": "oui" if r.SIR_ok else "NON",
                "Canaux / cellule": r.canaux_label, "Abonnés / cellule": round(r.abonnes_cellule),
                "Actifs / cellule": round(r.actifs_cellule),
                "Capacité OK": "oui" if r.capacite_ok else "NON",
                "SIR variante cours (dB)": round(r.SIR_cours_dB, 2)} for r in rows])
            st.dataframe(df, hide_index=True)

    with t_diag:
        lines = diagnostic_lines(diagnose_sir(p))
        (st.success if res.SIR_ok else st.warning)(lines[0])
        for line in lines[1:]:
            st.markdown(line)
        st.info("Dans ce modèle, SIR = (1/6)·(√(3N))^n ne dépend que de N et n : "
                "réduire R améliore la capacité, pas le SIR. "
                f"Variante du cours, (1/6)·(D/R − 1)^n : {res.SIR_cours_dB:.2f} dB (complément, plus pessimiste).")

    with t_env:
        envs = compare_environments(p)
        st.pyplot(build_environment_figure(envs))
        st.dataframe(pd.DataFrame(envs), hide_index=True)

    with t_dens:
        rows = density_study(p)
        st.pyplot(build_density_figure(rows, res.canaux_cellule_min, p.N))
        df = pd.DataFrame(rows)
        df["motifs_compatibles"] = df["motifs_compatibles"].apply(lambda v: " ".join(map(str, v)) or "aucun")
        st.dataframe(df, hide_index=True)

    with t_alloc:
        sp = min_intra_group_spacing(groups)
        st.write(f"Stratégie **{p.allocation}** — écart minimal entre deux canaux d'un même groupe : **{sp}**")
        st.dataframe(pd.DataFrame([{"Groupe": g + 1, "Nb canaux": len(ch), "Canaux": format_channels(ch, 8)}
                                   for g, ch in enumerate(groups)]), hide_index=True)
        df = pd.DataFrame([{"ligne": x.row, "colonne": x.col, "x_km": round(x.x, 3), "y_km": round(x.y, 3),
                            "groupe": x.group + 1, "nb_canaux": len(x.channels),
                            "canaux": " ".join(map(str, x.channels))} for x in cells])
        st.dataframe(df, hide_index=True)
        st.download_button("⬇️ Exporter l'allocation (CSV)", df.to_csv(sep=";", index=False).encode("utf-8"),
                           file_name=f"allocation_N{p.N}.csv", mime="text/csv")


main()