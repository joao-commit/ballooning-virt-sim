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
        self.allocation_ops_total: int = 0

    def _find_vm(self, vm_id: str) -> VirtualMachine:
        """Localiza uma VM pelo id.

        Raises:
            ValueError: Se nenhuma VM com o id informado estiver registrada.
        """
        for vm in self.vms:
            if vm.id == vm_id:
                return vm
        raise ValueError(f"VM com id '{vm_id}' nao esta registrada.")

    def register_vm(self, vm: VirtualMachine) -> None:
        """Registra uma VM no hipervisor.

        Rejeita o registro se a soma do backing de todas as VMs (incluindo a
        nova) mais a reserva do host exceder a RAM fisica total.

        Args:
            vm: Instancia da VM a ser registrada.

        Raises:
            ValueError: Se ja existir uma VM com o mesmo id ou se o registro
                violar a restricao fisica de memoria do host.
        """
        if any(v.id == vm.id for v in self.vms):
            raise ValueError(f"VM com id '{vm.id}' ja registrada.")

        prospective_total = sum(v.backed_memory_gb for v in self.vms) + vm.backed_memory_gb
        if prospective_total + self.host_reservation_gb > self.total_ram_gb + 1e-9:
            raise ValueError(
                "Registro rejeitado: backing das VMs ("
                f"{prospective_total:.2f}GB) mais reserva do host ("
                f"{self.host_reservation_gb:.2f}GB) excede a RAM fisica total ("
                f"{self.total_ram_gb:.2f}GB)."
            )

        self.vms.append(vm)
        self.drivers[vm.id] = BalloonDriver(vm)
        self.validate_vm_limits()

    def host_free_memory_gb(self) -> float:
        """Retorna a memoria fisica livre no host, excluindo a reserva.

        Calculado como:
            total_ram - host_reservation - sum(backed_de_todas_as_VMs)

        Retorna o valor bruto, podendo ser negativo quando a restricao
        fisica esta violada (nao esconde a violação retornando zero).
        """
        used_by_vms = sum(v.backed_memory_gb for v in self.vms)
        return self.total_ram_gb - self.host_reservation_gb - used_by_vms

    def allocate_backing(self, vm_id: str, amount_gb: float) -> float:
        """Aloca backing físico livre do host a uma VM.

        Operacao distinta da deflacao do balao: nao toca em
        reclaimed_by_balloon_gb da VM. Respeita o limite configurado da
        VM, a memoria fisica livre do host e o invariante B + L <= C.

        Args:
            vm_id: Identificador da VM beneficiada.
            amount_gb: Quantidade a alocar em GB. Deve ser >= 0.

        Returns:
            Quantidade efetivamente alocada em GB.

        Raises:
            ValueError: Se a VM nao existir ou amount_gb for negativo.
        """
        if amount_gb < 0:
            raise ValueError("Quantidade de alocacao nao pode ser negativa.")
        if amount_gb == 0.0:
            return 0.0

        vm = self._find_vm(vm_id)
        host_free = self.host_free_memory_gb()
        if host_free <= 0:
            return 0.0

        # Espaco real para receber backing: C - B - L. O balao ocupado
        # reduz a capacidade de receber backing, de modo que B + L <= C
        # seja sempre preservado.
        headroom = (
            vm.configured_memory_gb
            - vm.backed_memory_gb
            - vm.reclaimed_by_balloon_gb
        )
        actual = max(0.0, min(amount_gb, headroom, host_free))

        if actual > 0.0:
            vm.backed_memory_gb += actual
            self.validate_physical_constraint()
            self.validate_vm_limits()

        return actual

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

    def validate_vm_limits(self) -> None:
        """Garante o invariante B + L <= C para todas as VMs.

        Raises:
            RuntimeError: Se alguma VM violar o limite B + L <= C.
        """
        for vm in self.vms:
            if (
                vm.backed_memory_gb + vm.reclaimed_by_balloon_gb
                > vm.configured_memory_gb + 1e-9
            ):
                raise RuntimeError(
                    "Violacao do limite de memoria da VM "
                    f"'{vm.id}': backed="
                    f"{vm.backed_memory_gb:.2f}GB + reclaimed="
                    f"{vm.reclaimed_by_balloon_gb:.2f}GB > configurado="
                    f"{vm.configured_memory_gb:.2f}GB."
                )

    def identify_needy(self) -> List[Tuple[VirtualMachine, float]]:
        """Identifica VMs com deficit atendivel (Nec_i > 0).

        Usa o deficit atendivel dentro da memoria configurada
        (Nec_i = max(0, min(D_i, C_i) - B_i)) em vez do deficit bruto
        (D_i - B_i). Assim, uma VM com demanda acima da configuracao
        (D_i > C_i) e backing ja no teto (B_i = C_i) nao e considerada
        necessitada, pois a parcela acima de C_i nao e atendivel por
        configuracao e nao deve motivar inflacao de doadoras.

        Retorna a lista ordenada por deficit atendivel decrescente
        (maior deficit tem prioridade). Empates sao desempatados pelo
        id da VM, de forma deterministica.

        Returns:
            Lista de tuplas (VM, deficit_atendivel_GB).
        """
        needy: List[Tuple[VirtualMachine, float]] = []
        for vm in self.vms:
            deficit = vm.attainable_deficit_gb()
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

    def identify_deflation_candidates(self) -> List[VirtualMachine]:
        """Identifica VMs com balao inflado que podem desinflar.

        Uma VM e candidata a deflacao quando:
        - possui balao inflado (`reclaimed_by_balloon_gb > 0`);
        - voltou a ter demanda nao atendida (`current_demand_gb > backed_memory_gb`);
        - ha memoria fisica livre no host (`host_free_memory_gb() > 0`).

        A ordem segue a lista de VMs registrada (deterministica).

        Returns:
            Lista de VMs candidatas a desinflar o proprio balao.
        """
        candidates: List[VirtualMachine] = []
        host_free = self.host_free_memory_gb()
        if host_free <= 0:
            return candidates
        for vm in self.vms:
            if vm.reclaimed_by_balloon_gb <= 0:
                continue
            if vm.attainable_deficit_gb() <= 0:
                continue
            candidates.append(vm)
        return candidates

    def redistribute(self) -> Dict[str, Any]:
        """Executa a redistribuicao de backing fisico entre VMs via ballooning.

        Fase 1: Infla baloes de VMs doadoras para liberar memoria ao host.
        Fase 2: Aloca backing fisico livre do host a VMs necessitadas (operacao
        distinta da deflacao do balao).
        Fase 3: Desinfla baloes de VMs que voltaram a ter demanda nao atendida,
        devolvendo memoria fisica do host para o proprio balao, limitado por H.

        Nao recupera memoria necessaria para a demanda da VM doadora.
        Nao ha transferencia direta de memoria entre VMs: o fluxo e sempre
        VM doadora -> hipervisor (H) -> VM necessitada.

        Returns:
            Dicionario com:
                - inflated_total_gb: memoria liberada pelos doadores (GB).
                - allocated_total_gb: memoria alocada as necessitadas (GB).
                - deflated_total_gb: memoria devolvida as VMs por deflacao (GB).
                - inflation_ops: numero de operacoes de inflacao.
                - deflation_ops: numero de operacoes de deflacao (balao proprio).
                - allocation_ops: numero de operacoes de alocacao de backing.
                - operations: lista de strings descrevendo cada operacao.
        """
        ops_log: List[str] = []
        needy = self.identify_needy()
        donors = self.identify_donors()

        total_needed = sum(deficit for _, deficit in needy)
        host_free = self.host_free_memory_gb()
        total_donor_capacity = sum(capacity for _, capacity in donors)

        # Usa primeiro a memoria fisica livre do host para atender as necessitadas.
        # Somente o que ainda faltar apos descontar o livre sera recuperado
        # por inflacao dos baloes dos doadores.
        free_to_use = min(total_needed, host_free)
        remaining_needed = total_needed - free_to_use

        # Quanto recuperar dos doadores: apenas o deficit restante, limitado
        # pela capacidade efetivamente recuperavel.
        to_free = max(0.0, min(remaining_needed, total_donor_capacity))

        # Fase 1: Inflacao dos doadores (libera memoria ao host).
        # Nao ocorre inflacao quando a memoria livre ja e suficiente.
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

        # Fase 2: Alocacao de backing livre do host as necessitadas.
        # Nao e deflacao do balao destas VMs; e alocacao direta de memoria
        # fisica livre do host (incluindo o liberado pela inflacao).
        # O espaco real para receber backing e
        # C - B - L (o balao ocupado reduz a capacidade de receber backing),
        # de modo que B + L <= C seja sempre preservado.
        allocated = 0.0
        allocation_ops = 0
        for vm, deficit in needy:
            if host_free <= 0:
                break
            espaco_real = (
                vm.configured_memory_gb
                - vm.backed_memory_gb
                - vm.reclaimed_by_balloon_gb
            )
            to_allocate = min(deficit, host_free, espaco_real)
            if to_allocate <= 0:
                continue
            actual = self.allocate_backing(vm.id, to_allocate)
            host_free -= actual
            allocated += actual
            if actual > 0:
                allocation_ops += 1
                ops_log.append(f"ALLOCATE {vm.id} +{actual:.2f}GB")

        self.allocation_ops_total += allocation_ops

        # Fase 3: Deflacao de baloes de VMs que voltaram a precisar de memoria.
        # Uma VM somente pode desinflar o proprio balao, limitado por:
        #   delta = min(L, Nec_i, H, C - B)
        # A deflacao diminui L e aumenta B da propria VM na mesma quantidade,
        # e consome memoria fisica livre do host (H).
        deflation_ops = 0
        deflated = 0.0
        for vm in self.identify_deflation_candidates():
            if host_free <= 0:
                break
            to_deflate = min(
                vm.reclaimed_by_balloon_gb,           # L: so o que ja foi cedido
                vm.attainable_deficit_gb(),           # Nec_i: necessario ate o teto C
                host_free,                            # H: fisica livre no host
                vm.configured_memory_gb - vm.backed_memory_gb,  # espaco ate C
            )
            if to_deflate <= 0:
                continue
            driver = self.drivers[vm.id]
            actual = driver.deflate(to_deflate)
            if actual > 0:
                deflated += actual
                host_free -= actual
                deflation_ops += 1
                ops_log.append(f"DEFLATE {vm.id} +{actual:.2f}GB")

        self.deflation_ops_total += deflation_ops

        self.validate_physical_constraint()
        self.validate_vm_limits()

        return {
            "inflated_total_gb": freed,
            "allocated_total_gb": allocated,
            "deflated_total_gb": deflated,
            "inflation_ops": inflation_ops,
            "deflation_ops": deflation_ops,
            "allocation_ops": allocation_ops,
            "operations": ops_log,
        }

    def snapshot(self) -> List[Dict[str, Any]]:
        """Retorna o estado atual de todas as VMs."""
        return [vm.status_dict() for vm in self.vms]
