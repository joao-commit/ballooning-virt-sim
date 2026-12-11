# Modelo de Memória — Memory Ballooning (Simulação)

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Disciplina:** Sistemas Operacionais
**Unidade padrão:** GB (gigabytes)
**Etapa:** Modelagem (sem implementação)
**Status do modelo:** FECHADO — decisão de modelagem tomada (seção 9)

---

## 1. Conceitos fundamentais e diferenciação de memórias

O modelo distingue claramente quatro grandezas por máquina virtual (VM). Essa diferenciação é obrigatória para coerência matemática do simulador.

| Conceito | Símbolo | Significado | Restrição |
|---|---|---|---|
| **Mínimo operacional** | `m_i` (`min_memory_gb`) | Reserva de funcionamento da VM `i`. É o mínimo de backing físico que o hipervisor **jamais** recupera da VM pela inflação do balão. Parâmetro constante por VM, definido no cenário. | `0 <= m_i <= C_i` |
| **Memória configurada** | `C_i` | Quantidade máxima de memória que o sistema operacional convidado (guest) acredita possuir. É o teto de alocação interna da VM. Não muda durante a execução. | `C_i >= 0` e `m_i <= C_i` |
| **Memória respaldada (backing)** | `B_i` | Memória física do host atualmente alocada/mapeada para a VM `i`. É a memória física que o host disponibiliza à VM e que sustenta suas páginas. Não é, necessariamente, a memória livre das aplicações convidadas. | `m_i <= B_i <= C_i` |
| **Memória disponível para aplicações** | `E_i` | Parte do backing que o guest pode entregar às aplicações. Páginas alocadas ao driver de balão já tiveram o backing físico retirado (foram recuperadas) e, portanto, não contam em `B_i` nem estão disponíveis para aplicações. | `E_i = B_i` (veja seção 4) |

> **Regra de ouro:** o hipervisor **não transfere memória diretamente de uma VM para outra**. O que ocorre é: o hipervisor recupera páginas físicas de uma VM doadora (elas tornam-se memória livre do host) e, em seguida, usa essa memória livre do host para respaldar páginas de uma VM necessitada que já possui capacidade configurada (`C_i`) disponível.

---

## 2. Estado de uma VM

Cada VM `i` é modelada pelos seguintes atributos de estado:

| Atributo | Símbolo | Tipo | Descrição |
|---|---|---|---|
| Identificador | `id` | string | `VM1`, `VM2`, `VM3` |
| Memória configurada | `C_i` | GB (constante) | Teto da VM; não muda durante a execução |
| Mínimo operacional | `m_i` (`min_memory_gb`) | GB (constante) | Piso de backing que a inflação jamais pode violar; definido no cenário |
| Memória respaldada | `B_i` | GB | Páginas físicas do host alocadas à VM. Representa a memória física que o host disponibiliza à VM; não é a memória livre das aplicações do guest. |
| Demanda das aplicações | `D_i` | GB | Memória que as aplicações dentro do guest solicitam no ciclo atual. Aproximação didática: trata-se de um valor agregado (em GB) que representa o quanto as aplicações gostariam de ter respaldado; o guest é modelado como um único consumidor de memória. |
| Tamanho do balão | `L_i` | GB | Memória alocada pelo driver de balão dentro do guest; indisponível para aplicações e sem backing físico após recuperação. |

Variável global do host:

| Atributo | Símbolo | Descrição |
|---|---|---|
| Memória física livre do host | `H` | GB de memória física do host não respaldando nenhuma VM |

---

## 3. Invariantes (consistência matemática)

Devem ser verdadeiros **em todo instante** da simulação:

1. **Piso operacional e teto de backing por VM:** `m_i <= B_i <= C_i`
   *Interpretação:* o backing nunca é reduzido abaixo do mínimo operacional `m_i`, nem excede a memória configurada `C_i`.
2. **Limite do balão dentro do configurado:** `0 <= L_i` e `B_i + L_i <= C_i`
   *Interpretação:* o guest não pode alocar (aplicações + balão) além do que está configurado. É o invariante explicitado pelo modelo.
3. **Limite físico do host:** `soma(B_i para todo i) <= BACKING_MAX`
4. **Memória livre do host:** `H = BACKING_MAX - soma(B_i)`  → logo `H >= 0` sempre.
5. **Memória disponível para aplicações:** `E_i = B_i`

> Justificativa de `E_i = B_i`: quando o balão é inflado, as páginas alocadas pelo driver deixam de ter backing físico (são recuperadas pelo hipervisor) e deixam de contar em `B_i`. Assim, toda memória respaldada remanescente da VM está disponível para aplicações. O balão `L_i` representa memória que o guest alocou e que já teve o backing físico retirado — por isso não está nem em `B_i` nem disponível para apps.

> **Piso operacional nunca violado:** a inflação só é permitida enquanto `B_i - delta >= max(D_i, m_i)` (seção 6), portanto `B_i` nunca desce abaixo de `m_i` nem abaixo de `D_i`. A deflação apenas aumenta `B_i`, então não viola o piso. O estado inicial deve respeitar `m_i <= B_i <= C_i`.

---

## 4. Grandezas derivadas por VM

* **Memória disponível para aplicações:** `E_i = B_i`
* **Demanda não atendida (total):** `NA_i = max(0, D_i - B_i)`
  Mede toda a demanda que não está respaldada, incluindo a parcela acima do teto configurado `C_i`.
* **Superávit recuperável (candidata a doadora):**
  `S_i = max(0, min(B_i - D_i, B_i - m_i))`  equivalentes a `max(0, B_i - max(D_i, m_i))`
  *É a quantidade máxima que pode ser recuperada da VM `i` pela inflação do balão respeitando **simultaneamente** a demanda da própria VM e o mínimo operacional: após a inflação vale `B_i >= max(D_i, m_i)`. Uma VM com `S_i = 0` não é doadora.*
* **Espaço configurado livre (capacidade de receber backing):** `Esp_i = C_i - B_i`
* **Déficit atendível (candidata a necessitada):** `Nec_i = max(0, min(D_i, C_i) - B_i)`
  *A demanda só pode ser atendida até o teto configurado `C_i`; a parcela acima de `C_i` exige reconfiguração da VM (fora do escopo do balão).*

### 4.1 Demanda não atendida (NA) vs déficit atendível (Nec)

| Grandeza | Fórmula | O que mede |
|---|---|---|
| **NA — demanda não atendida (total)** | `NA_i = max(0, D_i - B_i)` | Toda demanda da VM que não está respaldada, inclusive a parcela acima do configurado (`D_i > C_i`). |
| **Nec — déficit atendível** | `Nec_i = max(0, min(D_i, C_i) - B_i)` | Parcela da demanda que o ballooning **pode, de fato**, atender: limitada ao teto configurado `C_i` e ao backing disponível. |

* Sempre vale `Nec_i <= NA_i`, porque `min(D_i, C_i) <= D_i`.
* A diferença `NA_i - Nec_i` concentra a parcela de demanda acima do configurado, `max(0, D_i - C_i)`, que é **inerentemente não atendível** pelo balão.
* **`D_i > C_i` não pode ser resolvido pelo ballooning:** o guest não pode usar backing físico além de `C_i` (seu teto configurado). Mesmo que haja memória física livre no host (`H > 0`) ou superávit em doadoras, a parcela `D_i - C_i` permanece não atendida; só uma reconfiguração da VM (aumentar `C_i`) a tornaria atendível, o que está fora do escopo do memory ballooning.

---

## 5. Cenário base — configuração inicial (ciclo 0)

**Parâmetros do host:**

* RAM física total: `RAM_TOTAL = 16 GB`
* Reserva obrigatória do host: `RESERVA_HOST = 2 GB`
* Backing máximo disponível para VMs: `BACKING_MAX = 16 - 2 = 14 GB`

**Configuração inicial das VMs:**

| VM | `C_i` | `B_i` | `D_i` | `m_i` (`min_memory_gb`) | `E_i` | `NA_i` | `S_i` | `Nec_i` | `Esp_i` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| VM1 | 6 | 4 | 5 | 1 | 4 | 1 | 0 | 1 | 2 |
| VM2 | 6 | 6 | 2 | 2 | 6 | 0 | 4 | 0 | 0 |
| VM3 | 4 | 4 | 3 | 1 | 4 | 0 | 1 | 0 | 0 |

*Cálculo do superávit com o mínimo operacional:*
* VM1: `S_1 = max(0, min(4 - 5, 4 - 1)) = max(0, -1) = 0` (não é doadora; `B_1 < D_1`)
* VM2: `S_2 = max(0, min(6 - 2, 6 - 2)) = 4` (doadora; piso `max(D_2, m_2) = max(2, 2) = 2`)
* VM3: `S_3 = max(0, min(4 - 3, 4 - 1)) = max(0, 1) = 1` (doadora; piso `max(D_3, m_3) = max(3, 1) = 3`)

**Verificações de consistência do estado inicial:**

* `B_1 + B_2 + B_3 = 4 + 6 + 4 = 14 = BACKING_MAX` → `H = 0` ✓
* `soma(B_i) + RESERVA_HOST = 14 + 2 = 16 = RAM_TOTAL` (limite físico respeitado) ✓
* `m_i <= B_i <= C_i` para toda VM (`1 <= 4 <= 6`, `2 <= 6 <= 6`, `1 <= 4 <= 4`) ✓
* `B_i <= C_i` para toda VM ✓
* `B_i + L_i <= C_i` com `L_i = 0` inicialmente ✓

> Observação importante: no estado inicial o host não tem memória física livre (`H = 0`). Qualquer atendimento de nova demanda exige **primeiro** inflar balões em VMs doadoras (recuperando backing físico, respeitando o piso `m_i` e a demanda `D_i`) e só então redistribuir esse backing para VMs necessitadas.

---

## 6. Operações primitivas do balão

### 6.1 Inflação do balão — `inflar(vm, delta)`

Recupera `delta` GB de memória física de uma VM doadora.

*Pré-condições (todas obrigatórias):*
1. `delta > 0`
2. `delta <= B_vm - D_vm`  →  recupera **somente memória que não é necessária para atender a demanda** da VM (após inflação, `B_vm >= D_vm` ainda vale)
3. `delta <= B_vm - m_vm`  →  **não viola o mínimo operacional** da VM (após inflação, `B_vm >= m_vm`)

   De 2 e 3: `delta <= min(B_vm - D_vm, B_vm - m_vm) = B_vm - max(D_vm, m_vm)`, logo após a inflação vale `B_vm >= max(D_vm, m_vm)`. (`delta <= B_vm` é consequente, pois `D_vm >= 0` e `m_vm >= 0`.)

*Efeitos:*
```
B_vm  <- B_vm - delta
L_vm  <- L_vm + delta
H     <- H + delta
```

*Invariantes preservados:* `B_vm - delta >= max(D_vm, m_vm)` (demanda e mínimo operacional ainda atendidos); `B_vm + L_vm` se conserva ((B-delta)+(L+delta) = B+L <= C) ✓; `H` continua >= 0; `m_vm <= B_vm` preservado.

> Efeito do mínimo operacional na inflação: quanto maior `m_vm`, menor o superávit recuperável `S_vm`. Uma VM respaldada apenas até seu mínimo (`B_vm = m_vm`) ou abaixo de sua demanda (`B_vm <= D_vm`) tem `S_vm = 0` e não é doadora.

### 6.2 Deflação do balão — `deflar(vm, delta)`

Devolve `delta` GB de memória física a uma VM que anteriormente teve páginas recuperadas (tinha balão inflado).

*Pré-condições:*
1. `delta > 0`
2. `delta <= L_vm`  →  não desinfla mais do que está inflado
3. `delta <= H`  →  deflação limitada pela disponibilidade de memória física no host
4. `B_vm + delta <= C_vm`  →  não excede memória configurada da VM

*Efeitos:*
```
B_vm  <- B_vm + delta
L_vm  <- L_vm - delta
H     <- H - delta
```

> A deflação pode ser limitada pela memória física do host: se `H = 0`, não há páginas físicas para devolver e a deflação é bloqueada. A deflação apenas aumenta `B_vm`, portanto nunca viola o piso operacional `m_vm`.

---

## 7. Fórmulas resumidas

```
BACKING_MAX      = RAM_TOTAL - RESERVA_HOST                  (= 14 GB)
H                = BACKING_MAX - soma(B_i)
E_i              = B_i
NA_i             = max(0, D_i - B_i)                  # demanda não atendida (total)
S_i              = max(0, min(B_i - D_i, B_i - m_i))  # superávit recuperável (doadora), respeita D_i e m_i
                 = max(0, B_i - max(D_i, m_i))
Esp_i            = C_i - B_i                          # espaço configurado livre
Nec_i            = max(0, min(D_i, C_i) - B_i)        # déficit atendível (necessitada)
```

---

## 8. Situações em que a demanda não pode ser atendida

1. `D_i > C_i`: a demanda excede a memória configurada da VM. O máximo atendível é `C_i`, mesmo que haja memória física livre no host. A parcela `D_i - C_i` é não atendível por definição de configuração e **não pode ser resolvida pelo ballooning** (exigiria reconfiguração da VM, fora do escopo).
2. `H = 0` e não existe VM doadora com `S_i > 0`: não há memória física para recuperar; `NA_i` persiste.
3. Deflação solicitada com `H = 0`: não há páginas físicas disponíveis para devolver; a deflação é bloqueada.
4. Soma das demandas `soma(D_i) > BACKING_MAX`: mesmo esgotando todo o superávit recuperável (respeitando os pisos `m_i`), parte da demanda fica não atendida (cenário de sobrecarga — limitação inerente do ballooning).
5. `B_i <= max(D_i, m_i)` para todas as VMs candidatas a doadora: nenhuma VM tem superávit recuperável (`S_i = 0` em toda parte), então não há backing a redistribuir.

---

## 9. Decisão de modelagem (política adotada) e fórmulas definitivas

### Política escolhida: o mínimo operacional faz parte do modelo

Cada VM possui um parâmetro constante **`min_memory_gb` (símbolo `m_i`)**, definido no cenário, com `0 <= m_i <= C_i`. O mínimo operacional **não é mais 0 por padrão nem uma decisão futura**: é parte integrante do modelo matemático.

Razão da decisão: a implementação já adota `min_memory_gb` com valores positivos nos cenários (por exemplo, `m = 1` / `2` / `1` GB), e esta etapa é de modelagem sem alteração de código Python. Manter o mínimo em zero exigiria remover os mínimos positivos da implementação e dos cenários, o que está fora do escopo desta branch e contraria o código já existente.

### Validações do mínimo operacional

1. **Parâmetro:** `0 <= m_i <= C_i` (o mínimo não pode exceder a memória configurada).
2. **Estado inicial:** `m_i <= B_i <= C_i` para toda VM (o backing inicial respeita o piso).
3. **Inflação:** após qualquer `inflar(vm, delta)`, deve valer `B_vm >= max(D_vm, m_vm)`; equivalentemente `delta <= min(B_vm - D_vm, B_vm - m_vm)`. Assim a inflação respeita ao mesmo tempo a demanda da própria VM e o mínimo operacional.
4. **Deflação:** apenas aumenta `B_vm`, portanto nunca viola o piso `m_vm` (limitada por `H`, `L_vm` e `C_vm`).

### Efeito na inflação (recuperação de backing)

A capacidade recuperável de uma VM doadora respeita simultaneamente a demanda da própria VM e o mínimo operacional:

```
recuperavel_i = max(0, min(B_i - D_i, B_i - m_i))
              = max(0, B_i - max(D_i, m_i))
```

Uma VM só é doadora se `S_i > 0`, isto é, se `B_i > max(D_i, m_i)`. Se `B_i <= m_i` (backing no piso) ou `B_i <= D_i` (sem sobra acima da demanda), `S_i = 0`.

### Fórmulas definitivas

| Grandeza | Fórmula definitiva |
|---|---|
| `H` (memória livre do host) | `H = BACKING_MAX - soma(B_k)` |
| `E_i` (disponível para aplicações) | `E_i = B_i` |
| `NA_i` (demanda não atendida, total) | `NA_i = max(0, D_i - B_i)` |
| `S_i` (superávit recuperável / doadora) | `S_i = max(0, min(B_i - D_i, B_i - m_i)) = max(0, B_i - max(D_i, m_i))` |
| `Esp_i` (espaço configurado livre) | `Esp_i = C_i - B_i` |
| `Nec_i` (déficit atendível / necessitada) | `Nec_i = max(0, min(D_i, C_i) - B_i)` |

### Invariantes definitivos (todo instante)

1. `m_i <= B_i <= C_i`  (piso operacional e teto configurado)
2. `0 <= L_i` e `B_i + L_i <= C_i`  (balão dentro do configurado)
3. `soma(B_i) <= BACKING_MAX`  (limite físico do host)
4. `H = BACKING_MAX - soma(B_i)`  → `H >= 0`
5. `E_i = B_i`

### Não atendível por design

* `D_i > C_i` → a parcela `D_i - C_i` é não atendível pelo ballooning (excede o configurado da VM).
* `soma(D_i) > BACKING_MAX` → limitação física; mesmo com todas as doadoras esgotadas (respeitando `m_i`) parte da demanda fica não atendida.

Esta seção fecha as ambigüades anteriores sobre o mínimo de backing: **não há mais "mínimo 0 ou decisão futura"** — o mínimo operacional `min_memory_gb` é regra final do modelo.
