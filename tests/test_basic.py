"""Testes basicos para os modulos do simulador."""

from __future__ import annotations

from src.balloon_driver import BalloonDriver
from src.hypervisor import Hypervisor
from src.metrics import MetricsCollector
from src.simulator import Simulator
from src.virtual_machine import VirtualMachine


def test_vm_creation_and_limits():
    vm = VirtualMachine("vm-1", "Test VM", 4.0, 1.0, 4.0)
    assert vm.id == "vm-1"
    assert vm.backed_memory_gb == 4.0
    assert vm.deficit_gb() == 0.0

    vm.update_demand(3.0)
    assert vm.current_demand_gb == 3.0
    assert vm.deficit_gb() == 0.0
    assert vm.surplus_gb() == 1.0

    # Atualizar com demanda negativa deve falhar.
    try:
        vm.update_demand(-1.0)
        assert False, " deveria lancar ValueError para demanda negativa"
    except ValueError:
        pass


def test_vm_cannot_exceed_limits():
    vm = VirtualMachine("vm-1", "Test VM", 4.0, 1.0, 2.0)
    # Tentar definir backing acima do configurado.
    try:
        vm.backed_memory_gb = 5.0
        assert False, "deveria lancar ValueError"
    except ValueError:
        pass
    # Tentar definir backing abaixo do minimo.
    try:
        vm.backed_memory_gb = 0.5
        assert False, "deveria lancar ValueError"
    except ValueError:
        pass


def test_balloon_inflate_deflate():
    vm = VirtualMachine("vm-1", "Test VM", 4.0, 1.0, 4.0)
    driver = BalloonDriver(vm)

    # Inflar 2 GB: backed vai de 4 para 2, reclaimed de 0 para 2.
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
    assert driver.inflation_ops == 2

    # Desinflar 1 GB: backed vai de 1 para 2, reclaimed de 3 para 2.
    actual = driver.deflate(1.0)
    assert actual == 1.0
    assert vm.backed_memory_gb == 2.0
    assert vm.reclaimed_by_balloon_gb == 2.0
    assert driver.deflation_ops == 1

    # Nao pode desinflar mais do que foi recuperado (reclaimed = 2).
    actual = driver.deflate(5.0)
    assert actual == 2.0
    assert vm.backed_memory_gb == 4.0
    assert vm.reclaimed_by_balloon_gb == 0.0


def test_hypervisor_physical_constraint():
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    vm1 = VirtualMachine("vm-1", "VM1", 8.0, 1.0, 8.0)
    vm2 = VirtualMachine("vm-2", "VM2", 8.0, 1.0, 8.0)
    hv.register_vm(vm1)
    hv.register_vm(vm2)
    # backed total = 16, reserva = 2, total = 18 > 16 -> excede a RAM fisica.
    # host_free fica negativo, entao e clamped em 0 pelo hipervisor.
    assert len(hv.vms) == 2
    assert hv.host_free_memory_gb() == 0.0


def test_hypervisor_redistribute_basic():
    hv = Hypervisor(total_ram_gb=16.0, host_reservation_gb=2.0)
    # vm-1 tem excedente (backed 4, demanda 1, min 1): pode doar ate 3.
    vm1 = VirtualMachine("vm-1", "Doador", 4.0, 1.0, 4.0)
    vm1.update_demand(1.0)
    # vm-2 tem deficit (backed 2, demanda 6, min 1): precisa de ate 4.
    vm2 = VirtualMachine("vm-2", "Necessitada", 8.0, 1.0, 2.0)
    vm2.update_demand(6.0)
    hv.register_vm(vm1)
    hv.register_vm(vm2)

    result = hv.redistribute()

    # vm-1 doa ate min: backed de 4 para 1 (libera 3).
    # vm-2 recebe ate configurado/disponivel: backed de 2 para 6 (recebe 4,
    # porem host livre apos inflacao = 16 - 2 - (1+2) = 11, suficiente).
    assert vm1.backed_memory_gb == 1.0
    assert vm2.backed_memory_gb == 6.0
    assert result["inflation_ops"] == 1
    assert result["deflation_ops"] == 1


def test_simulator_runs_scenario():
    sim = Simulator("scenarios/basic.json")
    metrics = sim.run(use_ballooning=True)
    assert len(metrics.cycle_records) == sim.cycles
    summary = metrics.summary()
    assert summary["total_cycles"] == sim.cycles


def test_simulator_comparison_modes():
    sim = Simulator("scenarios/basic.json")
    with_b, without_b = sim.run_comparison()
    assert len(with_b.cycle_records) == sim.cycles
    assert len(without_b.cycle_records) == sim.cycles
    # Sem ballooning nao deve ter operacoes.
    assert summary_no_ops(without_b)


def summary_no_ops(metrics: MetricsCollector) -> bool:
    for rec in metrics.cycle_records:
        if rec["inflation_ops"] != 0 or rec["deflation_ops"] != 0:
            return False
    return True
