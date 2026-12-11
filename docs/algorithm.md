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
Esp_i            = max(0, C_i - B_i - L_i)                # espaço para backing direto sem deflacionar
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

O backing recuperado (agora em `H`) é disponibilizado para VMs necessitadas **apenas até o espaço disponível para receber backing sem deflacionar**, isto é, `Esp_i = max(0, C_i - B_i - L_i)`. O balão `L_i` já ocupa parte da memória configurada; por isso o limite não é apenas `C_i - B_i`. Não há transferência direta VM→VM: o fluxo é sempre `VM doadora → hipervisor (H) → VM necessitada`. Quando `Esp_i = 0` e a VM tem balão (`L_i > 0`), a única forma de aumentar `B_i` é deflacionar o próprio balão, consumindo `H`.

### 1.7 Identificação de VMs

| Tipo | Condição | Grandeza usada |
|---|---|---|
| **Doadora** | `B_i > D_i` | Superávit recuperável `S_i = B_i - D_i` |
| **Necessitada** | `D_i > B_i` | Déficit atendível `Nec_i = min(D_i, C_i) - B_i` |

Uma VM pode ser doadora em um ciclo e necessitada no próximo (cenário dinâmico).

### 1.8 Limites mínimos e máximos

* `B_i` mínimo: `0` (fixado em 0 GB nesta etapa; não há parâmetro de backing mínimo).
* `B_i` máximo: `C_i`.
* `L_i` mínimo: `0`.
* `B_i + L_i <= C_i` em todo instante (o balão ocupa parte da memória configurada).
* `soma(B_i)` máximo: `BACKING_MAX` (= 14 GB).
* `delta` de inflação máximo de uma doadora: `S_i` (sem prejudicar sua própria demanda).

### 1.9 Situações em que a demanda não pode ser atendida

1. `D_i > C_i`: demanda acima do configurado; o máximo atendível é `C_i` e o excedente `D_i - C_i` é contabilizado separadamente como não atendível por configuração.
2. `H = 0` e não existe doadora com `S_i > 0`: não há memória física para recuperar.
3. Deflação direta bloqueada porque `H = 0`. Se houver doadora com `S_i > 0`, o algoritmo pode inflá-la primeiro para criar `H` e então deflacionar a VM necessitada.
4. `soma(min(D_i, C_i)) > BACKING_MAX`: mesmo esgotando todo o superávit, parte da demanda atendível permanece não atendida (limitação física — cenário de sobrecarga).
5. `B_i + L_i = C_i` e `L_i > 0`: a VM não pode receber backing por alocação direta (`Esp_i = 0`); ela só pode aumentar `B_i` por deflação do próprio balão, o que exige `H > 0`.

### 1.10 Diferença entre as operações do balão

O modelo distingue quatro conceitos, que não devem ser confundidos:

| Operação/conceito | O que acontece | Quem executa | Efeito em `B`, `L`, `H` |
|---|---|---|---|
| **Inflação do balão** (`inflar`) | O driver de balão da VM doadora aloca páginas para o balão; o hipervisor **recupera** o backing físico dessas páginas, tornando-as memória livre do host. | Hipervisor + driver da VM doadora | `B_vm -= delta`, `L_vm += delta`, `H += delta` |
| **Deflação do balão** (`deflar`) | O hipervisor **devolve** backing físico a uma VM que tinha balão inflado; o driver desaloca páginas do balão. Limitado pela memória física livre do host (`H`). | Hipervisor + driver da VM | `B_vm += delta`, `L_vm -= delta`, `H -= delta` |
| **Recuperação de backing físico** | É o efeito da inflação: o hipervisor reassume páginas físicas que estavam respaldando páginas do balão da VM doadora. Essa memória passa a ser `H`. Não é uma chamada separada ao driver; ocorre dentro de `inflar`. | Hipervisor | `H += delta` (dentro de `inflar`) |
| **Alocação de backing físico** | O backing recuperado (agora em `H`) é atribuído a uma VM necessitada, respeitando `B_vm + L_vm <= C_vm`, ou seja, até `Esp_vm = C_vm - B_vm - L_vm`. Não altera `L`. Não há transferência direta VM→VM: o fluxo é `VM doadora → hipervisor (H) → VM necessitada`. | Hipervisor | `B_vm += delta`, `H -= delta` |

**Nota importante:** recuperação e alocação são etapas separadas. A recuperação acontece na inflação (a doadora solta páginas em `H`); a alocação acontece depois, direcionando páginas de `H` para a necessitada. Entre as duas, a memória pode ficar brevemente em `H`.

### 1.11 Política de prioridade e deflação

1. **Atender demanda não atendida tem prioridade.** O algoritmo usa primeiro a memória já livre do host (`H`); se ela não bastar, recupera apenas o necessário de VMs doadoras (inflação) e então aplica essa memória às VMs necessitadas.
2. **A deflação só existe para atender demanda não atendida da própria VM.** Uma VM com balão inflado só é desinflada se `L_i > 0`, `D_i > B_i` e `H > 0`, respeitando `delta <= L_i`, `delta <= D_i - B_i`, `delta <= H` e `B_i + delta <= C_i`. Nunca se desinfla um balão apenas para "limpá-lo" quando a demanda da VM já está atendida.
3. **Deflação é o único caminho quando não há espaço para alocação direta.** Se `B_i + L_i = C_i` (`Esp_i = 0`), a VM necessitada não pode receber backing diretamente; o algoritmo deve recuperar de uma doadora exatamente o `H` necessário para deflacionar o balão dessa VM. Isso é o que ocorre no ciclo 2 do cenário dinâmico.
4. **Sem desperdício de recuperação.** O algoritmo não infla todas as doadoras até esgotar o superávit; recupera no máximo o necessário para cobrir o déficit atendível remanescente. O superávit não utilizado permanece na doadora.

Em resumo: toda operação de balão deve estar ligada ao atendimento de uma demanda não atendida; não há deflação periódica nem recuperação além do necessário.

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

FUNCAO espaco_recebimento(vm):
    retornar max(0, vm.C - vm.B - vm.L)   # espaco para backing direto sem deflacionar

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

    # Ordem deterministica usada nas etapas seguintes:
    #   necessitadas: maior deficit_atendivel primeiro; empate pelo id crescente.
    #   doadoras:     maior superavit_recuperavel primeiro; empate pelo id crescente.
    ordenar necessitadas por deficit_atendivel decrescente, depois id crescente
    ordenar doadoras    por superavit_recuperavel decrescente, depois id crescente

    # Etapa 4: usar a memoria livre do host que ja existe (alocacao direta, sem balao)
    para cada v em necessitadas:
        delta = min(deficit_atendivel(v), espaco_recebimento(v), H)
        se delta > 0:
            v.B <- v.B + delta
            H   <- H - delta

    # Etapa 5: recuperar das doadoras apenas o necessario para o deficit remanescente.
    # Nao se esgota o superavit das doadoras se a demanda ja pode ser coberta.
    deficit_restante  = soma(deficit_atendivel(v) para v em necessitadas)
    superavit_total   = soma(superavit_recuperavel(d) para d em doadoras)
    a_recuperar       = min(max(0, deficit_restante - H), superavit_total)

    enquanto a_recuperar > 0:
        d = doadora com maior superavit_recuperavel e superavit_recuperavel(d) > 0
        se nao existir d: interromper laco
        delta = min(superavit_recuperavel(d), a_recuperar)
        inflar(d, delta)                    # B_d -= delta; L_d += delta; H += delta
        a_recuperar <- a_recuperar - delta

    # Etapa 5.1: distribuir H por alocacao direta, respeitando B + L <= C
    para cada v em necessitadas:
        delta = min(deficit_atendivel(v), espaco_recebimento(v), H)
        se delta > 0:
            v.B <- v.B + delta
            H   <- H - delta

    # Etapa 6: deflacao somente para atender demanda nao atendida da propria VM.
    # Ordem: maior deficit_atendivel primeiro; empate pelo id crescente.
    para cada v em necessitadas:
        se v.L > 0 e v.D > v.B e H > 0:
            delta = min(v.L, deficit_atendivel(v), H, v.C - v.B)
            se delta > 0:
                deflar(v, delta)            # B_v += delta; L_v -= delta; H -= delta

    # Etapa 7: registrar metricas do ciclo
    registrar_metricas(ciclo_atual, vms, H)
```

### 2.1 Tratamento de múltiplas doadoras e múltiplas necessitadas

O algoritmo é determinístico e guloso, com as seguintes regras:

* **Múltiplas necessitadas:** são ordenadas por maior `Nec_i` (déficit atendível); empates são resolvidos pelo `id` crescente. A alocação direta usa `Esp_i = C_i - B_i - L_i` como limite, além de `H`.
* **Múltiplas doadoras:** são ordenadas por maior `S_i` (superávit recuperável); empates pelo `id` crescente. Em cada iteração, a doadora escolhida cede `min(S_i, a_recuperar)`; se ainda restar valor a recuperar, a próxima doadora da ordem é usada.
* **Recuperação limitada ao necessário:** `a_recuperar = min(max(0, déficit_atendível_total - H), superávit_total)`. Assim, não se inflam doadoras além do necessário para cobrir o déficit atendível remanescente.
* **Deflação:** depois da alocação direta, cada VM necessitada com `L_i > 0`, `D_i > B_i` e `H > 0` pode desinflar até `min(L_i, Nec_i, H, C_i - B_i)`. A ordem também é por maior `Nec_i` e depois por `id` crescente.
* **Término:** o processamento termina quando todo o déficit atendível foi coberto ou quando não há mais `H` nem superávit recuperável. Qualquer `NA_i` remanescente é não atendível por limitação física ou por `D_i > C_i`.

> Decisão fixada para esta etapa: maior superávit / maior déficit primeiro, com desempate determinístico por `id`. Não há alocação proporcional nem round-robin no modelo canônico.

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

### 3.1 Rastreamento numérico completo — Cenario B (dinamico)

**Parametros do host:** `RAM_TOTAL = 16`, `RESERVA_HOST = 2`, `BACKING_MAX = 14`.

**Estado inicial (ciclo 0):**

| VM | C | B | D | L | NA | S | Nec | Esp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| VM1 | 6 | 4 | 5 | 0 | 1 | 0 | 1 | 2 |
| VM2 | 6 | 6 | 2 | 0 | 0 | 4 | 0 | 0 |
| VM3 | 4 | 4 | 3 | 0 | 0 | 1 | 0 | 0 |

`H = 14 - (4+6+4) = 0`

**Ciclo 1 (demandas: VM1=5, VM2=2, VM3=3):**

| Etapa | VM1 (B,L;D) | VM2 (B,L;D) | VM3 (B,L;D) | H | Observação |
|---|---|---|---|---|---|
| Início | (4,0;5) | (6,0;2) | (4,0;3) | 0 | VM1 Nec=1; VM2 S=4 (doadora); VM3 S=1 (doadora) |
| inflar(VM2,1) | (4,0;5) | (5,1;2) | (4,0;3) | 1 | Recupera 1 GB de VM2 (S2=4 >= 1; B2=5 >= D2=2 ✓) |
| alocar p/ VM1 | (5,0;5) | (5,1;2) | (4,0;3) | 0 | VM1 atendida (B1=5 = D1=5) |

**Resultado do ciclo 1:**
```
VM1: B=5  L=0  D=5  NA=0
VM2: B=5  L=1  D=2  NA=0   (S2 = 5-2 = 3)
VM3: B=4  L=0  D=3  NA=0   (S3 = 4-3 = 1)
H = 0
Verificacoes: soma(B)=14=BACKING_MAX ✓; B_i<=C_i ✓; B_i+L_i<=C_i ✓ (5+0<=6, 5+1<=6, 4+0<=4)
NA total = 0
```
Operacoes: 1 inflacao (VM2, 1 GB); 0 deflacoes. Memoria recuperada: 1 GB.

**Ciclo 2 (demandas: VM1=3, VM2=6, VM3=3):**

| Etapa | VM1 (B,L;D) | VM2 (B,L;D) | VM3 (B,L;D) | H | Observação |
|---|---|---|---|---|---|
| Início | (5,0;3) | (5,1;6) | (4,0;3) | 0 | VM1 S=2 (doadora); VM2 NA=1, Nec=1, B2+L2=6=C; VM3 S=1 (doadora) |
| inflar(VM1,1) | (4,1;3) | (5,1;6) | (4,0;3) | 1 | VM1 doa 1 GB (S1=5-3=2 >= 1; B1=4 >= D1=3 ✓) |
| alocar p/ VM2 | (4,1;3) | (5,1;6) | (4,0;3) | 1 | Bloqueada: espaco_real = C2-B2-L2 = 6-5-1 = 0 (VM2 no limite B+L=C) |
| deflar(VM2,1) | (4,1;3) | (6,0;6) | (4,0;3) | 0 | VM2 desinfla 1 GB, limitado por H=1 (D2=6 > B2=5 ✓) |

**Resultado do ciclo 2:**
```
VM1: B=4  L=1  D=3  NA=0   (S1 = 4-3 = 1)
VM2: B=6  L=0  D=6  NA=0   (S2 = 6-6 = 0)
VM3: B=4  L=0  D=3  NA=0   (S3 = 4-3 = 1)
H = 0
Verificacoes: soma(B)=14=BACKING_MAX ✓; B_i<=C_i ✓; B_i+L_i<=C_i ✓ (4+1<=6, 6+0<=6, 4+0<=4)
NA total = 0
```
Operacoes: 1 inflacao (VM1, 1 GB); 1 deflacao (VM2, 1 GB, limitada por H=1). A deflacao do balao da propria VM doadora (VM2) atende sua demanda elevada. Observe que o algoritmo recupera apenas 1 GB (o deficit de VM2), e nao todo o superavit de VM1 (S1=2), pois a recuperacao e limitada ao deficit atendivel remanescente.

**Ciclo 3 (demandas: VM1=5, VM2=2, VM3=3):**

| Etapa | VM1 (B,L;D) | VM2 (B,L;D) | VM3 (B,L;D) | H | Observação |
|---|---|---|---|---|---|
| Início | (4,1;5) | (6,0;2) | (4,0;3) | 0 | VM1 NA=1, Nec=1 (ja tem L=1); VM2 S=4 (doadora); VM3 S=1 (doadora) |
| inflar(VM2,1) | (4,1;5) | (5,1;2) | (4,0;3) | 1 | VM2 doa 1 GB (S2=6-2=4 >= 1; B2=5 >= D2=2 ✓) |
| alocar p/ VM1 | (5,1;5) | (5,1;2) | (4,0;3) | 0 | espaco_real = C1-B1-L1 = 6-4-1 = 1; alocar = min(1,1,1,1) = 1 |

**Resultado do ciclo 3:**
```
VM1: B=5  L=1  D=5  NA=0   (S1 = 5-5 = 0)
VM2: B=5  L=1  D=2  NA=0   (S2 = 5-2 = 3)
VM3: B=4  L=0  D=3  NA=0   (S3 = 4-3 = 1)
H = 0
Verificacoes: soma(B)=14=BACKING_MAX ✓; B_i<=C_i ✓; B_i+L_i<=C_i ✓ (5+1<=6, 5+1<=6, 4+0<=4)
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

Todas as operacoes preservam as invariantes do modelo em todos os ciclos.

---

## 4. Regras de parada e encerramento

Uma simulação encerra quando:
* todos os ciclos do cenário foram executados, **ou**
* em um ciclo completo não ocorre nenhuma alteração de estado (`B`, `L`, `H` inalterados) e não há demanda não atendida passível de correção.

---

## 5. Decisões de modelagem fixadas

Estas decisões são normativas para a implementação e para os cenários canônicos:

1. **Granularidade:** o simulador trabalha com GB contínuos (valores decimais são permitidos). Não há quantização em páginas nesta etapa; os cenários canônicos usam valores inteiros em GB apenas por simplicidade.
2. **Backing mínimo por VM:** fixado em `0 GB` nesta etapa. Não existe parâmetro `min_backing_i`; a inflação pode reduzir `B_i` até `max(0, D_i)`.
3. **Política de deflação:** uma VM só é desinflada se `L_i > 0`, `D_i > B_i` e `H > 0`. Não há deflação periódica para "limpar" balões de VMs com demanda atendida. Se `B_i + L_i = C_i`, a deflação do próprio balão é o único mecanismo para aumentar `B_i`.
4. **Desempate:** maior superávit recuperável para doadoras e maior déficit atendível para necessitadas; empates pelo `id` crescente. O resultado é determinístico.
5. **Demanda acima do configurado (`D_i > C_i`):** o excedente `D_i - C_i` não é atendível pelo balão e deve ser reportado separadamente da parcela não atendida por limitação física.
6. **Persistência do estado:** `B_i` e `L_i` persistem entre ciclos; o estado final de um ciclo é o estado inicial do próximo, até que uma operação de inflação, deflação ou alocação altere os valores.
7. **Sem transferência direta:** não existe operação VM→VM. Toda memória recuperada passa por `H` e é alocada a partir de `H`.

**Fora do escopo desta etapa:** fragmentação/paginação real, swap do guest, backing mínimo, reconfiguração de `C_i`, políticas proporcionais ou round-robin e qualquer código Python do simulador.