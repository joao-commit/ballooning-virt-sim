"""Script de execução dos seis experimentos (3 cenários × 2 modos).

Gera:
- Dados brutos em CSV e JSON por cenário e modo (ballooning / baseline).
- summary.json por cenário com métricas agregadas.
- 5 gráficos por cenário (demanda não atendida, backing por VM, memória livre,
  memória recuperada pelo balão, operações realizadas).
"""

from __future__ import annotations

import csv
import json
import os
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.simulator import Simulator

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(BASE_DIR, "results")
SCENARIOS = ["basic", "dynamic", "overload"]
MODES = ["ballooning", "baseline"]


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def run_experiment(scenario_name: str, use_ballooning: bool) -> Dict[str, Any]:
    """Executa um cenário em um modo específico e retorna os dados completos."""
    sim = Simulator(os.path.join(BASE_DIR, "scenarios", f"{scenario_name}.json"))
    if use_ballooning:
        metrics = sim.run(use_ballooning=True)
    else:
        metrics = sim.run(use_ballooning=False)

    # Construir registros detalhados por ciclo
    cycle_records: List[Dict[str, Any]] = []
    for rec in metrics.cycle_records:
        cycle_data = {
            "cycle": rec["cycle"],
            "host_free_gb": rec["host_free_gb"],
            "total_backed_gb": rec["total_backed_gb"],
            "total_reclaimed_gb": rec["total_reclaimed_gb"],
            "total_demand_gb": rec["total_demand_gb"],
            "total_demand_met_gb": rec["total_demand_met_gb"],
            "total_unmet_gb": rec["total_unmet_gb"],
            "service_rate": rec["service_rate"],
            "inflation_ops": rec["inflation_ops"],
            "deflation_ops": rec["deflation_ops"],
            "allocation_ops": rec["allocation_ops"],
            "inflated_gb": rec["inflated_gb"],
            "deflated_gb": rec["deflated_gb"],
            "allocated_gb": rec["allocated_gb"],
            "per_vm": {},
        }
        for vm_id, data in rec["per_vm"].items():
            cycle_data["per_vm"][vm_id] = {
                "backed_gb": data["backed_gb"],
                "inflated_gb": data["inflated_gb"],
                "demand_gb": data["demand_gb"],
                "deficit_gb": data["deficit_gb"],
            }
        cycle_records.append(cycle_data)

    summary = metrics.summary()
    summary["mode"] = "ballooning" if use_ballooning else "baseline"
    summary["scenario"] = scenario_name

    return {
        "scenario": scenario_name,
        "mode": "ballooning" if use_ballooning else "baseline",
        "host": {
            "total_ram_gb": sim.total_ram_gb,
            "host_reservation_gb": sim.host_reservation_gb,
            "backing_max_gb": sim.total_ram_gb - sim.host_reservation_gb,
        },
        "vms_config": sim.vm_configs,
        "demand_schedule": sim.demand_schedule,
        "cycles": sim.cycles,
        "cycle_records": cycle_records,
        "summary": summary,
    }


def save_csv(data: Dict[str, Any], path: str) -> None:
    """Salva os registros de ciclo em CSV."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        # Cabeçalho
        header = [
            "cycle",
            "host_free_gb",
            "total_backed_gb",
            "total_reclaimed_gb",
            "total_demand_gb",
            "total_demand_met_gb",
            "total_unmet_gb",
            "service_rate",
            "inflation_ops",
            "deflation_ops",
            "allocation_ops",
            "inflated_gb",
            "deflated_gb",
            "allocated_gb",
        ]
        # Adicionar colunas por VM
        vm_ids = sorted(data["cycle_records"][0]["per_vm"].keys())
        for vm_id in vm_ids:
            header.extend(
                [f"{vm_id}_backed_gb", f"{vm_id}_inflated_gb",
                 f"{vm_id}_demand_gb", f"{vm_id}_deficit_gb"]
            )
        writer.writerow(header)

        for rec in data["cycle_records"]:
            row = [
                rec["cycle"],
                rec["host_free_gb"],
                rec["total_backed_gb"],
                rec["total_reclaimed_gb"],
                rec["total_demand_gb"],
                rec["total_demand_met_gb"],
                rec["total_unmet_gb"],
                rec["service_rate"],
                rec["inflation_ops"],
                rec["deflation_ops"],
                rec["allocation_ops"],
                rec["inflated_gb"],
                rec["deflated_gb"],
                rec["allocated_gb"],
            ]
            for vm_id in vm_ids:
                vm = rec["per_vm"][vm_id]
                row.extend(
                    [vm["backed_gb"], vm["inflated_gb"],
                     vm["demand_gb"], vm["deficit_gb"]]
                )
            writer.writerow(row)


def save_json(data: Dict[str, Any], path: str) -> None:
    """Salva os dados brutos em JSON."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _mode_block(summary: Dict[str, Any]) -> Dict[str, Any]:
    """Bloco de um modo (com ou sem ballooning) no summary comparativo."""
    return {
        "aggregate": {
            "total_cycles": summary["total_cycles"],
            "demand_total_gb": summary["total_demand_gb"],
            "demand_met_gb": summary["total_demand_met_gb"],
            "demand_unmet_gb": summary["total_demand_unmet_gb"],
            "weighted_service_rate": summary["weighted_service_rate"],
        },
        "last_cycle": summary["last_cycle"],
        "peak_unmet_gb": summary["peak_unmet_gb"],
        "total_inflation_ops": summary["total_inflation_ops"],
        "total_deflation_ops": summary["total_deflation_ops"],
        "total_allocation_ops": summary["total_allocation_ops"],
        "total_inflated_gb": summary["total_inflated_gb"],
        "total_deflated_gb": summary["total_deflated_gb"],
        "total_allocated_gb": summary["total_allocated_gb"],
        # Estoque atualmente inflado no balao ao final (GB). Separado do
        # volume historico recuperado (total_inflated_gb / total_deflated_gb).
        "balloon_inflated_gb_end": summary["last_cycle"]["total_reclaimed_gb"],
    }


def save_summary(data_w: Dict[str, Any], data_wo: Dict[str, Any], path: str) -> None:
    """Salva o summary comparativo por cenário.

    Padronizacao dos deltas (secao difference_ballooning_minus_baseline):
    a maioria das diferencas segue ballooning menos baseline. A excecao e
    deliberada e tem nome proprio:
    - demand_unmet_reduction_gb = baseline - ballooning (positivo indica
      reducao da demanda nao atendida graças ao ballooning);
    - service_rate_delta_pp = ballooning - baseline (variacao na taxa de
      atendimento, em pontos percentuais).
    Nenhuma metrica com sentido de subtracao diferente compartilha um nome
    que sugira a mesma subtracao.
    """
    sw = data_w["summary"]
    swo = data_wo["summary"]

    # Sentido padronizado: ballooning menos baseline.
    demand_unmet_reduction_gb = (
        swo["total_demand_unmet_gb"] - sw["total_demand_unmet_gb"]
    )
    service_rate_delta_pp = (
        sw["weighted_service_rate"] - swo["weighted_service_rate"]
    ) * 100.0
    inflation_ops_diff = sw["total_inflation_ops"] - swo["total_inflation_ops"]
    deflation_ops_diff = sw["total_deflation_ops"] - swo["total_deflation_ops"]
    allocation_ops_diff = sw["total_allocation_ops"] - swo["total_allocation_ops"]
    total_inflated_gb_diff = sw["total_inflated_gb"] - swo["total_inflated_gb"]
    total_deflated_gb_diff = sw["total_deflated_gb"] - swo["total_deflated_gb"]
    total_allocated_gb_diff = sw["total_allocated_gb"] - swo["total_allocated_gb"]

    summary = {
        "scenario": data_w["scenario"],
        "host": data_w["host"],
        # Demanda total agregada de todos os ciclos. Ambos os modos
        # executam o mesmo cronograma de demanda, portanto o valor e o
        # mesmo em ambos e nunca sai nulo.
        "demand_total_gb": sw["total_demand_gb"],
        "ballooning": _mode_block(sw),
        "baseline": _mode_block(swo),
        "difference_ballooning_minus_baseline": {
            # Reducao da demanda nao atendida: baseline menos ballooning.
            # Positivo significa que o ballooning reduziu a nao atendida.
            "demand_unmet_reduction_gb": demand_unmet_reduction_gb,
            # Variacao da taxa de atendimento: ballooning menos baseline.
            "service_rate_delta_pp": service_rate_delta_pp,
            # Demais diferencas: ballooning menos baseline.
            "inflation_ops_diff": inflation_ops_diff,
            "deflation_ops_diff": deflation_ops_diff,
            "allocation_ops_diff": allocation_ops_diff,
            "total_inflated_gb_diff": total_inflated_gb_diff,
            "total_deflated_gb_diff": total_deflated_gb_diff,
            "total_allocated_gb_diff": total_allocated_gb_diff,
        },
    }

    with open(path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)


def plot_unmet_demand(
    scenario_name: str, data_w: Dict[str, Any], data_wo: Dict[str, Any], out_dir: str
) -> None:
    """Gráfico 1: Demanda não atendida por ciclo (com vs sem ballooning)."""
    cycles_w = [r["cycle"] for r in data_w["cycle_records"]]
    unmet_w = [r["total_unmet_gb"] for r in data_w["cycle_records"]]
    cycles_wo = [r["cycle"] for r in data_wo["cycle_records"]]
    unmet_wo = [r["total_unmet_gb"] for r in data_wo["cycle_records"]]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(cycles_w, unmet_w, marker="o", linewidth=2, label="Com Ballooning")
    ax.plot(cycles_wo, unmet_wo, marker="s", linewidth=2, label="Sem Ballooning (Baseline)")
    ax.set_xlabel("Ciclo")
    ax.set_ylabel("Demanda não atendida (GB)")
    ax.set_title(f"{scenario_name} - Demanda Não Atendida por Ciclo")
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_xticks(cycles_w)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "01_unmet_demand.png"), dpi=150)
    plt.close(fig)


def plot_backing_by_vm(
    scenario_name: str, data_w: Dict[str, Any], data_wo: Dict[str, Any], out_dir: str
) -> None:
    """Gráfico 2: Evolução do backing por VM (com vs sem ballooning)."""
    vm_ids = sorted(data_w["cycle_records"][0]["per_vm"].keys())

    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    fig.suptitle(f"{scenario_name} - Evolução do Backing Físico por VM", fontsize=14)

    # Com ballooning
    ax = axes[0]
    for vm_id in vm_ids:
        values = [r["per_vm"][vm_id]["backed_gb"] for r in data_w["cycle_records"]]
        ax.plot(
            [r["cycle"] for r in data_w["cycle_records"]],
            values,
            marker="o",
            linewidth=2,
            label=vm_id,
        )
    ax.set_xlabel("Ciclo")
    ax.set_ylabel("Backing (GB)")
    ax.set_title("Com Ballooning")
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_xticks([r["cycle"] for r in data_w["cycle_records"]])

    # Sem ballooning
    ax = axes[1]
    for vm_id in vm_ids:
        values = [r["per_vm"][vm_id]["backed_gb"] for r in data_wo["cycle_records"]]
        ax.plot(
            [r["cycle"] for r in data_wo["cycle_records"]],
            values,
            marker="s",
            linewidth=2,
            label=vm_id,
        )
    ax.set_xlabel("Ciclo")
    ax.set_ylabel("Backing (GB)")
    ax.set_title("Sem Ballooning (Baseline)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_xticks([r["cycle"] for r in data_wo["cycle_records"]])

    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "02_backing_by_vm.png"), dpi=150)
    plt.close(fig)


def plot_host_free_memory(
    scenario_name: str, data_w: Dict[str, Any], data_wo: Dict[str, Any], out_dir: str
) -> None:
    """Gráfico 3: Memória livre do host por ciclo (com vs sem ballooning)."""
    cycles_w = [r["cycle"] for r in data_w["cycle_records"]]
    free_w = [r["host_free_gb"] for r in data_w["cycle_records"]]
    cycles_wo = [r["cycle"] for r in data_wo["cycle_records"]]
    free_wo = [r["host_free_gb"] for r in data_wo["cycle_records"]]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(cycles_w, free_w, marker="o", linewidth=2, label="Com Ballooning")
    ax.plot(cycles_wo, free_wo, marker="s", linewidth=2, label="Sem Ballooning (Baseline)")
    ax.set_xlabel("Ciclo")
    ax.set_ylabel("Memória Livre do Host (GB)")
    ax.set_title(f"{scenario_name} - Memória Livre do Host por Ciclo")
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_xticks(cycles_w)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "03_host_free_memory.png"), dpi=150)
    plt.close(fig)


def plot_balloon_reclaimed(
    scenario_name: str, data_w: Dict[str, Any], out_dir: str
) -> None:
    """Gráfico 4: Memória recuperada pelo balão por VM (apenas modo ballooning)."""
    vm_ids = sorted(data_w["cycle_records"][0]["per_vm"].keys())

    fig, ax = plt.subplots(figsize=(8, 5))
    for vm_id in vm_ids:
        values = [r["per_vm"][vm_id]["inflated_gb"] for r in data_w["cycle_records"]]
        ax.plot(
            [r["cycle"] for r in data_w["cycle_records"]],
            values,
            marker="o",
            linewidth=2,
            label=vm_id,
        )
    ax.set_xlabel("Ciclo")
    ax.set_ylabel("Memória Recuperada pelo Balão (GB)")
    ax.set_title(f"{scenario_name} - Memória Recuperada pelo Balão por VM")
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_xticks([r["cycle"] for r in data_w["cycle_records"]])
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "04_balloon_reclaimed.png"), dpi=150)
    plt.close(fig)


def plot_operations(
    scenario_name: str, data_w: Dict[str, Any], out_dir: str
) -> None:
    """Gráfico 5: Operações realizadas por ciclo (balonamento)."""
    cycles = [r["cycle"] for r in data_w["cycle_records"]]
    inflations = [r["inflation_ops"] for r in data_w["cycle_records"]]
    deflations = [r["deflation_ops"] for r in data_w["cycle_records"]]
    allocations = [r["allocation_ops"] for r in data_w["cycle_records"]]

    x = range(len(cycles))
    width = 0.25

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(
        [i - width for i in x],
        inflations,
        width,
        label="Inflações",
        color="#2ecc71",
        alpha=0.8,
    )
    ax.bar(x, deflations, width, label="Deflações", color="#e74c3c", alpha=0.8)
    ax.bar(
        [i + width for i in x],
        allocations,
        width,
        label="Alocações de Backing",
        color="#3498db",
        alpha=0.8,
    )

    ax.set_xlabel("Ciclo")
    ax.set_ylabel("Quantidade de Operações")
    ax.set_title(f"{scenario_name} - Operações de Ballooning por Ciclo")
    ax.set_xticks(list(x))
    ax.set_xticklabels([str(c) for c in cycles])
    ax.legend()
    ax.grid(True, alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "05_operations.png"), dpi=150)
    plt.close(fig)


def main() -> None:
    """Executa os seis experimentos e gera todos os resultados."""
    ensure_dir(RESULTS_DIR)

    # Estrutura de diretórios
    for scenario in SCENARIOS:
        ensure_dir(os.path.join(RESULTS_DIR, scenario))
        ensure_dir(os.path.join(RESULTS_DIR, "plots", scenario))

    all_data: Dict[str, Dict[str, Dict[str, Any]]] = {}

    for scenario in SCENARIOS:
        all_data[scenario] = {}
        for mode in MODES:
            print(f"\n=== Executando: {scenario} / {mode} ===")
            data = run_experiment(scenario, use_ballooning=(mode == "ballooning"))
            all_data[scenario][mode] = data

            scenario_dir = os.path.join(RESULTS_DIR, scenario)
            mode_file = "ballooning" if mode == "ballooning" else "baseline"

            # Salvar CSV
            csv_path = os.path.join(scenario_dir, f"{mode_file}.csv")
            save_csv(data, csv_path)
            print(f"  CSV salvo: {csv_path}")

            # Salvar JSON
            json_path = os.path.join(scenario_dir, f"{mode_file}.json")
            save_json(data, json_path)
            print(f"  JSON salvo: {json_path}")

        # Gerar summary comparativo
        summary_path = os.path.join(RESULTS_DIR, scenario, "summary.json")
        save_summary(all_data[scenario]["ballooning"], all_data[scenario]["baseline"], summary_path)
        print(f"  Summary salvo: {summary_path}")

        # Gerar gráficos
        plots_dir = os.path.join(RESULTS_DIR, "plots", scenario)
        data_w = all_data[scenario]["ballooning"]
        data_wo = all_data[scenario]["baseline"]

        plot_unmet_demand(scenario, data_w, data_wo, plots_dir)
        plot_backing_by_vm(scenario, data_w, data_wo, plots_dir)
        plot_host_free_memory(scenario, data_w, data_wo, plots_dir)
        plot_balloon_reclaimed(scenario, data_w, plots_dir)
        plot_operations(scenario, data_w, plots_dir)
        print(f"  Gráficos salvos em: {plots_dir}")

    print("\n=== Todos os experimentos concluídos ===")


if __name__ == "__main__":
    main()
