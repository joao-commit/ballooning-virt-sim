# Modelo de Memória — Memory Ballooning (Simulação)

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Disciplina:** Sistemas Operacionais
**Unidade padrão:** GB (gigabytes)
**Etapa:** Modelagem (sem implementação)

---

## 1. Conceitos fundamentais e diferenciação de memórias

O modelo distingue claramente três grandezas por máquina virtual (VM). Essa diferenciação é obrigatória para coerência matemática do simulador.

| Conceito | Símbolo | Significado | Restrição |
|---|---|---|---|
| **Memória configurada** | `C_i` | Quantidade máxima de memória que o sistema operacional convidado (guest) acredita possuir. É o teto de alocação interna da VM. | `0 <= B_i + L_i <= C_i` |
| **Memória respaldada (backing)** | `B_i` | Páginas de memória física do host atualmente alocadas/mapeadas para a VM `i`. É a memória física que sustenta a VM. | `0 <= B_i <= C_i` |
| **Memória disponível para aplicações** | `E_i` | Parte da memória respaldada que o guest pode entregar às aplicações. Páginas alocadas ao driver de balão não estão disponíveis. | `E_i = B_i` (veja seção 3) |

> **Regra de ouro:** o hipervisor **não transfere memória diretamente de uma VM para outra**. O que ocorre é: o hipervisor recupera páginas físicas de uma VM doadora (elas tornam-se memória livre do host) e, em seguida, usa essa memória livre do host para respaldar páginas de uma VM necessitada que já possui capacidade configurada (`C_i`) disponível.

---

## 2. Estado de uma VM

Cada VM `i` é modelada pelos seguintes atributos de estado:

| Atributo | Símbolo | Tipo | Descrição |
|---|---|---|---|
| Identificador | `id` | string | `VM1`, `VM2`, `VM3` |
| Memória configurada | `C_i` | GB (constante) | Teto da VM; não muda durante a execução |
| Memória respaldada | `B_i` | GB | Páginas físicas do host alocadas à VM |
| Demanda das aplicações | `D_i` | GB | Memória que as aplicações dentro do guest solicitam no ciclo atual |
| Tamanho do balão | `L_i` | GB | Memória alocada pelo driver de balão dentro do guest; indisponível para aplicações e sem backing físico após recuperação |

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
4. **Memória livre do host:** `H = BACKING_MAX - soma(B_i)`  → logo `H >= 0` sempre.
5. **Memória disponível para aplicações:** `E_i = B_i`

> Justificativa de `E_i = B_i`: quando o balão é inflado, as páginas alocadas pelo driver deixam de ter backing físico (são recuperadas pelo hipervisor) e deixam de contar em `B_i`. Assim, toda memória respaldada remanescente da VM está disponível para aplicações. O balão `L_i` representa memória que o guest alocou e que já teve o backing físico retirado — por isso não está nem em `B_i` nem disponível para apps.

Grandezas derivadas por VM:

* **Memória disponível para aplicações:** `E_i = B_i`
* **Demanda não atendida:** `NA_i = max(0, D_i - B_i)`
* **Superávit recuperável (candidata a doadora):** `S_i = max(0, B_i - D_i)`
  *É a quantidade máxima que pode ser recuperada da VM `i` sem prejudicar o atendimento da sua própria demanda.*
* **Espaço configurado livre (capacidade de receber backing):** `Esp_i = C_i - B_i`
* **Déficit atendível (candidata a necessitada):** `Nec_i = max(0, min(D_i, C_i) - B_i)`
  *A demanda só pode ser atendida até o teto configurado `C_i`; além disso só com reconfiguração da VM (fora do escopo do balão).*

---

## 4. Cenário base — configuração inicial (ciclo 0)

**Parâmetros do host:**

* RAM física total: `RAM_TOTAL = 16 GB`
* Reserva obrigatória do host: `RESERVA_HOST = 2 GB`
* Backing máximo disponível para VMs: `BACKING_MAX = 16 - 2 = 14 GB`

**Configuração inicial das VMs:**

| VM | `C_i` (configurada) | `B_i` (respaldada inicial) | `D_i` (demanda inicial) | `E_i` | `NA_i` | `S_i` | `Nec_i` |
|---|---:|---:|---:|---:|---:|---:|---:|
| VM1 | 6 | 4 | 5 | 4 | 1 | 0 | 1 |
| VM2 | 6 | 6 | 2 | 6 | 0 | 4 | 0 |
| VM3 | 4 | 4 | 3 | 4 | 0 | 1 | 0 |

**Verificações de consistência do estado inicial:**

* `B_1 + B_2 + B_3 = 4 + 6 + 4 = 14 = BACKING_MAX` → `H = 0` ✓
* `soma(B_i) + RESERVA_HOST = 14 + 2 = 16 = RAM_TOTAL` (limite físico respeitado) ✓
* `B_i <= C_i` para toda VM ✓
* `B_i + L_i <= C_i` com `L_i = 0` inicialmente ✓

> Observação importante: no estado inicial o host não tem memória física livre (`H = 0`). Qualquer atendimento de nova demanda exige **primeiro** inflar balões em VMs doadoras (recuperando backing físico) e só então redistribuir esse backing para VMs necessitadas.

---

## 5. Operações primitivas do balão

### 5.1 Inflação do balão — `inflar(vm, delta)`

Recupera `delta` GB de memória física de uma VM doadora.

*Pré-condições (todas obrigatórias):*
1. `delta > 0`
2. `delta <= B_vm - D_vm`  →  só recupera memória **não necessária para atender a demanda** da VM (após inflação, `B_vm >= D_vm` ainda vale)
3. `delta <= B_vm`  →  não deixa backing negativo

*Efeitos:*
```
B_vm  <- B_vm - delta
L_vm  <- L_vm + delta
H     <- H + delta
```

*Invariantes preservados:* `B_vm - delta >= D_vm` (demanda ainda atendida); `B_vm + L_vm` é conservado ((B-delta)+(L+delta) = B+L <= C) ✓; `H` continua >= 0.

### 5.2 Deflação do balão — `deflar(vm, delta)`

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

> A deflação pode ser limitada pela memória física do host: se `H = 0`, não há páginas físicas para devolver e a deflação não ocorre.

---

## 6. Fórmulas resumidas

```
BACKING_MAX      = RAM_TOTAL - RESERVA_HOST                  (= 14 GB)
H                = BACKING_MAX - soma(B_i)
E_i              = B_i
NA_i             = max(0, D_i - B_i)
S_i              = max(0, B_i - D_i)        # superávit recuperável (doadora)
Esp_i            = C_i - B_i                 # espaço configurado livre
Nec_i            = max(0, min(D_i, C_i) - B_i)  # déficit atendível (necessitada)
```

---

## 7. Situações em que a demanda não pode ser atendida

1. `D_i > C_i`: a demanda excede a memória configurada da VM. O máximo atendível é `C_i`, mesmo que haja memória física livre no host. A parcela `D_i - C_i` é não atendível por definição de configuração.
2. `H = 0` e não existe VM doadora com `S_i > 0`: não há memória física para recuperar; `NA_i` persiste.
3. Deflação solicitada com `H = 0`: não há páginas físicas disponíveis para devolver; a deflação é bloqueada.
4. Soma das demandas `soma(D_i) > BACKING_MAX`: mesmo esgotando todo o superávit recuperável, parte da demanda fica não atendida (cenário de sobrecarga — limitações inerentes do ballooning).

---