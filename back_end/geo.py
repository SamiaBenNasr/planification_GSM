"""Positionnement automatique de plusieurs clusters + coordonnées GPS.

Un *cluster* est un motif de N cellules (une cellule par groupe de fréquences).
Les clusters sont posés sur le réseau de réutilisation engendré par les vecteurs
(i, j) et (-j, i+j) : deux clusters voisins sont donc décalés de D = R·√(3N), et les
cellules co-canal sont exactement à la distance D (comme dans back_end/hexgrid.py).

Les positions (x, y) en km sont ensuite projetées sur la Terre (latitude / longitude)
autour d'une origine géographique (réelle ou fictive) avec une rotation optionnelle :

    lat = lat0 + y' / 110.574
    lon = lon0 + x' / (111.320 · cos(lat0))      avec (x', y') = rotation de (x, y)

Projection plane locale : très précise pour des zones de quelques centaines de km.
Aucune dépendance externe (la carte folium est dans front_end/geo_map.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .hexgrid import Cell, cluster_shifts, group_index

KM_PER_DEG_LAT = 110.574
KM_PER_DEG_LON_EQ = 111.320

# Directions voisines (dq, dr) <-> arête k de l'hexagone « pointe en haut » :
# les sommets sont à 90° + 60°·k, l'arête k relie les sommets k et k+1.
_EDGE_NEIGHBOUR = {0: (-1, 1), 1: (-1, 0), 2: (0, -1), 3: (1, -1), 4: (1, 0), 5: (0, 1)}


@dataclass
class GeoCell(Cell):
    cluster: int = 0          # 0-based : indice du cluster auquel appartient la cellule
    lat: float = 0.0
    lon: float = 0.0


@dataclass
class Cluster:
    index: int                # 0-based
    x: float                  # centre géométrique (km)
    y: float
    lat: float
    lon: float
    cells: list[GeoCell] = field(default_factory=list)


# ---------------------------------------------------------------- projection GPS
def xy_to_latlon(x_km: float, y_km: float, lat0: float, lon0: float,
                 rotation_deg: float = 0.0) -> tuple[float, float]:
    """(x, y) en km (x = est, y = nord, avant rotation) -> (latitude, longitude) en degrés."""
    a = math.radians(rotation_deg)
    xr = x_km * math.cos(a) - y_km * math.sin(a)
    yr = x_km * math.sin(a) + y_km * math.cos(a)
    lat = lat0 + yr / KM_PER_DEG_LAT
    lon = lon0 + xr / (KM_PER_DEG_LON_EQ * math.cos(math.radians(lat0)))
    return lat, lon


def hex_vertices_km(x: float, y: float, R_km: float) -> list[tuple[float, float]]:
    """6 sommets de l'hexagone (rayon R = centre -> sommet, pointe en haut)."""
    return [(x + R_km * math.cos(math.radians(90 + 60 * k)),
             y + R_km * math.sin(math.radians(90 + 60 * k))) for k in range(6)]


# ---------------------------------------------------------------- placement des clusters
def _axial_xy(q: int, r: int, R_km: float) -> tuple[float, float]:
    return R_km * math.sqrt(3) * (q + r / 2), R_km * 1.5 * r


def build_clusters(n_clusters: int, N: int, R_km: float, lat0: float, lon0: float,
                   rotation_deg: float = 0.0) -> tuple[list[GeoCell], list[Cluster]]:
    """Place automatiquement `n_clusters` clusters complets de N cellules chacun.

    - Les centres de clusters sont les `n_clusters` points du réseau de réutilisation les
      plus proches de l'origine (1 -> 7 -> 19 ... clusters forment une rosace compacte).
    - Chaque cellule appartient au cluster dont le centre est le plus proche (cellule de
      Voronoi du réseau de réutilisation) : exactement N cellules par cluster, une par groupe.
    - Le déploiement est recentré pour que son centre de gravité soit l'origine GPS.
    Retourne (cellules, clusters) ; chaque GeoCell porte (x, y) en km et (lat, lon).
    """
    if n_clusters < 1:
        raise ValueError("n_clusters doit être >= 1")
    i, j = cluster_shifts(N)
    a1, a2 = (i, j), (-j, i + j)                       # vecteurs du réseau de réutilisation (axial)

    # 1) centres de clusters : les points du réseau les plus proches de l'origine
    span = int(math.ceil(math.sqrt(n_clusters))) + 2
    lattice = []
    for a in range(-span, span + 1):
        for b in range(-span, span + 1):
            qc, rc = a * a1[0] + b * a2[0], a * a1[1] + b * a2[1]
            x, y = _axial_xy(qc, rc, R_km)
            lattice.append((round(math.hypot(x, y), 6), math.atan2(y, x) % (2 * math.pi), qc, rc))
    lattice.sort()
    centres = [(qc, rc) for _, _, qc, rc in lattice[:n_clusters]]

    # 2) affectation des cellules (Voronoi du réseau, décalage infinitésimal contre les égalités)
    eps = (1.7e-3 * R_km, 2.9e-3 * R_km)
    rad = math.isqrt(N) + 3
    raw: list[tuple[int, int, int]] = []               # (cluster, q, r)
    for ci, (qc, rc) in enumerate(centres):
        for q in range(qc - rad, qc + rad + 1):
            for r in range(rc - rad, rc + rad + 1):
                x, y = _axial_xy(q, r, R_km)
                # le centre (qc, rc) doit être le plus proche parmi les points voisins du réseau
                d_here = math.hypot(x - eps[0] - _axial_xy(qc, rc, R_km)[0],
                                    y - eps[1] - _axial_xy(qc, rc, R_km)[1])
                nearest = True
                for da in range(-2, 3):
                    for db in range(-2, 3):
                        if da == 0 and db == 0:
                            continue
                        qn = qc + da * a1[0] + db * a2[0]
                        rn = rc + da * a1[1] + db * a2[1]
                        xn, yn = _axial_xy(qn, rn, R_km)
                        if math.hypot(x - eps[0] - xn, y - eps[1] - yn) < d_here:
                            nearest = False
                            break
                    if not nearest:
                        break
                if nearest:
                    raw.append((ci, q, r))

    # 3) recentrage sur le centre de gravité + coordonnées GPS
    pts = [_axial_xy(q, r, R_km) for _, q, r in raw]
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)

    cells: list[GeoCell] = []
    clusters = [Cluster(ci, 0.0, 0.0, 0.0, 0.0) for ci in range(len(centres))]
    for (ci, q, r), (x0, y0) in zip(raw, pts):
        x, y = x0 - cx, y0 - cy
        lat, lon = xy_to_latlon(x, y, lat0, lon0, rotation_deg)
        cell = GeoCell(row=ci, col=len(clusters[ci].cells), q=q, r=r, x=x, y=y,
                       group=group_index(q, r, N), cluster=ci, lat=lat, lon=lon)
        cells.append(cell)
        clusters[ci].cells.append(cell)
    for cl in clusters:
        cl.x = sum(c.x for c in cl.cells) / len(cl.cells)
        cl.y = sum(c.y for c in cl.cells) / len(cl.cells)
        cl.lat, cl.lon = xy_to_latlon(cl.x, cl.y, lat0, lon0, rotation_deg)
    return cells, clusters


# ---------------------------------------------------------------- géométrie dérivée
def cell_polygon_latlon(c: GeoCell, R_km: float, lat0: float, lon0: float,
                        rotation_deg: float = 0.0) -> list[tuple[float, float]]:
    """Hexagone de la cellule en [(lat, lon), ...] (6 sommets)."""
    return [xy_to_latlon(vx, vy, lat0, lon0, rotation_deg) for vx, vy in hex_vertices_km(c.x, c.y, R_km)]


def cluster_boundary_latlon(cells: list[GeoCell], R_km: float, lat0: float, lon0: float,
                            rotation_deg: float = 0.0) -> list[list[tuple[float, float]]]:
    """Segments [(lat, lon), (lat, lon)] du contour de chaque cluster
    (arêtes dont la cellule voisine appartient à un autre cluster ou n'existe pas)."""
    owner = {(c.q, c.r): c.cluster for c in cells}
    segs = []
    for c in cells:
        verts = hex_vertices_km(c.x, c.y, R_km)
        for k, (dq, dr) in _EDGE_NEIGHBOUR.items():
            if owner.get((c.q + dq, c.r + dr)) != c.cluster:
                a, b = verts[k], verts[(k + 1) % 6]
                segs.append([xy_to_latlon(a[0], a[1], lat0, lon0, rotation_deg),
                             xy_to_latlon(b[0], b[1], lat0, lon0, rotation_deg)])
    return segs


def bounds_latlon(cells: list[GeoCell], R_km: float, lat0: float, lon0: float,
                  rotation_deg: float = 0.0) -> tuple[float, float, float, float]:
    """(lat_min, lon_min, lat_max, lon_max) englobant toutes les cellules."""
    pts = [pt for c in cells for pt in cell_polygon_latlon(c, R_km, lat0, lon0, rotation_deg)]
    lats = [p[0] for p in pts]; lons = [p[1] for p in pts]
    return min(lats), min(lons), max(lats), max(lons)