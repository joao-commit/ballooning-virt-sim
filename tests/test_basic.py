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
    necessaria para sua propria demanda."""
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    # vm-1: backed 4, demanda 1, min 1. Pode doar ate min(4-1, 4-1)=3.
    vm1 = VirtualMachine("vm-1", "Doador", 4.0, 1.0, 4.0)
    vm1.update_demand(1.0)
    # vm-2: backed 2, demanda 6, min 1. Necessita de ate 4.
    vm2 = VirtualMachine("vm-2", "Necessitada", 8.0, 1.0, 2.0)
    vm2.update_demand(6.0)
    hv.register_vm(vm1)
    hv.register_vm(vm2)

    result = hv.redistribute()

    # Doador desce ate o minimo (preservando demanda 1 e min 1): backed 4->1.
    assert vm1.backed_memory_gb == 1.0
    assert vm1.reclaimed_by_balloon_gb == 3.0
    assert vm1.current_demand_gb == 1.0  # demanda preservada
    # Necessitada recebe via alocacao de backing livre (nao deflacao propria).
    assert vm2.backed_memory_gb == 6.0
    assert vm2.reclaimed_by_balloon_gb == 0.0  # nao desinflou balao proprio
    assert result["inflation_ops"] == 1
    assert result["allocation_ops"] == 1
    assert result["deflation_ops"] == 0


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
