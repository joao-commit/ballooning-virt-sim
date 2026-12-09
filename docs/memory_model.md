# Modelo de Memória

Este documento define o modelo de memória utilizado pelo simulador e
esclarece as grandezas envolvidas no memory ballooning, evitando a
dupla contagem da memória recuperada pelo balão.

## Unidades

Todas as quantidades de memória são expressas em **GB** (gigabytes).

## Grandezas do modelo

Para cada máquina virtual (VM) são distinguidas as seguintes grandezas:

| Grandeza | Significado |
|----------|-------------|
| `configured_memory_gb` | Memória configurada para a VM. É o limite superior do backing físico que a VM pode ter. |
| `backed_memory_gb` | Memória física atualmente respaldada (alocada) à VM pelo host. É a memória de fato disponível às aplicações da VM. |
| `reclaimed_by_balloon_gb` | Memória que a VM doou ao host via inflação do próprio balão e ainda não recuperou. Saiu do `backed_memory_gb` e foi para o pool livre do host. |
| Memória ocupada pelo balão | Sinônimo de `reclaimed_by_balloon_gb`: porção da memória da VM atualmente retida pelo balão, indisponível às aplicações. |
| Memória disponível às aplicações | Igual a `backed_memory_gb`. A memória já doada ao balão já saiu do backing, portanto não é descontada duas vezes. |
| `host_free_gb` | Memória física livre do host, excluindo a reserva do host: `total_ram - host_reservation - sum(backed_de_todas_as_VMs)`. |

### Memória livre do host vs memória disponível às aplicações

- **Memória livre do host (`host_free_gb`)**: memória física não alocada a
  nenhuma VM. Pertence ao host e pode ser alocada a qualquer VM.
- **Memória disponível às aplicações (dentro de uma VM)**: o `backed_memory_gb`
  dessa VM. É distinta da memória livre do host; uma VM só pode usar a
  memória física que lhe foi respaldada.

A memória recuperada pelo balão (`reclaimed_by_balloon_gb`) já foi removida
do `backed_memory_gb` no momento da inflação. Por isso, ao calcular a
memória disponível às aplicações, não se desconta `reclaimed_by_balloon_gb`
nunca mais — isso evitaria a dupla contagem.

## Entidade Host Físico

- `total_ram_gb`: quantidade total de RAM física do host.
- `host_reservation_gb`: memória reservada para o próprio host (não disponível para VMs).
- `host_free_gb`: memória livre disponível para alocação às VMs, calculada como:
  ```
  host_free = total_ram - host_reservation - sum(backed_de_todas_as_VMs)
  ```

## Regras do Modelo

1. **Sem valores negativos**: nenhuma quantidade de memória pode ser negativa.
2. **Limite superior do backing**: `backed_memory_gb <= configured_memory_gb`.
3. **Limite inferior do backing**: `backed_memory_gb >= min_memory_gb`.
4. **Restrição física do host**:
   ```
   sum(backed_de_todas_as_VMs) + host_reservation_gb <= total_ram_gb
   ```
5. **Déficit de uma VM**: `max(0, current_demand_gb - backed_memory_gb)`.
6. **Excedente de uma VM**: `max(0, backed_memory_gb - current_demand_gb)`.
7. **Máximo recuperável de uma VM (dona)**:
   ```
   max(0, min(backed - demanda, backed - min_memoria))
   ```
   Isso garante que não se recupere memória necessária para a demanda da
   VM doadora nem que se desça abaixo do mínimo.
8. **Inflação do balão**: reduz o `backed_memory_gb` da VM doadora e
   aumenta seu `reclaimed_by_balloon_gb`. A memória doada volta ao pool
   livre do host.
9. **Deflação do balão**: devolve somente memória previamente doada pela
   própria VM (`reclaimed_by_balloon_gb`), aumentando o `backed_memory_gb`
   e diminuindo o `reclaimed_by_balloon_gb`. Nunca representa alocação de
   memória de outra VM.
10. **Alocação de backing pelo hipervisor**: operação distinta da deflação,
    que aloca memória física livre do host a uma VM necessitada, respeitando
    o limite configurado da VM e a memória livre do host. Não altera o
    `reclaimed_by_balloon_gb` da VM beneficiada.

## Memória Livre Host vs Memória Disponível na VM (reforço)

A memória livre do host é a memória física não alocada a nenhuma VM.
A memória disponível para aplicações dentro de uma VM é o seu backing
(respaldado). Estas são grandezas distintas e não devem ser confundidas.
