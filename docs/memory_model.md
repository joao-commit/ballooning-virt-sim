# Modelo de Memória — Memory Ballooning (Simulação)

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Disciplina:** Sistemas Operacionais
**Unidade padrão:** GB (gigabytes)
**Estado:** Implementado em `src/` e validado por testes automatizados (`tests/`).

---

## 1. Conceitos fundamentais e diferenciação de memórias

O modelo distingue claramente três grandezas por máquina virtual (VM). Essa diferenciação é obrigatória para coerência matemática do simulador.

| Conceito | Símbolo | Significado | Restrição |
|---|---|---|---|
| **Memória configurada** | `C_i` | Quantidade máxima de memória que o sistema operacional convidado (guest) acredita possuir. É o teto de alocação interna da VM. | `0 <= B_i + L_i <= C_i` |
| **Memória respaldada (backing)** | `B_i` | Memória física do host atualmente alocada/mapeada para a VM `i`. É a memória física que o host disponibiliza à VM e que sustenta suas páginas. Não é, necessariamente, a memória livre das aplicações convidadas. | `0 <= B_i <= C_i` |
| **Memória disponível para aplicações** | `E_i` | Parte do backing que o guest pode entregar às aplicações. Páginas alocadas ao driver de balão já tiveram o backing físico retirado (foram recuperadas) e, portanto, não contam em `B_i` nem estão disponíveis para aplicações. | `E_i = B_i` (veja seção 3) |

> **Regra de ouro:** o hipervisor **não transfere memória diretamente de uma VM para outra**. O que ocorre é: o hipervisor recupera páginas físicas de uma VM doadora (elas tornam-se memória livre do host) e, em seguida, usa essa memória livre do host para respaldar páginas de uma VM necessitada que já possui capacidade configurada (`C_i`) disponível.

---

## 2. Estado de uma VM

Cada VM `i` é modelada pelos seguintes atributos de estado:

| Atributo | Símbolo | Tipo | Descrição |
|---|---|---|---|
| Identificador | `id` | string | `vm-1`, `vm-2`, `vm-3` |
| Memória configurada | `C_i` | GB (constante) | Teto da VM; não muda durante a execução |
<<<<<<< HEAD
| Memória respaldada | `B_i` | GB | Páginas físicas do host alocadas à VM. Representa a memória física que o host disponibiliza à VM; não é a memória livre das aplicações do guest. |
| Demanda das aplicações | `D_i` | GB | Memória que as aplicações dentro do guest solicitam no ciclo atual. Aproximação didática: trata-se de um valor agregado (em GB) que representa o quanto as aplicações gostariam de ter respaldado; o guest é modelado como um único consumidor de memória. |
| Tamanho do balão | `L_i` | GB | Memória alocada pelo driver de balão dentro do guest; indisponível para aplicações e sem backing físico após recuperação. |
=======
| Memória respaldada | `B_i` | GB | Páginas físicas do host alocadas à VM |
| Demanda das aplicações | `D_i` | GB | Memória que as aplicações dentro do guest solicitam no ciclo atual |
| Tamanho do balão (estoque atual) | `L_i` | GB | Memória alocada pelo driver de balão dentro do guest; indisponível para aplicações e sem backing físico após recuperação. **Este é o estoque atual ao final do ciclo, não o volume acumulado histórico.** |
>>>>>>> feature/experimentos

Variável global do host:

| Atributo | Símbolo | Descrição |
|---|---|---|
| Memória física livre do host | `H` | GB de memória física do host não respaldando nenhuma VM |

---

## 3. Invariantes (consistência matemática)

Devem ser verdadeiros **em todo instante** da simulação:

1. **Limite de backing por VM:** `0 <= B_i <= C_i`
2. **Limite do balão dentro do configurado:** `0 <= L_i` e `B_i + L_i <= C_i`
   *Interpretação:* o guest não pode alocar (aplicações + balão) além do que está configurado.
3. **Limite físico do host:** `soma(B_i para todo i) <= BACKING_MAX`
4. **Memória livre do host:** `H = BACKING_MAX - soma(B_i)` → logo `H >= 0` sempre.
5. **Memória disponível para aplicações:** `E_i = B_i`

> Justificativa de `E_i = B_i`: quando o balão é inflado, as páginas alocadas pelo driver deixam de ter backing físico (são recuperadas pelo hipervisor) e deixam de contar em `B_i`. Assim, toda memória respaldada remanescente da VM está disponível para aplicações. O balão `L_i` representa memória que o guest alocou e que já teve o backing físico retirado — por isso não está nem em `B_i` nem disponível para apps.

---

## 4. Distinção entre estoque atual e volumes acumulados

O simulador separa duas grandezas que costumam ser confundidas:

| Grandeza | Símbolo | Significado |
|---|---|---|
| **Estoque atual do balão ao final do ciclo** | `L_i` (ou `total_reclaimed_gb` por ciclo) | Quantidade atualmente inflada no balão da VM naquele instante. É um estado (estoque), não um acumulado. |
| **Volume acumulado de inflações** | `total_inflated_gb` | Soma de tudo o que foi inflado ao longo de todos os ciclos. |
| **Volume acumulado de deflações** | `total_deflated_gb` | Soma de tudo o que foi desinflado ao longo de todos os ciclos. |

Relação entre elas (ao final da simulação):
```
estoque_atual_total = total_inflated_gb - total_deflated_gb
```

Por exemplo, no cenário `dynamic` com ballooning: `total_inflated_gb = 3.0`, `total_deflated_gb = 1.0`, logo o estoque atual ao final é `2.0 GB` (que confere com `total_reclaimed_gb` do último ciclo). Isso mostra que o balão terminou com 2 GB inflados, embora 3 GB tenham sido inflados ao longo do experimento (1 GB foi depois desinflado).

---

## 5. Grandezas derivadas por VM

* **Memória disponível para aplicações:** `E_i = B_i`
* **Demanda não atendida:** `NA_i = max(0, D_i - B_i)`
* **Superávit recuperável (candidata a doadora):** `S_i = max(0, B_i - D_i)`
  *É a quantidade máxima que pode ser recuperada da VM `i` sem prejudicar o atendimento da sua própria demanda.*
* **Espaço configurado livre (teto de recebimento):** `Esp_i = C_i - B_i` — quanto a VM ainda pode receber até atingir sua memória configurada.
* **Espaço real para alocação direta:** `Esp_real_i = max(0, C_i - B_i - L_i)` — quanto a VM pode receber de backing físico do host no ciclo, descontando o espaço já ocupado pelo balão (`L_i`). Uma VM com balão inflado ocupa parte de sua capacidade configurada com o balão, portanto não pode receber backing acima desse espaço real, sob risco de violar `B_i + L_i <= C_i`. A alocação direta de backing **não pode** utilizar o espaço já ocupado pelo balão.
* **Déficit atendível (candidata a necessitada):** `Nec_i = max(0, min(D_i, C_i) - B_i)`
  *A demanda só pode ser atendida até o teto configurado `C_i`; além disso só com reconfiguração da VM (fora do escopo do balão). Uma VM com `D_i > C_i` e `B_i = C_i` não possui déficit atendível.*

### 3.5 Observações sobre a contabilidade e a aproximação didática

**Backing não é memória livre das aplicações.** `B_i` é a memória física do host disponibilizada à VM, e não a quantidade de memória que as aplicações convidadas efetivamente têm livre para usar. Quando o balão é inflado, o driver de balão aloca páginas dentro do guest, mas essas páginas perdem o backing físico (são recuperadas pelo hipervisor). Assim, `L_i` não consome backing físico: ao contrário, a inflação *libera* backing físico (reduz `B_i` e aumenta `H`). Toda memória respaldada remanescente (`B_i`) está disponível para aplicações, por isso `E_i = B_i`.

**Aproximação didática da demanda.** `D_i` é modelada como um valor agregado (em GB) que representa o quanto as aplicações dentro do guest gostariam de ter respaldado no ciclo atual. O simulador não modela processos individuais, alocação de páginas dentro do guest, swap ou paginação do guest; considera apenas o total de memória física que o host deve respaldar para cada VM.

**Sem dupla contagem.** O backing físico de uma página é contado em exatamente um lugar: ou em `B_i` de alguma VM (ainda respaldando a VM) ou em `H` (memória livre do host, já recuperada). Quando o balão infla, `delta` sai de `B_vm` e entra em `H` — não é somado em ambos. Quando o balão desinfla, `delta` sai de `H` e entra em `B_vm` — novamente, não é somado em ambos. A soma `soma(B_i) + H` é sempre igual a `BACKING_MAX`, garantindo que nenhuma página física seja contada duas vezes.

---

## 6. Métricas agregadas do experimento (summary)

Para cada modo (com/sem ballooning) o resumo agrega todos os ciclos:

| Métrica | Significado |
|---|---|
| `total_demand_gb` | Soma da demanda de todos os ciclos |
| `total_demand_met_gb` | Soma da demanda atendida de todos os ciclos |
| `total_demand_unmet_gb` | Soma da demanda não atendida de todos os ciclos |
| `weighted_service_rate` | `total_demand_met_gb / total_demand_gb` (taxa ponderada pelo volume, não média aritmética das taxas por ciclo) |
| `peak_unmet_gb` | Pico (máximo) de demanda não atendida em qualquer ciclo |
| `total_inflation_ops` / `total_deflation_ops` / `total_allocation_ops` | Contagem acumulada de operações |
| `total_inflated_gb` / `total_deflated_gb` / `total_allocated_gb` | Volume acumulado (GB) de inflação, deflação e alocação |
| `last_cycle.*` | Resultado do último ciclo (bloco separado; não confunda com agregados) |
| `balloon_inflated_gb_end` | Estoque atualmente inflado no balão ao final (separado do histórico acumulado) |

---

## 7. Parâmetros do host e cenário base

**Parâmetros do host (comuns aos três cenários):**

* RAM física total: `RAM_TOTAL = 16 GB`
* Reserva obrigatória do host: `RESERVA_HOST = 2 GB`
* Backing máximo disponível para VMs: `BACKING_MAX = 16 - 2 = 14 GB`

**Configuração inicial do cenário `basic` (ciclo 0):**

| VM | `C_i` (configurada) | `B_i` (respaldada inicial) | `D_i` (demanda inicial) | `E_i` | `NA_i` | `S_i` | `Nec_i` |
|---|---:|---:|---:|---:|---:|---:|---:|
| vm-1 | 6 | 4 | 5 | 4 | 1 | 0 | 1 |
| vm-2 | 6 | 6 | 2 | 6 | 0 | 4 | 0 |
| vm-3 | 4 | 4 | 3 | 4 | 0 | 1 | 0 |

**Verificações de consistência do estado inicial (basic):**

* `B_1 + B_2 + B_3 = 4 + 6 + 4 = 14 = BACKING_MAX` → `H = 0` ✓
* `soma(B_i) + RESERVA_HOST = 14 + 2 = 16 = RAM_TOTAL` (limite físico respeitado) ✓
* `B_i <= C_i` para toda VM ✓
* `B_i + L_i <= C_i` com `L_i = 0` inicialmente ✓

> Observação importante: no estado inicial do cenário `basic` o host não tem memória física livre (`H = 0`). Qualquer atendimento de nova demanda exige **primeiro** inflar balões em VMs doadoras (recuperando backing físico) e só então redistribuir esse backing para VMs necessitadas.

---

## 8. Operações primitivas do balão

### 8.1 Inflação do balão — `inflar(vm, delta)`

Recupera `delta` GB de memória física de uma VM doadora.

*Pré-condições (todas obrigatórias):*
1. `delta > 0`
2. `delta <= B_vm - D_vm` → só recupera memória **não necessária para atender a demanda** da VM (após inflação, `B_vm >= D_vm` ainda vale)
3. `delta <= B_vm` → não deixa backing negativo

*Efeitos:*
```
B_vm  <- B_vm - delta
L_vm  <- L_vm + delta
H     <- H + delta
```

*Invariantes preservados:* `B_vm - delta >= D_vm` (demanda ainda atendida); `B_vm + L_vm` é conservado; `H` continua >= 0.

### 8.2 Deflação do balão — `deflar(vm, delta)`

Devolve `delta` GB de memória física a uma VM que anteriormente teve páginas recuperadas (tinha balão inflado).

*Pré-condições:*
1. `delta > 0`
2. `delta <= L_vm` → não desinfla mais do que está inflado
3. `delta <= H` → deflação limitada pela disponibilidade de memória física no host
4. `B_vm + delta <= C_vm` → não excede memória configurada da VM

*Efeitos:*
```
B_vm  <- B_vm + delta
L_vm  <- L_vm - delta
H     <- H - delta
```

> A deflação pode ser limitada pela memória física do host: se `H = 0`, não há páginas físicas para devolver e a deflação é bloqueada.

---

## 9. Fórmulas resumidas

```
BACKING_MAX      = RAM_TOTAL - RESERVA_HOST                  (= 14 GB)
H                = BACKING_MAX - soma(B_i)
E_i              = B_i
NA_i             = max(0, D_i - B_i)
S_i              = max(0, B_i - D_i)        # superávit recuperável (doadora)
Esp_i            = C_i - B_i                 # espaço configurado livre (teto)
Esp_real_i       = max(0, C_i - B_i - L_i)   # espaço real para alocação direta
Nec_i            = max(0, min(D_i, C_i) - B_i)  # déficit atendível (necessitada)
estoque_atual    = total_inflated_gb - total_deflated_gb
weighted_rate    = total_demand_met_gb / total_demand_gb
```

---

## 10. Situações em que a demanda não pode ser atendida

1. `D_i > C_i`: a demanda excede a memória configurada da VM. O máximo atendível é `C_i`, mesmo que haja memória física livre no host. A parcela `D_i - C_i` é não atendível por definição de configuração.
2. `H = 0` e não existe VM doadora com `S_i > 0`: não há memória física para recuperar; `NA_i` persiste.
3. Deflação solicitada com `H = 0`: não há páginas físicas disponíveis para devolver; a deflação é bloqueada.
4. Soma das demandas `soma(D_i) > BACKING_MAX`: mesmo esgotando todo o superávit recuperável, parte da demanda fica não atendida (cenário de sobrecarga — limitações inerentes do ballooning).

---
