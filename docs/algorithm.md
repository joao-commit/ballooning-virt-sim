# Algoritmo de Gerenciamento — Memory Ballooning

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Unidade padrão:** GB
**Etapa:** Modelagem (pseudocódigo, sem implementação)
**Status do modelo:** FECHADO — mínimo operacional (`min_memory_gb`) é parte do modelo (veja `docs/memory_model.md`, seção 9)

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

Cada VM `i` possui estado `id`, `C` (configurada), `B` (respaldada), `D` (demanda), `L` (balão) e `m` = `min_memory_gb` (mínimo operacional).

```
H                = BACKING_MAX - soma(B_k para todo k)   # memória física livre do host
E_i              = B_i                                    # disponível para aplicações
NA_i             = max(0, D_i - B_i)                      # demanda não atendida (total)
S_i              = max(0, min(B_i - D_i, B_i - m_i))      # superávit recuperável (doadora)
                 = max(0, B_i - max(D_i, m_i))            # respeita demanda e mínimo operacional
Esp_i            = C_i - B_i                              # espaço configurado livre
Nec_i            = max(0, min(D_i, C_i) - B_i)            # déficit atendível (necessitada)
```

Sempre vale `Nec_i <= NA_i`. A parcela `max(0, D_i - C_i)` da demanda está acima do teto configurado e **não pode ser atendida pelo ballooning** (exigiria reconfiguração da VM).

### 1.3 Inflação do balão — `inflar(vm, delta)`

**Definição:** o driver de balão da VM doadora aloca `delta` GB para o balão (retirando do pool disponível para aplicações) e o hipervisor recupera o backing físico correspondente dessas páginas, tornando-as memória livre do host.

**Pré-condições (obrigatórias):**
1. `delta > 0`
2. `delta <= B_vm - D_vm`  →  recupera **somente memória que não é necessária para atender a demanda** da VM doadora; após a inflação ainda vale `B_vm >= D_vm`.
3. `delta <= B_vm - m_vm`  →  **não viola o mínimo operacional** da VM doadora; após a inflação ainda vale `B_vm >= m_vm`.

   De 2 e 3: `delta <= min(B_vm - D_vm, B_vm - m_vm) = B_vm - max(D_vm, m_vm)`, portanto após a inflação vale `B_vm >= max(D_vm, m_vm)`.

**Efeitos:**
```
B_vm <- B_vm - delta
L_vm <- L_vm + delta
H    <- H + delta
```

**Invariantes preservados:** `B_vm + L_vm` se conserva (continua `<= C_vm`); `m_vm <= B_vm` preservado; `H >= 0`.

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

A deflação apenas aumenta `B_vm`, portanto nunca viola o piso operacional `m_vm`.

### 1.5 Recuperação de memória física

Ocorre dentro de `inflar`: o hipervisor reassume as páginas físicas do host que estavam respaldando as páginas alocadas ao balão da VM doadora. Essa memória passa a ser `H` (memória livre do host) e pode ser reatribuída. A recuperação respeita o piso operacional `m_vm` e a demanda `D_vm` da doadora (pré-condições de `inflar`).

### 1.6 Redistribuição do backing físico

O backing recuperado (agora em `H`) é disponibilizado para VMs necessitadas **apenas até o limite da memória configurada de cada uma** (`Esp_i = C_i - B_i`). Não há transferência direta VM→VM: o fluxo é sempre `VM doadora → hipervisor (H) → VM necessitada`. A alocação nunca excede `C_i` e respeita `B_i + L_i <= C_i`.

### 1.7 Identificação de VMs

| Tipo | Condição | Grandeza usada |
|---|---|---|
| **Doadora** | `B_i > max(D_i, m_i)`  (equivalente a `S_i > 0`) | Superávit recuperável `S_i = max(0, min(B_i - D_i, B_i - m_i))` |
| **Necessitada** | `D_i > B_i`  (equivalente a `Nec_i > 0`) | Déficit atendível `Nec_i = max(0, min(D_i, C_i) - B_i)` |

Uma VM pode ser doadora em um ciclo e necessitada no próximo (cenário dinâmico).

### 1.8 Limites mínimos e máximos

* `m_i = min_memory_gb`: mínimo operacional por VM, parâmetro constante do cenário, `0 <= m_i <= C_i`. **Não é mais 0 por padrão nem decisão futura** (política fechada — veja `docs/memory_model.md`, seção 9).
* `B_i` mínimo: `m_i` (piso operacional; a inflação nunca reduz `B_i` abaixo de `max(D_i, m_i)`).
* `B_i` máximo: `C_i`.
* `L_i` mínimo: `0`.
* `soma(B_i)` máximo: `BACKING_MAX` (= 14 GB).
* `delta` de inflação máximo de uma doadora: `S_i` (sem prejudicar sua própria demanda nem violar seu mínimo operacional).

### 1.9 Situações em que a demanda não pode ser atendida

1. `D_i > C_i`: demanda acima do configurado; o máximo atendível é `C_i`. A parcela `D_i - C_i` **não pode ser resolvida pelo ballooning** (exigiria reconfiguração da VM, fora do escopo).
2. `H = 0` e não existe doadora com `S_i > 0`: não há memória física para recuperar.
3. Deflação bloqueada porque `H = 0`.
4. `soma(D_i) > BACKING_MAX`: mesmo esgotando todo o superávit (respeitando os pisos `m_i`), parte da demanda permanece não atendida (limitação física — cenário de sobrecarga).
5. `B_i <= max(D_i, m_i)` para toda candidata a doadora: `S_i = 0` em toda parte; não há backing a redistribuir.

### 1.10 Diferença entre as quatro operações do balão

O modelo trabalha com quatro operações distintas, que não devem ser confundidas:

| Operação | O que acontece | Quem executa | Efeito em `B`, `L`, `H` |
|---|---|---|---|
| **Inflação do balão** (`inflar`) | O driver de balão da VM doadora aloca páginas para o balão; o hipervisor **recupera** o backing físico dessas páginas, tornando-as memória livre do host. Respeita `m_i` e `D_i` da doadora. | Hipervisor + driver da VM doadora | `B_vm -= delta`, `L_vm += delta`, `H += delta` |
| **Deflação do balão** (`deflar`) | O hipervisor **devolve** backing físico a uma VM que tinha balão inflado; o driver desaloca páginas do balão. Limitado pela memória física livre do host (`H`). | Hipervisor + driver da VM | `B_vm += delta`, `L_vm -= delta`, `H -= delta` |
| **Recuperação de backing físico** | É o efeito colateral da inflação: o hipervisor reassume páginas físicas que estavam respaldando páginas do balão da VM doadora. Essa memória passa a ser `H`. | Hipervisor | `H += delta` (ocorre dentro de `inflar`) |
| **Alocação de backing físico** | O backing recuperado (agora em `H`) é atribuído a uma VM necessitada, até o limite da memória configurada e respeitando `B_vm + L_vm <= C_vm`. Não há transferência direta VM→VM: o fluxo é `VM doadora → hipervisor (H) → VM necessitada`. | Hipervisor | `B_vm += delta`, `H -= delta` |

**Nota importante:** recuperação e alocação são etapas separadas. A recuperação acontece na inflação (a doadora solta páginas em `H`); a alocação acontece depois, direcionando páginas de `H` para a necessitada. Entre as duas, a memória pode ficar brevemente em `H`.

### 1.11 Política de prioridade

Quando há simultaneamente VMs necessitadas (déficit) e VMs com balão inflado que poderiam ser desinfladas:

1. **Prioridade 1 — atender VMs necessitadas.** Enquanto houver memória física livre (`H`) ou superávit recuperável em doadoras, o algoritmo first recupera backing (infla doadoras, respeitando `m_i` e `D_i`) e aloca para necessitadas. Só depois considera desinflação.
2. **Prioridade 2 — devolver backing a VMs com balão inflado.** A desinflação só ocorre quando a VM com balão inflado ainda tem demanda não atendida (`D_i > B_i`) **e** há memória física livre (`H > 0`). A desinflação nunca é feita apenas para "limpar" o balão; ela é feita para aliviar uma demanda não atendida da própria VM, limitada por `H`.

Em resumo: atender a demanda não atendida de qualquer VM tem prioridade sobre devolver backing a uma VM que já tem sua demanda atendida.

---

## 2. Pseudocódigo do algoritmo de gerenciamento

```text
CONSTANTES:
    RAM_TOTAL      = 16.0   # GB
    RESERVA_HOST   = 2.0    # GB
    BACKING_MAX    = RAM_TOTAL - RESERVA_HOST   # 14 GB

ESTADO GLOBAL:
    vms: lista de objetos VM (cada uma com id, C, B, D, L, m)
          m = min_memory_gb (mínimo operacional, 0 <= m <= C, constante por VM)
    H: memoria fisica livre do host  (derivada, nao armazenada como estado independente)

FUNCAO memoria_livre_host():
    retornar BACKING_MAX - soma(vm.B para vm em vms)

FUNCAO superavit_recuperavel(vm):
    # Respeita simultaneamente a demanda da VM e o minimo operacional.
    retornar max(0, min(vm.B - vm.D, vm.B - vm.m))
    # equivalente a max(0, vm.B - max(vm.D, vm.m))

FUNCAO deficit_atendivel(vm):
    retornar max(0, min(vm.D, vm.C) - vm.B)

PROCEDIMENTO inflar(vm, delta):
    # Pre-condicoes:
    #   delta > 0
    #   delta <= vm.B - vm.D        (so recupera memoria nao necessaria a demanda;
    #                                apos a operacao vm.B >= vm.D)
    #   delta <= vm.B - vm.m        (nao viola o minimo operacional;
    #                                apos a operacao vm.B >= vm.m)
    #   => delta <= vm.B - max(vm.D, vm.m)
    se nao (delta > 0): falha "delta invalido"
    se nao (delta <= vm.B - vm.D): falha "inflacao prejudicaria a demanda da doadora"
    se nao (delta <= vm.B - vm.m): falha "inflacao violaria o minimo operacional da doadora"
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
    # Doadora: tem superavit recuperavel (B > max(D, m), ou seja S_i > 0).
    # Necessitada: tem deficit atendivel (D > B, ou seja Nec_i > 0).
    doadoras    = [vm para vm em vms se vm.B > max(vm.D, vm.m)]      # S_i > 0
    necessitadas = [vm para vm em vms se vm.D > vm.B]                # Nec_i > 0

    # Etapa 4: usar memoria livre do host primeiro (alocacao direta, sem balao)
    ordenar necessitadas por deficit_atendivel decrescente
    para cada vm em necessitadas:
        # Limite: a VM nao pode exceder B + L <= C. O espaco real para receber
        # backing e C - B - L (quando L > 0, parte do configurado ja esta ocupada pelo balao).
        espaco_real = vm.C - vm.B - vm.L
        delta = min(vm.D - vm.B, vm.C - vm.B, espaco_real, H)
        se delta > 0:
            vm.B <- vm.B + delta
            H    <- H - delta

    # Etapa 5: enquanto houver necessitadas com deficit
    #                       e doadoras com superavit recuperavel
    enquanto existir vm em necessitadas com vm.D > vm.B
           e existir d em doadoras com superavit_recuperavel(d) > 0:

        # Escolher doadora com maior superavit recuperavel
        d = doadora com maximo (superavit_recuperavel(d))

        # Escolher necessitada com maior deficit atendivel
        v = necessitada com maximo (deficit_atendivel(v))

        delta_doador  = superavit_recuperavel(d)   # max recuperavel sem prejudicar d nem violar m_d
        delta_necess  = deficit_atendivel(v)        # o que v pode receber (ate C_v)
        delta = min(delta_doador, delta_necess)

        se delta <= 0: interromper laco

        # Solicitar inflacao do balao na VM doadora (recuperacao de memoria fisica)
        inflar(d, delta)                                          # H aumenta em delta

        # Disponibilizar o backing recuperado para a VM necessitada.
        # Limite: a VM nao pode exceder B + L <= C (espaco real = C - B - L).
        espaco_real = v.C - v.B - v.L
        alocar = min(delta, H, delta_necess, espaco_real)
        se alocar > 0:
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

* **Múltiplas doadoras:** em cada iteração escolhe-se a doadora com maior `S_i`. Após cada inflação, `S_i` dessa doadora diminui (pois `B_i` cai e o piso `max(D_i, m_i)` é respeitado); ela pode ser escolhida novamente em iterações seguintes se ainda tiver superávit.
* **Múltiplas necessitadas:** em cada iteração escolhe-se a necessitada com maior déficit atendível `Nec_i`. O backing recuperado da doadora é direcionado prioritariamente a ela.
* **Término:** o laço termina quando não há mais necessitadas com `D > B` **ou** não há mais doadoras com `S_i > 0`. Neste ponto, qualquer `NA_i` remanescente é não atendível por limitação física (não há superávit nem `H`).

> Ordem de prioridade adotada: maior superávit / maior déficit primeiro. Alternativa válida: alocação proporcional. A escolha deve ser fixada antes da implementação e documentada como parâmetro de política.

---

## 3. Rastreamento exemplificado — Cenário A (básico)

**Estado inicial (ciclo 0):**
```
VM1: C=6  B=4  D=5  m=1  L=0   (NA=1, S=0,  Nec=1, Esp=2)
VM2: C=6  B=6  D=2  m=2  L=0   (NA=0, S=4,  Nec=0, Esp=0)
VM3: C=4  B=4  D=3  m=1  L=0   (NA=0, S=1,  Nec=0, Esp=0)
H = 14 - (4+6+4) = 0
```
*Verificações: soma(B)=14=BACKING_MAX ✓; m_i <= B_i <= C_i ✓ (1<=4<=6, 2<=6<=6, 1<=4<=4); B_i+L_i<=C_i com L=0 ✓.*

**Ciclo 1 (demandas inalteradas: VM1=5, VM2=2, VM3=3):**

| Ação | VM1 | VM2 | VM3 | H | Observação |
|---|---|---|---|---|---|
| Início | B=4 | B=6 | B=4 | 0 | VM1 necessitada (Nec=1); VM2 e VM3 doadoras (S>0) |
| inflar(VM2, 1) | B=4 | B=5, L=1 | B=4 | 1 | Recupera 1 GB de VM2 (S2=4 >= 1; apos B2=5 >= max(D2=2, m2=2) = 2 ✓) |
| alocar p/ VM1 | B=5 | B=5 | B=4 | 0 | VM1 atendida (B1=5 = D1=5; B1>=m1=1 ✓) |

**Resultado do ciclo 1:**
```
VM1: B=5  L=0  NA=0   (demanda atendida)
VM2: B=5  L=1  NA=0   (sobra acima da demanda e do minimo m2=2)
VM3: B=4  L=0  NA=0
H = 0
Verificacoes: soma(B)=14 = BACKING_MAX ✓; B_i <= C_i ✓ (5<=6, 5<=6, 4<=4); B_i+L_i <= C_i ✓ (5+0<=6, 5+1<=6, 4+0<=4); m_i <= B_i ✓
```

**Métricas do ciclo 1:**
* Inflações: 1 (VM2, 1 GB); Deflações: 0.
* Memória recuperada pelo balão: 1 GB.
* Demanda não atendida total: 0 GB.
* Taxa de atendimento: (5+2+3)/(5+2+3) = 100%.

---

### 3.1 Rastreamento numérico completo — Cenário B (dinâmico)

**Parâmetros do host:** `RAM_TOTAL = 16`, `RESERVA_HOST = 2`, `BACKING_MAX = 14`.

**Estado inicial (ciclo 0):**

| VM | C | B | D | m | L | NA | S | Nec | Esp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| VM1 | 6 | 4 | 5 | 1 | 0 | 1 | 0 | 1 | 2 |
| VM2 | 6 | 6 | 2 | 2 | 0 | 0 | 4 | 0 | 0 |
| VM3 | 4 | 4 | 3 | 1 | 0 | 0 | 1 | 0 | 0 |

`H = 14 - (4+6+4) = 0`

**Ciclo 1 (demandas: VM1=5, VM2=2, VM3=3):**

| Etapa | VM1 (B,L;D,m) | VM2 (B,L;D,m) | VM3 (B,L;D,m) | H | Observação |
|---|---|---|---|---|---|
| Início | (4,0;5,1) | (6,0;2,2) | (4,0;3,1) | 0 | VM1 Nec=1; VM2 S=4 (doadora); VM3 S=1 (doadora) |
| inflar(VM2,1) | (4,0;5,1) | (5,1;2,2) | (4,0;3,1) | 1 | Recupera 1 GB de VM2 (S2=4 >= 1; B2=5 >= max(2,2)=2 ✓) |
| alocar p/ VM1 | (5,0;5,1) | (5,1;2,2) | (4,0;3,1) | 0 | VM1 atendida (B1=5 = D1=5; B1>=m1=1 ✓) |

**Resultado do ciclo 1:**
```
VM1: B=5  L=0  D=5  NA=0
VM2: B=5  L=1  D=2  NA=0   (S2 = max(0,min(5-2,5-2)) = 3; piso max(2,2)=2)
VM3: B=4  L=0  D=3  NA=0   (S3 = max(0,min(4-3,4-1)) = 1)
H = 0
Verificacoes: soma(B)=14=BACKING_MAX ✓; B_i<=C_i ✓; B_i+L_i<=C_i ✓ (5+0<=6, 5+1<=6, 4+0<=4); m_i<=B_i ✓
NA total = 0
```
Operacoes: 1 inflacao (VM2, 1 GB); 0 deflacoes. Memoria recuperada: 1 GB.

**Ciclo 2 (demandas: VM1=3, VM2=6, VM3=3):**

| Etapa | VM1 (B,L;D,m) | VM2 (B,L;D,m) | VM3 (B,L;D,m) | H | Observação |
|---|---|---|---|---|---|
| Início | (5,0;3,1) | (5,1;6,2) | (4,0;3,1) | 0 | VM1 S=2 (doadora; piso max(3,1)=3); VM2 NA=1, Nec=1, B2+L2=6=C; VM3 S=1 (doadora) |
| inflar(VM1,1) | (4,1;3,1) | (5,1;6,2) | (4,0;3,1) | 1 | VM1 doa 1 GB (S1=max(0,min(5-3,5-1))=2 >= 1; B1=4 >= max(3,1)=3 ✓) |
| alocar p/ VM2 | (4,1;3,1) | (5,1;6,2) | (4,0;3,1) | 1 | Bloqueada: espaco_real = C2-B2-L2 = 6-5-1 = 0 (VM2 no limite B+L=C) |
| deflar(VM2,1) | (4,1;3,1) | (6,0;6,2) | (4,0;3,1) | 0 | VM2 desinfla 1 GB, limitado por H=1 (D2=6 > B2=5 ✓) |

**Resultado do ciclo 2:**
```
VM1: B=4  L=1  D=3  NA=0   (S1 = max(0,min(4-3,4-1)) = 1; piso max(3,1)=3)
VM2: B=6  L=0  D=6  NA=0   (S2 = max(0,min(6-6,6-2)) = 0)
VM3: B=4  L=0  D=3  NA=0   (S3 = 1)
H = 0
Verificacoes: soma(B)=14=BACKING_MAX ✓; B_i<=C_i ✓; B_i+L_i<=C_i ✓ (4+1<=6, 6+0<=6, 4+0<=4); m_i<=B_i ✓
NA total = 0
```
Operacoes: 1 inflacao (VM1, 1 GB); 1 deflacao (VM2, 1 GB, limitada por H=1). A deflacao do balao da propria VM doadora (VM2) atende sua demanda elevada.

**Ciclo 3 (demandas: VM1=5, VM2=2, VM3=3):**

| Etapa | VM1 (B,L;D,m) | VM2 (B,L;D,m) | VM3 (B,L;D,m) | H | Observação |
|---|---|---|---|---|---|
| Início | (4,1;5,1) | (6,0;2,2) | (4,0;3,1) | 0 | VM1 NA=1, Nec=1 (ja tem L=1); VM2 S=4 (doadora; piso max(2,2)=2); VM3 S=1 (doadora) |
| inflar(VM2,1) | (4,1;5,1) | (5,1;2,2) | (4,0;3,1) | 1 | VM2 doa 1 GB (S2=max(0,min(6-2,6-2))=4 >= 1; B2=5 >= max(2,2)=2 ✓) |
| alocar p/ VM1 | (5,1;5,1) | (5,1;2,2) | (4,0;3,1) | 0 | espaco_real = C1-B1-L1 = 6-4-1 = 1; alocar = min(1,1,1,1) = 1 |

**Resultado do ciclo 3:**
```
VM1: B=5  L=1  D=5  NA=0   (S1 = max(0,min(5-5,5-1)) = 0)
VM2: B=5  L=1  D=2  NA=0   (S2 = max(0,min(5-2,5-2)) = 3)
VM3: B=4  L=0  D=3  NA=0   (S3 = 1)
H = 0
Verificacoes: soma(B)=14=BACKING_MAX ✓; B_i<=C_i ✓; B_i+L_i<=C_i ✓ (5+1<=6, 5+1<=6, 4+0<=4); m_i<=B_i ✓
NA total = 0
```
Operacoes: 1 inflacao (VM2, 1 GB); 0 deflacoes. Rebalanceamento: VM2 doa, VM1 recebe diretamente; o balao permanece em VM1 e um novo balao e criado em VM2.

**Resumo do cenario dinamico:**

| Metrica | Valor |
|---|---|
| Total de inflacoes | 3 |
| Total de deflacoes | 1 |
| Memoria recuperada total pelo balao | 3 GB |
| Host livre final (H) | 0 GB |
| Demanda nao atendida total | 0 GB |
| Taxa de atendimento geral | 100% |

Todas as operacoes preservam as invariantes do modelo em todos os ciclos, incluindo o piso operacional `m_i <= B_i`.

---

## 4. Regras de parada e encerramento

Uma simulação encerra quando:
* todos os ciclos do cenário foram executados, **ou**
* em um ciclo completo não ocorre nenhuma alteração de estado (`B`, `L`, `H` inalterados) e não há demanda não atendida passível de correção.

---

## 5. Ambiguidades e problemas conceituais a resolver antes da implementação

1. **Granularidade da memória:** o modelo opera em GB contínuos (ex.: 1.5 GB). Páginas reais são alocadas em tamanhos fixos (KB/MB). Decidir se o simulador trabalha com valores contínuos ou quantiza em páginas (o que introduz arredondamento e possíveis "perdas" por fragmentação interna).
2. **Política exata de deflação:** o pseudocódigo desinfla apenas quando a VM com balão voltou a ter `D > B` e `H > 0`. Alternativa: desinflar periodicamente sempre que `H > 0` para reduzir a pressão sobre o guest. Essa decisão altera o número de operações de deflação e as métricas.
3. **Desempate entre doadoras/necessitadas:** definido como "maior superávit/déficit primeiro"; pode ser substituído por proporcional ou round-robin sem alterar a estrutura do algoritmo.
4. **Persistência do balão entre ciclos:** `L_i` persiste de ciclo para ciclo (uma VM permanece com balão inflado até que ocorra deflação). Isso deve ser explicitado no estado do simulador.

> Regras já decididas e, portanto, **removidas desta lista de ambiguidades**:
> * Mínimo de backing por VM: definido como `min_memory_gb` (`m_i`) por VM, parte integrante do modelo (`docs/memory_model.md`, seção 9).
> * Demanda acima do configurado (`D_i > C_i`): não é resolvida pelo ballooning; é não atendível por definição de configuração (`docs/memory_model.md`, seções 4.1 e 8, item 1).
