"""Modèles radio : bilan de liaison, rayon, réutilisation, SIR, capacité (§4.1-4.4)."""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict, replace

from .params import Params


# ---------------------------------------------------------------- 4.1 Bilan de liaison
def p_tx_dbm(p: Params) -> float:
    """Sens le plus défavorable : min(P_BTS, P_MS)."""
    return min(p.P_BTS_dBm, p.P_MS_dBm)


def mapl_db(p: Params) -> float:
    """MAPL = P_TX + G_ant - P_sens."""
    return p_tx_dbm(p) + p.G_ant - p.P_sens_dBm


def free_space_loss_db(d_km: float, f_mhz: float) -> float:
    """Friis : FSPL(dB) = 32.44 + 20·log10(d_km) + 20·log10(f_MHz)."""
    return 32.44 + 20 * math.log10(d_km) + 20 * math.log10(f_mhz)


def pl_ref_db(p: Params) -> float:
    """PL(d0) : valeur imposée (PL_d0_dB) ou espace libre à d0."""
    if p.PL_d0_dB is not None:
        return p.PL_d0_dB
    return free_space_loss_db(p.d0_km, p.f_port_MHz)


def path_loss_db(p: Params, d_km: float) -> float:
    """Log-distance : PL(d) = PL(d0) + 10·n·log10(d/d0)."""
    return pl_ref_db(p) + 10 * p.Pathloss_exp * math.log10(d_km / p.d0_km)


def cell_radius_km(p: Params) -> float:
    """R = d0 · 10^((MAPL - PL(d0)) / (10·n))  (résolution de PL(R) = MAPL)."""
    return p.d0_km * 10 ** ((mapl_db(p) - pl_ref_db(p)) / (10 * p.Pathloss_exp))


# ------------------------------------------------------------ 4.2 / 4.3 Réutilisation, SIR
def reuse_ratio(N: int) -> float:
    """D/R = √(3N)."""
    return math.sqrt(3 * N)


def reuse_distance_km(R_km: float, N: int) -> float:
    return R_km * reuse_ratio(N)


def sir_db(N: int, n: float) -> float:
    """SIR = (1/6)·(D/R)^n   (6 interféreurs du 1er anneau), en dB."""
    return 10 * math.log10((1 / 6) * reuse_ratio(N) ** n)


def sir_cours_db(N: int, n: float) -> float:
    """Variante du cours (diapo 31) : C/I = 1 / (K1·(q-1)^-n), K1 = 6, q = D/R.

    Plus pessimiste que la formule du sujet (1/6)·q^n car la distance de l'interféreur
    le plus proche est prise égale à D - R (bord de la cellule servie) et non D.
    Fournie en complément : le critère officiel du mini-projet reste sir_db().
    """
    return 10 * math.log10((1 / 6) * (reuse_ratio(N) - 1) ** n)


def min_pattern_for_sir(n: float, sir_min_db: float, max_N: int = 60) -> int | None:
    """Plus petit motif valide N atteignant SIR >= SIR_min (None si aucun)."""
    from .hexgrid import valid_patterns

    for N in valid_patterns(max_N):
        if sir_db(N, n) >= sir_min_db:
            return N
    return None


# ------------------------------------------------------------ 4.4 Canaux et capacité
def cell_area_km2(R_km: float) -> float:
    """Surface d'un hexagone de rayon R : (3√3/2)·R²."""
    return 3 * math.sqrt(3) / 2 * R_km ** 2


def radius_for_capacity_km(channels: float, dst_ab: float, t_act: float) -> float:
    """Rayon maximal pour que (surface·Dst·T_act) <= canaux disponibles."""
    if dst_ab <= 0:
        return math.inf
    return math.sqrt(channels / (3 * math.sqrt(3) / 2 * dst_ab * t_act))


@dataclass
class Result:
    N: int
    P_TX_dBm: float
    G_ant_dB: float
    MAPL_dB: float
    PL_d0_dB: float
    n: float
    R_km: float
    D_km: float
    D_sur_R: float
    SIR_dB: float
    SIR_min_dB: float
    SIR_ok: bool
    marge_SIR_dB: float
    SIR_cours_dB: float              # variante du cours : (1/6)·(D/R - 1)^n
    SIR_cours_ok: bool
    surface_km2: float
    abonnes_cellule: float
    actifs_cellule: float
    canaux_cellule_exact: float      # Nf / N
    canaux_cellule_min: int          # floor(Nf / N)
    canaux_cellule_max: int          # ceil si reste
    canaux_label: str
    capacite_ok: bool                # actifs <= canaux (cellule la moins dotée)
    R_capacite_km: float             # rayon max respectant la capacité
    sites_couverture: int            # zone / surface(R)
    sites_capacite: int              # zone / surface(R_capacité)
    sites_requis: int                # max des deux

    def to_dict(self) -> dict:
        return asdict(self)


def compute(p: Params, N: int | None = None) -> Result:
    """Calcule toutes les grandeurs pour le motif N (par défaut p.N)."""
    q = replace(p, N=N if N is not None else p.N).validate()
    R = cell_radius_km(q)
    D = reuse_distance_km(R, q.N)
    sir = sir_db(q.N, q.Pathloss_exp)
    surf = cell_area_km2(R)
    abo = surf * q.Dst_ab
    act = abo * q.T_act
    base, rem = divmod(q.Nf, q.N)
    cmax = base + (1 if rem else 0)
    label = f"{base}" if rem == 0 else f"{base}–{cmax}"
    R_cap = radius_for_capacity_km(base, q.Dst_ab, q.T_act)
    s_cov = math.ceil(q.zone_area_km2 / surf)
    s_cap = math.ceil(q.zone_area_km2 / cell_area_km2(R_cap)) if math.isfinite(R_cap) else 0
    return Result(
        N=q.N, P_TX_dBm=p_tx_dbm(q), G_ant_dB=q.G_ant, MAPL_dB=mapl_db(q),
        PL_d0_dB=pl_ref_db(q), n=q.Pathloss_exp, R_km=R, D_km=D, D_sur_R=reuse_ratio(q.N),
        SIR_dB=sir, SIR_min_dB=q.SIR_min_dB, SIR_ok=sir >= q.SIR_min_dB,
        marge_SIR_dB=sir - q.SIR_min_dB,
        SIR_cours_dB=sir_cours_db(q.N, q.Pathloss_exp),
        SIR_cours_ok=sir_cours_db(q.N, q.Pathloss_exp) >= q.SIR_min_dB, surface_km2=surf, abonnes_cellule=abo,
        actifs_cellule=act, canaux_cellule_exact=q.Nf / q.N, canaux_cellule_min=base,
        canaux_cellule_max=cmax, canaux_label=label, capacite_ok=act <= base,
        R_capacite_km=R_cap, sites_couverture=s_cov, sites_capacite=s_cap,
        sites_requis=max(s_cov, s_cap),
    )