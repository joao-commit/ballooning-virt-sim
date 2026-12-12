# Pasta `results/`

Contém as **saídas dos experimentos** geradas por `run_experiments.py` (e, na raiz, por `src/main.py`). A pasta já está populada com os dados dos seis experimentos (3 cenários × 2 modos).

## Estrutura

```
results/
    basic/
        ballooning.csv      # dados brutos por ciclo (com ballooning)
        ballooning.json     # dados brutos completos (com ballooning)
        baseline.csv        # dados brutos por ciclo (sem ballooning / referência)
        baseline.json       # dados brutos completos (sem ballooning / referência)
        summary.json        # resumo comparativo do cenário
    dynamic/
        (mesmos 4 arquivos)
    overload/
        (mesmos 4 arquivos)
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
    basic_unmet_demand.png          # gerado por src.main
    basic_backing_evolution.png     # gerado por src.main
    basic_balloon_reclaimed.png     # gerado por src.main
    dynamic_*.png                   # idem
    overload_*.png                  # idem
```

## Conteúdo dos CSVs

Cada linha é um ciclo com as colunas:
`cycle, host_free_gb, total_backed_gb, total_reclaimed_gb, total_demand_gb,
total_demand_met_gb, total_unmet_gb, service_rate, inflation_ops,
deflation_ops, allocation_ops, inflated_gb, deflated_gb, allocated_gb`
seguidas das colunas por VM (`<id>_backed_gb`, `<id>_inflated_gb`,
`<id>_demand_gb`, `<id>_deficit_gb`).

* `total_reclaimed_gb` é o **estoque atualmente inflado** no balão naquele ciclo (estado), não o volume acumulado histórico.
* `inflated_gb`, `deflated_gb`, `allocated_gb` são os **volumes daquele ciclo** (não acumulados).

## Conteúdo do summary.json

Ver `docs/algorithm.md` (seção 6). O resumo distingue:
* agregados de todos os ciclos (`aggregate`: demanda, atendida, não atendida, taxa ponderada);
* resultado do último ciclo (`last_cycle`);
* pico de demanda não atendida (`peak_unmet_gb`);
* operações e volumes acumulados;
* estoque atualmente inflado ao final (`balloon_inflated_gb_end`), separado do volume histórico acumulado.

**Atenção:** percentuais de atendimento podem referir-se ao **último ciclo** (`last_cycle.service_rate`) ou ao **experimento inteiro** (`aggregate.weighted_service_rate`). Eles nem sempre coincidem. Exemplo: no cenário `dynamic` sem ballooning, a taxa do último ciclo é 90,91%, mas a taxa ponderada dos 6 ciclos é 89,23%.

Os gráficos antigos na raiz de `results/` são gerados pela execução direta de `src.main` e mantidos para compatibilidade.

---
