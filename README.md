# ballooning-virt-sim

Simulação de Memory Ballooning (Driver de Balão) para Rebalanceamento de Memória em Virtualização — Trabalho final da disciplina de Sistemas Operacionais.

## Status

**Etapa atual: Testes e Experimentos.** O simulador está totalmente implementado em `src/` e os experimentos foram executados para os três cenários (basic, dynamic, overload) nos dois modos (com e sem Memory Ballooning), totalizando seis execuções experimentais.

## Conteúdo do projeto

| Pasta/Arquivo | Conteúdo |
|---------------|----------|
| `src/` | Código-fonte do simulador: `virtual_machine.py`, `balloon_driver.py`, `hypervisor.py`, `simulator.py`, `metrics.py`, `main.py` |
| `tests/` | Testes unitários (48 testes) com `pytest` |
| `scenarios/` | Definições de cenário em JSON: `basic.json`, `dynamic.json`, `overload.json` |
| `docs/` | Documentação conceitual: `memory_model.md`, `architecture.md`, `algorithm.md` |
| `results/` | Resultados dos experimentos (dados brutos CSV/JSON, summary JSON e gráficos PNG) |
| `run_experiments.py` | Script para executar os seis experimentos e gerar todos os resultados |

## Requisitos

- Python 3.10+
- `matplotlib` (para geração de gráficos estáticos)
- `pytest` (para execução dos testes)

## Instalação

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pytest
```

## Execução dos cenários (simulador)

```bash
python -m src.main --scenario basic
python -m src.main --scenario dynamic
python -m src.main --scenario overload
```

Cada execução roda ambos os modos (com e sem Memory Ballooning) e gera gráficos em `results/`.

## Execução dos seis experimentos

O script `run_experiments.py` executa os três cenários nos dois modos (com ballooning e baseline/sem ballooning), salva dados brutos em CSV/JSON, gera `summary.json` por cenário e produz 5 gráficos por cenário em `results/plots/<cenario>/`.

```bash
python3 run_experiments.py
```

Estrutura dos resultados:

```
results/
    basic/
        ballooning.csv      # dados brutos com ballooning
        ballooning.json
        baseline.csv        # dados brutos sem ballooning (referência)
        baseline.json
        summary.json        # resumo comparativo
    dynamic/
        ballooning.csv
        ballooning.json
        baseline.csv
        baseline.json
        summary.json
    overload/
        ballooning.csv
        ballooning.json
        baseline.csv
        baseline.json
        summary.json
    plots/
        basic/
            01_unmet_demand.png
            02_backing_by_vm.png
            03_host_free_memory.png
            04_balloon_reclaimed.png
            05_operations.png
        dynamic/
            (mesmos 5 gráficos)
        overload/
            (mesmos 5 gráficos)
```

Os gráficos antigos (raiz de `results/`) são gerados pela execução direta de `src.main` e mantidos para compatibilidade.

## Execução dos testes

```bash
source .venv/bin/activate
python -m pytest tests/ -v
```

Os 48 testes cobrem: criação e limites de VM, inflação/deflação do balão, impossibilidade de desinflar memória não cedida, alocação de backing pelo hipervisor, restrição física do host, invariante B + L <= C, comportamento dos três cenários nos dois modos, e lógica de recuperação (memória livre primeiro, inflação apenas para o restante).

## Invariantes do modelo

Em todo instante da simulação, para cada VM `i` e para o host:

1. `0 <= B_i <= C_i` (backing entre 0 e configurado)
2. `0 <= L_i` e `B_i + L_i <= C_i` (balão dentro do configurado)
3. `soma(B_i) <= BACKING_MAX = RAM_TOTAL - RESERVA_HOST` (limite físico do host)
4. `H = BACKING_MAX - soma(B_i) >= 0` (memória livre do host não negativa)

## Resultados esperados (ilustrativos)

- **basic**: demanda atendida integralmente com ballooning (100%); sem ballooning há déficit de 1 GB (90%).
- **dynamic**: demanda flutuante; o balonamento redistribui memória e elimina o déficit (100% com ballooning vs ~91% sem).
- **overload**: demanda total (18 GB) excede a capacidade física (14 GB); não há alívio possível via ballooning (77.8% em ambos os modos).

## Restrições de trabalho

- Projeto de simulação didática: não implementa um driver real de kernel.
- Sem interface gráfica nem aplicação web.
- A soma do backing físico das VMs mais a reserva do host nunca excede a RAM física total.
