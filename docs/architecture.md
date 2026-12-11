# Arquitetura do Simulador de Memory Ballooning

Este documento descreve a arquitetura de alto nível do simulador de
memory ballooning (driver de balão) para rebalanceamento de memória
em virtualização.

## Visão Geral

O simulador modela um hipervisor que gerencia a memória física de um
host e a distribui entre várias máquinas virtuais (VMs) usando o
mecanismo de ballooning. A simulação é executada por ciclos discretos,
em que a demanda de cada VM é atualizada, déficits de memória são
identificados e o hipervisor decide quais balões inflar ou desinflar.

## Módulos

| Módulo | Responsabilidade |
|--------|------------------|
| `virtual_machine.py` | Modelo de domínio de uma VM (memória, demanda, limites). |
| `balloon_driver.py` | Simula o driver de balão de uma VM (inflar/desinflar). |
| `hypervisor.py` | Gerencia a memória física, identifica doadores e necessitados, redistribui backing. |
| `simulator.py` | Orquestra a simulação ciclo a ciclo, com e sem ballooning. |
| `metrics.py` | Coleta e agrega métricas de cada ciclo. |
| `main.py` | Interface de terminal (português) e geração de gráficos. |

## Fluxo de um Ciclo

1. **Atualização da demanda**: cada VM recebe sua demanda do cenário.
2. **Identificação de déficits**: o hipervisor identifica VMs com
   déficit atendível (Nec = max(0, min(D, C) - B)).
3. **Gerenciamento do hipervisor**: executa três fases:
   - infla balões de doadoras para liberar memória ao host;
   - aloca backing físico livre do host às VMs necessitadas (operação
     distinta da deflação do balão);
   - desinfla balões de VMs que voltaram a ter demanda não atendida,
     limitada pela memória física livre do host (H).
4. **Registro de operações**: inflações, alocações de backing e
   deflações são logadas pelo hipervisor e contabilizadas por ciclo.
5. **Registro de métricas**: o módulo `metrics.py` coleta, por ciclo,
   demanda total, demanda atendida, demanda não atendida (NA total),
   backing por VM, memória recuperada pelo balão por VM (L atual),
   memória livre do host, e contagens de inflação, deflação e
   alocação de backing.
6. **Registro de estado**: o estado de todas as VMs é gravado.

## Comparação de Modos

A simulação é executada duas vezes por cenário:

- **Com Memory Ballooning**: redistribuição ativa de backing físico.
- **Sem Memory Ballooning**: o backing inicial é mantido; nenhuma recuperação ou redistribuição ocorre.

## Restrições Invariantes

- A soma do backing físico de todas as VMs mais a reserva do host nunca excede a RAM física total.
- O backing de uma VM nunca é negativo nem excede sua memória configurada.
- O backing de uma VM nunca cai abaixo de seu limite mínimo operacional.
- A deflação de um balão não devolve mais memória do que foi previamente recuperada.
