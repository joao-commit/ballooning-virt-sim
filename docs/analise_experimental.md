# Análise Experimental — Memory Ballooning

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Disciplina:** Sistemas Operacionais
**Base:** dados gerados por `run_experiments.py` (CSVs, JSONs e `summary.json` em `results/`).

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

Esses valores podem divergir. No cenário `dynamic` sem ballooning, por exemplo, a taxa ponderada dos 6 ciclos é 89,23%, enquanto a taxa do último ciclo é 90,91%.

Também se distingue o **estoque atualmente inflado** no balão ao final (`balloon_inflated_gb_end`, igual ao `total_reclaimed_gb` do último ciclo) dos **volumes acumulados** de inflação e deflação (`total_inflated_gb`, `total_deflated_gb`). O estoque final equivale a `total_inflated_gb − total_deflated_gb`.

Os deltas em `difference_ballooning_minus_baseline` seguem a convenção:
* `demand_unmet_reduction_gb = baseline − ballooning` (positivo = redução da não atendida);
* `service_rate_delta_pp = ballooning − baseline`;
* operações e volumes: `ballooning − baseline`.

---

## 3. Cenário `basic`

### 3.1 Objetivo

Demonstrar o rebalanceamento básico de memória: uma VM necessita de mais memória física do que tem respaldada (vm-1: demanda 5 GB, backing 4 GB → déficit 1 GB), enquanto outra possui capacidade subutilizada (vm-2: demanda 2 GB, backing 6 GB → superávit 4 GB). O hipervisor recupera memória de vm-2 por inflação do balão e aloca backing livre do host para vm-1, sem transferência direta de memória entre VMs.

### 3.2 O que ocorreu em cada ciclo

O cenário tem **3 ciclos**, com demanda constante (vm-1=5, vm-2=2, vm-3=3 → 10 GB/ciclo).

| Ciclo | Demanda | Não atendida | Ballooning: inflação | Ballooning: alocação | Estoque balão final |
|---|---:|---:|---:|---:|---:|
| 1 | 10 GB | 0 GB | 1 op / 1 GB (vm-2) | 1 op / 1 GB (vm-1) | 1 GB |
| 2 | 10 GB | 0 GB | 0 | 0 | 1 GB |
| 3 | 10 GB | 0 GB | 0 | 0 | 1 GB |
| **Total** | **30 GB** | **0 GB** | **1 op / 1 GB** | **1 op / 1 GB** | **1 GB** |

No ciclo 1, como `H = 0` inicialmente (as 14 GB disponíveis já estão respaldadas), não há memória livre do host para usar diretamente. O hipervisor infla 1 GB do balão de vm-2 (backing 6→5 GB, balão 0→1 GB), recuperando 1 GB ao host, e então aloca esse 1 GB para vm-1 (backing 4→5 GB). A demanda de vm-1 fica integralmente atendida. Nos ciclos 2 e 3 as demandas não mudam e não há déficit, portanto não ocorrem operações.

### 3.3 Comparação com baseline

| Métrica | Ballooning | Baseline | Delta (ballooning − baseline) |
|---|---:|---:|---:|
| Demanda total (3 ciclos) | 30 GB | 30 GB | — |
| Demanda atendida | 30 GB | 27 GB | — |
| Demanda não atendida | 0 GB | 3 GB | redução 3,0 GB |
| Taxa ponderada | 100% | 90% | +0,10 pp |
| Último ciclo (taxa) | 100% | 90% | — |
| Pico de não atendida | 0 GB | 1 GB | — |
| Operações de inflação | 1 (1 GB) | 0 | +1 |
| Operações de alocação | 1 (1 GB) | 0 | +1 |
| Operações de deflação | 0 | 0 | 0 |
| Estoque balão ao final | 1 GB | 0 GB | — |

No baseline não há operações: vm-1 fica com déficit de 1 GB em cada um dos 3 ciclos (total 3 GB não atendidos), taxa de 90%.

### 3.4 Significado dos gráficos

* `01_unmet_demand.png`: com ballooning a não atendida fica em 0 GB em todos os ciclos; sem ballooning permanece em 1 GB.
* `02_backing_by_vm.png`: com ballooning, vm-1 sobe de 4→5 GB e vm-2 desce de 6→5 GB no ciclo 1, estabilizando; sem ballooning permanecem 4/6/4 GB.
* `03_host_free_memory.png`: `H = 0 GB` em todos os ciclos em ambos os modos (o host está totalmente respaldado).
* `04_balloon_reclaimed.png`: com ballooning, o estoque do balão de vm-2 sobe para 1 GB no ciclo 1 e permanece; sem ballooning fica em 0 GB.
* `05_operations.png`: com ballooning, 1 inflação e 1 alocação no ciclo 1; sem ciclo 2 e 3.

### 3.5 Limitação demonstrada

Nenhuma: neste cenário o balonamento elimina totalmente a não atendida porque há superávit recuperável suficiente (vm-2 pode doar até 4 GB, são necessários apenas 1 GB) e a memória configurada das VMs não é excedida.

---

## 4. Cenário `dynamic`

### 4.1 Objetivo

Avaliar o comportamento com demanda flutuante: uma VM pode ser doadora em um ciclo e necessitada em outro, exigindo tanto inflação quanto deflação do balão ao longo do tempo.

### 4.2 O que ocorreu em cada ciclo

O cenário tem **6 ciclos** com demanda variando por VM (total acumulado 65 GB).

| Ciclo | Demanda total | Não atendida (balooning) | Não atendida (baseline) | Taxa ponderada até o ciclo (balooning) | Operações balooning | Estoque balão final |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 9 GB | 0 GB | 0 GB | 100% | — | 0 GB |
| 2 | 12 GB | 0 GB | 2 GB | 100% | 2 alocações (2 GB) | 0 GB |
| 3 | 12 GB | 0 GB | 1 GB | 100% | 1 alocação (1 GB) | 0 GB |
| 4 | 12 GB | 0 GB | 3 GB | 100% | 1 inflação (2 GB, vm-1), 1 alocação (2 GB, vm-2) | 2 GB |
| 5 | 9 GB | 0 GB | 0 GB | 100% | 1 inflação (1 GB, vm-1), 1 deflação (1 GB, vm-2) | 2 GB |
| 6 | 11 GB | 0 GB | 1 GB | 100% | — | 2 GB |
| **Total** | **65 GB** | **0 GB** | **7 GB** | **100%** | **2 inf (3 GB), 1 defl (1 GB), 4 aloc (5 GB)** | **2 GB** |

Detalhe dos ciclos com ballooning:
* **Ciclo 1:** demanda 9 GB ≤ backing 11 GB; memória livre `H = 3 GB`, sem operações.
* **Ciclo 2:** demanda sobe para 12 GB; há déficit de vm-1 (1 GB) e vm-3 (não, demanda caiu para 2). Usa-se a memória livre do host para alocar backing direto (vm-1 3→4 GB, vm-2 5→6 GB). `H` cai de 3→1 GB.
* **Ciclo 3:** demanda 12 GB; `H = 1 GB` insuficiente para o déficit restante (vm-3 precisa de 1 GB); aloca-se o último 1 GB livre. `H = 0`, backing total = 14 GB (limite físico esgotado).
* **Ciclo 4:** vm-2 demanda 8 GB com backing 5 GB (déficit 3 GB); vm-1 demanda cai para 1 GB com backing 4 GB (superávit). Como `H = 0`, infla-se vm-1 em 2 GB (backing 4→2 GB, balão 0→2 GB), recuperando memória ao host, e aloca-se 2 GB para vm-2 (backing 6→8 GB). Estoque do balão sobe para 2 GB.
* **Ciclo 5:** vm-2 demanda cai para 4 GB (backing 8 GB → superávit) e vm-1 demanda sobe para 3 GB (backing 2 GB → déficit 1 GB). Desinfla-se 1 GB do próprio balão de vm-2 (volta para backing dela, 8→7 GB) e infla-se 1 GB de vm-1 (backing 2→3 GB, balão 2→1 GB). O estoque total do balão permanece em 2 GB (vm-1: 1 GB, vm-2: 1 GB).
* **Ciclo 6:** demanda 11 GB, backing 14 GB, sem déficit; nenhuma operação. Estoque do balão permanece 2 GB.

No **baseline** (sem ballooning), o backing permanece fixo nos valores iniciais (vm-1=3, vm-2=5, vm-3=3 GB, total 11 GB, `H = 3 GB` nunca usado). A não atendida aparece nos ciclos 2 (2 GB), 3 (1 GB), 4 (3 GB — pico) e 6 (1 GB), totalizando 7 GB não atendidos.

### 4.3 Comparação com baseline

| Métrica | Ballooning | Baseline | Delta (ballooning − baseline) |
|---|---:|---:|---:|
| Demanda total (6 ciclos) | 65 GB | 65 GB | — |
| Demanda atendida | 65 GB | 58 GB | — |
| Demanda não atendida | 0 GB | 7 GB | redução 7,0 GB |
| Taxa ponderada | 100% | 89,23% | +10,77 pp |
| Último ciclo (taxa) | 100% | 90,91% | — |
| Pico de não atendida | 0 GB | 3 GB | — |
| Operações de inflação | 2 (3 GB) | 0 | +2 |
| Operações de deflação | 1 (1 GB) | 0 | +1 |
| Operações de alocação | 4 (5 GB) | 0 | +4 |
| Estoque balão ao final | 2 GB | 0 GB | — |

Observação importante: a taxa ponderada do baseline (89,23%) difere da taxa do último ciclo (90,91%). Isso ocorre porque o pico de não atendida no ciclo 4 (3 GB de 12 GB, taxa 75%) puxa a média ponderada para baixo.

### 4.4 Significado dos gráficos

* `01_unmet_demand.png`: com ballooning a não atendida fica em 0 GB em todos os ciclos; sem ballooning oscila, atingindo pico de 3 GB no ciclo 4.
* `02_backing_by_vm.png`: com ballooning o backing de cada VM se adapta à demanda (ex.: vm-2 sobe para 8 GB no ciclo 4 e desce para 7 GB no ciclo 5); sem ballooning permanece fixo (3/5/3 GB).
* `03_host_free_memory.png`: com ballooning `H` cai de 3→0 GB até o ciclo 3 e permanece 0; sem ballooning `H` mantém-se em 3 GB (memória livre nunca utilizada).
* `04_balloon_reclaimed.png`: com ballooning o estoque do balão sobe para 2 GB no ciclo 4 e permanece até o ciclo 6 (redistribuído entre vm-1 e vm-2 no ciclo 5).
* `05_operations.png`: com ballooning, alocações nos ciclos 2 e 3, inflação no ciclo 4, inflação+deflação no ciclo 5.

### 4.5 Limitação demonstrada

Mesmo com `H = 0` e backing total no limite físico (14 GB), o balonamento consegue atender toda a demanda porque redistribui memória já respaldada entre VMs (via inflação de doadoras + alocação do host). A limitação só apareceria se a soma das demandas excedesse `BACKING_MAX` — caso do cenário `overload`.

---

## 5. Cenário `overload`

### 5.1 Objetivo

Demonstrar o limite físico intrínseco do memory ballooning: quando a demanda total excede a capacidade física disponível para backing, não há alívio possível via balonamento.

### 5.2 O que ocorreu em cada ciclo

O cenário tem **5 ciclos**, todos com a mesma demanda (vm-1=6, vm-2=6, vm-3=6 → 18 GB/ciclo; 90 GB acumulados).

| Ciclo | Demanda | Atendida | Não atendida | Taxa | Estoque balão |
|---|---:|---:|---:|---:|---:|
| 1 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| 2 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| 3 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| 4 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| 5 | 18 GB | 14 GB | 4 GB | 77,78% | 0 GB |
| **Total** | **90 GB** | **70 GB** | **20 GB** | **77,78%** | **0 GB** |

Detalhe por VM (todos os ciclos, idênticos):
* vm-1: C=6, B=4, D=6 → não atendida 2 GB (falta de capacidade física, `H = 0`).
* vm-2: C=6, B=6, D=6 → não atendida 0 GB.
* vm-3: C=4, D=6 → não atendida 2 GB (2 GB acima do configurado `C_i = 4`; não atendível por definição de configuração, mesmo que houvesse memória física livre).

Backing total = 14 GB = `BACKING_MAX`; `H = 0` em todos os ciclos. Não há doadoras com superávit recuperável (todas as VMs já estão no limite ou com `B >= D` sem excedente recuperável sem prejudicar demanda própria). Portanto, nem mesmo com ballooning ocorrem operações (0 inflações, 0 deflações, 0 alocações em todos os ciclos).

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

Este é o cenário de limite físico. Mesmo esgotando todo o superávit recuperável (que neste cenário é zero), parte da demanda permanece não atendida porque `soma(D_i) = 18 GB > BACKING_MAX = 14 GB`. Além disso, 2 GB da demanda de vm-3 excedem sua memória configurada (`C_i = 4 GB`) e são não atendíveis por definição. Isso confirma que o memory ballooning redistribui memória existente, mas não expande a capacidade física do host.

---

## 6. Tabela comparativa final (dados gerados)

| Cenário | Modo | Ciclos | Demanda total | Atendida | Não atendida | Taxa ponderada | Último ciclo (taxa) | Pico não atendida | Estoque balão final |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| basic | ballooning | 3 | 30 GB | 30 GB | 0 GB | 100% | 100% | 0 GB | 1 GB |
| basic | baseline | 3 | 30 GB | 27 GB | 3 GB | 90% | 90% | 1 GB | 0 GB |
| dynamic | ballooning | 6 | 65 GB | 65 GB | 0 GB | 100% | 100% | 0 GB | 2 GB |
| dynamic | baseline | 6 | 65 GB | 58 GB | 7 GB | 89,23% | 90,91% | 3 GB | 0 GB |
| overload | ballooning | 5 | 90 GB | 70 GB | 20 GB | 77,78% | 77,78% | 4 GB | 0 GB |
| overload | baseline | 5 | 90 GB | 70 GB | 20 GB | 77,78% | 77,78% | 4 GB | 0 GB |

## 7. Conclusões gerais

1. **O balonamento elimina a não atendida quando há superávit recuperável físico.** Nos cenários `basic` e `dynamic`, a demanda não atendida cai para 0 GB com ballooning (reduções de 3,0 GB e 7,0 GB em relação ao baseline).
2. **O balonamento não cria memória física.** No cenário `overload`, onde `soma(D_i) > BACKING_MAX`, ambos os modos atendem apenas 70 GB de 90 GB (77,78%) e o delta é zero.
3. **Estoque atual ≠ volume acumulado.** No `dynamic`, foram inflados 3 GB ao longo do experimento e desinflados 1 GB, de modo que o estoque final do balão é de 2 GB (conferido em `last_cycle.total_reclaimed_gb` e nos CSVs).
4. **Último ciclo ≠ agregado.** No `dynamic` sem ballooning, a taxa ponderada é 89,23% enquanto a do último ciclo é 90,91%; ler um como o outro gera interpretação equivocada do experimento.
5. **Todos os invariantes físicos são preservados** em todos os ciclos de todos os cenários (`soma(B_i) <= 14 GB`, `H >= 0`, `B_i + L_i <= C_i`).

---
