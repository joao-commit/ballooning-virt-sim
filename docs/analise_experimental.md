# Análise Experimental — Memory Ballooning

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Disciplina:** Sistemas Operacionais
**Base:** dados gerados por `run_experiments.py` (CSVs, JSONs e `summary.json` em `results/`), executados sobre os três cenários oficiais da modelagem (`scenarios/basic.json`, `scenarios/dynamic.json`, `scenarios/overload.json`).

---

## 1. Ambiente comum a todos os cenários

Todos os três cenários compartilham os mesmos parâmetros físicos do host:

| Parâmetro | Valor |
|---|---|
| RAM física total | 16 GB |
| Reserva obrigatória do host | 2 GB |
| Backing máximo disponível para VMs (`BACKING_MAX`) | 14 GB |

A regra física `soma(B_i) + RESERVA_HOST <= RAM_TOTAL` (ou seja, `soma(B_i) <= 14 GB`) é respeitada em todos os ciclos de todos os experimentos.

## 2. Metodologia

Cada cenário é executado em **dois modos**:

* **com ballooning:** o hipervisor executa a redistribuição (3 fases: usar memória livre do host primeiro → inflar balões de doadoras → alocar backing livre às necessitadas → desinflar balões próprios quando apropriado);
* **sem ballooning (baseline):** o backing inicial é mantido, não há inflação, deflação nem alocação.

Para cada modo são gravados CSV e JSON por ciclo, além do `summary.json` comparativo por cenário.

### Atenção à leitura dos números

O summary distingue **agregado de todo o experimento** (`aggregate`) do **último ciclo** (`last_cycle`):

* `aggregate.weighted_service_rate = soma(atendida) / soma(demandada)` sobre todos os ciclos.
* `last_cycle.service_rate` = taxa apenas do ciclo final.

Esses valores podem divergir.

Também se distingue o **estoque atualmente inflado** no balão ao final (`balloon_inflated_gb_end`, igual ao `total_reclaimed_gb` do último ciclo) dos **volumes acumulados** de inflação e deflação (`total_inflated_gb`, `total_deflated_gb`). O estoque final equivale a `total_inflated_gb − total_deflated_gb`.

Os deltas em `difference_ballooning_minus_baseline` seguem a convenção:
* `demand_unmet_reduction_gb = baseline − ballooning` (positivo = redução da não atendida);
* `service_rate_delta_pp = (ballooning − baseline) × 100` (pontos percentuais);
* operações e volumes: `ballooning − baseline`.

---

## 3. Cenário `basic`

### 3.1 Objetivo

Demonstrar o rebalanceamento básico de memória: uma VM necessita de mais memória física do que tem respaldada (VM1: demanda 5 GB, backing 4 GB → déficit 1 GB), enquanto outra possui capacidade subutilizada (VM2: demanda 2 GB, backing 6 GB → superávit 4 GB). O hipervisor recupera memória de VM2 por inflação do balão e aloca backing livre do host para VM1, sem transferência direta de memória entre VMs.

### 3.2 O que ocorreu em cada ciclo

O cenário tem **3 ciclos**, com demanda constante (VM1=5, VM2=2, VM3=3 → 10 GB/ciclo).

| Ciclo | Demanda | Não atendida | Ballooning: inflação | Ballooning: alocação | Estoque balão final |
|---|---:|---:|---:|---:|---:|
| 1 | 10 GB | 0 GB | 1 op / 1 GB (VM2) | 1 op / 1 GB (VM1) | 1 GB |
| 2 | 10 GB | 0 GB | 0 | 0 | 1 GB |
| 3 | 10 GB | 0 GB | 0 | 0 | 1 GB |
| **Total** | **30 GB** | **0 GB** | **1 op / 1 GB** | **1 op / 1 GB** | **1 GB** |

No ciclo 1, como `H = 0` inicialmente (as 14 GB disponíveis já estão respaldadas), não há memória livre do host para usar diretamente. O hipervisor infla 1 GB do balão de VM2 (backing 6→5 GB, balão 0→1 GB), recuperando 1 GB ao host, e então aloca esse 1 GB para VM1 (backing 4→5 GB). A demanda de VM1 fica integralmente atendida. Nos ciclos 2 e 3 as demandas não mudam e não há déficit, portanto não ocorrem operações.

### 3.3 Comparação com baseline

| Métrica | Ballooning | Baseline | Delta (ballooning − baseline) |
|---|---:|---:|---:|
| Demanda total (3 ciclos) | 30 GB | 30 GB | — |
| Demanda atendida | 30 GB | 27 GB | — |
| Demanda não atendida | 0 GB | 3 GB | redução 3,0 GB |
| Taxa ponderada | 100% | 90% | +10,00 pp |
| Último ciclo (taxa) | 100% | 90% | — |
| Pico de não atendida | 0 GB | 1 GB | — |
| Operações de inflação | 1 (1 GB) | 0 | +1 |
| Operações de deflação | 0 | 0 | 0 |
| Operações de alocação | 1 (1 GB) | 0 | +1 |
| Estoque balão ao final | 1 GB | 0 GB | — |

No baseline não há operações: VM1 fica com déficit de 1 GB em cada um dos 3 ciclos (total 3 GB não atendidos), taxa de 90%.

### 3.4 Significado dos gráficos

* `01_unmet_demand.png`: com ballooning a não atendida fica em 0 GB em todos os ciclos; sem ballooning permanece em 1 GB.
* `02_backing_by_vm.png`: com ballooning, VM1 sobe de 4→5 GB e VM2 desce de 6→5 GB no ciclo 1, estabilizando; sem ballooning permanecem 4/6/4 GB.
* `03_host_free_memory.png`: `H = 0 GB` em todos os ciclos em ambos os modos (o host está totalmente respaldado).
* `04_balloon_reclaimed.png`: com ballooning, o estoque do balão de VM2 sobe para 1 GB no ciclo 1 e permanece; sem ballooning fica em 0 GB.
* `05_operations.png`: com ballooning, 1 inflação e 1 alocação no ciclo 1; sem ciclo 2 e 3.

### 3.5 Limitação demonstrada

Nenhuma: neste cenário o balonamento elimina totalmente a não atendida porque há superávit recuperável suficiente (VM2 pode doar até 4 GB, são necessários apenas 1 GB) e a memória configurada das VMs não é excedida.

---

## 4. Cenário `dynamic`

### 4.1 Objetivo

Avaliar o comportamento com demanda flutuante: uma VM pode ser doadora em um ciclo e necessitada em outro, exigindo tanto inflação quanto deflação do balão ao longo do tempo.

### 4.2 O que ocorreu em cada ciclo

O cenário tem **3 ciclos** com demanda variando por VM (total acumulado 32 GB).

| Ciclo | Demanda total | Não atendida (balooning) | Não atendida (baseline) | Operações balooning | Estoque balão final |
|---|---:|---:|---:|---:|---:|
| 1 | 10 GB | 0 GB | 1 GB | 1 inflação (1 GB, VM2), 1 alocação (1 GB, VM1) | 1 GB |
| 2 | 12 GB | 0 GB | 0 GB | 1 inflação (1 GB, VM1), 1 deflação (1 GB, VM2) | 1 GB |
| 3 | 10 GB | 0 GB | 1 GB | 1 inflação (1 GB, VM2), 1 alocação (1 GB, VM1) | 2 GB |
| **Total** | **32 GB** | **0 GB** | **2 GB** | **3 inf (3 GB), 1 defl (1 GB), 2 aloc (2 GB)** | **2 GB** |

Detalhe dos ciclos com ballooning:
* **Ciclo 1:** demanda 10 GB, `H = 0`. VM1 necessita de 1 GB; VM2 doadora (superávit 4 GB). Infla-se VM2 em 1 GB (backing 6→5 GB, balão 0→1 GB) e aloca-se 1 GB para VM1 (backing 4→5 GB). Estoque do balão: 1 GB.
* **Ciclo 2:** demanda sobe para 12 GB (VM1=3, VM2=6, VM3=3). `H = 0`. VM1 doa 1 GB (backing 5→4 GB, balão 1→2 GB), recuperando memória ao host, que permite desinflar VM2... (rebalanceamento conforme demanda oscila). Sem alocação direta porque `H` só volta a ser positivo após inflação.
* **Ciclo 3:** VM1 volta a necessitar (5 GB); VM2 doa 1 GB, alocado diretamente para VM1 (backing 4→5 GB). Estoque do balão sobe para 2 GB (VM1 mantém 1 GB do ciclo 2, VM2 cria 1 GB novo).

No **baseline** (sem ballooning), o backing permanece fixo nos valores iniciais (VM1=4, VM2=6, VM3=4 GB, total 14 GB, `H = 0`). A não atendida aparece nos ciclos 1 (1 GB) e 3 (1 GB), totalizando 2 GB não atendidos.

### 4.3 Comparação com baseline

| Métrica | Ballooning | Baseline | Delta (ballooning − baseline) |
|---|---:|---:|---:|
| Demanda total (3 ciclos) | 32 GB | 32 GB | — |
| Demanda atendida | 32 GB | 30 GB | — |
| Demanda não atendida | 0 GB | 2 GB | redução 2,0 GB |
| Taxa ponderada | 100% | 93,75% | +6,25 pp |
| Último ciclo (taxa) | 100% | 90% | — |
| Pico de não atendida | 0 GB | 1 GB | — |
| Operações de inflação | 3 (3 GB) | 0 | +3 |
| Operações de deflação | 1 (1 GB) | 0 | +1 |
| Operações de alocação | 2 (2 GB) | 0 | +2 |
| Estoque balão ao final | 2 GB | 0 GB | — |

### 4.4 Significado dos gráficos

* `01_unmet_demand.png`: com ballooning a não atendida fica em 0 GB em todos os ciclos; sem ballooning oscila.
* `02_backing_by_vm.png`: com ballooning o backing de cada VM se adapta à demanda; sem ballooning permanece fixo (4/6/4 GB).
* `03_host_free_memory.png`: com ballooning `H` se mantém em 0 GB (limite físico atingido); sem ballooning `H = 0 GB` também (backing total 14 GB).
* `04_balloon_reclaimed.png`: com ballooning o estoque do balão sobe para 2 GB ao final (redistribuído entre VMs).
* `05_operations.png`: com ballooning, inflações e alocações em todos os ciclos, com deflação no ciclo 2.

### 4.5 Limitação demonstrada

Mesmo com `H = 0` e backing total no limite físico (14 GB), o balonamento consegue atender toda a demanda porque redistribui memória já respaldada entre VMs. A limitação só apareceria se a soma das demandas excedesse `BACKING_MAX` — caso do cenário `overload`.

---

## 5. Cenário `overload`

### 5.1 Objetivo

Demonstrar o limite físico intrínseco do memory ballooning: quando a demanda total excede a capacidade física disponível para backing, não há alívio possível via balonamento.

### 5.2 O que ocorreu em cada ciclo

O cenário tem **5 ciclos**, todos com a mesma demanda (VM1=6, VM2=6, VM3=6 → 18 GB/ciclo; 90 GB acumulados).

| Ciclo | Demanda | Atendida | Não atendida | Taxa | Estoque balão |
|---|---:|---:|---:|---:|---:|
| 1 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| 2 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| 3 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| 4 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| 5 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| **Total** | **90 GB** | **70 GB** | **20 GB** | **77,78%** | **0 GB** |

Detalhe por VM (todos os ciclos, idênticos):
* VM1: C=6, B=4, D=6 → não atendida 2 GB (falta de capacidade física, `H = 0`).
* VM2: C=6, B=6, D=6 → não atendida 0 GB.
* VM3: C=4, D=6 → não atendida 2 GB (2 GB acima do configurado `C_i = 4`; não atendível por definição de configuração, mesmo que houvesse memória física livre).

Backing total = 14 GB = `BACKING_MAX`; `H = 0` em todos os ciclos. Não há doadoras com superávit recuperável. Portanto, nem mesmo com ballooning ocorrem operações (0 inflações, 0 deflações, 0 alocações em todos os ciclos).

### 5.3 Comparação com baseline

| Métrica | Ballooning | Baseline | Delta |
|---|---:|---:|---:|
| Demanda total (5 ciclos) | 90 GB | 90 GB | — |
| Demanda atendida | 70 GB | 70 GB | — |
| Demanda não atendida | 20 GB | 20 GB | redução 0,0 GB |
| Taxa ponderada | 77,78% | 77,78% | +0,00 pp |
| Último ciclo (taxa) | 77,78% | 77,78% | — |
| Pico de não atendida | 4 GB | 4 GB | — |
| Operações (inflação/deflação/alocação) | 0/0/0 | 0/0/0 | 0 |
| Estoque balão ao final | 0 GB | 0 GB | — |

Os dois modos produzem resultados idênticos: o balonamento não cria memória física.

### 5.4 Significado dos gráficos

* `01_unmet_demand.png`: com e sem ballooning a não atendida fica constante em 4 GB em todos os 5 ciclos (as linhas se sobrepõem).
* `02_backing_by_vm.png`: backing fixo (4/6/4 GB) em ambos os modos, sem variação entre ciclos.
* `03_host_free_memory.png`: `H = 0 GB` em todos os ciclos, ambos os modos.
* `04_balloon_reclaimed.png`: estoque do balão sempre 0 GB.
* `05_operations.png`: sem operações em nenhum ciclo (barras ausentes).

### 5.5 Limitação demonstrada

Este é o cenário de limite físico. Mesmo esgotando todo o superávit recuperável (que neste cenário é zero), parte da demanda permanece não atendida porque `soma(D_i) = 18 GB > BACKING_MAX = 14 GB`. Além disso, 2 GB da demanda de VM3 excedem sua memória configurada (`C_i = 4 GB`) e são não atendíveis por definição. Isso confirma que o memory ballooning redistribui memória existente, mas não expande a capacidade física do host.

---

## 6. Tabela comparativa final (dados gerados)

| Cenário | Modo | Ciclos | Demanda total | Atendida | Não atendida | Taxa ponderada | Último ciclo (taxa) | Pico não atendida | Estoque balão final |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| basic | ballooning | 3 | 30 GB | 30 GB | 0 GB | 100% | 100% | 0 GB | 1 GB |
| basic | baseline | 3 | 30 GB | 27 GB | 3 GB | 90% | 90% | 1 GB | 0 GB |
| dynamic | ballooning | 3 | 32 GB | 32 GB | 0 GB | 100% | 100% | 0 GB | 2 GB |
| dynamic | baseline | 3 | 32 GB | 30 GB | 2 GB | 93,75% | 90% | 1 GB | 0 GB |
| overload | ballooning | 5 | 90 GB | 70 GB | 20 GB | 77,78% | 77,78% | 4 GB | 0 GB |
| overload | baseline | 5 | 90 GB | 70 GB | 20 GB | 77,78% | 77,78% | 4 GB | 0 GB |

## 7. Conclusões gerais

1. **O balonamento elimina a não atendida quando há superávit recuperável físico.** Nos cenários `basic` e `dynamic`, a demanda não atendida cai para 0 GB com ballooning (reduções de 3,0 GB e 2,0 GB em relação ao baseline).
2. **O balonamento não cria memória física.** No cenário `overload`, onde `soma(D_i) > BACKING_MAX`, ambos os modos atendem apenas 70 GB de 90 GB (77,78%) e o delta é zero.
3. **Estoque atual ≠ volume acumulado.** No `dynamic`, foram inflados 3 GB ao longo do experimento e desinflados 1 GB, de modo que o estoque final do balão é de 2 GB (conferido em `last_cycle.total_reclaimed_gb` e nos CSVs).
4. **Todos os invariantes físicos são preservados** em todos os ciclos de todos os cenários (`soma(B_i) <= 14 GB`, `H >= 0`, `B_i + L_i <= C_i`).

---
