"""Testes basicos para os modulos do simulador de memory ballooning.

Cobre:
- Limites de backing minimo e maximo da VM.
- Inflacao e deflacao corretas do driver de balao.
- Impossibilidade de deflacionar memoria nao previamente inflada pela
  mesma VM.
- Alocacao de backing pelo hipervisor.
- Restricao fisica do host (registro rejeitado quando excede a RAM).
- Preservacao da demanda das VMs doadoras.
- Comportamento sem memoria livre.
- Determinismo da redistribuicao.
- Execucao dos cenarios com e sem ballooning.
"""

from __future__ import annotations

from src.balloon_driver import BalloonDriver
from src.hypervisor import Hypervisor
from src.metrics import MetricsCollector
from src.simulator import Simulator
from src.virtual_machine import VirtualMachine


# ---------------------------------------------------------------------------
# VirtualMachine
# ---------------------------------------------------------------------------

def test_vm_creation_and_limits():
    vm = VirtualMachine("vm-1", "Test VM", 4.0, 1.0, 4.0)
    assert vm.id == "vm-1"
    assert vm.name == "Test VM"
    assert vm.configured_memory_gb == 4.0
    assert vm.min_memory_gb == 1.0
    assert vm.backed_memory_gb == 4.0
    assert vm.reclaimed_by_balloon_gb == 0.0
    assert vm.deficit_gb() == 0.0

    vm.update_demand(3.0)
    assert vm.current_demand_gb == 3.0
    assert vm.deficit_gb() == 0.0
    assert vm.surplus_gb() == 1.0

    # Demanda negativa e invalida.
    try:
        vm.update_demand(-1.0)
        assert False, "deveria lancar ValueError para demanda negativa"
    except ValueError:
        pass


def test_vm_backed_limits_min_and_max():
    vm = VirtualMachine("vm-1", "Test VM", 4.0, 1.0, 2.0)

    # Acima do configurado: invalido.
    try:
        vm.backed_memory_gb = 5.0
        assert False, "deveria lancar ValueError acima do configurado"
    except ValueError:
        pass

    # Abaixo do minimo: invalido.
    try:
        vm.backed_memory_gb = 0.5
        assert False, "deveria lancar ValueError abaixo do minimo"
    except ValueError:
        pass

    # Dentro dos limites: valido.
    vm.backed_memory_gb = 3.0
    assert vm.backed_memory_gb == 3.0

    # min == configured == backed: valido (caso extremo).
    vm2 = VirtualMachine("vm-2", "Test VM 2", 4.0, 4.0, 4.0)
    assert vm2.backed_memory_gb == 4.0
    assert vm2.max_reclaimable_gb() == 0.0


def test_vm_negative_values_rejected():
    # Memoria configurada negativa.
    try:
        VirtualMachine("vm", "X", -1.0, 0.0, 0.0)
        assert False, "deveria lancar ValueError"
    except ValueError:
        pass
    # Memoria minima negativa.
    try:
        VirtualMachine("vm", "X", 4.0, -1.0, 1.0)
        assert False, "deveria lancar ValueError"
    except ValueError:
        pass
    # Backing inicial negativo.
    try:
        VirtualMachine("vm", "X", 4.0, 1.0, -1.0)
        assert False, "deveria lancar ValueError"
    except ValueError:
        pass


# ---------------------------------------------------------------------------
# BalloonDriver
# ---------------------------------------------------------------------------

def test_balloon_inflate_deflate():
    vm = VirtualMachine("vm-1", "Test VM", 4.0, 1.0, 4.0)
    driver = BalloonDriver(vm)

    # Inflar 2 GB: backed 4->2, reclaimed 0->2.
    actual = driver.inflate(2.0)
    assert actual == 2.0
    assert vm.backed_memory_gb == 2.0
    assert vm.reclaimed_by_balloon_gb == 2.0
    assert driver.inflated_amount_gb == 2.0
    assert driver.inflation_ops == 1

    # Nao pode inflar abaixo do minimo (1.0): restante inflavel = 1.0.
    actual = driver.inflate(2.0)
    assert actual == 1.0
    assert vm.backed_memory_gb == 1.0
    assert vm.reclaimed_by_balloon_gb == 3.0
    assert driver.inflation_ops == 2

    # Desinflar 1 GB (so o que esta doado): backed 1->2, reclaimed 3->2.
    actual = driver.deflate(1.0)
    assert actual == 1.0
    assert vm.backed_memory_gb == 2.0
    assert vm.reclaimed_by_balloon_gb == 2.0
    assert driver.deflation_ops == 1

    # Nao pode desinflar mais do que foi previamente recuperado (reclaimed=2).
    actual = driver.deflate(5.0)
    assert actual == 2.0
    assert vm.backed_memory_gb == 4.0
    assert vm.reclaimed_by_balloon_gb == 0.0
    assert driver.inflated_amount_gb == 0.0


def test_balloon_cannot_deflate_never_inflated_memory():
    """Uma VM que nunca doou memoria nao pode 'deflacionar' para receber
    backing de outra VM. A deflacao e limitada ao que ela mesma doou."""
    vm = VirtualMachine("vm-1", "Test VM", 4.0, 1.0, 2.0)
    driver = BalloonDriver(vm)
    # reclaimed = 0: nada doado, portanto nada para devolver.
    actual = driver.deflate(3.0)
    assert actual == 0.0
    assert vm.backed_memory_gb == 2.0
    assert vm.reclaimed_by_balloon_gb == 0.0
    assert driver.deflation_ops == 0


def test_balloon_inflate_respects_minimum():
    vm = VirtualMachine("vm-1", "Test VM", 4.0, 2.0, 2.0)
    driver = BalloonDriver(vm)
    # ja esta no minimo: nao pode inflar.
    actual = driver.inflate(1.0)
    assert actual == 0.0
    assert vm.backed_memory_gb == 2.0
    assert vm.reclaimed_by_balloon_gb == 0.0


def test_balloon_deflate_respects_configured_limit():
    vm = VirtualMachine("vm-1", "Test VM", 4.0, 1.0, 1.0)
    driver = BalloonDriver(vm)
    # Doa tudo possivel ate o minimo: backed 1 -> nao pode mais doar.
    # Para ter algo para devolver, primeiro simulamos reclaimed manualmente
    # nao eh possivel pelo driver; usamos inflate quando houver folga.
    vm2 = VirtualMachine("vm-2", "Test VM 2", 4.0, 1.0, 4.0)
    driver2 = BalloonDriver(vm2)
    driver2.inflate(3.0)  # backed 4->1, reclaimed 3
    # Tentar devolver mais que o headroom (configurado - backed = 3).
    actual = driver2.deflate(10.0)
    assert actual == 3.0
    assert vm2.backed_memory_gb == 4.0
    assert vm2.reclaimed_by_balloon_gb == 0.0


# ---------------------------------------------------------------------------
# Hypervisor
# ---------------------------------------------------------------------------

def test_hypervisor_register_vm_rejects_physical_violation():
    """Registro deve ser rejeitado quando backed das VMs + reserva >
    RAM fisica total."""
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm1 = VirtualMachine("vm-1", "VM1", 8.0, 1.0, 8.0)
    vm2 = VirtualMachine("vm-2", "VM2", 8.0, 1.0, 8.0)
    hv.register_vm(vm1)  # backed total = 8, + reserva 2 = 10 <= 16. OK.

    # vm2 levaria backed total a 16, + reserva 2 = 18 > 16: rejeitado.
    try:
        hv.register_vm(vm2)
        assert False, "deveria lancar ValueError por exceder a RAM fisica"
    except ValueError:
        pass
    assert len(hv.vms) == 1


def test_hypervisor_host_free_negative_when_violated():
    """host_free_memory_gb nao deve mascarar uma violacao fisica."""
    # Criamos o hipervisor e injetamos backed fora da restricao diretamente
    # para confirmar que host_free retorna o valor bruto (negativo).
    hv = Hypervisor(total_ram_gb=10.0, host_reservation_gb=2.0)
    vm = VirtualMachine("vm-1", "VM1", 10.0, 0.0, 10.0)
    # Forcar backed acima do permitido sem passar por register_vm validado:
    hv.vms.append(vm)
    hv.drivers[vm.id] = BalloonDriver(vm)
    free = hv.host_free_memory_gb()
    assert free == 10.0 - 2.0 - 10.0  # = -2.0 (nao mascarado em zero)
    try:
        hv.validate_physical_constraint()
        assert False, "deveria lancar RuntimeError"
    except RuntimeError:
        pass


def test_hypervisor_redistribute_donor_preserves_demand():
    """A VM doadora doa apenas seu excedente, preservando a memoria
    necessaria para sua propria demanda.

    Quando ja ha memoria livre suficiente no host, nao deve ocorrer
    inflacao do balao do doador; a necessidade e atendida pela memoria
    livre existente.
    """
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    # vm-1: backed 4, demanda 1, min 1. Pode doar ate 3, mas nao precisa.
    vm1 = VirtualMachine("vm-1", "Doador", 4.0, 1.0, 4.0)
    vm1.update_demand(1.0)
    # vm-2: backed 2, demanda 6, min 1. Necessita de ate 4.
    vm2 = VirtualMachine("vm-2", "Necessitada", 8.0, 1.0, 2.0)
    vm2.update_demand(6.0)
    hv.register_vm(vm1)
    hv.register_vm(vm2)

    # host_free = 16 - 2 - (4 + 2) = 8 GB, suficiente para atender o
    # deficit de 4 GB sem nenhuma inflacao.
    assert hv.host_free_memory_gb() == 8.0

    result = hv.redistribute()

    # Nenhuma inflacao necessaria: memoria livre ja basta.
    assert result["inflation_ops"] == 0
    assert result["inflated_total_gb"] == 0.0
    # Doador nao e alterado: backed mantido em 4, demanda preservada em 1.
    assert vm1.backed_memory_gb == 4.0
    assert vm1.current_demand_gb == 1.0
    # Necessitada recebe alocacao da memoria livre do host.
    assert result["allocation_ops"] == 1
    assert result["allocated_total_gb"] == 4.0
    assert vm2.backed_memory_gb == 6.0
    # Memoria livre do host: 8 - 4 = 4 GB.
    assert hv.host_free_memory_gb() == 4.0


def test_hypervisor_no_free_memory_no_allocation():
    """Sem memoria livre do host e sem doadores, nao ocorre alocacao."""
    hv = Hypervisor(total_ram_gb=10.0, host_reservation_gb=2.0)
    # backed total 8 + reserva 2 = 10. host_free = 0.
    vm1 = VirtualMachine("vm-1", "VM1", 8.0, 1.0, 4.0)
    vm1.update_demand(8.0)  # deficit 4
    # vm-2: backed == demanda => sem excedente recuperavel, nao e doadora.
    vm2 = VirtualMachine("vm-2", "VM2", 4.0, 1.0, 4.0)
    vm2.update_demand(4.0)
    hv.register_vm(vm1)
    hv.register_vm(vm2)

    assert hv.host_free_memory_gb() == 0.0
    result = hv.redistribute()
    assert result["allocated_total_gb"] == 0.0
    assert result["allocation_ops"] == 0
    assert result["inflation_ops"] == 0
    assert vm1.backed_memory_gb == 4.0  # nao recebeu memoria
    assert vm1.deficit_gb() == 4.0


def test_hypervisor_determinism():
    """Mesmo estado inicial e cronograma de demanda => resultado igual."""
    def run_once():
        hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
        a = VirtualMachine("vm-a", "A", 6.0, 1.0, 6.0)
        a.update_demand(2.0)
        b = VirtualMachine("vm-b", "B", 6.0, 1.0, 2.0)
        b.update_demand(6.0)
        hv.register_vm(a)
        hv.register_vm(b)
        return hv.redistribute(), (a.backed_memory_gb, b.backed_memory_gb)

    r1 = run_once()
    r2 = run_once()
    assert r1 == r2


# ---------------------------------------------------------------------------
# Simulator / scenarios
# ---------------------------------------------------------------------------

def test_simulator_runs_scenario():
    sim = Simulator("scenarios/basic.json")
    metrics = sim.run(use_ballooning=True)
    assert len(metrics.cycle_records) == sim.cycles
    assert metrics.summary()["total_cycles"] == sim.cycles


def test_simulator_comparison_modes():
    sim = Simulator("scenarios/basic.json")
    with_b, without_b = sim.run_comparison()
    assert len(with_b.cycle_records) == sim.cycles
    assert len(without_b.cycle_records) == sim.cycles
    # Sem ballooning nao deve ter operacoes.
    for rec in without_b.cycle_records:
        assert rec["inflation_ops"] == 0
        assert rec["allocation_ops"] == 0
        assert rec["deflation_ops"] == 0


def test_simulator_all_scenarios_run():
    for name in ["basic", "dynamic", "overload"]:
        sim = Simulator(f"scenarios/{name}.json")
        with_b, without_b = sim.run_comparison()
        assert len(with_b.cycle_records) == sim.cycles
        assert len(without_b.cycle_records) == sim.cycles
        # A restricao fisica nunca deve ser violada.
        for rec in with_b.cycle_records:
            assert rec["total_backed_gb"] + sim.host_reservation_gb <= (
                sim.total_ram_gb + 1e-9
            )
        for rec in without_b.cycle_records:
            assert rec["total_backed_gb"] + sim.host_reservation_gb <= (
                sim.total_ram_gb + 1e-9
            )


# ---------------------------------------------------------------------------
# Cenario basic - rebalanceamento por Memory Ballooning
# ---------------------------------------------------------------------------

def _build_basic_hypervisor_cycle_1():
    """Constrói o hipervisor do cenario basic com a demanda do ciclo 1 aplicada."""
    sim = Simulator("scenarios/basic.json")
    vms = sim._build_vms()
    hv = sim._build_hypervisor(vms)
    sim._apply_demand(vms, 1)
    return sim, hv, vms


def test_basic_scenario_initial_parameters():
    """Verifica os parametros iniciais do cenario basic (host e VMs)."""
    sim = Simulator("scenarios/basic.json")

    # Host fisico.
    assert sim.total_ram_gb == 16.0
    assert sim.host_reservation_gb == 2.0
    assert sim.total_ram_gb - sim.host_reservation_gb == 14.0
    assert sim.cycles == 3

    vms = {cfg["id"]: cfg for cfg in sim.vm_configs}

    # VM1: configurado 6 GB, backing inicial 4 GB, demanda 5 GB (ciclo 1).
    assert vms["vm-1"]["configured_memory_gb"] == 6.0
    assert vms["vm-1"]["initial_backed_gb"] == 4.0
    assert sim.demand_schedule["vm-1"][0] == 5.0

    # VM2: configurado 6 GB, backing inicial 6 GB, demanda 2 GB (ciclo 1).
    assert vms["vm-2"]["configured_memory_gb"] == 6.0
    assert vms["vm-2"]["initial_backed_gb"] == 6.0
    assert sim.demand_schedule["vm-2"][0] == 2.0

    # VM3: configurado 4 GB, backing inicial 4 GB, demanda 3 GB (ciclo 1).
    assert vms["vm-3"]["configured_memory_gb"] == 4.0
    assert vms["vm-3"]["initial_backed_gb"] == 4.0
    assert sim.demand_schedule["vm-3"][0] == 3.0

    # Memoria livre inicial do host = 0 GB (as 14 GB disponiveis estao respaldadas).
    initial_backed = sum(float(cfg["initial_backed_gb"]) for cfg in sim.vm_configs)
    assert sim.total_ram_gb - sim.host_reservation_gb - initial_backed == 0.0


def test_basic_scenario_cycle1_deficit_and_reclaimable():
    """VM1 apresenta deficit de 1 GB e VM2 excedente recuperavel de 4 GB."""
    _, hv, vms = _build_basic_hypervisor_cycle_1()

    vm1 = hv._find_vm("vm-1")
    vm2 = hv._find_vm("vm-2")
    vm3 = hv._find_vm("vm-3")

    assert vm1.backed_memory_gb == 4.0
    assert vm1.current_demand_gb == 5.0
    assert vm1.deficit_gb() == 1.0

    assert vm2.backed_memory_gb == 6.0
    assert vm2.current_demand_gb == 2.0
    assert vm2.max_reclaimable_gb() == 4.0

    assert vm3.backed_memory_gb == 4.0
    assert vm3.current_demand_gb == 3.0

    assert hv.host_free_memory_gb() == 0.0


def test_basic_scenario_cycle1_inflation_of_vm2():
    """O driver de VM2 infla o balao em 1 GB; nao ha deflacao (sem transferencia direta)."""
    _, hv, vms = _build_basic_hypervisor_cycle_1()
    result = hv.redistribute()

    assert result["inflation_ops"] == 1
    assert result["inflated_total_gb"] == 1.0
    assert result["deflation_ops"] == 0

    vm2 = hv._find_vm("vm-2")
    vm1 = hv._find_vm("vm-1")

    # VM2 doou 1 GB via inflacao: backed 6 -> 5, reclaimed 0 -> 1.
    assert vm2.backed_memory_gb == 5.0
    assert vm2.reclaimed_by_balloon_gb == 1.0
    # VM1 nao doou nada (reclaimed mantido em 0).
    assert vm1.reclaimed_by_balloon_gb == 0.0


def test_basic_scenario_cycle1_allocation_to_vm1():
    """O hipervisor aloca 1 GB de backing livre do host para VM1."""
    _, hv, vms = _build_basic_hypervisor_cycle_1()
    result = hv.redistribute()

    assert result["allocation_ops"] == 1
    assert result["allocated_total_gb"] == 1.0

    vm1 = hv._find_vm("vm-1")
    # VM1 recebeu 1 GB via alocacao de backing (nao por desinflacao do proprio balao).
    assert vm1.backed_memory_gb == 5.0
    assert vm1.reclaimed_by_balloon_gb == 0.0


def test_basic_scenario_cycle1_final_state():
    """Estado apos o rebalanceamento do ciclo 1."""
    _, hv, vms = _build_basic_hypervisor_cycle_1()
    hv.redistribute()

    vm1 = hv._find_vm("vm-1")
    vm2 = hv._find_vm("vm-2")
    vm3 = hv._find_vm("vm-3")

    assert vm1.backed_memory_gb == 5.0
    assert vm2.backed_memory_gb == 5.0
    assert vm3.backed_memory_gb == 4.0

    assert hv.host_free_memory_gb() == 0.0
    assert sum(v.reclaimed_by_balloon_gb for v in vms) == 1.0
    assert sum(v.deficit_gb() for v in vms) == 0.0


def test_basic_scenario_physical_limits_preserved():
    """A restricao fisica do host e respeitada em todos os ciclos."""
    sim = Simulator("scenarios/basic.json")
    with_b, _ = sim.run_comparison()
    for rec in with_b.cycle_records:
        assert rec["total_backed_gb"] + sim.host_reservation_gb <= sim.total_ram_gb + 1e-9
        assert rec["host_free_gb"] >= 0.0


def test_basic_scenario_full_run_expected_results():
    """Execucao completa do cenario basic produz os resultados esperados."""
    sim = Simulator("scenarios/basic.json")
    with_b, without_b = sim.run_comparison()
    last = with_b.cycle_records[-1]
    per_vm = last["per_vm"]

    # Backing final por VM.
    assert per_vm["vm-1"]["backed_gb"] == 5.0
    assert per_vm["vm-2"]["backed_gb"] == 5.0
    assert per_vm["vm-3"]["backed_gb"] == 4.0

    # Memoria livre do host e memoria recuperada pelo balao de VM2.
    assert last["host_free_gb"] == 0.0
    assert last["total_reclaimed_gb"] == 1.0
    assert per_vm["vm-2"]["inflated_gb"] == 1.0

    # Atendimento integral da demanda.
    assert last["total_unmet_gb"] == 0.0
    assert last["service_rate"] == 1.0

    # Nenhuma transferencia direta de memoria entre VMs: nao ha deflacao de baloes proprios.
    total_deflation_ops = sum(r["deflation_ops"] for r in with_b.cycle_records)
    assert total_deflation_ops == 0

    # Limites fisicos preservados em todos os ciclos.
    for rec in with_b.cycle_records:
        assert rec["total_backed_gb"] + sim.host_reservation_gb <= sim.total_ram_gb + 1e-9
        assert rec["host_free_gb"] >= 0.0


# ---------------------------------------------------------------------------
# Deflacao do balao integrada ao hipervisor
# ---------------------------------------------------------------------------

def _build_hypervisor_with_vms(vm_specs):
    """Constrói um hipervisor com VMs a partir de uma lista de dicts.

    Cada dict deve conter: id, name, configured, min, initial_backed.
    A demanda deve ser ajustada apos a construcao via update_demand.
    """
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    for spec in vm_specs:
        vm = VirtualMachine(
            vm_id=spec["id"],
            name=spec["name"],
            configured_memory_gb=spec["configured"],
            min_memory_gb=spec.get("min", 0.0),
            initial_backed_gb=spec["initial_backed"],
        )
        hv.register_vm(vm)
    return hv


def test_deflation_blocked_without_free_host_memory():
    """Deflacao deve ser bloqueada quando nao ha memoria fisica livre (H=0).

    Mesmo com uma VM que tenha balao inflado e demanda nao atendida,
    a deflacao nao ocorre se H = 0. Nao ha doadores, entao nada e
    liberado e nada e alocado; H permanece 0.
    """
    # VM1: B=6, D=8, C=10 (deficit 2, balao 2). VM2: B=8, D=8, C=10 (sem superavit).
    # Total backed = 14 => H = 0. Nao ha doadores.
    hv = _build_hypervisor_with_vms([
        {"id": "vm-1", "name": "VM1", "configured": 10.0, "initial_backed": 6.0},
        {"id": "vm-2", "name": "VM2", "configured": 10.0, "initial_backed": 8.0},
    ])
    assert hv.host_free_memory_gb() == 0.0

    vm1 = hv._find_vm("vm-1")
    vm1.update_demand(8.0)  # D1=8 > B1=6 => deficit 2, tem balao inflado.
    vm1.reclaimed_by_balloon_gb = 2.0
    vm2 = hv._find_vm("vm-2")
    vm2.update_demand(8.0)  # D2=8 = B2 => sem superavit, nao e doadora

    result = hv.redistribute()

    # Sem doadores e com H=0: nada e liberado, nada e alocado, deflacao bloqueada.
    assert result["inflation_ops"] == 0
    assert result["allocation_ops"] == 0
    assert result["deflation_ops"] == 0
    assert result["deflated_total_gb"] == 0.0
    assert vm1.backed_memory_gb == 6.0
    assert vm1.reclaimed_by_balloon_gb == 2.0
    assert hv.host_free_memory_gb() == 0.0


def test_deflation_with_sufficient_free_memory():
    """Deflacao ocorre quando ha memoria fisica livre e VM tem balao + deficit.

    Usamos VMs sem superavit (nao doadoras) para isolar a deflacao na Fase 3.
    """
    # VM1: B=4, L=2, C=6, D=6 (deficit 2, balao 2). VM2: B=6, D=6 (sem superavit).
    # Total backed = 10 => H = 4.
    hv = _build_hypervisor_with_vms([
        {"id": "vm-1", "name": "VM1", "configured": 6.0, "initial_backed": 4.0},
        {"id": "vm-2", "name": "VM2", "configured": 6.0, "initial_backed": 6.0},
    ])
    assert hv.host_free_memory_gb() == 4.0

    vm1 = hv._find_vm("vm-1")
    vm1.update_demand(6.0)  # D1=6 > B1=4 => deficit 2.
    vm1.reclaimed_by_balloon_gb = 2.0  # balao inflado previamente
    vm2 = hv._find_vm("vm-2")
    vm2.update_demand(6.0)  # D2=6 = B2 => sem superavit, nao e doadora

    result = hv.redistribute()

    # Nenhum doador => nenhuma inflacao. Nenhum espaco real (B+L=C) => nenhuma alocacao.
    # Fase 3: VM1 desinfla min(L=2, D-B=2, H=4, C-B=2) = 2 GB.
    assert result["inflation_ops"] == 0
    assert result["allocation_ops"] == 0
    assert result["deflation_ops"] == 1
    assert result["deflated_total_gb"] == 2.0
    assert vm1.backed_memory_gb == 6.0      # B: 4 -> 6
    assert vm1.reclaimed_by_balloon_gb == 0.0  # L: 2 -> 0
    assert hv.host_free_memory_gb() == 2.0      # H: 4 -> 2


def test_deflation_cannot_exceed_balloon_amount():
    """Nao e possivel desinflar mais memoria do que a VM ja cediu (L)."""
    hv = _build_hypervisor_with_vms([
        {"id": "vm-1", "name": "VM1", "configured": 6.0, "initial_backed": 4.0},
    ])
    hv.host_free_memory_gb()  # H = 10 GB livres
    vm1 = hv._find_vm("vm-1")
    vm1.update_demand(6.0)
    vm1.reclaimed_by_balloon_gb = 2.0  # so 2 GB foram cedidos

    result = hv.redistribute()

    # Limite por L = 2 GB, mesmo que D-B = 2 e H = 10.
    assert result["deflated_total_gb"] == 2.0
    assert result["deflation_ops"] == 1
    assert vm1.backed_memory_gb == 6.0
    assert vm1.reclaimed_by_balloon_gb == 0.0


def test_deflation_is_per_vm_own_balloon_only():
    """Uma VM nao pode desinflar o balao de outra VM; cada driver e independente.

    Apenas a VM com balao inflado e deficit pode desinflar o proprio balao.
    Fluxo completo: Fase 2 aloca 2 GB para VM1 (espaco real = C-B-L = 2),
    depois Fase 3 desinfla 2 GB do proprio balao de VM1.
    """
    # VM1: B=4, L=2, C=8, D=8 (deficit 4, balao 2). VM2: B=6, D=6, C=8 (sem superavit, sem balao).
    # Total backed = 10 => H = 4. Nao ha doadores.
    hv = _build_hypervisor_with_vms([
        {"id": "vm-1", "name": "VM1", "configured": 8.0, "initial_backed": 4.0},
        {"id": "vm-2", "name": "VM2", "configured": 8.0, "initial_backed": 6.0},
    ])
    assert hv.host_free_memory_gb() == 4.0

    vm1 = hv._find_vm("vm-1")
    vm1.update_demand(8.0)  # D1=8 > B1=4 => deficit 4.
    vm1.reclaimed_by_balloon_gb = 2.0  # balao inflado previamente
    vm2 = hv._find_vm("vm-2")
    vm2.update_demand(6.0)  # D2=6 = B2 => sem deficit, sem balao

    result = hv.redistribute()

    # Nao ha doadores (sem inflacao). Fase 2 aloca 2 GB para VM1 (espaco real = 2).
    # Fase 3: VM1 desinfla 2 GB do proprio balao (min(L=2, D-B=2, H=2, C-B=2)).
    assert result["inflation_ops"] == 0
    assert result["allocation_ops"] == 1
    assert result["allocated_total_gb"] == 2.0
    assert result["deflation_ops"] == 1
    assert result["deflated_total_gb"] == 2.0
    assert vm1.backed_memory_gb == 8.0      # B: 4 -> 6 (alocacao) -> 8 (deflacao)
    assert vm1.reclaimed_by_balloon_gb == 0.0  # L: 2 -> 0
    assert vm2.backed_memory_gb == 6.0   # inalterado
    assert vm2.reclaimed_by_balloon_gb == 0.0
    assert hv.host_free_memory_gb() == 0.0   # H: 4 -> 2 (alocacao) -> 0 (deflacao)


def test_deflation_updates_backing_and_balloon_state():
    """Deflacao diminui L e aumenta B da propria VM na mesma quantidade, e consome H.

    Estado inicial valido: B=4, L=3, C=8 => B+L=7 <= C.
    Fluxo: Fase 2 aloca 1 GB (espaco real = C-B-L = 1), depois Fase 3 desfila 3 GB.
    """
    hv = _build_hypervisor_with_vms([
        {"id": "vm-1", "name": "VM1", "configured": 8.0, "initial_backed": 4.0},
    ])
    # H = 14 - 4 = 10 GB livres.
    vm1 = hv._find_vm("vm-1")
    vm1.update_demand(8.0)  # D=8 > B=4 => deficit 4.
    vm1.reclaimed_by_balloon_gb = 3.0  # balao inflado previamente (B+L=7 <= C=8)

    result = hv.redistribute()

    # Fase 2: espaco real = C - B - L = 8 - 4 - 3 = 1. Aloca 1 GB.
    # Fase 3: delta = min(L=3, D-B=3, H=9, C-B=3) = 3 GB. Desinfla 3 GB.
    assert result["allocation_ops"] == 1
    assert result["allocated_total_gb"] == 1.0
    assert result["deflated_total_gb"] == 3.0
    assert result["deflation_ops"] == 1
    assert vm1.backed_memory_gb == 8.0      # B: 4 -> 5 (aloc) -> 8 (defla)
    assert vm1.reclaimed_by_balloon_gb == 0.0  # L: 3 -> 0
    assert hv.host_free_memory_gb() == 6.0      # H: 10 -> 9 (aloc) -> 6 (defla)
    # Invariante B + L <= C preservado: 8 + 0 = 8 <= 8.
    assert vm1.backed_memory_gb + vm1.reclaimed_by_balloon_gb <= vm1.configured_memory_gb


def _build_dynamic_model_hypervisor():
    """Constrói o hipervisor do rastreamento dinamico (feature/modelagem).

    Valores originais do modelo (nao inventados):
      VM1: C=6 B=4, VM2: C=6 B=6, VM3: C=4 B=4
      Host: RAM=16, Reserva=2, BACKING_MAX=14
    """
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm1 = VirtualMachine("VM1", "VM1", 6.0, 0.0, 4.0)
    vm2 = VirtualMachine("VM2", "VM2", 6.0, 0.0, 6.0)
    vm3 = VirtualMachine("VM3", "VM3", 4.0, 0.0, 4.0)
    hv.register_vm(vm1)
    hv.register_vm(vm2)
    hv.register_vm(vm3)
    return hv, vm1, vm2, vm3


def _apply_dynamic_demand(hv, vm1, vm2, vm3, d1, d2, d3):
    vm1.update_demand(d1)
    vm2.update_demand(d2)
    vm3.update_demand(d3)


def test_dynamic_scenario_deflation_sequence():
    """Execucao da sequencia dinamica esperada (ciclos 1-3 do modelo).

    Ciclo 1: VM2 infla 1 GB, doado para VM1. (Nenhuma deflacao.)
    Ciclo 2: VM1 doa 1 GB (inflacao); VM2 desinfla 1 GB limitada por H=1.
    Ciclo 3: VM2 doa 1 GB para VM1. (Nenhuma deflacao.)
    """
    hv, vm1, vm2, vm3 = _build_dynamic_model_hypervisor()
    results = []

    # ----- Ciclo 1: D = {VM1: 5, VM2: 2, VM3: 3} -----
    _apply_dynamic_demand(hv, vm1, vm2, vm3, 5.0, 2.0, 3.0)
    r1 = hv.redistribute()
    results.append(("ciclo 1", r1, (vm1.backed_memory_gb, vm1.reclaimed_by_balloon_gb),
                        (vm2.backed_memory_gb, vm2.reclaimed_by_balloon_gb),
                        (vm3.backed_memory_gb, vm3.reclaimed_by_balloon_gb),
                        hv.host_free_memory_gb()))

    # Ciclo 1: VM2 doa 1 GB para VM1.
    assert r1["inflation_ops"] == 1
    assert r1["inflated_total_gb"] == 1.0
    assert r1["deflation_ops"] == 0
    assert r1["deflated_total_gb"] == 0.0
    assert r1["allocation_ops"] == 1
    assert r1["allocated_total_gb"] == 1.0
    assert vm1.backed_memory_gb == 5.0
    assert vm1.reclaimed_by_balloon_gb == 0.0
    assert vm2.backed_memory_gb == 5.0
    assert vm2.reclaimed_by_balloon_gb == 1.0
    assert vm3.backed_memory_gb == 4.0
    assert hv.host_free_memory_gb() == 0.0

    # ----- Ciclo 2: D = {VM1: 3, VM2: 6, VM3: 3} -----
    _apply_dynamic_demand(hv, vm1, vm2, vm3, 3.0, 6.0, 3.0)
    r2 = hv.redistribute()
    results.append(("ciclo 2", r2, (vm1.backed_memory_gb, vm1.reclaimed_by_balloon_gb),
                        (vm2.backed_memory_gb, vm2.reclaimed_by_balloon_gb),
                        (vm3.backed_memory_gb, vm3.reclaimed_by_balloon_gb),
                        hv.host_free_memory_gb()))

    # Ciclo 2: VM1 doa 1 GB (inflacao); VM2 desinfla 1 GB limitada por H=1.
    assert r2["inflation_ops"] == 1
    assert r2["inflated_total_gb"] == 1.0
    assert r2["deflation_ops"] == 1
    assert r2["deflated_total_gb"] == 1.0
    assert r2["allocation_ops"] == 0  # alocacao para VM2 bloqueada (B+L=C)
    assert vm1.backed_memory_gb == 4.0
    assert vm1.reclaimed_by_balloon_gb == 1.0
    assert vm2.backed_memory_gb == 6.0
    assert vm2.reclaimed_by_balloon_gb == 0.0
    assert vm3.backed_memory_gb == 4.0
    assert hv.host_free_memory_gb() == 0.0

    # ----- Ciclo 3: D = {VM1: 5, VM2: 2, VM3: 3} -----
    _apply_dynamic_demand(hv, vm1, vm2, vm3, 5.0, 2.0, 3.0)
    r3 = hv.redistribute()
    results.append(("ciclo 3", r3, (vm1.backed_memory_gb, vm1.reclaimed_by_balloon_gb),
                        (vm2.backed_memory_gb, vm2.reclaimed_by_balloon_gb),
                        (vm3.backed_memory_gb, vm3.reclaimed_by_balloon_gb),
                        hv.host_free_memory_gb()))

    # Ciclo 3: VM2 doa 1 GB para VM1 (alocacao direta).
    assert r3["inflation_ops"] == 1
    assert r3["inflated_total_gb"] == 1.0
    assert r3["deflation_ops"] == 0
    assert r3["deflated_total_gb"] == 0.0
    assert r3["allocation_ops"] == 1
    assert r3["allocated_total_gb"] == 1.0
    assert vm1.backed_memory_gb == 5.0
    assert vm1.reclaimed_by_balloon_gb == 1.0  # balao persiste do ciclo 2
    assert vm2.backed_memory_gb == 5.0
    assert vm2.reclaimed_by_balloon_gb == 1.0  # novo balao criado
    assert vm3.backed_memory_gb == 4.0
    assert hv.host_free_memory_gb() == 0.0

    # Invariantes fisicas em todos os ciclos.
    for ciclo_nome, rec, _, _, _, h in results:
        total_backed = sum(v.backed_memory_gb for v in hv.vms)
        assert total_backed + 2.0 <= 16.0 + 1e-9  # B + reserva <= RAM
        assert h >= 0.0
        for v in hv.vms:
            assert v.backed_memory_gb + v.reclaimed_by_balloon_gb <= v.configured_memory_gb + 1e-9

    # Resumo esperado do modelo.
    total_inflations = sum(r["inflation_ops"] for _, r, _, _, _, _ in results)
    total_deflations = sum(r["deflation_ops"] for _, r, _, _, _, _ in results)
    assert total_inflations == 3
    assert total_deflations == 1


# ---------------------------------------------------------------------------
# Integracao: cenario dinamico carregado via Simulator a partir do JSON
# ---------------------------------------------------------------------------

def test_dynamic_scenario_integration_via_json():
    """Carrega scenarios/dynamic.json via Simulator e valida ciclo a ciclo.

    Valida:
      1. backing e memoria recuperada pelo balao de cada VM;
      2. memoria livre do host (H) e demanda nao atendida (NA);
      3. quantidades de inflacao, alocacao e deflacao por ciclo;
      4. invariantes B + L <= C para cada VM e soma(B) + reserva <= RAM total.

    Nao reconstrói as VMs manualmente: carrega o proprio arquivo JSON
    usado na execucao real.
    """
    sim = Simulator("scenarios/dynamic.json")
    with_b, without_b = sim.run_comparison()

    assert len(with_b.cycle_records) == sim.cycles == 3
    assert len(without_b.cycle_records) == sim.cycles == 3

    # Mapa id -> configuracao para recuperar C de cada VM.
    cfg_by_id = {cfg["id"]: cfg for cfg in sim.vm_configs}

    # Esperados ciclo a ciclo (modelo aprovado, feature/modelagem).
    expected = [
        {
            "cycle": 1,
            "demand": {"vm-1": 5.0, "vm-2": 2.0, "vm-3": 3.0},
            "backed": {"vm-1": 5.0, "vm-2": 5.0, "vm-3": 4.0},
            "reclaimed": {"vm-1": 0.0, "vm-2": 1.0, "vm-3": 0.0},
            "unmet": 0.0,
            "host_free": 0.0,
            "inflation_ops": 1,
            "allocation_ops": 1,
            "deflation_ops": 0,
        },
        {
            "cycle": 2,
            "demand": {"vm-1": 3.0, "vm-2": 6.0, "vm-3": 3.0},
            "backed": {"vm-1": 4.0, "vm-2": 6.0, "vm-3": 4.0},
            "reclaimed": {"vm-1": 1.0, "vm-2": 0.0, "vm-3": 0.0},
            "unmet": 0.0,
            "host_free": 0.0,
            "inflation_ops": 1,
            "allocation_ops": 0,
            "deflation_ops": 1,
        },
        {
            "cycle": 3,
            "demand": {"vm-1": 5.0, "vm-2": 2.0, "vm-3": 3.0},
            "backed": {"vm-1": 5.0, "vm-2": 5.0, "vm-3": 4.0},
            "reclaimed": {"vm-1": 1.0, "vm-2": 1.0, "vm-3": 0.0},
            "unmet": 0.0,
            "host_free": 0.0,
            "inflation_ops": 1,
            "allocation_ops": 1,
            "deflation_ops": 0,
        },
    ]

    total_inflation = 0
    total_allocation = 0
    total_deflation = 0

    for rec, exp in zip(with_b.cycle_records, expected):
        assert rec["cycle"] == exp["cycle"]
        assert rec["total_unmet_gb"] == exp["unmet"]
        assert rec["host_free_gb"] == exp["host_free"]
        assert rec["inflation_ops"] == exp["inflation_ops"]
        assert rec["allocation_ops"] == exp["allocation_ops"]
        assert rec["deflation_ops"] == exp["deflation_ops"]

        total_inflation += rec["inflation_ops"]
        total_allocation += rec["allocation_ops"]
        total_deflation += rec["deflation_ops"]

        # Por ciclo: backing, reclaimed, demanda de cada VM.
        for vm_id in ("vm-1", "vm-2", "vm-3"):
            data = rec["per_vm"][vm_id]
            cfg = cfg_by_id[vm_id]
            configured = cfg["configured_memory_gb"]

            assert data["demand_gb"] == exp["demand"][vm_id], (
                f"Ciclo {rec['cycle']}, {vm_id}: demanda "
                f"{data['demand_gb']} != {exp['demand'][vm_id]}"
            )
            assert data["backed_gb"] == exp["backed"][vm_id], (
                f"Ciclo {rec['cycle']}, {vm_id}: backed "
                f"{data['backed_gb']} != {exp['backed'][vm_id]}"
            )
            assert data["inflated_gb"] == exp["reclaimed"][vm_id], (
                f"Ciclo {rec['cycle']}, {vm_id}: reclaimed "
                f"{data['inflated_gb']} != {exp['reclaimed'][vm_id]}"
            )

            # Invariante B + L <= C para cada VM.
            assert (
                data["backed_gb"] + data["inflated_gb"]
                <= configured + 1e-9
            ), (
                f"Ciclo {rec['cycle']}, {vm_id}: "
                f"B={data['backed_gb']} + L={data['inflated_gb']} > C={configured}"
            )

    # Invariante física do host: soma(B) + reserva <= RAM total.
    for rec in with_b.cycle_records:
        assert (
            rec["total_backed_gb"] + sim.host_reservation_gb
            <= sim.total_ram_gb + 1e-9
        ), (
            f"Ciclo {rec['cycle']}: soma(B) + reserva excede RAM total"
        )
        assert rec["host_free_gb"] >= 0.0

    # Totais do cenario.
    assert total_inflation == 3
    assert total_allocation == 2
    assert total_deflation == 1

    # Modo baseline (sem ballooning): nenhuma operacao.
    for rec in without_b.cycle_records:
        assert rec["inflation_ops"] == 0
        assert rec["allocation_ops"] == 0
        assert rec["deflation_ops"] == 0
        assert rec["host_free_gb"] == 0.0


# ---------------------------------------------------------------------------
# Logica de recuperacao: usar memoria livre do host primeiro, inflacao apenas
# para o restante (correcao do hipervisor)
# ---------------------------------------------------------------------------

def test_no_inflation_when_free_memory_sufficient():
    """Exemplo 1: memoria livre (3 GB) eh suficiente para o deficit (2 GB).

    Resultado esperado:
      - Usar 2 GB da memoria livre existente.
      - Nao realizar nenhuma inflacao.
      - Nao recuperar memoria desnecessariamente.
      - Restar 1 GB de memoria livre no host.
    """
    # VM1: backed=6, demanda=2, C=8 (sem deficit, sera doadora com S=4).
    # VM2: backed=4, demanda=6, C=8 (deficit 2).
    # Total backed = 10 => H = 14 - 10 = 4 GB.
    # Ajustamos para ter exatamente H=3: adicionamos uma terceira VM respaldando 1 GB.
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm1 = VirtualMachine("vm-1", "Doadora", 8.0, 0.0, 6.0)
    vm1.update_demand(2.0)  # sem deficit, superavit 4
    vm2 = VirtualMachine("vm-2", "Necessitada", 8.0, 0.0, 4.0)
    vm2.update_demand(6.0)  # deficit 2
    vm3 = VirtualMachine("vm-3", "Ocupante", 4.0, 0.0, 1.0)
    vm3.update_demand(1.0)  # sem deficit
    hv.register_vm(vm1)
    hv.register_vm(vm2)
    hv.register_vm(vm3)

    assert hv.host_free_memory_gb() == 3.0

    result = hv.redistribute()

    # Memoria livre eh suficiente para o deficit de 2 GB: nenhuma inflacao.
    assert result["inflation_ops"] == 0
    assert result["inflated_total_gb"] == 0.0
    # Nao recupera memoria desnecessariamente.
    assert vm1.backed_memory_gb == 6.0  # inalterado
    assert vm1.reclaimed_by_balloon_gb == 0.0
    # VM2 recebe 2 GB da memoria livre.
    assert result["allocation_ops"] == 1
    assert result["allocated_total_gb"] == 2.0
    assert vm2.backed_memory_gb == 6.0
    # Memoria livre restante: 3 - 2 = 1 GB.
    assert hv.host_free_memory_gb() == 1.0
    # Invariante fisica preservada.
    total_backed = sum(v.backed_memory_gb for v in hv.vms)
    assert total_backed + 2.0 <= 16.0 + 1e-9


def test_inflation_only_for_remaining_after_free_memory():
    """Exemplo 2: memoria livre (1 GB) nao eh suficiente para o deficit (3 GB).

    Resultado esperado:
      - Usar inicialmente 1 GB livre.
      - Recuperar apenas mais 2 GB por inflacao.
      - Disponibilizar os 3 GB necessarios para alocacao.
    """
    # VM1: backed=6, demanda=2, C=8 (doadora, S=4).
    # VM2: backed=5, demanda=8, C=8 (deficit 3).
    # Total backed = 11 => H = 14 - 11 = 3 GB... nao, queremos H=1.
    # Ajuste: VM1 backed=7, demanda=2 (S=5); VM2 backed=6, demanda=8 (deficit 2)... 
    # Queremos H=1 e deficit total=3.
    # VM1: backed=6, demanda=2 (S=4); VM2: backed=7, demanda=8 (deficit 1)... deficit so 1.
    # Vamos usar: VM1 backed=6 (S=4), VM2 backed=7 (D=8, deficit 1)... nao da 3.
    # Para H=1: total backed = 13. VM1=6, VM2=7 => 13. VM2 demanda=8 => deficit 1. Nao chega a 3.
    # Precisamos de deficit total 3 com H=1.
    # VM1: backed=6, demanda=2 (S=4, doadora). VM2: backed=7, demanda=8 (deficit 1).
    # Total = 13, H=1. Deficit total = 1. Nao eh 3.
    # Vamos usar 3 VMs para criar H=1 e deficit=3:
    # VM1 (doadora): backed=6, demanda=2, C=8 => S=4
    # VM2 (necessitada): backed=6, demanda=8, C=8 => deficit 2
    # VM3 (necessitada): backed=1, demanda=2, C=8 => deficit 1
    # Total backed = 13 => H = 1. Deficit total = 3.
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm1 = VirtualMachine("vm-1", "Doadora", 8.0, 0.0, 6.0)
    vm1.update_demand(2.0)  # S = 4
    vm2 = VirtualMachine("vm-2", "Necessitada1", 8.0, 0.0, 6.0)
    vm2.update_demand(8.0)  # deficit 2
    vm3 = VirtualMachine("vm-3", "Necessitada2", 8.0, 0.0, 1.0)
    vm3.update_demand(2.0)  # deficit 1
    hv.register_vm(vm1)
    hv.register_vm(vm2)
    hv.register_vm(vm3)

    assert hv.host_free_memory_gb() == 1.0

    result = hv.redistribute()

    # Usa 1 GB livre + recupera 2 GB por inflacao do doador.
    assert result["inflation_ops"] == 1
    assert result["inflated_total_gb"] == 2.0
    # VM1 doa 2 GB (dentro da capacidade de 4).
    assert vm1.backed_memory_gb == 4.0   # B: 6 -> 4
    assert vm1.reclaimed_by_balloon_gb == 2.0
    # Nao recupera mais do que o necessario (so 2 GB, nao 3 ou 4).
    assert result["inflated_total_gb"] == 2.0
    # Os 3 GB necessarios estao disponiveis para alocacao.
    assert result["allocation_ops"] == 2  # uma para cada necessitada
    assert result["allocated_total_gb"] == 3.0
    assert vm2.backed_memory_gb == 8.0   # B: 6 -> 8 (recebeu 2)
    assert vm3.backed_memory_gb == 2.0   # B: 1 -> 2 (recebeu 1)
    # Memoria livre apos tudo: 1 (inicial) + 2 (inflacao) - 3 (alocacao) = 0.
    assert hv.host_free_memory_gb() == 0.0


def test_partial_free_memory_and_partial_donor_capacity():
    """Memoria livre parcial (2 GB) mais capacidade parcial dos doadores.

    Situacao: H=2, deficit total=5, capacidade dos doadores=4.
    Esperado: usar 2 GB livres, recuperar 3 GB por inflacao (limitado por capacidade 4).
    """
    # VM1 (doadora): backed=6, demanda=2, C=8 => S=4
    # VM2 (necessitada): backed=5, demanda=8, C=8 => deficit 3
    # VM3 (necessitada): backed=2, demanda=4, C=8 => deficit 2
    # Total backed = 13 => H = 1... precisamos H=2.
    # Ajuste: VM1=5, VM2=5, VM3=1 => total=11, H=3. Nao.
    # Para H=2: total backed = 12.
    # VM1 (doadora): backed=5, demanda=2, C=8 => S=3
    # VM2 (necessitada): backed=5, demanda=8, C=8 => deficit 3
    # VM3 (necessitada): backed=2, demanda=3, C=8 => deficit 1
    # Total = 12 => H=2. Deficit total = 4. Capacidade = 3.
    # Esperado: usar 2 GB livres, recuperar 2 GB por inflacao (min(2, 3)).
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm1 = VirtualMachine("vm-1", "Doadora", 8.0, 0.0, 5.0)
    vm1.update_demand(2.0)  # S = 3
    vm2 = VirtualMachine("vm-2", "Necessitada1", 8.0, 0.0, 5.0)
    vm2.update_demand(8.0)  # deficit 3
    vm3 = VirtualMachine("vm-3", "Necessitada2", 8.0, 0.0, 2.0)
    vm3.update_demand(3.0)  # deficit 1
    hv.register_vm(vm1)
    hv.register_vm(vm2)
    hv.register_vm(vm3)

    assert hv.host_free_memory_gb() == 2.0

    result = hv.redistribute()

    # Usa 2 GB livres + recupera 2 GB por inflacao (deficit restante = 2, capacidade = 3).
    assert result["inflation_ops"] == 1
    assert result["inflated_total_gb"] == 2.0
    assert vm1.backed_memory_gb == 3.0   # B: 5 -> 3
    assert vm1.reclaimed_by_balloon_gb == 2.0
    # Alocacao dos 4 GB totais (2 livres + 2 recuperados).
    assert result["allocated_total_gb"] == 4.0
    assert vm2.backed_memory_gb == 8.0   # B: 5 -> 8
    assert vm3.backed_memory_gb == 3.0   # B: 2 -> 3
    # Memoria livre final: 2 + 2 - 4 = 0.
    assert hv.host_free_memory_gb() == 0.0


def test_no_deficit_no_operations():
    """Sem deficit de nenhuma versao: nenhuma inflacao, nenhuma alocacao."""
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm1 = VirtualMachine("vm-1", "VM1", 8.0, 0.0, 4.0)
    vm1.update_demand(4.0)  # sem deficit
    vm2 = VirtualMachine("vm-2", "VM2", 8.0, 0.0, 6.0)
    vm2.update_demand(2.0)  # sem deficit (S=4, doadora mas ninguem precisa)
    hv.register_vm(vm1)
    hv.register_vm(vm2)

    assert hv.host_free_memory_gb() == 4.0

    result = hv.redistribute()

    assert result["inflation_ops"] == 0
    assert result["inflated_total_gb"] == 0.0
    assert result["allocation_ops"] == 0
    assert result["allocated_total_gb"] == 0.0
    assert result["deflation_ops"] == 0
    assert result["deflated_total_gb"] == 0.0
    assert vm1.backed_memory_gb == 4.0  # inalterado
    assert vm2.backed_memory_gb == 6.0  # inalterado
    assert hv.host_free_memory_gb() == 4.0  # inalterado


def test_no_donors_no_inflation():
    """Sem doadores: mesmo com deficit, nao ha inflacao; alocacao limitada pelo livre."""
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    # VM1: backed=5, demanda=8, C=8 => deficit 3 (necessitada, nao e doadora)
    # VM2: backed=7, demanda=7, C=8 => sem deficit, sem superavit (nao e doadora)
    # Total backed = 12 => H = 2.
    vm1 = VirtualMachine("vm-1", "Necessitada", 8.0, 0.0, 5.0)
    vm1.update_demand(8.0)  # deficit 3
    vm2 = VirtualMachine("vm-2", "Estavel", 8.0, 0.0, 7.0)
    vm2.update_demand(7.0)  # sem deficit, sem superavit
    hv.register_vm(vm1)
    hv.register_vm(vm2)

    assert hv.host_free_memory_gb() == 2.0

    result = hv.redistribute()

    # Sem doadores: nenhuma inflacao.
    assert result["inflation_ops"] == 0
    assert result["inflated_total_gb"] == 0.0
    # Alocacao limitada pelo memoria livre disponivel (2 GB).
    assert result["allocation_ops"] == 1
    assert result["allocated_total_gb"] == 2.0
    assert vm1.backed_memory_gb == 7.0   # B: 5 -> 7 (recebeu 2 dos 3 necessarios)
    assert hv.host_free_memory_gb() == 0.0


# ---------------------------------------------------------------------------
# Invariante B + L <= C - validacao de limites de memoria das VMs
# ---------------------------------------------------------------------------

def test_allocate_backing_respects_balloon_memory_example1():
    """Exemplo 1 do usuario: C=8, B=7, L=1. Nao ha espaco para alocacao.

    Uma tentativa de alocar 1 GB adicional deve ser recusada (0 GB alocado)
    porque B + L = 8 = C, espaco real = C - B - L = 0.
    """
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm = VirtualMachine("vm-1", "VM1", 8.0, 0.0, 7.0)
    vm.reclaimed_by_balloon_gb = 1.0  # B + L = 8 = C, sem espaco
    hv.register_vm(vm)

    # H = 14 - 7 = 7 GB livres no host, mas a VM nao tem espaco.
    assert hv.host_free_memory_gb() == 7.0

    result_amount = hv.allocate_backing("vm-1", 1.0)

    # Nenhuma alocacao deve ocorrer: espaco real = C - B - L = 0.
    assert result_amount == 0.0
    assert vm.backed_memory_gb == 7.0
    assert vm.reclaimed_by_balloon_gb == 1.0
    assert vm.backed_memory_gb + vm.reclaimed_by_balloon_gb <= vm.configured_memory_gb


def test_allocate_backing_respects_balloon_memory_example2():
    """Exemplo 2 do usuario: C=8, B=6, L=1. Apenas 1 GB disponivel.

    Uma tentativa de alocar 2 GB deve ser limitada a 1 GB
    (espaco real = C - B - L = 1).
    """
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm = VirtualMachine("vm-1", "VM1", 8.0, 0.0, 6.0)
    vm.reclaimed_by_balloon_gb = 1.0  # B + L = 7 <= C = 8
    hv.register_vm(vm)

    # H = 14 - 6 = 8 GB livres no host.
    assert hv.host_free_memory_gb() == 8.0

    result_amount = hv.allocate_backing("vm-1", 2.0)

    # Deve ser limitado a 1 GB (espaco real = C - B - L = 8 - 6 - 1 = 1).
    assert result_amount == 1.0
    assert vm.backed_memory_gb == 7.0   # B: 6 -> 7
    assert vm.reclaimed_by_balloon_gb == 1.0
    assert vm.backed_memory_gb + vm.reclaimed_by_balloon_gb == 8.0  # B + L = C
    assert vm.backed_memory_gb + vm.reclaimed_by_balloon_gb <= vm.configured_memory_gb


def test_inflate_preserves_balloon_limit():
    """Inflacao mantem o invariante B + L <= C."""
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm = VirtualMachine("vm-1", "VM1", 8.0, 1.0, 6.0)
    vm.reclaimed_by_balloon_gb = 1.0  # B + L = 7 <= C = 8
    hv.register_vm(vm)

    driver = hv.drivers["vm-1"]
    actual = driver.inflate(2.0)  # B: 6 -> 4, L: 1 -> 3. B + L = 7 <= 8.

    assert actual == 2.0
    assert vm.backed_memory_gb == 4.0
    assert vm.reclaimed_by_balloon_gb == 3.0
    assert vm.backed_memory_gb + vm.reclaimed_by_balloon_gb <= vm.configured_memory_gb


def test_deflate_preserves_balloon_limit():
    """Deflacao mantem o invariante B + L <= C."""
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm = VirtualMachine("vm-1", "VM1", 8.0, 0.0, 4.0)
    vm.reclaimed_by_balloon_gb = 4.0  # B + L = 8 = C
    hv.register_vm(vm)

    driver = hv.drivers["vm-1"]
    actual = driver.deflate(2.0)  # B: 4 -> 6, L: 4 -> 2. B + L = 8 <= 8.

    assert actual == 2.0
    assert vm.backed_memory_gb == 6.0
    assert vm.reclaimed_by_balloon_gb == 2.0
    assert vm.backed_memory_gb + vm.reclaimed_by_balloon_gb <= vm.configured_memory_gb


def test_inflate_cannot_exceed_balloon_limit():
    """Inflacao nao pode fazer com que B + L exceda C.

    Como a inflacao reduz B e aumenta L na mesma quantidade, B + L e
    conservado. Se o estado inicial eh valido, permanece valido.
    """
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm = VirtualMachine("vm-1", "VM1", 8.0, 0.0, 5.0)
    vm.reclaimed_by_balloon_gb = 3.0  # B + L = 8 = C
    hv.register_vm(vm)

    driver = hv.drivers["vm-1"]
    # Pode inflar ate B atingir min_memory (0): maximo 5 GB.
    actual = driver.inflate(5.0)  # B: 5 -> 0, L: 3 -> 8. B + L = 8 <= 8.

    assert actual == 5.0
    assert vm.backed_memory_gb == 0.0
    assert vm.reclaimed_by_balloon_gb == 8.0
    assert vm.backed_memory_gb + vm.reclaimed_by_balloon_gb <= vm.configured_memory_gb


def test_redistribute_preserves_balloon_limit_all_cycles():
    """Redistribuicao nao viola B + L <= C em nenhuma VM em nenhum ciclo."""
    sim = Simulator("scenarios/dynamic.json")
    with_b, _ = sim.run_comparison()

    for rec in with_b.cycle_records:
        for vm_id, data in rec["per_vm"].items():
            backed = data["backed_gb"]
            reclaimed = data["inflated_gb"]  # reclaimed_by_balloon_gb
            # Reconstruir C a partir da configuracao do cenario
            cfg = next(c for c in sim.vm_configs if c["id"] == vm_id)
            configured = cfg["configured_memory_gb"]
            assert backed + reclaimed <= configured + 1e-9, (
                f"Ciclo {rec['cycle']}, {vm_id}: B={backed} + L={reclaimed} > C={configured}"
            )


def test_scenarios_do_not_generate_invalid_states():
    """Nenhum dos tres cenarios produz estados onde B + L > C."""
    for name in ["basic", "dynamic", "overload"]:
        sim = Simulator(f"scenarios/{name}.json")
        with_b, _ = sim.run_comparison()

        for rec in with_b.cycle_records:
            # Validacao fisica do host
            assert rec["total_backed_gb"] + sim.host_reservation_gb <= sim.total_ram_gb + 1e-9
            assert rec["host_free_gb"] >= 0.0
            # Validacao do invariante B + L <= C para cada VM
            for vm_id, data in rec["per_vm"].items():
                cfg = next(c for c in sim.vm_configs if c["id"] == vm_id)
                configured = cfg["configured_memory_gb"]
                backed = data["backed_gb"]
                reclaimed = data["inflated_gb"]
                assert backed + reclaimed <= configured + 1e-9, (
                    f"Cenario {name}, ciclo {rec['cycle']}, {vm_id}: "
                    f"B={backed} + L={reclaimed} > C={configured}"
                )


# ---------------------------------------------------------------------------
# Cenario overload - sobrecarga de memoria
# ---------------------------------------------------------------------------

def test_overload_scenario_general_parameters():
    """Verifica os parametros gerais do cenario overload."""
    sim = Simulator("scenarios/overload.json")

    # Host fisico.
    assert sim.total_ram_gb == 16.0
    assert sim.host_reservation_gb == 2.0
    assert sim.total_ram_gb - sim.host_reservation_gb == 14.0
    assert sim.cycles == 5

    # Quantidade de VMs: 3.
    assert len(sim.vm_configs) == 3

    vm_configs = {cfg["id"]: cfg for cfg in sim.vm_configs}

    # VM1: C=6, B=4, min=2.
    assert vm_configs["vm-1"]["configured_memory_gb"] == 6.0
    assert vm_configs["vm-1"]["min_memory_gb"] == 2.0
    assert vm_configs["vm-1"]["initial_backed_gb"] == 4.0

    # VM2: C=6, B=6, min=2.
    assert vm_configs["vm-2"]["configured_memory_gb"] == 6.0
    assert vm_configs["vm-2"]["min_memory_gb"] == 2.0
    assert vm_configs["vm-2"]["initial_backed_gb"] == 6.0

    # VM3: C=4, B=4, min=2.
    assert vm_configs["vm-3"]["configured_memory_gb"] == 4.0
    assert vm_configs["vm-3"]["min_memory_gb"] == 2.0
    assert vm_configs["vm-3"]["initial_backed_gb"] == 4.0

    # Memoria livre inicial do host = 0 GB (backing total = 14 = BACKING_MAX).
    initial_backed = sum(float(cfg["initial_backed_gb"]) for cfg in sim.vm_configs)
    assert initial_backed == 14.0
    assert sim.total_ram_gb - sim.host_reservation_gb - initial_backed == 0.0


def test_overload_scenario_three_vms():
    """Verifica a existencia de tres VMs no cenario overload."""
    sim = Simulator("scenarios/overload.json")
    vm_ids = [cfg["id"] for cfg in sim.vm_configs]
    assert len(vm_ids) == 3
    assert "vm-1" in vm_ids
    assert "vm-2" in vm_ids
    assert "vm-3" in vm_ids


def test_overload_scenario_total_demand():
    """Verifica a demanda total prevista de 18 GB por ciclo."""
    sim = Simulator("scenarios/overload.json")

    for cycle_index in range(sim.cycles):
        cycle_demand = 0.0
        for cfg in sim.vm_configs:
            vm_id = cfg["id"]
            cycle_demand += float(sim.demand_schedule[vm_id][cycle_index])

        assert cycle_demand == 18.0, (
            f"Ciclo {cycle_index + 1}: demanda total = {cycle_demand} GB, esperado 18 GB"
        )


def test_overload_scenario_host_reservation_preserved():
    """Verifica que a reserva de 2 GB do host eh preservada."""
    sim = Simulator("scenarios/overload.json")
    with_b, _ = sim.run_comparison()

    for rec in with_b.cycle_records:
        # soma(backed) + reserva <= RAM total
        assert rec["total_backed_gb"] + sim.host_reservation_gb <= sim.total_ram_gb + 1e-9
        # Reserva sempre 2 GB
        assert sim.host_reservation_gb == 2.0


def test_overload_scenario_physical_backing_limit():
    """Verifica que o backing total nunca excede 14 GB (BACKING_MAX)."""
    sim = Simulator("scenarios/overload.json")
    with_b, _ = sim.run_comparison()

    for rec in with_b.cycle_records:
        assert rec["total_backed_gb"] <= 14.0 + 1e-9
        assert rec["total_backed_gb"] + sim.host_reservation_gb <= sim.total_ram_gb + 1e-9


def test_overload_scenario_comparison_with_without_ballooning():
    """Verifica o comportamento com e sem ballooning no cenario overload."""
    sim = Simulator("scenarios/overload.json")
    with_b, without_b = sim.run_comparison()

    assert len(with_b.cycle_records) == sim.cycles
    assert len(without_b.cycle_records) == sim.cycles

    for rec_w, rec_wo in zip(with_b.cycle_records, without_b.cycle_records):
        # Sem ballooning nao tem operacoes.
        assert rec_wo["inflation_ops"] == 0
        assert rec_wo["allocation_ops"] == 0
        assert rec_wo["deflation_ops"] == 0

        # Com ballooning: sem doadores com superavit, sem memoria livre, entao sem operacoes.
        assert rec_w["inflation_ops"] == 0
        assert rec_w["allocation_ops"] == 0
        assert rec_w["deflation_ops"] == 0

        # Backing total e o mesmo em ambos os modos (14 GB).
        assert rec_w["total_backed_gb"] == rec_wo["total_backed_gb"]
        assert rec_w["total_backed_gb"] == 14.0

        # Demanda nao atendida e a mesma (balonamento nao cria memoria fisica).
        assert rec_w["total_unmet_gb"] == rec_wo["total_unmet_gb"]


def test_overload_scenario_unmet_demand_expected():
    """Verifica que a demanda nao atendida e compatível com a capacidade fisica.

    Modelo esperado:
    - VM1: D=6, B=4, C=6 → NA = 2 (por falta de capacidade fisica, H=0)
    - VM2: D=6, B=6, C=6 → NA = 0
    - VM3: D=6, B=4, C=4 → NA = 2 (2 GB acima do configurado, nao atendivel)
    - Total NA = 4 GB
    - Taxa de atendimento = 14/18 ≈ 77.78%
    """
    sim = Simulator("scenarios/overload.json")
    with_b, _ = sim.run_comparison()

    for rec in with_b.cycle_records:
        # Demanda total = 18 GB.
        assert rec["total_demand_gb"] == 18.0

        # Demanda nao atendida total = 4 GB.
        assert rec["total_unmet_gb"] == 4.0

        # Demanda atendida = 14 GB.
        assert rec["total_demand_met_gb"] == 14.0

        # Taxa de atendimento = 14/18 ≈ 77.78%.
        expected_rate = 14.0 / 18.0
        assert abs(rec["service_rate"] - expected_rate) < 1e-9

        # Memoria livre do host = 0 GB.
        assert rec["host_free_gb"] == 0.0

        # Detalhamento por VM.
        per_vm = rec["per_vm"]
        # VM1: B=4, D=6, NA=2.
        assert per_vm["vm-1"]["backed_gb"] == 4.0
        assert per_vm["vm-1"]["demand_gb"] == 6.0
        assert per_vm["vm-1"]["deficit_gb"] == 2.0
        # VM2: B=6, D=6, NA=0.
        assert per_vm["vm-2"]["backed_gb"] == 6.0
        assert per_vm["vm-2"]["demand_gb"] == 6.0
        assert per_vm["vm-2"]["deficit_gb"] == 0.0
        # VM3: B=4, D=6, C=4 → NA = 2 (2 GB acima do configurado).
        assert per_vm["vm-3"]["backed_gb"] == 4.0
        assert per_vm["vm-3"]["demand_gb"] == 6.0
        assert per_vm["vm-3"]["deficit_gb"] == 2.0


def test_overload_scenario_no_artificial_memory_creation():
    """Verifica que nao ha criacao artificial de memoria fisica.

    O backing total permanece em 14 GB em todos os ciclos e nao ha
    operacoes de inflacao/deflacao/alocacao, pois nao ha doadores com
    superavit nem memoria livre do host.
    """
    sim = Simulator("scenarios/overload.json")
    with_b, _ = sim.run_comparison()

    total_inflation_ops = 0
    total_allocation_ops = 0
    total_deflation_ops = 0

    for rec in with_b.cycle_records:
        total_inflation_ops += rec["inflation_ops"]
        total_allocation_ops += rec["allocation_ops"]
        total_deflation_ops += rec["deflation_ops"]

        # Backing total sempre 14 GB.
        assert rec["total_backed_gb"] == 14.0
        # Memoria livre sempre 0 GB.
        assert rec["host_free_gb"] == 0.0

    assert total_inflation_ops == 0
    assert total_allocation_ops == 0
    assert total_deflation_ops == 0


# ---------------------------------------------------------------------------
# Regressao: diferenca entre demanda nao atendida total (NA) e
# deficit atendivel (Nec) quando a demanda excede o configurado (D > C)
# ---------------------------------------------------------------------------

def test_vm_metrics_when_demand_exceeds_configured():
    """VM com C=4, B=4, D=7: NA=3, acima do configurado=3, dentro do
    configurado (atendivel)=0.
    """
    vm = VirtualMachine("vm-1", "VM1", 4.0, 0.0, 4.0)
    vm.update_demand(7.0)

    # Demanda nao atendida total: max(0, D - B) = max(0, 7 - 4) = 3.
    assert vm.deficit_gb() == 3.0
    # Parcela acima do configurado: max(0, D - C) = max(0, 7 - 4) = 3.
    assert vm.unattended_above_configured_gb() == 3.0
    # Parcela nao atendida dentro do configurado (atendivel):
    # max(0, min(D, C) - B) = max(0, min(7, 4) - 4) = max(0, 4 - 4) = 0.
    assert vm.unattended_within_configured_gb() == 0.0
    assert vm.attainable_deficit_gb() == 0.0
    # Invariante B + L <= C preservado.
    assert vm.backed_memory_gb + vm.reclaimed_by_balloon_gb <= vm.configured_memory_gb


def test_hypervisor_no_inflation_when_demand_exceeds_configured():
    """Caso reproduzido: VM com C=4, B=4, D=7 tem deficit atendivel zero.
    Mesmo havendo doador com superavit, nao deve ocorrer inflacao, pois
    toda a demanda restante e impossivel de atender (limitada por C).
    """
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    # VM limitada: C=4, B=4, D=7 => Nec = 0 (nada atendivel).
    vm_limited = VirtualMachine("vm-limited", "Limitada", 4.0, 0.0, 4.0)
    vm_limited.update_demand(7.0)
    # Doador: C=8, B=6, D=2 => pode doar ate 4 (respeitando min=0 e demanda).
    vm_donor = VirtualMachine("vm-donor", "Doadora", 8.0, 0.0, 6.0)
    vm_donor.update_demand(2.0)
    # Total backed = 10 => H = 4.
    hv.register_vm(vm_limited)
    hv.register_vm(vm_donor)

    assert hv.host_free_memory_gb() == 4.0
    assert vm_limited.attainable_deficit_gb() == 0.0
    assert vm_donor.max_reclaimable_gb() == 4.0

    result = hv.redistribute()

    # Nao deve inflar o doador: deficit atendivel total e zero.
    assert result["inflation_ops"] == 0
    assert result["inflated_total_gb"] == 0.0
    assert result["allocation_ops"] == 0
    assert result["allocated_total_gb"] == 0.0
    assert result["deflation_ops"] == 0
    assert result["deflated_total_gb"] == 0.0

    # Estado inalterado.
    assert vm_limited.backed_memory_gb == 4.0
    assert vm_donor.backed_memory_gb == 6.0
    assert hv.host_free_memory_gb() == 4.0

    # Invariantes fisicas preservadas.
    total_backed = sum(v.backed_memory_gb for v in hv.vms)
    assert total_backed + hv.host_reservation_gb <= hv.total_ram_gb + 1e-9
    for v in hv.vms:
        assert v.backed_memory_gb + v.reclaimed_by_balloon_gb <= v.configured_memory_gb + 1e-9


def test_hypervisor_mixed_scenario_above_configured_and_attainable_deficit():
    """Cenario misto: uma VM acima do configurado (D > C, Nec=0) e outra
    com deficit atendivel (Nec > 0). O doador nao e inflado para a VM
    limitada por C (Nec=0), mas pode ser inflado para atender o deficit
    atendivel real da outra VM depois de esgotada a memoria livre do host.
    """
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    # VM acima do configurado: C=4, B=4, D=7 => Nec = 0, NA = 3.
    vm_above = VirtualMachine("vm-above", "Acima", 4.0, 0.0, 4.0)
    vm_above.update_demand(7.0)
    # VM com deficit atendivel: C=8, B=2, D=6 => Nec = min(6,8) - 2 = 4.
    vm_needy = VirtualMachine("vm-needy", "Necessitada", 8.0, 0.0, 2.0)
    vm_needy.update_demand(6.0)
    # Doador: C=8, B=6, D=2 => pode doar ate 4.
    vm_donor = VirtualMachine("vm-donor", "Doadora", 8.0, 0.0, 6.0)
    vm_donor.update_demand(2.0)
    # Total backed = 12 => H = 2.
    hv.register_vm(vm_above)
    hv.register_vm(vm_needy)
    hv.register_vm(vm_donor)

    assert hv.host_free_memory_gb() == 2.0
    assert vm_above.attainable_deficit_gb() == 0.0
    assert vm_needy.attainable_deficit_gb() == 4.0
    assert vm_donor.max_reclaimable_gb() == 4.0

    result = hv.redistribute()

    # Usa os 2 GB livres do host + 2 GB recuperados por inflacao do doador
    # para atender todo o deficit atendivel (4 GB) da necessitada.
    # A VM acima do configurado nao recebe nada (Nec=0).
    assert result["inflation_ops"] == 1
    assert result["inflated_total_gb"] == 2.0  # doador doa 2 GB
    assert result["allocation_ops"] == 1
    assert result["allocated_total_gb"] == 4.0  # todo o Nec=4 atendido
    assert vm_needy.backed_memory_gb == 6.0  # B: 2 -> 6 (2 do host + 2 do doador)
    assert vm_donor.backed_memory_gb == 4.0  # B: 6 -> 4 (doou 2 via inflacao)
    assert vm_donor.reclaimed_by_balloon_gb == 2.0  # L: 0 -> 2
    assert vm_above.backed_memory_gb == 4.0  # inalterada
    assert vm_above.reclaimed_by_balloon_gb == 0.0
    assert hv.host_free_memory_gb() == 0.0

    # Invariantes fisicas preservadas.
    total_backed = sum(v.backed_memory_gb for v in hv.vms)
    assert total_backed + hv.host_reservation_gb <= hv.total_ram_gb + 1e-9
    for v in hv.vms:
        assert v.backed_memory_gb + v.reclaimed_by_balloon_gb <= v.configured_memory_gb + 1e-9
