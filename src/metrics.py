"""Registro e agregacao de metricas de execucao do simulador.

Coleta, por ciclo:
- Memoria fisica respaldada por VM.
- Memoria inflada por VM (estoque atual do balao).
- Memoria livre no host.
- Memoria recuperada pelos baloes (estoque atual).
- Demanda total, atendida e nao atendida.
- Taxa de atendimento da demanda.
- Operacoes de inflacao, deflacao e alocacao de backing (contagem e volume).

O resumo agregado distingue:
- agregados de todos os ciclos (somas e taxa ponderada);
- resultado do ultimo ciclo (bloco separado);
- pico de demanda nao atendida;
- operacoes e volumes acumulados de inflacao, alocacao e deflacao;
- quantidade atualmente inflada no balao ao final, separada do volume
  historico recuperado (volumes acumulados de inflacao/deflacao).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .virtual_machine import VirtualMachine


class MetricsCollector:
    """Coleta e agrega metricas de cada ciclo da simulacao.

    Atributos:
        cycle_records: Lista de registros, um por ciclo executado.
    """

    def __init__(self) -> None:
        self.cycle_records: List[Dict[str, Any]] = []

    def record_cycle(
        self,
        cycle: int,
        vms: List[VirtualMachine],
        host_free_gb: float,
        total_reclaimed_gb: float,
        inflation_ops: int,
        deflation_ops: int,
        allocation_ops: int,
        inflated_gb: float = 0.0,
        deflated_gb: float = 0.0,
        allocated_gb: float = 0.0,
        operations: Optional[List[str]] = None,
    ) -> None:
        """Registra as metricas de um ciclo.

        Args:
            cycle: Numero do ciclo (base 1).
            vms: Lista de VMs no estado atual.
            host_free_gb: Memoria livre no host (GB).
            total_reclaimed_gb: Memoria atualmente recuperada pelos baloes,
                ou seja, estoque atual de memoria inflada (GB).
            inflation_ops: Numero de operacoes de inflacao no ciclo.
            deflation_ops: Numero de operacoes de deflacao no ciclo.
            allocation_ops: Numero de operacoes de alocacao de backing no ciclo.
            inflated_gb: Volume efetivamente inflado no ciclo (GB).
            deflated_gb: Volume efetivamente desinflado no ciclo (GB).
            allocated_gb: Volume de backing alocado do host no ciclo (GB).
            operations: Descricao das operacoes executadas no ciclo.
        """
        total_backed = sum(v.backed_memory_gb for v in vms)
        total_demand = sum(v.current_demand_gb for v in vms)
        total_demand_met = sum(
            min(v.current_demand_gb, v.backed_memory_gb) for v in vms
        )
        total_unmet = sum(v.deficit_gb() for v in vms)
        service_rate = (
            total_demand_met / total_demand if total_demand > 0 else 1.0
        )

        per_vm: Dict[str, Dict[str, float]] = {}
        for vm in vms:
            per_vm[vm.id] = {
                "backed_gb": vm.backed_memory_gb,
                "inflated_gb": vm.reclaimed_by_balloon_gb,
                "demand_gb": vm.current_demand_gb,
                "deficit_gb": vm.deficit_gb(),
            }

        record: Dict[str, Any] = {
            "cycle": cycle,
            "host_free_gb": host_free_gb,
            "total_backed_gb": total_backed,
            "total_reclaimed_gb": total_reclaimed_gb,
            "total_demand_gb": total_demand,
            "total_demand_met_gb": total_demand_met,
            "total_unmet_gb": total_unmet,
            "service_rate": service_rate,
            "inflation_ops": inflation_ops,
            "deflation_ops": deflation_ops,
            "allocation_ops": allocation_ops,
            "inflated_gb": inflated_gb,
            "deflated_gb": deflated_gb,
            "allocated_gb": allocated_gb,
            "operations": operations if operations is not None else [],
            "per_vm": per_vm,
        }
        self.cycle_records.append(record)

    def latest(self) -> Optional[Dict[str, Any]]:
        """Retorna o registro do ultimo ciclo, se houver."""
        return self.cycle_records[-1] if self.cycle_records else None

    def summary(self) -> Dict[str, Any]:
        """Retorna um resumo agregado e explicitado da simulacao.

        Estrutura:
        - agregados de todos os ciclos: soma da demanda, soma atendida,
          soma nao atendida e taxa ponderada (atendida / demandada);
        - bloco separado com o resultado do ultimo ciclo;
        - pico de demanda nao atendida;
        - operacoes e volumes acumulados de inflacao, alocacao e deflacao;
        - estoque atualmente inflado no balao ao final, separado do volume
          historico recuperado (volumes acumulados).

        Chaves mantidas por compatibilidade com consumidores existentes:
        final_host_free_gb, final_service_rate, final_total_unmet_gb,
        final_total_reclaimed_gb, initial_service_rate.
        """
        if not self.cycle_records:
            return {}
        first = self.cycle_records[0]
        last = self.cycle_records[-1]

        total_demand = sum(r["total_demand_gb"] for r in self.cycle_records)
        total_demand_met = sum(
            r["total_demand_met_gb"] for r in self.cycle_records
        )
        total_demand_unmet = sum(
            r["total_unmet_gb"] for r in self.cycle_records
        )
        weighted_service_rate = (
            total_demand_met / total_demand if total_demand > 0 else 1.0
        )

        return {
            "total_cycles": len(self.cycle_records),
            # Agregados de todos os ciclos.
            "total_demand_gb": total_demand,
            "total_demand_met_gb": total_demand_met,
            "total_demand_unmet_gb": total_demand_unmet,
            "weighted_service_rate": weighted_service_rate,
            # Resultado do ultimo ciclo (bloco separado).
            "last_cycle": {
                "cycle": last["cycle"],
                "host_free_gb": last["host_free_gb"],
                "total_backed_gb": last["total_backed_gb"],
                "total_reclaimed_gb": last["total_reclaimed_gb"],
                "total_demand_gb": last["total_demand_gb"],
                "total_demand_met_gb": last["total_demand_met_gb"],
                "total_unmet_gb": last["total_unmet_gb"],
                "service_rate": last["service_rate"],
            },
            # Pico de demanda nao atendida em qualquer ciclo.
            "peak_unmet_gb": max(
                r["total_unmet_gb"] for r in self.cycle_records
            ),
            # Operacoes acumuladas (contagens).
            "total_inflation_ops": sum(
                r["inflation_ops"] for r in self.cycle_records
            ),
            "total_deflation_ops": sum(
                r["deflation_ops"] for r in self.cycle_records
            ),
            "total_allocation_ops": sum(
                r["allocation_ops"] for r in self.cycle_records
            ),
            # Volumes acumulados (GB) ao longo de todos os ciclos.
            "total_inflated_gb": sum(
                r["inflated_gb"] for r in self.cycle_records
            ),
            "total_deflated_gb": sum(
                r["deflated_gb"] for r in self.cycle_records
            ),
            "total_allocated_gb": sum(
                r["allocated_gb"] for r in self.cycle_records
            ),
            # Mantidos por compatibilidade com consumidores existentes.
            "final_host_free_gb": last["host_free_gb"],
            "final_total_reclaimed_gb": last["total_reclaimed_gb"],
            "final_service_rate": last["service_rate"],
            "final_total_unmet_gb": last["total_unmet_gb"],
            "initial_service_rate": first["service_rate"],
        }

    def to_dataframe_dict(self) -> Dict[str, Any]:
        """Retorna os dados organizados para geracao de graficos.

        Returns:
            Dicionario com listas indexadas por ciclo e por VM.
        """
        cycles: List[int] = []
        unmet: List[float] = []
        service_rate: List[float] = []
        backed_by_vm: Dict[str, List[float]] = {}
        reclaimed_by_vm: Dict[str, List[float]] = {}

        for record in self.cycle_records:
            cycles.append(record["cycle"])
            unmet.append(record["total_unmet_gb"])
            service_rate.append(record["service_rate"])
            for vm_id, data in record["per_vm"].items():
                backed_by_vm.setdefault(vm_id, []).append(data["backed_gb"])
                reclaimed_by_vm.setdefault(vm_id, []).append(data["inflated_gb"])

        return {
            "cycle": cycles,
            "unmet_gb": unmet,
            "service_rate": service_rate,
            "backed_by_vm": backed_by_vm,
            "reclaimed_by_vm": reclaimed_by_vm,
        }
