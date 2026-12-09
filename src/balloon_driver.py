"""Driver de balao - simula o driver de memory ballooning dentro de uma VM.

Oferece operacoes de inflacao, deflacao e consulta. Nao toma decisoes de
redistribuicao; essa responsabilidade pertence ao hipervisor.
"""

from __future__ import annotations

from typing import Any, Dict

from .virtual_machine import VirtualMachine


class BalloonDriver:
    """Simula o driver de balao de uma unica VM.

    O driver executa operacoes de inflacao e deflacao solicitadas pelo
    hipervisor, aplicando os limites de memoria da propria VM.

    Atributos:
        vm: A VM a qual este driver pertence.
        inflated_amount_gb: Quantidade atualmente inflada (GB).
        inflation_ops: Numero total de operacoes de inflacao realizadas.
        deflation_ops: Numero total de operacoes de deflacao realizadas.
    """

    def __init__(self, vm: VirtualMachine) -> None:
        """Inicializa o driver de balao associado a uma VM.

        Args:
            vm: Instancia da maquina virtual associada.
        """
        self.vm: VirtualMachine = vm
        self.inflated_amount_gb: float = 0.0
        self.inflation_ops: int = 0
        self.deflation_ops: int = 0

    def inflate(self, amount_gb: float) -> float:
        """Infla o balao, reduzindo o backing fisico da VM.

        A memoria liberada volta para o pool livre do host. Respeita o
        limite minimo da VM, de modo que o backing nunca desça abaixo de
        min_memory_gb.

        Args:
            amount_gb: Quantidade a inflar em GB. Deve ser >= 0.

        Returns:
            A quantidade efetivamente inflada em GB.

        Raises:
            ValueError: Se amount_gb for negativo.
        """
        if amount_gb < 0:
            raise ValueError("Quantidade de inflacao nao pode ser negativa.")
        if amount_gb == 0.0:
            return 0.0

        # Limite: nao reduzir backing abaixo da memoria minima.
        max_inflatable = self.vm.backed_memory_gb - self.vm.min_memory_gb
        actual = min(amount_gb, max_inflatable)
        actual = max(0.0, actual)

        if actual > 0.0:
            self.vm.backed_memory_gb -= actual
            self.vm.reclaimed_by_balloon_gb += actual
            self.inflated_amount_gb += actual
            self.inflation_ops += 1

        return actual

    def deflate(self, amount_gb: float) -> float:
        """Desinfla o balao, aumentando o backing fisico da VM.

        A memoria e alocada do pool livre do host. Respeita o limite de
        memoria configurada e nao devolve mais do que foi previamente
        recuperado pelo balao.

        Args:
            amount_gb: Quantidade a desinflar em GB. Deve ser >= 0.

        Returns:
            A quantidade efetivamente desinflada em GB.

        Raises:
            ValueError: Se amount_gb for negativo.
        """
        if amount_gb < 0:
            raise ValueError("Quantidade de deflacao nao pode ser negativa.")
        if amount_gb == 0.0:
            return 0.0

        # Limite superior: nao exceder a memoria configurada da VM (headroom).
        # A disponibilidade fisica do host e verificada pelo hipervisor antes
        # de solicitar a deflacao.
        headroom = self.vm.configured_memory_gb - self.vm.backed_memory_gb
        actual = min(amount_gb, headroom)
        actual = max(0.0, actual)

        if actual > 0.0:
            self.vm.backed_memory_gb += actual
            # Reduz a divida de balao desta VM (memoria ja doada), sem ficar negativa.
            # Memoria recebida do host que excede a doacao propria nao afeta o reclaimed.
            self.vm.reclaimed_by_balloon_gb = max(
                0.0, self.vm.reclaimed_by_balloon_gb - actual
            )
            self.inflated_amount_gb = max(
                0.0, self.inflated_amount_gb - actual
            )
            self.deflation_ops += 1

        return actual

    def metrics_dict(self) -> Dict[str, Any]:
        """Retorna um dicionario com as metricas do driver de balao."""
        return {
            "vm_id": self.vm.id,
            "inflated_gb": self.inflated_amount_gb,
            "reclaimed_gb": self.vm.reclaimed_by_balloon_gb,
            "inflation_ops": self.inflation_ops,
            "deflation_ops": self.deflation_ops,
        }
