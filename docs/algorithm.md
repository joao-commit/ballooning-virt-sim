# Algoritmo de Redistribuição (Ballooning)

Este documento descreve o algoritmo determinístico utilizado pelo
hipervisor para rebalancear a memória física entre as VMs.

## Visão Geral

Em cada ciclo, após a atualização da demanda das VMs, o hipervisor
executa três fases determinísticas:

1. **Inflação de doadoras**: VMs com excedente de backing têm seus
   balões inflados, doando memória de volta ao pool livre do host.
2. **Alocação de backing livre às necessitadas**: VMs com déficit de
   backing recebem memória física livre do host. Esta é uma operação
   distinta da deflação do balão; não representa desinflação do balão
   da própria VM necessitada.
3. **Deflação do balão da própria VM**: VMs que têm balão inflado e
   voltaram a ter demanda não atendida devolvem parte da memória
   previamente doada ao próprio balão, limitada pela memória física
   livre do host (H).

O driver de balão apenas executa as operações solicitadas; a decisão
de quem doa, quem recebe e quem desinfla cabe exclusivamente ao
hipervisor.

## Passos Detalhados

### Passo 1 - Identificar VMs necessitadas

Para cada VM, calcula-se o déficit:

```
deficit = max(0, current_demand - backed_memory)
```

VMs com `deficit > 0` são necessitadas. São ordenadas por déficit
decrescente (maior déficit tem prioridade). Em caso de empate, usa-se
o identificador da VM como critério de desempate (ordem alfabética),
garantindo determinismo.

### Passo 2 - Identificar VMs doadoras

Para cada VM, calcula-se a quantidade máxima recuperável:

```
reclaimable = max(0, min(backed - current_demand, backed - min_memory))
```

VMs com `reclaimable > 0` são doadoras. São ordenadas por
recoverable decrescente. Em caso de empate, usa-se o identificador da
VM como critério de desempate.

### Passo 3 - Calcular quanto liberar dos doadores

```
total_necessario = soma dos déficits de todas as VMs necessitadas
livre_host = memoria livre do host (valor bruto, pode ser negativo)
capacidade_doadores = soma do reclaimable de todas as VMs doadoras
a_liberar = max(0, min(total_necessario, livre_host + capacidade_doadores))
```

Apenas o necessário é liberado dos doadores, limitando-se ao que pode
ser utilizado pelas necessitadas.

### Passo 4 - Inflação dos doadores

Para cada doadora (na ordem definida), infla-se o balão pela menor
quantidade entre:

- sua capacidade restante de recuperação, e
- a quantidade ainda necessária para atingir `a_liberar`.

A inflação reduz o `backed_memory` da doadora e aumenta seu
`reclaimed_by_balloon`, aumentando a memória livre do host.

### Passo 5 - Alocação de backing às necessitadas

Para cada necessitada (na ordem definida), aloca-se backing físico
livre do host pela menor quantidade entre:

- seu déficit atendível (Nec),
- a memória livre do host disponível no momento, e
- o espaço real para receber backing: `C - B - L`, ou seja,
  `configured_memory_gb - backed_memory_gb - reclaimed_by_balloon_gb`.

O espaço real limita a alocação porque o balão ocupado (L) reduz a
capacidade de receber novo backing, preservando o invariante
`B + L <= C`.

A alocação aumenta o `backed_memory` da necessitada e consome a
memória livre do host. **Não altera o `reclaimed_by_balloon` da
VM**, pois não se trata de desinflação do seu próprio balão.

### Passo 6 - Deflação do balão da própria VM

Após a alocação, o hipervisor identifica VMs que têm balão inflado
(`reclaimed_by_balloon_gb > 0`), voltaram a ter demanda não atendida
(`current_demand_gb > backed_memory_gb`) e há memória física livre no
host (`H > 0`). Para cada candidata (na ordem de registro), desfila-se
pela menor quantidade entre:

- o balão atualmente inflado (`reclaimed_by_balloon_gb`, L),
- o déficit atual (`current_demand_gb - backed_memory_gb`, D - B),
- a memória livre do host (`H`), e
- o espaço até o limite configurado (`configured_memory_gb - backed_memory_gb`, C - B).

A deflação diminui L e aumenta B da própria VM na mesma quantidade, e
consome memória física livre do host (H). Nunca devolve mais memória do
que a própria VM doou anteriormente.

## Operações do driver de balão

- `inflate(X)`: reduz o backing da VM e aumenta sua memória recuperada
  pelo balão. Limitado pelo mínimo operacional (`backed - min_memory`).
- `deflate(X)`: devolve somente memória previamente doada pela própria
  VM (`reclaimed_by_balloon_gb`), limitada também pelo espaço até o
  limite configurado. Nunca representa alocação de memória de outra VM.

## Propriedades

- **Determinismo**: dado o mesmo estado inicial e o mesmo cronograma de
  demanda, o resultado é sempre o mesmo.
- **Sem violação de limites**: nenhuma VM excede `configured_memory`
  nem desce abaixo de `min_memory`.
- **Sem recuperar memória da demanda da doadora**: o `reclaimable`
  respeita `backed - current_demand`, preservando o necessário à
  demanda da VM doadora.
- **Restrição física respeitada**: a soma dos backings mais a reserva
  do host nunca excede a RAM física total. O registro de uma VM que
  violasse essa restrição é rejeitado.
