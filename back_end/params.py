"""Lecture / validation / sauvegarde des paramètres (params.json)."""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict, fields
from pathlib import Path

ALLOCATIONS = ("contigue", "entrelacee")

# Exposants de propagation typiques (hypothèse, modifiables) par environnement.
ENVIRONMENTS = {"urbain": 3.5, "suburbain": 3.0, "rural": 2.5}


@dataclass
class Params:
    # --- Puissances ---
    P_BTS_dBm: float = 43.0
    P_MS_dBm: float = 23.0
    P_sens_dBm: float = -100.0
    # --- Radio ---
    Nf: int = 124
    f_port_MHz: float = 900.0
    # --- Motif cellulaire / interférence ---
    N: int = 7
    SIR_min_dB: float = 17.0
    # --- Trafic ---
    Dst_ab: float = 20.0       # abonnés / km²
    T_act: float = 0.10        # taux d'activité simultanée (0-1)
    # --- Propagation ---
    Pathloss_exp: float = 3.5
    d0_km: float = 1.0
    G_ant: float = 2.0         # gain forfaitaire émission + réception (dB)
    PL_d0_dB: float | None = None   # None => espace libre à d0_km
    # --- Paramètres additionnels (documentés dans le README) ---
    allocation: str = "entrelacee"  # "contigue" | "entrelacee"
    grid_rows: int = 7
    grid_cols: int = 7
    zone_area_km2: float = 1000.0   # zone à couvrir (calcul du nb de sites)
    # --- Positionnement géographique des clusters (carte) ---
    n_clusters: int = 7             # nombre de clusters de N cellules posés automatiquement
    geo_lat: float = 36.8065        # latitude de l'origine du déploiement (réelle ou fictive)
    geo_lon: float = 10.1815        # longitude de l'origine du déploiement
    geo_rotation_deg: float = 0.0   # rotation du réseau cellulaire autour de l'origine (degrés)

    def validate(self) -> "Params":
        from .hexgrid import is_valid_N

        if self.Nf < 1:
            raise ValueError("Nf doit être >= 1")
        if not is_valid_N(int(self.N)):
            raise ValueError(f"N={self.N} invalide : N doit valoir i²+i·j+j² (1,3,4,7,9,12,13...)")
        if self.N > self.Nf:
            raise ValueError("N ne peut pas dépasser Nf (au moins 1 canal par groupe)")
        if not 0 < self.T_act <= 1:
            raise ValueError("T_act doit être dans ]0, 1]")
        if self.Pathloss_exp <= 0 or self.d0_km <= 0 or self.f_port_MHz <= 0:
            raise ValueError("Pathloss_exp, d0_km et f_port_MHz doivent être > 0")
        if self.Dst_ab < 0:
            raise ValueError("Dst_ab doit être >= 0")
        if self.allocation not in ALLOCATIONS:
            raise ValueError(f"allocation doit être l'une de {ALLOCATIONS}")
        if self.grid_rows < 1 or self.grid_cols < 1:
            raise ValueError("grid_rows et grid_cols doivent être >= 1")
        if self.n_clusters < 1:
            raise ValueError("n_clusters doit être >= 1")
        if not -85 <= self.geo_lat <= 85:
            raise ValueError("geo_lat doit être dans [-85, 85]")
        if not -180 <= self.geo_lon <= 180:
            raise ValueError("geo_lon doit être dans [-180, 180]")
        return self

    def to_dict(self) -> dict:
        return asdict(self)


def params_from_dict(d: dict) -> Params:
    names = {f.name for f in fields(Params)}
    clean = {k: v for k, v in d.items() if k in names}  # ignore "_commentaire", etc.
    return Params(**clean).validate()


def load_params(path: str | Path = "params.json") -> Params:
    with open(path, "r", encoding="utf-8") as fh:
        return params_from_dict(json.load(fh))


def save_params(p: Params, path: str | Path = "params.json") -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(p.to_dict(), fh, indent=2, ensure_ascii=False)