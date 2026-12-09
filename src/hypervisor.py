"""Hipervisor - gerencia a memoria fisica e o balonamento das VMs.

Responsabilidades:
- Controlar a RAM fisica total.
- Preservar a reserva do host.
- Controlar o backing de cada VM.
- Identificar VMs doadoras e necessitadas.
- Solicitar inflacao e deflacao aos drivers de balao.
- Redistribuir backing fisico.
- Impedir violacoes dos limites de memoria.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from .balloon_driver import BalloonDriver
from .virtual_machine import VirtualMachine


class Hypervisor:
    """Gerencia a memoria fisica do host e o ballooning das VMs convidadas.

    Atributos:
        total_ram_gb: RAM fisica total do host (GB).
        host_reservation_gb: Memoria reservada para o host (GB).
        vms: Lista de VMs registradas.
        drivers: Mapeamento de id de VM para seu BalloonDriver.
        inflation_ops_total: Total de operacoes de inflacao acumuladas.
        deflation_ops_total: Total de operacoes de deflacao acumuladas.
    """

    def __init__(self, total_ram_gb: float, host_reservation_gb: float) -> None:
        """Inicializa o hipervisor com a configuracao fisica do host.

        Args:
            total_ram_gb: RAM fisica total em GB. Deve ser > 0.
            host_reservation_gb: Reserva do host em GB. Deve ser >= 0 e <= total_ram.

        Raises:
            ValueError: Se os valores forem invalidos.
        """
        if total_ram_gb <= 0:
            raise ValueError("RAM fisica total deve ser positiva.")
        if host_reservation_gb < 0:
            raise ValueError("Reserva do host nao pode ser negativa.")
        if host_reservation_gb > total_ram_gb:
            raise ValueError(
                "Reserva do host nao pode exceder a RAM fisica total."
            )

        self.total_ram_gb: float = total_ram_gb
        self.host_reservation_gb: float = host_reservation_gb
        self.vms: List[VirtualMachine] = []
        self.drivers: Dict[str, BalloonDriver] = {}
        self.inflation_ops_total: int = 0
        self.deflation_ops_total: int = 0

    def register_vm(self, vm: VirtualMachine) -> None:
        """Registra uma VM no hipervisor.

        Args:
            vm: Instancia da VM a ser registrada.

        Raises:
            ValueError: Se ja existir uma VM com o mesmo id.
        """
        if any(v.id == vm.id for v in self.vms):
            raise ValueError(f"VM com id '{vm.id}' ja registrada.")
        self.vms.append(vm)
        self.drivers[vm.id] = BalloonDriver(vm)

    def host_free_memory_gb(self) -> float:
        """Retorna a memoria fisica livre no host, excluindo a reserva.

        Calculado como:
            total_ram - host_reservation - sum(backed_de_todas_as_VMs)

        Returns:
            Memoria livre disponivel em GB (sempre >= 0).
        """
        used_by_vms = sum(v.backed_memory_gb for v in self.vms)
        free = self.total_ram_gb - self.host_reservation_gb - used_by_vms
        return max(0.0, free)

    def validate_physical_constraint(self) -> None:
        """Garante que backed + reserva nao exceda a RAM fisica total.

        Raises:
            RuntimeError: Se a restricao fisica for violada.
        """
        total_backed = sum(v.backed_memory_gb for v in self.vms)
        if total_backed + self.host_reservation_gb > self.total_ram_gb + 1e-9:
            raise RuntimeError(
                "Violacao de memoria fisica: "
                f"backed={total_backed:.2f}GB + reserva="
                f"{self.host_reservation_gb:.2f}GB > total="
                f"{self.total_ram_gb:.2f}GB"
            )

    def identify_needy(self) -> List[Tuple[VirtualMachine, float]]:
        """Identifica VMs com deficit de backing.

        Retorna a lista ordenada por deficit decrescente (maior deficit
        tem prioridade). Empates sao desempatados pelo id da VM, de
        forma deterministica.

        Returns:
            Lista de tuplas (VM, deficit_GB).
        """
        needy: List[Tuple[VirtualMachine, float]] = []
        for vm in self.vms:
            deficit = vm.deficit_gb()
            if deficit > 0:
                needy.append((vm, deficit))
        needy.sort(key=lambda item: (-item[1], item[0].id))
        return needy

    def identify_donors(self) -> List[Tuple[VirtualMachine, float]]:
        """Identifica VMs que podem doar memoria.

        Retorna a lista ordenada por capacidade de recuperacao
        decrescente. Empates sao desempatados pelo id da VM, de forma
        deterministica.

        Returns:
            Lista de tuplas (VM, capacidade_recuperavel_GB).
        """
        donors: List[Tuple[VirtualMachine, float]] = []
        for vm in self.vms:
            reclaimable = vm.max_reclaimable_gb()
            if reclaimable > 0:
                donors.append((vm, reclaimable))
        donors.sort(key=lambda item: (-item[1], item[0].id))
        return donors

    def redistribute(self) -> Dict[str, Any]:
        """Executa a redistribuicao de backing fisico entre VMs via ballooning.

        Fase 1: Infla baloes de VMs doadoras para liberar memoria ao host.
        Fase 2: Desinfla baloes de VMs necessitadas para alocar memoria
        do host livre.

        Nao recupera memoria necessaria para a demanda da VM doadora.

        Returns:
            Dicionario com:
                - inflated_total_gb: memoria liberada pelos doadores (GB).
                - deflated_total_gb: memoria alocada as necessitadas (GB).
                - inflation_ops: numero de operacoes de inflacao.
                - deflation_ops: numero de operacoes de deflacao.
                - operations: lista de strings descrevendo cada operacao.
        """
        ops_log: List[str] = []
        needy = self.identify_needy()
        donors = self.identify_donors()

        total_needed = sum(deficit for _, deficit in needy)
        host_free = self.host_free_memory_gb()
        total_donor_capacity = sum(capacity for _, capacity in donors)

        # Quanto liberar dos doadores, limitado ao necessario e ao disponível.
        to_free = min(total_needed, host_free + total_donor_capacity)

        # Fase 1: Inflacao dos doadores (libera memoria ao host).
        freed = 0.0
        inflation_ops = 0
        for vm, capacity in donors:
            if freed >= to_free:
                break
            to_inflate = min(capacity, to_free - freed)
            driver = self.drivers[vm.id]
            actual = driver.inflate(to_inflate)
            freed += actual
            if actual > 0:
                inflation_ops += 1
                ops_log.append(f"INFLATE {vm.id} +{actual:.2f}GB")

        self.inflation_ops_total += inflation_ops

        # Recalcula a memoria livre do host apos a inflacao.
        host_free = self.host_free_memory_gb()

        # Fase 2: Deflacao das necessitadas (aloca memoria do host).
        deflated = 0.0
        deflation_ops = 0
        for vm, deficit in needy:
            if host_free <= 0:
                break
            to_deflate = min(deficit, host_free)
            driver = self.drivers[vm.id]
            actual = driver.deflate(to_deflate)
            host_free -= actual
            deflated += actual
            if actual > 0:
                deflation_ops += 1
                ops_log.append(f"DEFLATE {vm.id} -{actual:.2f}GB")

        self.deflation_ops_total += deflation_ops

        self.validate_physical_constraint()

        return {
            "inflated_total_gb": freed,
            "deflated_total_gb": deflated,
            "inflation_ops": inflation_ops,
            "deflation_ops": deflation_ops,
            "operations": ops_log,
        }

    def snapshot(self) -> List[Dict[str, Any]]:
        """Retorna o estado atual de todas as VMs."""
        return [vm.status_dict() for vm in self.vms]
