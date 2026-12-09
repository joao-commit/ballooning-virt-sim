# Algoritmo de Gerenciamento — Memory Ballooning

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Unidade padrão:** GB
**Etapa:** Modelagem (pseudocódigo, sem implementação)

---

## 1. Regras formais do Memory Ballooning

Todas as regras abaixo são derivadas do modelo em `docs/memory_model.md` e devem ser implementadas exatamente como descritas para garantir consistência matemática.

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

**Definição:** o driver de balão da VM doadora aloca `delta` GB para o balão (retirando do pool disponível para aplicações) e o hipervisor recupera o backing físico correspondente dessas páginas, tornando-as memória livre do host.

**Pré-condições (obrigatórias):**
1. `delta > 0`
2. `delta <= B_vm - D_vm`  →  recupera **somente memória que não é necessária para atender a demanda** da VM doadora; após a inflação ainda vale `B_vm >= D_vm`.
3. `delta <= B_vm`         →  não deixa backing negativo.

**Efeitos:**
```
B_vm <- B_vm - delta
L_vm <- L_vm + delta
H    <- H + delta
```

**Invariantes preservados:** `B_vm + L_vm` se conserva (continua `<= C_vm`); `H >= 0`.

### 1.4 Deflação do balão — `deflar(vm, delta)`

**Definição:** devolve `delta` GB de memória física à VM que anteriormente teve páginas recuperadas (tinha balão inflado).

**Pré-condições:**
1. `delta > 0`
2. `delta <= L_vm`         →  não desinfla mais do que está inflado.
3. `delta <= H`            →  a deflação é **limitada pela disponibilidade de memória física no host**; se `H = 0`, a deflação é bloqueada.
4. `B_vm + delta <= C_vm`  →  não excede a memória configurada da VM.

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

* `B_i` mínimo: `0` (ou parâmetro de segurança futuro; padrão 0 GB neste modelo).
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

## 2. Pseudocódigo do algoritmo de gerenciamento

```text
CONSTANTES:
    RAM_TOTAL      = 16.0   # GB
    RESERVA_HOST   = 2.0    # GB
    BACKING_MAX    = RAM_TOTAL - RESERVA_HOST   # 14 GB

ESTADO GLOBAL:
    vms: lista de objetos VM (cada uma com id, C, B, D, L)
    H: memoria fisica livre do host  (derivada, nao armazenada como estado independente)

FUNCAO memoria_livre_host():
    retornar BACKING_MAX - soma(vm.B para vm em vms)

FUNCAO superavit_recuperavel(vm):
    retornar max(0, vm.B - vm.D)

FUNCAO deficit_atendivel(vm):
    retornar max(0, min(vm.D, vm.C) - vm.B)

PROCEDIMENTO inflar(vm, delta):
    # Pre-condicoes:
    #   delta > 0
    #   delta <= vm.B - vm.D        (so recupera memoria nao necessaria a demanda)
    #   delta <= vm.B
    se nao (delta > 0): falha "delta invalido"
    se nao (delta <= vm.B - vm.D): falha "inflacao prejudicaria a demanda da doadora"
    se nao (delta <= vm.B): falha "backup insuficiente"
    vm.B <- vm.B - delta
    vm.L <- vm.L + delta
    # H e' derivada; apos a operacao, H aumenta em delta (implicit)
    vm.contador_inflacoes += 1
    vm.recuperado_total += delta

PROCEDIMENTO deflar(vm, delta):
    # Pre-condicoes:
    #   delta > 0
    #   delta <= vm.L
    #   delta <= memoria_livre_host()
    #   vm.B + delta <= vm.C
    se nao (delta > 0): falha "delta invalido"
    se nao (delta <= vm.L): falha "balao insuficiente"
    se nao (delta <= memoria_livre_host()): falha "memoria fisica insuficiente para deflacao"
    se nao (vm.B + delta <= vm.C): falha "excederia memoria configurada"
    vm.B <- vm.B + delta
    vm.L <- vm.L - delta
    vm.contador_deflacoes += 1

PROCEDIMENTO ciclo(demandas: dicionario id -> GB):
    # Etapa 1: identificar demandas (atualizar estado das VMs)
    para cada vm em vms:
        vm.D <- demandas[vm.id]

    # Etapa 2: memoria fisica livre no host
    H <- memoria_livre_host()

    # Etapa 3: identificar VMs doadoras e necessitadas
    doadoras    = [vm para vm em vms se vm.B > vm.D]           # S_i > 0
    necessitadas = [vm para vm em vms se vm.D > vm.B]          # Nec_i > 0

    # Etapa 4/5: usar memoria livre do host primeiro (alocacao direta, sem balao)
    ordenar necessitadas por deficit_atendivel decrescente
    para cada vm em necessitadas:
        delta = min(vm.D - vm.B, vm.C - vm.B, H)
        se delta > 0:
            vm.B <- vm.B + delta
            H    <- H - delta

    # Etapa 5 (continuacao): enquanto houver necessitadas com deficit
    #                       e doadoras com superavit recuperavel
    enquanto existir vm em necessitadas com vm.D > vm.B
           e existir d em doadoras com d.B > d.D:

        # Escolher doadora com maior superavit recuperavel
        d = doadora com maximo (d.B - d.D)

        # Escolher necessitada com maior deficit atendivel
        v = necessitada com maximo (min(v.D - v.B, v.C - v.B))

        delta_doador  = d.B - d.D                                 # max recuperavel sem prejudicar d
        delta_necess  = min(v.D - v.B, v.C - v.B)                 # o que v pode receber
        delta = min(delta_doador, delta_necess)

        se delta <= 0: interromper laco

        # Solicitar inflacao do balao na VM doadora (recuperacao de memoria fisica)
        inflar(d, delta)                                          # H aumenta em delta

        # Disponibilizar o backing recuperado para a VM necessitada
        alocar = min(delta, H, delta_necess)
        v.B <- v.B + alocar
        H   <- H - alocar

    # Etapa 6: deflacao quando apropriado
    # Politica adotada: devolver memoria fisica a VMs que tem balao inflado
    #                  e que voltaram a ter demanda nao atendida,
    #                  limitado pela memoria fisica disponivel.
    para cada vm em vms com vm.L > 0:
        se vm.D > vm.B e H > 0:
            delta = min(vm.L, vm.D - vm.B, H, vm.C - vm.B)
            se delta > 0:
                deflar(vm, delta)

    # Etapa 7: registrar metricas do ciclo
    registrar_metricas(ciclo_atual, vms, H)
```

### 2.1 Tratamento de múltiplas doadoras e múltiplas necessitadas

O laço principal (Etapa 5) é guloso e iterado:

* **Múltiplas doadoras:** em cada iteração escolhe-se a doadora com maior `S_i`. Após cada inflação, `S_i` dessa doadora diminui; ela pode ser escolhida novamente em iterações seguintes se ainda tiver superávit.
* **Múltiplas necessitadas:** em cada iteração escolhe-se a necessitada com maior déficit atendível. O backing recuperado da doadora é direcionado prioritariamente a ela; se sobrar backing (não ocorre no fluxo acima porque `alocar` consome tudo o que foi recuperado, mas a estrutura permite), prossegue para a próxima necessitada.
* **Término:** o laço termina quando não há mais necessitadas com `D > B` **ou** não há mais doadoras com `B > D`. Neste ponto, qualquer `NA_i` remanescente é não atendível por limitação física (não há superávit nem `H`).

> Ordem de prioridade adotada: maior superávit / maior déficit primeiro. Alternativa válida: alocação proporcional. A escolha deve ser fixada antes da implementação e documentada como parâmetro de política.

---

## 3. Rastreamento exemplificado — Cenário A (básico)

**Estado inicial (ciclo 0):**
```
VM1: C=6  B=4  D=5  L=0   (NA=1, S=0,  Nec=1)
VM2: C=6  B=6  D=2  L=0   (NA=0, S=4,  Nec=0)
VM3: C=4  B=4  D=3  L=0   (NA=0, S=1,  Nec=0)
H = 14 - (4+6+4) = 0
```

**Ciclo 1 (demandas inalteradas: VM1=5, VM2=2, VM3=3):**

| Ação | VM1 | VM2 | VM3 | H | Observação |
|---|---:|---:|---:|---:|---|
| Início | B=4 | B=6 | B=4 | 0 | VM1 necessitada (Nec=1); VM2 e VM3 doadoras |
| inflar(VM2, 1) | B=4 | B=5, L=1 | B=4 | 1 | Recupera 1 GB de VM2 (S2=4 >= 1; B2=5 >= D2=2 ✓) |
| alocar p/ VM1 | B=5 | B=5 | B=4 | 0 | VM1 atendida (B1=5 = D1=5) |

**Resultado do ciclo 1:**
```
VM1: B=5  L=0  NA=0   (demanda atendida)
VM2: B=5  L=1  NA=0   (sobra 3 GB acima da demanda)
VM3: B=4  L=0  NA=0
H = 0
Verificacoes: soma(B)=14 = BACKING_MAX ✓; B_i <= C_i ✓ (5<=6, 5<=6, 4<=4); B_i+L_i <= C_i ✓
```

**Métricas do ciclo 1:**
* Inflações: 1 (VM2, 1 GB); Deflações: 0.
* Memória recuperada pelo balão: 1 GB.
* Demanda não atendida total: 0 GB.
* Taxa de atendimento: (5+2+3)/(5+2+3) = 100%.

---

## 4. Regras de parada e encerramento

Uma simulação encerra quando:
* todos os ciclos do cenário foram executados, **ou**
* em um ciclo completo não ocorre nenhuma alteração de estado (`B`, `L`, `H` inalterados) e não há demanda não atendida passível de correção.

---

## 5. Ambiguidades e problemas conceituais a resolver antes da implementação

1. **Granularidade da memória:** o modelo opera em GB contínuos (ex.: 1.5 GB). Páginas reais são alocadas em tamanhos fixos (KB/MB). Decidir se o simulador trabalha com valores contínuos ou quantiza em páginas (o que introduz arredondamento e possíveis "perdas" por fragmentação interna).
2. **Mínimo de backing por VM:** atualmente `mínimo = 0`. Em sistemas reais, uma VM precisa de um mínimo para funcionar. Decidir se adicionar parâmetro `min_backing_i` e como ele afeta `S_i` (o superávit recuperável seria `max(0, B_i - max(D_i, min_backing_i))`).
3. **Política exata de deflação:** o pseudocódigo desinfla apenas quando a VM com balão voltou a ter `D > B` e `H > 0`. Alternativa: desinflar periodicamente sempre que `H > 0` para reduzir a pressão sobre o guest. Essa decisão altera o número de operações de deflação e as métricas.
4. **Desempate entre doadoras/necessitadas:** definido como "maior superávit/déficit primeiro"; pode ser substituído por proporcional ou round-robin sem alterar a estrutura do algoritmo.
5. **Demanda acima do configurado (`D_i > C_i`):** não é tratada pelo balão (exigiria reconfiguração da VM, fora do escopo). Deve ser tratada como não atendível e reportada nas métricas.
6. **Persistência do balão entre ciclos:** `L_i` persiste de ciclo para ciclo (uma VM permanece com balão inflado até que ocorra deflação). Isso deve ser explicitado no estado do simulador.