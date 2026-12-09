# Modelo de Memória

Este documento define o modelo de memória utilizado pelo simulador.

## Unidades

Todas as quantidades de memória são expressas em **GB** (gigabytes).

## Entidades

### Host Físico

- `total_ram_gb`: quantidade total de RAM física do host.
- `host_reservation_gb`: memória reservada para o próprio host (não disponível para VMs).
- `host_free_gb`: memória livre disponível para alocação às VMs, calculada como:
  ```
  host_free = total_ram - host_reservation - sum(backed_de_todas_as_VMs)
  ```

### Máquina Virtual (VM)

Cada VM possui os seguintes atributos de memória:

| Atributo | Significado |
|----------|-------------|
| `configured_memory_gb` | Memória configurada para a VM (limite superior do backing). |
| `min_memory_gb` | Limite mínimo operacional de backing da VM. |
| `backed_memory_gb` | Memória física atualmente respaldada (alocada) à VM. |
| `current_demand_gb` | Demanda atual de memória das aplicações dentro da VM. |
| `reclaimed_by_balloon_gb` | Memória recuperada pelo driver de balão desta VM. |

## Regras do Modelo

1. **Sem valores negativos**: nenhuma quantidade de memória pode ser negativa.
2. **Limite superior**: `backed_memory_gb <= configured_memory_gb`.
3. **Limite inferior**: `backed_memory_gb >= min_memory_gb`.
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
   Isso garante que não se recupere memória necessária para a demanda da VM doadora nem que se desça abaixo do mínimo.
8. **Máximo recebível de uma VM (necessitada)**:
   ```
   max(0, min(configured - backed, reclaimed_by_balloon))
   ```

## Memória Livre Host vs Memória Disponível na VM

A memória livre do host é a memória física não alocada a nenhuma VM.
A memória disponível para aplicações dentro de uma VM é o seu backing
menos a memória consumida pelo balão. Estas são grandezas distintas e
não devem ser confundidas.
