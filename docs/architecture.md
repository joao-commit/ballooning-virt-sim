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
2. **Identificação de déficits**: o hipervisor identifica VMs com demanda maior que o backing.
3. **Gerenciamento do hipervisor**: infla balões de doadores e aloca
   backing físico livre do host às VMs necessitadas (operação distinta da
   deflação do balão).
4. **Atualização do ballooning**: as operações de inflação e alocação são
   aplicadas.
5. **Registro de estado**: o estado de todas as VMs é gravado.
6. **Registro de métricas**: as métricas do ciclo são coletadas.

## Comparação de Modos

A simulação é executada duas vezes por cenário:

- **Com Memory Ballooning**: redistribuição ativa de backing físico.
- **Sem Memory Ballooning**: o backing inicial é mantido; nenhuma recuperação ou redistribuição ocorre.

## Restrições Invariantes

- A soma do backing físico de todas as VMs mais a reserva do host nunca excede a RAM física total.
- O backing de uma VM nunca é negativo nem excede sua memória configurada.
- O backing de uma VM nunca cai abaixo de seu limite mínimo operacional.
- A deflação de um balão não devolve mais memória do que foi previamente recuperada.
