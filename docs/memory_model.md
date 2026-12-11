# Modelo de Memória — Memory Ballooning (Simulação)

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Disciplina:** Sistemas Operacionais
**Unidade padrão:** GB (gigabytes)
**Etapa:** Modelagem (sem implementação)

---

## 1. Conceitos fundamentais e diferenciação de memórias

O modelo distingue claramente três grandezas de memória por máquina virtual (VM) — configurada (`C_i`), respaldada (`B_i`) e disponível para aplicações (`E_i`) — além do tamanho do balão (`L_i`). Essa diferenciação é obrigatória para coerência matemática do simulador.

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
| Identificador | `id` | string | `VM1`, `VM2`, `VM3` |
| Memória configurada | `C_i` | GB (constante) | Teto da VM; não muda durante a execução |
| Memória respaldada | `B_i` | GB | Páginas físicas do host alocadas à VM. Representa a memória física que o host disponibiliza à VM; não é a memória livre das aplicações do guest. |
| Demanda das aplicações | `D_i` | GB | Memória que as aplicações dentro do guest solicitam no ciclo atual. Aproximação didática: trata-se de um valor agregado (em GB) que representa o quanto as aplicações gostariam de ter respaldado; o guest é modelado como um único consumidor de memória. |
| Tamanho do balão | `L_i` | GB | Memória alocada pelo driver de balão dentro do guest; indisponível para aplicações e sem backing físico após recuperação. Persiste entre ciclos: só muda por inflação ou deflação. |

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
* **Espaço para receber backing sem deflacionar:** `Esp_i = max(0, C_i - B_i - L_i)`
  *É o quanto de backing novo pode ser alocado diretamente à VM mantendo o balão atual. Como `B_i + L_i <= C_i`, o balão já ocupa parte da memória configurada. Uma VM no limite `B_i + L_i = C_i` tem `Esp_i = 0` e só pode aumentar `B_i` por deflação do próprio balão.*
* **Déficit atendível (candidata a necessitada):** `Nec_i = max(0, min(D_i, C_i) - B_i)`
  *A demanda só pode ser atendida até o teto configurado `C_i`; além disso só com reconfiguração da VM (fora do escopo do balão). O déficit pode ser coberto por alocação direta de backing livre (`H`) e/ou por deflação do balão da própria VM, desde que `B_i + L_i <= C_i` seja preservado.*

### 3.5 Observações sobre a contabilidade e a aproximação didática

**Backing não é memória livre das aplicações.** `B_i` é a memória física do host disponibilizada à VM, e não a quantidade de memória que as aplicações convidadas efetivamente têm livre para usar. Quando o balão é inflado, o driver de balão aloca páginas dentro do guest, mas essas páginas perdem o backing físico (são recuperadas pelo hipervisor). Assim, `L_i` não consome backing físico: ao contrário, a inflação *libera* backing físico (reduz `B_i` e aumenta `H`). Toda memória respaldada remanescente (`B_i`) está disponível para aplicações, por isso `E_i = B_i`.

**Aproximação didática da demanda.** `D_i` é modelada como um valor agregado (em GB) que representa o quanto as aplicações dentro do guest gostariam de ter respaldado no ciclo atual. O simulador não modela processos individuais, alocação de páginas dentro do guest, swap ou paginação do guest; considera apenas o total de memória física que o host deve respaldar para cada VM.

**Sem dupla contagem.** O backing físico de uma página é contado em exatamente um lugar: ou em `B_i` de alguma VM (ainda respaldando a VM) ou em `H` (memória livre do host, já recuperada). Quando o balão infla, `delta` sai de `B_vm` e entra em `H` — não é somado em ambos. Quando o balão desinfla, `delta` sai de `H` e entra em `B_vm` — novamente, não é somado em ambos. A soma `soma(B_i) + H` é sempre igual a `BACKING_MAX`, garantindo que nenhuma página física seja contada duas vezes.

**Capacidade de receber backing.** Uma VM só pode receber alocação direta de backing até `C_i - B_i - L_i`, pois o balão `L_i` ocupa parte da memória configurada. Se `B_i + L_i = C_i`, a alocação direta é impossível (`Esp_i = 0`); nesse caso, a única forma de aumentar `B_i` é desinflar o balão da própria VM, o que consome memória livre do host (`H`). A deflação conserva `B_i + L_i`, portanto não viola o limite configurado.

**Persistência do balão e do backing.** `B_i` e `L_i` são estado persistente: o valor ao final de um ciclo é o valor inicial do ciclo seguinte. Apenas as operações de inflação, deflação e alocação alteram esses valores, conforme as regras da seção 5 e de `docs/algorithm.md`.

---

## 4. Cenário base — configuração inicial (ciclo 0)

**Parâmetros do host:**

* RAM física total: `RAM_TOTAL = 16 GB`
* Reserva obrigatória do host: `RESERVA_HOST = 2 GB`
* Backing máximo disponível para VMs: `BACKING_MAX = 16 - 2 = 14 GB`

**Configuração inicial das VMs:**

| VM | `C_i` (configurada) | `B_i` (respaldada inicial) | `L_i` (balão inicial) | `D_i` (demanda inicial) | `E_i` | `NA_i` | `S_i` | `Nec_i` | `Esp_i` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| VM1 | 6 | 4 | 0 | 5 | 4 | 1 | 0 | 1 | 2 |
| VM2 | 6 | 6 | 0 | 2 | 6 | 0 | 4 | 0 | 0 |
| VM3 | 4 | 4 | 0 | 3 | 4 | 0 | 1 | 0 | 0 |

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

> A deflação é limitada pela memória física do host: com `H = 0`, não há páginas físicas para devolver e a deflação direta não ocorre. O algoritmo pode, antes, inflar uma VM doadora para criar `H` e então viabilizar a deflação de uma VM necessitada (ver cenário dinâmico em `docs/algorithm.md`).

---

## 6. Fórmulas resumidas

```
BACKING_MAX      = RAM_TOTAL - RESERVA_HOST                  (= 14 GB)
H                = BACKING_MAX - soma(B_i)
E_i              = B_i
NA_i             = max(0, D_i - B_i)
S_i              = max(0, B_i - D_i)        # superávit recuperável (doadora)
Esp_i            = max(0, C_i - B_i - L_i)   # espaço para backing direto sem deflacionar
Nec_i            = max(0, min(D_i, C_i) - B_i)  # déficit atendível (necessitada)
```

---

## 7. Situações em que a demanda não pode ser atendida

1. `D_i > C_i`: a demanda excede a memória configurada da VM. O máximo atendível é `C_i`, mesmo que haja memória física livre no host. A parcela `D_i - C_i` é não atendível por definição de configuração e deve ser contabilizada separadamente nas métricas.
2. `H = 0` e não existe VM doadora com `S_i > 0`: não há memória física para recuperar; `NA_i` persiste.
3. Deflação solicitada com `H = 0`: a deflação direta é bloqueada. Se existir doadora com `S_i > 0`, o algoritmo pode inflar a doadora primeiro para criar `H` e então deflacionar a VM necessitada.
4. Soma das demandas atendíveis `soma(min(D_i, C_i)) > BACKING_MAX`: mesmo esgotando todo o superávit recuperável, parte da demanda fica não atendida por limitação física (cenário de sobrecarga — limitação inerente do ballooning).
5. `B_i + L_i = C_i` e `L_i > 0`: a VM não pode receber backing por alocação direta (`Esp_i = 0`). Ela só pode aumentar `B_i` por deflação do próprio balão, o que exige `H > 0`.

---