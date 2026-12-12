"""Simulador de ciclos de memory ballooning.

Orquestra a simulacao ciclo a ciclo, executando os modos com e sem
Memory Ballooning para comparacao de resultados.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Tuple

from .hypervisor import Hypervisor
from .metrics import MetricsCollector
from .virtual_machine import VirtualMachine


class Simulator:
    """Executa a simulacao de memory ballooning ciclo a ciclo.

    Atributos:
        scenario: Dicionario carregado do arquivo JSON do cenario.
        name: Nome do cenario.
        cycles: Numero de ciclos da simulacao.
        total_ram_gb: RAM fisica total do host (GB).
        host_reservation_gb: Reserva de memoria do host (GB).
        vm_configs: Lista de configuracoes das VMs.
        demand_schedule: Cronograma de demanda por VM e ciclo.
    """

    def __init__(self, scenario_path: str) -> None:
        """Carrega o cenario a partir de um arquivo JSON.

        Args:
            scenario_path: Caminho para o arquivo JSON do cenario.

        Raises:
            FileNotFoundError: Se o arquivo nao existir.
            json.JSONDecodeError: Se o JSON for invalido.
            KeyError: Se campos obrigatorios estiverem ausentes.
        """
        if not os.path.exists(scenario_path):
            raise FileNotFoundError(f"Cenario nao encontrado: {scenario_path}")

        with open(scenario_path, "r", encoding="utf-8") as f:
            self.scenario: Dict[str, Any] = json.load(f)

        self.name: str = self.scenario.get("nome", "cenario")

        # Numero de ciclos definido pela lista de ciclos do cenario oficial.
        ciclos_raw: List[Dict[str, Any]] = self.scenario.get("ciclos", [])
        self.cycles: int = len(ciclos_raw)

        host_cfg = self.scenario.get("host", {})
        self.total_ram_gb: float = float(host_cfg["ram_total_gb"])
        self.host_reservation_gb: float = float(
            host_cfg.get("reserva_host_gb", 0.0)
        )

        # VMs do cenario oficial: chaves configurada_gb / respaldada_inicial_gb /
        # demanda_inicial_gb. Nao ha name nem min_memory_gb no JSON oficial;
        # usamos o id como nome e minimo 0.0 (modelagem adota minimo 0).
        self.vm_configs: List[Dict[str, Any]] = []
        for cfg in self.scenario.get("vms_iniciais", []):
            self.vm_configs.append(
                {
                    "id": cfg["id"],
                    "name": cfg["id"],
                    "configured_memory_gb": float(cfg["configurada_gb"]),
                    "min_memory_gb": float(cfg.get("min_memory_gb", 0.0)),
                    "initial_backed_gb": float(cfg["respaldada_inicial_gb"]),
                }
            )

        # Cronograma de demanda por VM e ciclo, extraido da lista de ciclos.
        self.demand_schedule: Dict[str, List[float]] = {}
        for ciclo in ciclos_raw:
            demandas = ciclo.get("demandas_gb", {})
            for vid, valor in demandas.items():
                self.demand_schedule.setdefault(vid, []).append(float(valor))

    def _build_vms(self) -> List[VirtualMachine]:
        """Construi a lista de VMs a partir da configuracao do cenario."""
        vms: List[VirtualMachine] = []
        for cfg in self.vm_configs:
            vm = VirtualMachine(
                vm_id=cfg["id"],
                name=cfg["name"],
                configured_memory_gb=float(cfg["configured_memory_gb"]),
                min_memory_gb=float(cfg.get("min_memory_gb", 0.0)),
                initial_backed_gb=float(cfg["initial_backed_gb"]),
            )
            vms.append(vm)
        return vms

    def _apply_demand(self, vms: List[VirtualMachine], cycle: int) -> None:
        """Atualiza a demanda das VMs conforme o ciclo atual.

        O indice usado no cronograma e cycle - 1 (ciclos comecam em 1).
        Se nao houver entrada para um ciclo, a demanda anterior e mantida.
        """
        index = cycle - 1
        for vm in vms:
            schedule = self.demand_schedule.get(vm.id, [])
            if index < len(schedule):
                vm.update_demand(float(schedule[index]))

    def _build_hypervisor(self, vms: List[VirtualMachine]) -> Hypervisor:
        """Cria um hipervisor e registra todas as VMs nele."""
        hv = Hypervisor(self.total_ram_gb, self.host_reservation_gb)
        for vm in vms:
            hv.register_vm(vm)
        return hv

    def run(self, use_ballooning: bool = True) -> MetricsCollector:
        """Executa a simulacao ciclo a ciclo.

        Args:
            use_ballooning: Se True, executa com memory ballooning
                (redistribuicao ativa). Se False, mantem o backing inicial
                sem executar operacoes de recuperacao ou redistribuicao.

        Returns:
            Um MetricsCollector com os registros de todos os ciclos.
        """
        vms = self._build_vms()
        hv = self._build_hypervisor(vms)
        metrics = MetricsCollector()

        for cycle in range(1, self.cycles + 1):
            # 1. Atualizar a demanda das VMs conforme o cenario.
            self._apply_demand(vms, cycle)

            # 2. Identificar deficitos de memoria (feito dentro do hipervisor).

            # 3. Executar o gerenciamento do hipervisor.
            if use_ballooning:
                result = hv.redistribute()
            else:
                # Sem ballooning: mantem backing inicial, sem operacoes.
                result = {
                    "inflated_total_gb": 0.0,
                    "allocated_total_gb": 0.0,
                    "deflated_total_gb": 0.0,
                    "inflation_ops": 0,
                    "deflation_ops": 0,
                    "allocation_ops": 0,
                    "operations": [],
                }

            # 4. Operacoes de ballooning ja foram executadas pelo hipervisor.

            # 5. Registrar o estado de todas as VMs.
            # 6. Registrar as metricas do ciclo, incluindo os volumes
            #    (GB) de inflacao, deflacao e alocacao do ciclo.
            host_free = hv.host_free_memory_gb()
            total_reclaimed = sum(v.reclaimed_by_balloon_gb for v in vms)

            metrics.record_cycle(
                cycle=cycle,
                vms=vms,
                host_free_gb=host_free,
                total_reclaimed_gb=total_reclaimed,
                inflation_ops=result["inflation_ops"],
                deflation_ops=result["deflation_ops"],
                allocation_ops=result["allocation_ops"],
                inflated_gb=result["inflated_total_gb"],
                deflated_gb=result["deflated_total_gb"],
                allocated_gb=result["allocated_total_gb"],
                operations=result["operations"],
            )

        return metrics

    def run_comparison(self) -> Tuple[MetricsCollector, MetricsCollector]:
        """Executa ambos os modos: com e sem memory ballooning.

        Returns:
            Tupla (metrics_com_ballooning, metrics_sem_ballooning).
        """
        with_balloon = self.run(use_ballooning=True)
        without_balloon = self.run(use_ballooning=False)
        return with_balloon, without_balloon
