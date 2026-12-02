"""Carte des clusters : fond de carte réel (folium / OpenStreetMap) ou coordonnées GPS fictives.

- build_cluster_map(...)        -> folium.Map (fond OpenStreetMap, nécessite Internet à l'ouverture)
- build_cluster_gps_figure(...) -> Figure matplotlib en longitude / latitude (hors ligne)
- cluster_geojson(...)          -> FeatureCollection GeoJSON (cellules, clusters, BTS)
- cells_gps_rows(...)           -> lignes CSV : cluster, groupe, canaux, lat, lon
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from matplotlib.collections import LineCollection
from matplotlib.colors import to_hex
from matplotlib.figure import Figure
from matplotlib.patches import Patch, Polygon

from back_end.allocation import format_channels
from back_end.geo import (Cluster, GeoCell, bounds_latlon, cell_polygon_latlon,
                          cluster_boundary_latlon)
from back_end.params import Params
from back_end.radio import Result
from .plot import group_colors


def _geo(p: Params) -> tuple[float, float, float]:
    return p.geo_lat, p.geo_lon, p.geo_rotation_deg


# ------------------------------------------------------------------ figure hors ligne
def build_cluster_gps_figure(cells: list[GeoCell], clusters: list[Cluster],
                             groups: list[list[int]], p: Params, res: Result) -> Figure:
    """Clusters en coordonnées GPS (lon/lat) — fonctionne sans Internet."""
    lat0, lon0, rot = _geo(p)
    R, N = res.R_km, res.N
    colors = group_colors(N)
    fig = Figure(figsize=(12.5, 8.5), dpi=100)
    ax = fig.add_subplot(111)

    for c in cells:
        poly = [(lon, lat) for lat, lon in cell_polygon_latlon(c, R, lat0, lon0, rot)]
        ax.add_patch(Polygon(poly, closed=True, facecolor=colors[c.group], alpha=0.75,
                             edgecolor="black", linewidth=0.5, zorder=2))
        ax.text(c.lon, c.lat, f"G{c.group + 1}", ha="center", va="center", fontsize=6,
                fontweight="bold", zorder=5)
    segs = [[(lon, lat) for lat, lon in s] for s in cluster_boundary_latlon(cells, R, lat0, lon0, rot)]
    ax.add_collection(LineCollection(segs, colors="black", linewidths=2.4, zorder=4))
    for cl in clusters:
        ax.text(cl.lon, cl.lat, f"C{cl.index + 1}", ha="center", va="center", fontsize=13,
                fontweight="bold", color="white", zorder=6,
                bbox=dict(boxstyle="round,pad=0.2", facecolor="black", alpha=0.65, linewidth=0))

    la0, lo0, la1, lo1 = bounds_latlon(cells, R, lat0, lon0, rot)
    mx, my = 0.04 * (lo1 - lo0), 0.04 * (la1 - la0)
    ax.set_xlim(lo0 - mx, lo1 + mx)
    ax.set_ylim(la0 - my, la1 + my)
    ax.set_aspect(1 / math.cos(math.radians(lat0)))      # 1° lon plus court que 1° lat
    ax.grid(True, alpha=0.3)
    ax.set_xlabel("Longitude (°E)"); ax.set_ylabel("Latitude (°N)")
    ax.set_title(f"{len(clusters)} cluster(s) de N = {N} cellules — R = {R:.2f} km, D = {res.D_km:.2f} km "
                 f"— origine ({lat0:.4f}°, {lon0:.4f}°), rotation {rot:g}°", fontsize=10)
    handles = [Patch(facecolor=colors[g], edgecolor="black",
                     label=f"Groupe {g + 1} — {len(groups[g])} can. : {format_channels(groups[g])}")
               for g in range(N)]
    handles.append(Patch(facecolor="white", edgecolor="black", linewidth=2.4, label="Contour d'un cluster (Cx)"))
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8,
              title=f"Allocation {p.allocation} — Nf = {p.Nf}", title_fontsize=9)
    fig.subplots_adjust(left=0.08, right=0.68, top=0.93, bottom=0.08)
    return fig


# ------------------------------------------------------------------ carte folium
def build_cluster_map(cells: list[GeoCell], clusters: list[Cluster], groups: list[list[int]],
                      p: Params, res: Result):
    """Carte interactive folium : hexagones colorés par groupe sur OpenStreetMap."""
    try:
        import folium
    except ImportError as exc:                              # pragma: no cover
        raise RuntimeError("folium n'est pas installé : pip install folium") from exc

    lat0, lon0, rot = _geo(p)
    R, N = res.R_km, res.N
    colors = [to_hex(c) for c in group_colors(N)]
    m = folium.Map(location=[lat0, lon0], zoom_start=9, tiles=None, control_scale=True)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap", control=True).add_to(m)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles © Esri — Source: Esri, Maxar, Earthstar Geographics", name="Satellite (Esri)",
        control=True).add_to(m)

    cells_fg = folium.FeatureGroup(name="Cellules (couleur = groupe de fréquences)")
    for c in cells:
        poly = cell_polygon_latlon(c, R, lat0, lon0, rot)
        tip = (f"Cluster {c.cluster + 1} — Groupe {c.group + 1}<br>"
               f"{len(c.channels)} canaux : {format_channels(c.channels, 8)}<br>"
               f"BTS : {c.lat:.5f}, {c.lon:.5f}")
        folium.Polygon(poly, color="#222222", weight=1, fill=True, fill_color=colors[c.group],
                       fill_opacity=0.45, tooltip=tip).add_to(cells_fg)
    cells_fg.add_to(m)

    bound_fg = folium.FeatureGroup(name="Contours des clusters")
    for seg in cluster_boundary_latlon(cells, R, lat0, lon0, rot):
        folium.PolyLine(seg, color="black", weight=4, opacity=0.9).add_to(bound_fg)
    bound_fg.add_to(m)

    bts_fg = folium.FeatureGroup(name="BTS (centres des cellules)")
    for c in cells:
        folium.CircleMarker([c.lat, c.lon], radius=3, color="black", weight=1, fill=True,
                            fill_color=colors[c.group], fill_opacity=1,
                            tooltip=f"BTS C{c.cluster + 1}-G{c.group + 1}").add_to(bts_fg)
    bts_fg.add_to(m)

    lab_fg = folium.FeatureGroup(name="Numéros de clusters")
    for cl in clusters:
        folium.Marker([cl.lat, cl.lon], icon=folium.DivIcon(html=(
            f'<div style="font:bold 14px sans-serif;color:#fff;background:rgba(0,0,0,.7);'
            f'border-radius:4px;padding:1px 6px;display:inline-block;transform:translate(-50%,-50%)">'
            f'C{cl.index + 1}</div>')), tooltip=f"Cluster {cl.index + 1} ({len(cl.cells)} cellules)"
        ).add_to(lab_fg)
    lab_fg.add_to(m)

    folium.Marker([lat0, lon0], tooltip="Origine du déploiement",
                  icon=folium.Icon(color="red", icon="star")).add_to(m)
    la0, lo0, la1, lo1 = bounds_latlon(cells, R, lat0, lon0, rot)
    m.fit_bounds([[la0, lo0], [la1, lo1]])
    folium.LayerControl(collapsed=False).add_to(m)
    return m


def export_cluster_map_html(cells, clusters, groups, p: Params, res: Result, path: str | Path) -> Path:
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    build_cluster_map(cells, clusters, groups, p, res).save(str(path))
    return path


# ------------------------------------------------------------------ exports
def cluster_geojson(cells: list[GeoCell], clusters: list[Cluster], p: Params, res: Result) -> dict:
    """GeoJSON (ouvrable dans QGIS, geojson.io, Google My Maps...) : [lon, lat]."""
    lat0, lon0, rot = _geo(p)
    feats = []
    for c in cells:
        ring = [[lon, lat] for lat, lon in cell_polygon_latlon(c, res.R_km, lat0, lon0, rot)]
        ring.append(ring[0])
        feats.append({"type": "Feature",
                      "properties": {"type": "cellule", "cluster": c.cluster + 1, "groupe": c.group + 1,
                                     "nb_canaux": len(c.channels), "canaux": " ".join(map(str, c.channels)),
                                     "lat_bts": round(c.lat, 6), "lon_bts": round(c.lon, 6)},
                      "geometry": {"type": "Polygon", "coordinates": [ring]}})
        feats.append({"type": "Feature",
                      "properties": {"type": "bts", "cluster": c.cluster + 1, "groupe": c.group + 1},
                      "geometry": {"type": "Point", "coordinates": [round(c.lon, 6), round(c.lat, 6)]}})
    for cl in clusters:
        feats.append({"type": "Feature",
                      "properties": {"type": "cluster", "cluster": cl.index + 1, "nb_cellules": len(cl.cells)},
                      "geometry": {"type": "Point", "coordinates": [round(cl.lon, 6), round(cl.lat, 6)]}})
    return {"type": "FeatureCollection", "features": feats}


def cells_gps_rows(cells: list[GeoCell]) -> list[dict]:
    return [{"cluster": c.cluster + 1, "groupe": c.group + 1, "x_km": round(c.x, 3), "y_km": round(c.y, 3),
             "latitude": round(c.lat, 6), "longitude": round(c.lon, 6), "nb_canaux": len(c.channels),
             "canaux": " ".join(map(str, c.channels))} for c in cells]


def export_cells_gps_csv(cells: list[GeoCell], path: str | Path) -> Path:
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    rows = cells_gps_rows(cells)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), delimiter=";")
        w.writeheader(); w.writerows(rows)
    return path


def export_cluster_geojson(cells, clusters, p: Params, res: Result, path: str | Path) -> Path:
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cluster_geojson(cells, clusters, p, res), ensure_ascii=False), encoding="utf-8")
    return path