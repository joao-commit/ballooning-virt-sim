# ballooning-virt-sim

Simulação de Memory Ballooning (Driver de Balão) para Rebalanceamento de Memória em Virtualização — Trabalho final da disciplina de Sistemas Operacionais.

## Status

**Etapa atual: Testes e Experimentos.** O simulador está totalmente implementado em `src/` e os experimentos foram executados para os três cenários (basic, dynamic, overload) nos dois modos (com e sem Memory Ballooning), totalizando seis execuções experimentais. Os resultados (CSVs, JSONs, `summary.json` e gráficos) estão em `results/` e a suíte de testes em `tests/` passa integralmente.

## Conteúdo do projeto

| Pasta/Arquivo | Conteúdo |
|---|---|
| `src/` | Código-fonte do simulador: `virtual_machine.py`, `balloon_driver.py`, `hypervisor.py`, `simulator.py`, `metrics.py`, `main.py` |
| `tests/` | Testes automatizados (60 testes) com `pytest` |
| `scenarios/` | Definições de cenário em JSON: `basic.json`, `dynamic.json`, `overload.json` |
| `docs/` | Documentação conceitual: `memory_model.md`, `architecture.md`, `algorithm.md`, `analise_experimental.md` |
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

## Estrutura dos resultados

```
results/
    basic/
        ballooning.csv      # dados brutos com ballooning
        ballooning.json
        baseline.csv        # dados brutos sem ballooning (referência)
        baseline.json
        summary.json        # resumo comparativo
    dynamic/
        (idem)
    overload/
        (idem)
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

Os 60 testes cobrem: criação e limites de VM, inflação/deflação do balão, impossibilidade de desinflar memória não cedida, alocação de backing pelo hipervisor, restrição física do host, invariante `B + L <= C`, comportamento dos três cenários nos dois modos, lógica de recuperação (memória livre primeiro, inflação apenas para o restante) e consistência dos `summary.json` com os CSVs.

## Invariantes do modelo

Em todo instante da simulação, para cada VM `i` e para o host:

1. `0 <= B_i <= C_i` (backing entre 0 e configurado)
2. `0 <= L_i` e `B_i + L_i <= C_i` (balão dentro do configurado)
3. `soma(B_i) <= BACKING_MAX = RAM_TOTAL - RESERVA_HOST` (limite físico do host)
4. `H = BACKING_MAX - soma(B_i) >= 0` (memória livre do host não negativa)

## Percentuais de atendimento: último ciclo vs. agregado do experimento

O `summary.json` apresenta **duas** formas de taxa de atendimento e elas não são necessariamente iguais:

* **`aggregate.weighted_service_rate`** — taxa ponderada de todo o experimento: `soma(atendida) / soma(demandada)` sobre todos os ciclos. Representa o experimento inteiro.
* **`last_cycle.service_rate`** — taxa apenas do último ciclo.

Exemplo concreto (cenário `dynamic`, sem ballooning):
* taxa ponderada dos 6 ciclos: **89,23%** (58/65 GB);
* taxa do **último ciclo** (ciclo 6): **90,91%** (10/11 GB).

Ao ler o summary ou os gráficos, verifique se o número diz respeito ao último ciclo ou ao agregado de todos os ciclos.

## Resultados dos experimentos (dados gerados)

| Cenário | Modo | Demanda total | Atendida | Não atendida | Taxa ponderada | Último ciclo (taxa) |
|---|---|---:|---:|---:|---:|---:|
| basic (3 ciclos, 10 GB/ciclo) | ballooning | 30 GB | 30 GB | 0 GB | 100% | 100% |
| basic | baseline | 30 GB | 27 GB | 3 GB | 90% | 90% |
| dynamic (6 ciclos, 65 GB) | ballooning | 65 GB | 65 GB | 0 GB | 100% | 100% |
| dynamic | baseline | 65 GB | 58 GB | 7 GB | 89,23% | 90,91% |
| overload (5 ciclos, 90 GB) | ballooning | 90 GB | 70 GB | 20 GB | 77,78% | 77,78% |
| overload | baseline | 90 GB | 70 GB | 20 GB | 77,78% | 77,78% |

No overload, por ciclo são 18 GB demandados e 4 GB não atendidos (idem em ambos os modos, pois o balonamento não cria memória física).

## Restrições de trabalho

- Projeto de simulação didática: não implementa um driver real de kernel.
- Sem interface gráfica nem aplicação web.
- A soma do backing físico das VMs mais a reserva do host nunca excede a RAM física total.

---
