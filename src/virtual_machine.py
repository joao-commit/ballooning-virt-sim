"""Modelo de dominio de uma maquina virtual (VM).

Representa uma maquina virtual com gerenciamento de memoria via balao,
armazenando identificador, nome, memoria configurada, backing fisico,
demanda atual, memoria recuperada pelo balao e limites operacionais.
"""

from __future__ import annotations

from typing import Any, Dict


class VirtualMachine:
    """Representa uma maquina virtual no simulador de ballooning.

    Atributos:
        id: Identificador unico da VM.
        name: Nome legivel da VM.
        configured_memory_gb: Memoria configurada para a VM (GB).
        min_memory_gb: Limite minimo operacional de backing (GB).
        backed_memory_gb: Memoria fisica atualmente respaldada (GB).
        current_demand_gb: Demanda atual das aplicacoes (GB).
        reclaimed_by_balloon_gb: Memoria recuperada pelo balao (GB).
    """

    def __init__(
        self,
        vm_id: str,
        name: str,
        configured_memory_gb: float,
        min_memory_gb: float,
        initial_backed_gb: float,
    ) -> None:
        """Inicializa uma nova VM validando os limites de memoria.

        Args:
            vm_id: Identificador unico da VM.
            name: Nome da VM.
            configured_memory_gb: Memoria configurada (GB), deve ser >= 0.
            min_memory_gb: Memoria minima operacional (GB), deve ser >= 0 e <= configured.
            initial_backed_gb: Backing inicial (GB), deve estar entre min e configured.

        Raises:
            ValueError: Se qualquer valor for negativo ou estiver fora dos limites.
        """
        if configured_memory_gb < 0:
            raise ValueError("Memoria configurada nao pode ser negativa.")
        if min_memory_gb < 0:
            raise ValueError("Memoria minima nao pode ser negativa.")
        if min_memory_gb > configured_memory_gb:
            raise ValueError(
                "Memoria minima nao pode exceder a memoria configurada."
            )
        if initial_backed_gb < 0:
            raise ValueError("Backing inicial nao pode ser negativo.")
        if initial_backed_gb > configured_memory_gb:
            raise ValueError(
                "Backing inicial nao pode exceder a memoria configurada."
            )
        if initial_backed_gb < min_memory_gb:
            raise ValueError(
                "Backing inicial nao pode estar abaixo da memoria minima."
            )

        self.id: str = vm_id
        self.name: str = name
        self.configured_memory_gb: float = configured_memory_gb
        self.min_memory_gb: float = min_memory_gb
        self._backed_memory_gb: float = initial_backed_gb
        self.current_demand_gb: float = 0.0
        self.reclaimed_by_balloon_gb: float = 0.0

    @property
    def backed_memory_gb(self) -> float:
        """Retorna a memoria fisica atualmente respaldada pela VM (GB)."""
        return self._backed_memory_gb

    @backed_memory_gb.setter
    def backed_memory_gb(self, value: float) -> None:
        """Define o backing fisico respeitando os limites da VM.

        Garante o invariante B + L <= C: o backing mais a memoria ja
        recuperada pelo balao nunca pode exceder a memoria configurada.
        """
        if value < 0:
            raise ValueError("Backing de memoria nao pode ser negativo.")
        if value > self.configured_memory_gb:
            raise ValueError("Backing nao pode exceder a memoria configurada.")
        if value + self.reclaimed_by_balloon_gb > self.configured_memory_gb:
            raise ValueError(
                "Backing mais memoria recuperada pelo balao ("
                f"{value + self.reclaimed_by_balloon_gb:.2f}GB) excede a "
                f"memoria configurada ({self.configured_memory_gb:.2f}GB)."
            )
        if value < self.min_memory_gb:
            raise ValueError(
                "Backing nao pode estar abaixo da memoria minima."
            )
        self._backed_memory_gb = value

    def update_demand(self, demand_gb: float) -> None:
        """Atualiza a demanda atual de memoria da VM.

        Args:
            demand_gb: Nova demanda em GB. Deve ser >= 0.

        Raises:
            ValueError: Se a demanda for negativa.
        """
        if demand_gb < 0:
            raise ValueError("Demanda nao pode ser negativa.")
        self.current_demand_gb = demand_gb

    def deficit_gb(self) -> float:
        """Retorna a demanda nao atendida total NA = max(0, D - B) (GB).

        Usada apenas para informar quanto da demanda declarada ficou sem
        backing fisico. Nao e usada pelo hipervisor para decisao de
        recuperacao/redistribuicao.
        """
        return max(0.0, self.current_demand_gb - self.backed_memory_gb)

    def unattended_above_configured_gb(self) -> float:
        """Retorna a parcela da demanda acima do configurado max(0, D - C) (GB).

        Essa parcela e impossivel de atender por ballooning, pois o backing
        nunca pode exceder a memoria configurada da VM.
        """
        return max(0.0, self.current_demand_gb - self.configured_memory_gb)

    def unattended_within_configured_gb(self) -> float:
        """Retorna a parcela nao atendida dentro do configurado
        max(0, min(D, C) - B) (GB).

        E o deficit atendivel: somente essa parcela pode ser coberta
        recuperando/realocando backing fisico. Usada pelo hipervisor para
        decidir inflacao e redistribuicao.
        """
        return max(0.0, min(self.current_demand_gb, self.configured_memory_gb) - self.backed_memory_gb)

    def attainable_deficit_gb(self) -> float:
        """Retorna o deficit atendivel Nec = max(0, min(D, C) - B) (GB).

        Alias para unattended_within_configured_gb(), mantido por
        compatibilidade com a documentacao do modelo de memoria.
        """
        return self.unattended_within_configured_gb()

    def surplus_gb(self) -> float:
        """Retorna o excedente de backing acima da demanda atual (GB)."""
        return max(0.0, self.backed_memory_gb - self.current_demand_gb)

    def max_reclaimable_gb(self) -> float:
        """Retorna a memoria maxima recuperavel desta VM via balao (GB).

        Respeita a memoria necessaria para a demanda da VM e o limite
        minimo operacional, de modo que nao se recupere memoria ainda
        necessaria nem se desça abaixo do minimo.
        """
        return max(
            0.0,
            min(
                self.backed_memory_gb - self.current_demand_gb,
                self.backed_memory_gb - self.min_memory_gb,
            ),
        )

    def can_receive_gb(self) -> float:
        """Retorna quanto memoria esta VM pode receber via desinflacao (GB).

        Respeita o limite de memoria configurada e a quantidade ja
        recuperada pelo balao.
        """
        return max(
            0.0,
            min(
                self.configured_memory_gb - self.backed_memory_gb,
                self.reclaimed_by_balloon_gb,
            ),
        )

    def status_dict(self) -> Dict[str, Any]:
        """Retorna um dicionario com o estado atual da VM."""
        return {
            "id": self.id,
            "name": self.name,
            "configured_gb": self.configured_memory_gb,
            "backed_gb": self.backed_memory_gb,
            "demand_gb": self.current_demand_gb,
            "reclaimed_gb": self.reclaimed_by_balloon_gb,
            "min_gb": self.min_memory_gb,
            "deficit_gb": self.deficit_gb(),
            "deficit_attainable_gb": self.attainable_deficit_gb(),
            "unattended_above_configured_gb": self.unattended_above_configured_gb(),
            "unattended_within_configured_gb": self.unattended_within_configured_gb(),
            "surplus_gb": self.surplus_gb(),
        }

    def __repr__(self) -> str:
        return (
            f"VirtualMachine(id={self.id!r}, name={self.name!r}, "
            f"backed={self.backed_memory_gb:.2f}GB, "
            f"demand={self.current_demand_gb:.2f}GB)"
        )
