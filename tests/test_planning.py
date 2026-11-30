import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from back_end.allocation import allocate_channels, min_intra_group_spacing
from back_end.analysis import diagnose_sir, diagnostic_lines
from back_end.hexgrid import build_grid, min_cochannel_distance, is_valid_N, group_index
from back_end.params import Params
from back_end.radio import compute, mapl_db, sir_db, cell_area_km2


def test_link_budget_example():
    p = Params()
    assert p.P_MS_dBm == 23 and mapl_db(p) == pytest.approx(125.0)
    r = compute(p)
    assert r.PL_d0_dB == pytest.approx(91.52, abs=0.01)
    assert r.R_km == pytest.approx(9.0455, abs=1e-3)


def test_pathloss_at_R_equals_mapl():
    from back_end.radio import path_loss_db
    p = Params()
    r = compute(p)
    assert path_loss_db(p, r.R_km) == pytest.approx(r.MAPL_dB)


@pytest.mark.parametrize("N,expected", [(3, 8.92), (7, 15.36), (9, 17.27)])
def test_sir_values(N, expected):
    assert sir_db(N, 3.5) == pytest.approx(expected, abs=0.01)


def test_sir_criterion_17db():
    assert not compute(Params(), 3).SIR_ok
    assert not compute(Params(), 7).SIR_ok
    assert compute(Params(), 9).SIR_ok


def test_sir_variante_cours():
    from back_end.radio import sir_cours_db
    q = math.sqrt(27)
    assert sir_cours_db(9, 3.5) == pytest.approx(10 * math.log10((q - 1) ** 3.5 / 6))
    assert sir_cours_db(9, 3.5) < sir_db(9, 3.5)
    assert compute(Params(), 9).SIR_cours_dB == pytest.approx(sir_cours_db(9, 3.5))


def test_area_and_subscribers():
    r = compute(Params())
    assert r.surface_km2 == pytest.approx(cell_area_km2(r.R_km))
    assert r.abonnes_cellule == pytest.approx(r.surface_km2 * 20)
    assert r.actifs_cellule == pytest.approx(r.abonnes_cellule * 0.1)


def test_valid_patterns():
    assert [n for n in range(1, 14) if is_valid_N(n)] == [1, 3, 4, 7, 9, 12, 13]


@pytest.mark.parametrize("N", [3, 4, 7, 9, 12, 13])
def test_cochannel_distance_matches_D(N):
    R = 2.0
    cells = build_grid(12, 12, N, R)
    assert {c.group for c in cells} == set(range(N))
    assert min_cochannel_distance(cells) == pytest.approx(R * math.sqrt(3 * N))


@pytest.mark.parametrize("strategy", ["contigue", "entrelacee"])
@pytest.mark.parametrize("Nf,N", [(124, 3), (124, 7), (124, 9), (100, 7)])
def test_allocation_complete_and_balanced(Nf, N, strategy):
    groups = allocate_channels(Nf, N, strategy)
    flat = sorted(c for g in groups for c in g)
    assert flat == list(range(1, Nf + 1))            # aucun canal perdu ni dupliqué
    sizes = [len(g) for g in groups]
    assert max(sizes) - min(sizes) <= 1              # répartition équilibrée
    assert sizes == sorted(sizes, reverse=True)      # le reste va aux premiers groupes


def test_interleaved_spreads_adjacent_channels():
    assert min_intra_group_spacing(allocate_channels(124, 7, "contigue")) == 1
    assert min_intra_group_spacing(allocate_channels(124, 7, "entrelacee")) == 7


def test_diagnose_sir_failure_suggests_n9():
    d = diagnose_sir(Params(), 7)
    assert not d["ok"] and d["N_min"] == 9
    assert d["n_requis"] == pytest.approx(3.75, abs=0.01)
    assert d["environnements_suffisants"] == []
    assert any("Réduire R" in l for l in diagnostic_lines(d))


def test_diagnose_sir_ok():
    d = diagnose_sir(Params(), 9)
    assert d["ok"] and "respecté" in diagnostic_lines(d)[0]


def test_report_includes_n4(tmp_path):
    from front_end.report import full_report
    info = full_report(Params(), tmp_path)
    assert [r.N for r in info["results"]] == [3, 7, 9]
    assert [r.N for r in info["results_all"]] == [3, 4, 7, 9]
    assert (tmp_path / "plan_cellulaire_N4.png").exists()
    assert (tmp_path / "diagnostic_sir.txt").exists()


def test_streamlit_app_runs_without_error():
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    at = AppTest.from_file(os.path.join(root, "front_end", "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    assert len(at.metric) == 6
    at.selectbox(key="N").select(9).run()
    assert not at.exception