"""Testes de integracao dos experimentos e do summary.json.

Verificacoes:
- demand_total_gb nunca e nulo nos summaries gerados.
- Os agregados do summary correspondem às somas das colunas dos CSVs.
- Os sinais dos deltas seguem a convencao documentada:
    * demand_unmet_reduction_gb = baseline - ballooning
      (positivo indica reducao da demanda nao atendida);
    * service_rate_delta_pp = ballooning - baseline;
    * operacoes e volumes: ballooning - baseline.
- O estoque atualmente inflado no balao ao final fica separado do volume
  historico recuperado (volumes acumulados de inflacao/deflacao).
"""

from __future__ import annotations

import csv
import json
import os

import pytest

from run_experiments import SCENARIOS, run_experiment, save_csv, save_summary


def _run_both(scenario_name: str, tmp_dir: str):
    """Executa um cenario nos dois modos e salva saidas em tmp_dir.

    Retorna (dados_com_ballooning, dados_sem_ballooning, summary_carregado).
    """
    data_w = run_experiment(scenario_name, use_ballooning=True)
    data_wo = run_experiment(scenario_name, use_ballooning=False)

    scenario_dir = os.path.join(tmp_dir, scenario_name)
    os.makedirs(scenario_dir, exist_ok=True)
    save_csv(data_w, os.path.join(scenario_dir, "ballooning.csv"))
    save_csv(data_wo, os.path.join(scenario_dir, "baseline.csv"))
    save_summary(data_w, data_wo, os.path.join(scenario_dir, "summary.json"))

    with open(os.path.join(scenario_dir, "summary.json"), encoding="utf-8") as f:
        summary = json.load(f)
    return data_w, data_wo, summary


def _read_csv_rows(path: str):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------------------
# demand_total_gb nunca e nulo
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("scenario", SCENARIOS)
def test_demand_total_gb_never_null(scenario, tmp_path):
    _, _, summary = _run_both(scenario, tmp_path)

    assert summary["demand_total_gb"] is not None
    assert summary["demand_total_gb"] > 0
    # Ambos os modos executam o mesmo cronograma de demanda.
    assert summary["ballooning"]["aggregate"]["demand_total_gb"] == (
        summary["demand_total_gb"]
    )
    assert summary["baseline"]["aggregate"]["demand_total_gb"] == (
        summary["demand_total_gb"]
    )


# ---------------------------------------------------------------------------
# Agregados correspondem às somas dos CSVs
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("scenario", SCENARIOS)
def test_summary_aggregates_match_csv_sums(scenario, tmp_path):
    _, _, summary = _run_both(scenario, tmp_path)
    scenario_dir = os.path.join(tmp_path, scenario)

    for mode in ("ballooning", "baseline"):
        rows = _read_csv_rows(os.path.join(scenario_dir, f"{mode}.csv"))
        block = summary[mode]["aggregate"]

        demand_sum = sum(float(r["total_demand_gb"]) for r in rows)
        met_sum = sum(float(r["total_demand_met_gb"]) for r in rows)
        unmet_sum = sum(float(r["total_unmet_gb"]) for r in rows)
        inflated_sum = sum(float(r["inflated_gb"]) for r in rows)
        deflated_sum = sum(float(r["deflated_gb"]) for r in rows)
        allocated_sum = sum(float(r["allocated_gb"]) for r in rows)

        assert block["demand_total_gb"] == pytest.approx(demand_sum)
        assert block["demand_met_gb"] == pytest.approx(met_sum)
        assert block["demand_unmet_gb"] == pytest.approx(unmet_sum)

        expected_rate = met_sum / demand_sum if demand_sum > 0 else 1.0
        assert block["weighted_service_rate"] == pytest.approx(expected_rate)

        # Volumes acumulados coincidem com a soma dos volumes por ciclo.
        assert summary[mode]["total_inflated_gb"] == pytest.approx(inflated_sum)
        assert summary[mode]["total_deflated_gb"] == pytest.approx(deflated_sum)
        assert summary[mode]["total_allocated_gb"] == pytest.approx(allocated_sum)

    # A demanda agregada e identica nos dois modos (mesmo cronograma).
    assert summary["ballooning"]["aggregate"]["demand_total_gb"] == pytest.approx(
        summary["baseline"]["aggregate"]["demand_total_gb"]
    )


# ---------------------------------------------------------------------------
# Sinais dos deltas seguem a convencao documentada
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("scenario", SCENARIOS)
def test_delta_signs_follow_documented_convention(scenario, tmp_path):
    _, _, summary = _run_both(scenario, tmp_path)
    diff = summary["difference_ballooning_minus_baseline"]
    blk_w = summary["ballooning"]
    blk_wo = summary["baseline"]
    agg_w = blk_w["aggregate"]
    agg_wo = blk_wo["aggregate"]

    # Reducao da demanda nao atendida: baseline menos ballooning.
    # Positivo significa que o ballooning reduziu a nao atendida.
    expected_reduction = (
        agg_wo["demand_unmet_gb"] - agg_w["demand_unmet_gb"]
    )
    assert diff["demand_unmet_reduction_gb"] == pytest.approx(expected_reduction)

    # Variacao da taxa de atendimento: ballooning menos baseline.
    # Expressa em pontos percentuais (fracao * 100).
    expected_rate_delta = (
        agg_w["weighted_service_rate"] - agg_wo["weighted_service_rate"]
    ) * 100.0
    assert diff["service_rate_delta_pp"] == pytest.approx(expected_rate_delta)

    # Contagens e volumes: ballooning menos baseline.
    assert diff["inflation_ops_diff"] == (
        blk_w["total_inflation_ops"] - blk_wo["total_inflation_ops"]
    )
    assert diff["deflation_ops_diff"] == (
        blk_w["total_deflation_ops"] - blk_wo["total_deflation_ops"]
    )
    assert diff["allocation_ops_diff"] == (
        blk_w["total_allocation_ops"] - blk_wo["total_allocation_ops"]
    )
    assert diff["total_inflated_gb_diff"] == pytest.approx(
        blk_w["total_inflated_gb"] - blk_wo["total_inflated_gb"]
    )
    assert diff["total_deflated_gb_diff"] == pytest.approx(
        blk_w["total_deflated_gb"] - blk_wo["total_deflated_gb"]
    )
    assert diff["total_allocated_gb_diff"] == pytest.approx(
        blk_w["total_allocated_gb"] - blk_wo["total_allocated_gb"]
    )


# ---------------------------------------------------------------------------
# Estoque atual do balao separado do volume historico recuperado
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("scenario", SCENARIOS)
def test_balloon_stock_end_separated_from_cumulative_volumes(scenario, tmp_path):
    _, _, summary = _run_both(scenario, tmp_path)
    ballooning = summary["ballooning"]

    # O estoque atualmente inflado ao final vem do ultimo ciclo e eh
    # separado do volume historico recuperado (volumes acumulados).
    assert ballooning["balloon_inflated_gb_end"] == (
        ballooning["last_cycle"]["total_reclaimed_gb"]
    )
    assert ballooning["balloon_inflated_gb_end"] == pytest.approx(
        ballooning["total_inflated_gb"] - ballooning["total_deflated_gb"]
    )
