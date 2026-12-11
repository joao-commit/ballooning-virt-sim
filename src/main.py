"""Ponto de entrada do simulador de memory ballooning.

Execucao:
    python -m src.main --scenario basic
    python -m src.main --scenario dynamic
    python -m src.main --scenario overload

As mensagens do terminal sao apresentadas em portugues. Os graficos
estaticos sao salvos em results/.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, List

from src.metrics import MetricsCollector
from src.simulator import Simulator


GB = "GB"


def format_table(
    headers: List[str], rows: List[List[str]]
) -> str:
    """Formata dados em uma tabela de texto alinhada.

    Args:
        headers: Cabecalhos das colunas.
        rows: Linhas de dados (cada celula como string).

    Returns:
        String com a tabela formatada.
    """
    n_cols = len(headers)
    col_widths: List[int] = []
    for i in range(n_cols):
        width = len(headers[i])
        for row in rows:
            if i < len(row):
                width = max(width, len(row[i]))
        col_widths.append(width)

    def fmt_row(row: List[str]) -> str:
        padded = [
            row[i].ljust(col_widths[i]) if i < len(row) else "".ljust(col_widths[i])
            for i in range(n_cols)
        ]
        return " | ".join(padded)

    separator = "-+-".join("-" * w for w in col_widths)
    lines = [fmt_row(headers), separator]
    for row in rows:
        lines.append(fmt_row(row))
    return "\n".join(lines)


def print_header(title: str) -> None:
    """Imprime um cabeçalho de secao no terminal."""
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def _generate_charts(
    scenario_name: str,
    with_b: MetricsCollector,
    without_b: MetricsCollector,
) -> None:
    """Gera graficos estaticos em results/ usando Matplotlib."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    results_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results"
    )
    os.makedirs(results_dir, exist_ok=True)

    data = with_b.to_dataframe_dict()
    cycles = data["cycle"]

    # Grafico 1: Comparacao da demanda nao atendida.
    fig, ax = plt.subplots(figsize=(8, 5))
    unmet_w = data["unmet_gb"]
    unmet_wo = [r["total_unmet_gb"] for r in without_b.cycle_records]
    ax.plot(cycles, unmet_w, marker="o", label="Com Ballooning")
    ax.plot(cycles, unmet_wo, marker="s", label="Sem Ballooning")
    ax.set_xlabel("Ciclo")
    ax.set_ylabel("Demanda nao atendida (GB)")
    ax.set_title(f"{scenario_name} - Demanda Nao Atendida por Ciclo")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(results_dir, f"{scenario_name}_unmet_demand.png"))
    plt.close(fig)

    # Grafico 2: Evolucao do backing fisico por VM.
    fig, ax = plt.subplots(figsize=(8, 5))
    for vm_id, values in data["backed_by_vm"].items():
        ax.plot(cycles, values, marker="o", label=vm_id)
    ax.set_xlabel("Ciclo")
    ax.set_ylabel("Backing fisico (GB)")
    ax.set_title(f"{scenario_name} - Evolucao do Backing Fisico por VM")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(
        os.path.join(results_dir, f"{scenario_name}_backing_evolution.png")
    )
    plt.close(fig)

    # Grafico 3: Evolucao do balao atualmente inflado por VM (L atual).
    # Mostra o estado do balao em cada ciclo, nao o total historico acumulado.
    fig, ax = plt.subplots(figsize=(8, 5))
    for vm_id, values in data["reclaimed_by_vm"].items():
        ax.plot(
            cycles,
            values,
            marker="o",
            label=f"{vm_id} - balao atualmente inflado (GB)",
        )
    ax.set_xlabel("Ciclo")
    ax.set_ylabel("Balcao atualmente inflado (GB)")
    ax.set_title(f"{scenario_name} - Balcao Atualmente Inflado por VM")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(
        os.path.join(results_dir, f"{scenario_name}_balloon_reclaimed.png")
    )
    plt.close(fig)


def run_scenario(scenario_name: str) -> None:
    """Executa um cenario e exibe a interface de terminal."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    scenario_path = os.path.join(base_dir, "scenarios", f"{scenario_name}.json")

    if not os.path.exists(scenario_path):
        print(f"Erro: cenario nao encontrado: {scenario_path}")
        sys.exit(1)

    sim = Simulator(scenario_path)
    with_b, without_b = sim.run_comparison()

    # ---- Cabecalho do cenario ----
    print_header(f"Cenario: {sim.name}")
    print(f"Descricao: {sim.scenario.get('description', '-')}")
    print(f"Ciclos: {sim.cycles}")
    print(f"Arquivo: {scenario_path}")

    # ---- Configuracao fisica ----
    print_header("Configuracao Fisica do Host")
    phys_rows = [
        ["RAM fisica total", f"{sim.total_ram_gb:.2f} {GB}"],
        ["Reserva do host", f"{sim.host_reservation_gb:.2f} {GB}"],
        [
            "Disponivel para VMs",
            f"{sim.total_ram_gb - sim.host_reservation_gb:.2f} {GB}",
        ],
    ]
    print(format_table(["Item", "Valor"], phys_rows))

    # ---- Estado inicial das VMs ----
    print_header("Estado Inicial das VMs (Ciclo 1)")
    initial = without_b.cycle_records[0] if without_b.cycle_records else {}
    vm_rows: List[List[str]] = []
    for vm_id, data in initial.get("per_vm", {}).items():
        vm_rows.append(
            [
                vm_id,
                f"{data['backed_gb']:.2f}",
                f"{data['demand_gb']:.2f}",
                f"{data['deficit_gb']:.2f}",
            ]
        )
    if vm_rows:
        print(
            format_table(
                ["VM", "Backing (GB)", "Demanda (GB)", "Deficit (GB)"],
                vm_rows,
            )
        )
    else:
        print("(nenhuma VM registrada)")

    # ---- Evolucao dos ciclos (com ballooning) ----
    print_header("Evolucao dos Ciclos (Com Memory Ballooning)")
    cycle_rows: List[List[str]] = []
    for rec in with_b.cycle_records:
        cycle_rows.append(
            [
                str(rec["cycle"]),
                f"{rec['host_free_gb']:.2f}",
                f"{rec['total_backed_gb']:.2f}",
                f"{rec['total_reclaimed_gb']:.2f}",
                f"{rec['total_demand_gb']:.2f}",
                f"{rec['total_demand_met_gb']:.2f}",
                f"{rec['total_unmet_gb']:.2f}",
                f"{rec['service_rate'] * 100:.1f}%",
                str(rec["inflation_ops"]),
                str(rec["deflation_ops"]),
                str(rec["allocation_ops"]),
            ]
        )
    print(
        format_table(
            [
                "Ciclo",
                "Livre Host (GB)",
                "Backing Total (GB)",
                "Reclamado (GB)",
                "Demanda Total (GB)",
                "Demanda Atendida (GB)",
                "Nao Atendida (GB)",
                "Taxa Atendimento",
                "Inflacoes",
                "Deflacoes",
                "Alocacoes",
            ],
            cycle_rows,
        )
    )

    # ---- Operacoes realizadas pelo hipervisor ----
    print_header("Operacoes Realizadas pelo Hipervisor (Com Memory Ballooning)")
    for rec in with_b.cycle_records:
        infl = rec["inflation_ops"]
        defl = rec["deflation_ops"]
        aloc = rec["allocation_ops"]
        if infl > 0 or defl > 0 or aloc > 0:
            partes = []
            if infl > 0:
                partes.append(f"{infl} inflacao(oes)")
            if defl > 0:
                partes.append(f"{defl} deflacao(oes)")
            if aloc > 0:
                partes.append(f"{aloc} alocacao(oes) de backing")
            print(f"Ciclo {rec['cycle']}: " + ", ".join(partes))
            for op in rec.get("operations", []):
                if op.startswith("DEFLATE"):
                    print(f"  {op}")
        else:
            print(f"Ciclo {rec['cycle']}: sem operacoes de ballooning")

    # ---- Estado final ----
    print_header("Estado Final das VMs (Com Memory Ballooning)")
    final = with_b.cycle_records[-1] if with_b.cycle_records else {}
    final_rows: List[List[str]] = []
    for vm_id, data in final.get("per_vm", {}).items():
        final_rows.append(
            [
                vm_id,
                f"{data['backed_gb']:.2f}",
                f"{data['demand_gb']:.2f}",
                f"{data['inflated_gb']:.2f}",
                f"{data['deficit_gb']:.2f}",
            ]
        )
    if final_rows:
        print(
            format_table(
                [
                    "VM",
                    "Backing Final (GB)",
                    "Demanda Final (GB)",
                    "Recuperado (GB)",
                    "Deficit Final (GB)",
                ],
                final_rows,
            )
        )

    # ---- Comparacao entre modos ----
    print_header("Comparacao: Com vs Sem Memory Ballooning")
    w_summary = with_b.summary()
    wo_summary = without_b.summary()
    comp_rows = [
        [
            "Demanda nao atendida final (GB)",
            f"{w_summary.get('final_total_unmet_gb', 0):.2f}",
            f"{wo_summary.get('final_total_unmet_gb', 0):.2f}",
        ],
        [
            "Taxa de atendimento final",
            f"{w_summary.get('final_service_rate', 0) * 100:.1f}%",
            f"{wo_summary.get('final_service_rate', 0) * 100:.1f}%",
        ],
        [
            "Memoria recuperada total (GB)",
            f"{w_summary.get('final_total_reclaimed_gb', 0):.2f}",
            "0.00",
        ],
        [
            "Operacoes de inflacao",
            str(w_summary.get("total_inflation_ops", 0)),
            "0",
        ],
        [
            "Operacoes de alocacao de backing",
            str(w_summary.get("total_allocation_ops", 0)),
            "0",
        ],
        [
            "Operacoes de deflacao (balao proprio)",
            str(w_summary.get("total_deflation_ops", 0)),
            "0",
        ],
        [
            "Pico de demanda nao atendida (GB)",
            f"{w_summary.get('peak_unmet_gb', 0):.2f}",
            f"{wo_summary.get('peak_unmet_gb', 0):.2f}",
        ],
    ]
    print(
        format_table(
            ["Metrica", "Com Ballooning", "Sem Ballooning"],
            comp_rows,
        )
    )

    # ---- Graficos ----
    _generate_charts(sim.name, with_b, without_b)
    print(f"\nGraficos salvos em: results/")


def main() -> None:
    """Funcao principal. Processa argumentos e executa o cenario."""
    parser = argparse.ArgumentParser(
        description="Simulador de Memory Ballooning"
    )
    parser.add_argument(
        "--scenario",
        required=True,
        choices=["basic", "dynamic", "overload"],
        help="Nome do cenario a executar (basic, dynamic ou overload)",
    )
    args = parser.parse_args()
    run_scenario(args.scenario)


if __name__ == "__main__":
    main()
