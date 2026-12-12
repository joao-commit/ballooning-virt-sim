# Algoritmo de Gerenciamento — Memory Ballooning

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Unidade padrão:** GB
**Estado:** Implementado em `src/hypervisor.py` (`Hypervisor.redistribute`), `src/simulator.py` e `src/metrics.py`.

---

## 1. Regras formais do Memory Ballooning

Todas as regras abaixo são derivadas do modelo em `docs/memory_model.md` e estão implementadas exatamente como descritas.

### 1.1 Constantes do host

```
RAM_TOTAL      = 16   # GB
RESERVA_HOST   = 2    # GB (reserva obrigatória, nunca alocada a VMs)
BACKING_MAX    = RAM_TOTAL - RESERVA_HOST   # = 14 GB
```

### 1.2 Grandezas derivadas por VM `i`

```
H                = BACKING_MAX - soma(B_k para todo k)   # memória física livre do host
E_i              = B_i                                    # disponível para aplicações
NA_i             = max(0, D_i - B_i)                      # demanda não atendida
S_i              = max(0, B_i - D_i)                      # superávit recuperável (doadora)
Esp_i            = C_i - B_i                              # espaço configurado livre
Nec_i            = max(0, min(D_i, C_i) - B_i)            # déficit atendível (necessitada)
```

### 1.3 Inflação do balão — `inflar(vm, delta)`

O driver de balão da VM doadora aloca `delta` GB para o balão (retirando do pool disponível para aplicações) e o hipervisor recupera o backing físico correspondente dessas páginas, tornando-as memória livre do host.

**Pré-condições (obrigatórias):**
1. `delta > 0`
2. `delta <= B_vm - D_vm` → recupera **somente memória que não é necessária para atender a demanda** da VM doadora; após a inflação ainda vale `B_vm >= D_vm`.
3. `delta <= B_vm` → não deixa backing negativo.

**Efeitos:**
```
B_vm <- B_vm - delta
L_vm <- L_vm + delta
H    <- H + delta
```

**Invariantes preservados:** `B_vm + L_vm` se conserva (continua `<= C_vm`); `H >= 0`.

### 1.4 Deflação do balão — `deflar(vm, delta)`

Devolve `delta` GB de memória física à VM que anteriormente teve páginas recuperadas (tinha balão inflado).

**Pré-condições:**
1. `delta > 0`
2. `delta <= L_vm` → não desinfla mais do que está inflado.
3. `delta <= H` → a deflação é **limitada pela disponibilidade de memória física no host**; se `H = 0`, a deflação é bloqueada.
4. `B_vm + delta <= C_vm` → não excede a memória configurada da VM.

**Efeitos:**
```
B_vm <- B_vm + delta
L_vm <- L_vm - delta
H    <- H - delta
```

### 1.5 Recuperação de memória física

Ocorre dentro de `inflar`: o hipervisor reassume as páginas físicas do host que estavam respaldando as páginas alocadas ao balão da VM doadora. Essa memória passa a ser `H` (memória livre do host) e pode ser reatribuída.

### 1.6 Redistribuição do backing físico

O backing recuperado (agora em `H`) é disponibilizado para VMs necessitadas **apenas até o limite da memória configurada de cada uma** (`Esp_i = C_i - B_i`). Não há transferência direta VM→VM: o fluxo é sempre `VM doadora → hipervisor (H) → VM necessitada`.

### 1.7 Identificação de VMs

| Tipo | Condição | Grandeza usada |
|---|---|---|
| **Doadora** | `B_i > D_i` | Superávit recuperável `S_i = B_i - D_i` |
| **Necessitada** | `D_i > B_i` | Déficit atendível `Nec_i = min(D_i, C_i) - B_i` |

Uma VM pode ser doadora em um ciclo e necessitada no próximo (cenário dinâmico).

### 1.8 Limites mínimos e máximos

* `B_i` mínimo: `0` (ou `min_memory_gb` do cenário, quando informado).
* `B_i` máximo: `C_i`.
* `L_i` mínimo: `0`.
* `soma(B_i)` máximo: `BACKING_MAX` (= 14 GB).
* `delta` de inflação máximo de uma doadora: `S_i` (sem prejudicar sua própria demanda).

### 1.9 Situações em que a demanda não pode ser atendida

1. `D_i > C_i`: demanda acima do configurado; o máximo atendível é `C_i`.
2. `H = 0` e não existe doadora com `S_i > 0`: não há memória física para recuperar.
3. Deflação bloqueada porque `H = 0`.
4. `soma(D_i) > BACKING_MAX`: mesmo esgotando todo o superávit, parte da demanda permanece não atendida (limitação física — cenário de sobrecarga).

---

## 2. Algoritmo de gerenciamento (implementado em `hypervisor.redistribute`)

A redistribuição executa **três fases por ciclo**, nessa ordem:

### Fase 1 — Usar memória livre do host primeiro, inflar doadores apenas para o restante

1. Identificar doadoras (`S_i > 0`) e necessitadas (`Nec_i > 0`).
2. `total_needed = soma(déficits das necessitadas)`.
3. `free_to_use = min(total_needed, H)` — usa primeiro a memória física livre do host.
4. `remaining_needed = total_needed - free_to_use`.
5. `to_free = max(0, min(remaining_needed, soma(S_i das doadoras)))` — quanto recuperar por inflação.
6. Inflar doadoras (maior superávit primeiro) até cobrir `to_free`. Cada inflação bem-sucedida conta como 1 operação de inflação e adiciona o volume a `inflated_gb`.

> Nenhuma inflação ocorre quando a memória livre já é suficiente para atender todas as necessitadas.

### Fase 2 — Alocar backing livre do host às necessitadas

Com a memória livre do host recalculada após as inflações, alocar backing direto (distinto de desinflação do próprio balão) a cada necessitada, limitado por `min(déficit, H, Esp_i)`. Cada alocação bem-sucedida conta como 1 operação de alocação e adiciona o volume a `allocated_gb`.

### Fase 3 — Deflação de balões próprios

Desinflar balões de VMs que:
* possuem balão inflado (`L_i > 0`);
* voltaram a ter demanda não atendida (`D_i > B_i`);
* e há memória física livre no host (`H > 0`).

O volume é `min(L_i, D_i - B_i, H, C_i - B_i)`. Cada desinflação bem-sucedida conta como 1 operação de deflação e subtrai do estoque `L_i`, adicionando o volume a `deflated_gb`.

O algoritmo é **determinístico**: doadoras e necessitadas são ordenadas (maior superávit/déficit primeiro; empates desempatados pelo id da VM), de modo que o mesmo cenário produz sempre o mesmo resultado.

---

## 3. Rastreamento exemplificado — Cenário `basic`

**Estado inicial (ciclo 0):**
```
vm-1: C=6  B=4  D=5  L=0   (NA=1, S=0,  Nec=1)
vm-2: C=6  B=6  D=2  L=0   (NA=0, S=4,  Nec=0)
vm-3: C=4  B=4  D=3  L=0   (NA=0, S=1,  Nec=0)
H = 14 - (4+6+4) = 0
```

**Ciclo 1 (demandas: vm-1=5, vm-2=2, vm-3=3):**

| Ação | vm-1 | vm-2 | vm-3 | H | Observação |
|---|---:|---:|---:|---:|---|
| Início | B=4 | B=6 | B=4 | 0 | vm-1 necessitada (Nec=1); vm-2 e vm-3 doadoras |
| inflar(vm-2, 1) | B=4 | B=5, L=1 | B=4 | 1 | Recupera 1 GB de vm-2 (S2=4 >= 1; B2=5 >= D2=2 ✓) |
| alocar p/ vm-1 | B=5 | B=5 | B=4 | 0 | vm-1 atendida (B1=5 = D1=5) |

**Resultado do ciclo 1:**
```
vm-1: B=5  L=0  NA=0   (demanda atendida)
vm-2: B=5  L=1  NA=0   (balão inflado com 1 GB)
vm-3: B=4  L=0  NA=0
H = 0
Verificações: soma(B)=14 = BACKING_MAX ✓; B_i <= C_i ✓; B_i+L_i <= C_i ✓
```

**Métricas do ciclo 1:**
* Inflações: 1 (vm-2, 1 GB); Deflações: 0; Alocações: 1 (vm-1, 1 GB).
* Memória recuperada pelo balão (estoque): 1 GB.
* Demanda não atendida total: 0 GB.
* Taxa de atendimento: (5+2+3)/(5+2+3) = 100%.

Nos ciclos 2 e 3 do cenário `basic` as demandas não mudam, não há déficit, não há doadoras necessárias e não ocorrem operações.

---

## 4. Rastreamento exemplificado — Cenário `dynamic`

O cenário `dynamic` tem 6 ciclos e demanda flutuante. Resumo por ciclo (modo **com ballooning**):

| Ciclo | Demanda total | Atendida | Não atendida | Taxa | Inflação (ops/GB) | Deflação (ops/GB) | Alocação (ops/GB) | Estoque balão final |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 9 | 9 | 0 | 100% | 0 / 0 | 0 / 0 | 0 / 0 | 0 |
| 2 | 12 | 12 | 0 | 100% | 0 / 0 | 0 / 0 | 2 / 2 | 0 |
| 3 | 12 | 12 | 0 | 100% | 0 / 0 | 0 / 0 | 1 / 1 | 0 |
| 4 | 12 | 12 | 0 | 100% | 1 / 2 | 0 / 0 | 1 / 2 | 2 |
| 5 | 9 | 9 | 0 | 100% | 1 / 1 | 1 / 1 | 0 / 0 | 2 |
| 6 | 11 | 11 | 0 | 100% | 0 / 0 | 0 / 0 | 0 / 0 | 2 |
| **Total** | **65** | **65** | **0** | **100%** | **2 / 3** | **1 / 1** | **4 / 5** | **2** |

* Ciclos 1–3: somente alocações da memória livre do host (H > 0), nenhuma inflação.
* Ciclo 4: vm-2 demanda 8 GB (acima do backing de 5 GB); infla-se vm-1 (2 GB) e aloca-se para vm-2. Estoque sobe para 2 GB.
* Ciclo 5: vm-2 demanda cai para 4 GB; desinfla-se 1 GB do próprio balão de vm-2 (volta para o backing dela) e infla-se 1 GB de vm-1. Estoque permanece 2 GB.
* Ciclo 6: sem operações.

Baseline (sem ballooning): nenhuma operação em nenhum ciclo; demanda não atendida total de 7 GB ao longo dos 6 ciclos (pico de 3 GB no ciclo 4), taxa ponderada de 89,23%. A taxa do **último ciclo** do baseline é 90,91% — não confunda com a taxa ponderada do experimento inteiro.

---

## 5. Regras de parada e encerramento

Uma simulação encerra quando todos os ciclos do cenário foram executados.

---

## 6. Métricas e deltas (summary.json)

Para cada cenário, `run_experiments.py` gera `results/<cenario>/summary.json` com:

* `demand_total_gb`: soma da demanda de todos os ciclos (igual nos dois modos; nunca nulo).
* `ballooning.aggregate` / `baseline.aggregate`: totais e taxa ponderada de todo o experimento.
* `ballooning.last_cycle` / `baseline.last_cycle`: resultado do último ciclo (bloco separado).
* `peak_unmet_gb`: pico de demanda não atendida em qualquer ciclo.
* `total_inflated_gb`, `total_deflated_gb`, `total_allocated_gb`: volumes acumulados (GB).
* `balloon_inflated_gb_end`: estoque atualmente inflado ao final (separado do histórico acumulado).
* `difference_ballooning_minus_baseline`: deltas padronizados:
  * `demand_unmet_reduction_gb = baseline − ballooning` (positivo = redução da não atendida graças ao ballooning);
  * `service_rate_delta_pp = ballooning − baseline` (variação da taxa de atendimento);
  * operações e volumes: `ballooning − baseline`.

---
