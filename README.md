# ballooning-virt-sim

Simulador didático de **Memory Ballooning** (driver de balão) para
rebalanceamento de memória em virtualização.

O projeto modela um hipervisor que gerencia a memória física de um host e
a distribui entre várias máquinas virtuais (VMs) usando o mecanismo de
balonamento. A simulação é executada por ciclos discretos e compara dois
modos de execução: com Memory Ballooning (redistribuição ativa) e sem
Memory Ballooning (backup inicial mantido, sem recuperação/redistribuição).

## Objetivo

Demonstrar, de forma simulada e acadêmica, como o memory ballooning
permite que um hipervisor recupere memória física de VMs com excedente
(doadoras) e a realoque para VMs com déficit (necessitadas), respeitando
limites de memória configurados, reservas do host e a capacidade física
total da máquina.

## Conceito de Memory Ballooning

- **Backing físico**: memória RAM do host atualmente alocada a uma VM.
- **Balão (balloon)**: driver dentro da VM que pode "inflar" (reter/
  doar memória ao host) ou "deflatar" (devolver memória previamente
  doada pela própria VM).
- **Inflação**: reduz o backing físico da VM doadora e aumenta a memória
  recuperada por ela; a memória doada volta ao pool livre do host.
- **Deflação**: devolve somente memória previamente doada pela **própria**
  VM, nunca memória de outra VM.
- **Alocação de backing**: operação distinta do hipervisor que atribui
  memória física livre do host a uma VM necessitada, respeitando o limite
  configurado da VM.

## Arquitetura dos módulos

Todos os módulos ficam em `src/` e utilizam nomes em inglês no código,
com mensagens de terminal em português.

| Módulo | Responsabilidade |
|--------|------------------|
| `virtual_machine.py` | Modelo de domínio de uma VM (memória, demanda, limites). |
| `balloon_driver.py` | Simula o driver de balão de uma VM (inflar/deflatar). |
| `hypervisor.py` | Gerencia a memória física, identifica doadores/necessitados, redistribui backing, aloca memória livre do host. |
| `simulator.py` | Orquestra a simulação ciclo a ciclo, com e sem ballooning. |
| `metrics.py` | Coleta e agrega métricas de cada ciclo. |
| `main.py` | Interface de terminal (português) e geração de gráficos estáticos. |

Os documentos conceituais ficam em `docs/`:
- `architecture.md` — arquitetura de alto nível e fluxo de ciclo.
- `memory_model.md` — modelo de memória e suas grandezas (configurado, backing, balão, disponível a aplicações, livre do host).
- `algorithm.md` — algoritmo determinístico de redistribuição.

Os cenários ficam em `scenarios/` (`basic`, `dynamic`, `overload`) e os
gráficos gerados são salvos em `results/`.

## Requisitos

- Python 3.10+
- `matplotlib` (para geração de gráficos estáticos)

## Instalação

Crie um ambiente virtual e instale as dependências:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Execução dos cenários

```bash
python -m src.main --scenario basic
python -m src.main --scenario dynamic
python -m src.main --scenario overload
```

Cada execução apresenta no terminal:
- Nome e descrição do cenário.
- Configuração física do host (RAM total, reserva, disponível).
- Estado inicial das VMs.
- Evolução dos ciclos (backing total, memória livre do host, memória
  recuperada, demanda total/atendida/não atendida, taxa de atendimento,
  operações de inflação e alocação).
- Operações realizadas pelo hipervisor.
- Estado final das VMs.
- Comparação entre os modos com e sem Memory Ballooning.

Os gráficos estáticos são salvos em `results/`:
- `<cenario>_unmet_demand.png` — comparação da demanda não atendida.
- `<cenario>_backing_evolution.png` — evolução do backing físico por VM.
- `<cenario>_balloon_reclaimed.png` — evolução da memória recuperada pelo balão.

A execução principal funciona pelo terminal; não há interface gráfica
nem aplicação web.

## Execução dos testes

O projeto utiliza `pytest`. Para executar a suíte de testes:

```bash
source .venv/bin/activate
pip install pytest
python -m pytest tests/ -v
```

Os testes cobrem: limites de backing (mínimo/máximo), inflação e
deflação corretas, impossibilidade de deflacionar memória não
previamente inflada pela mesma VM, alocação de backing pelo hipervisor,
restrição física do host, preservação da demanda de VMs doadoras,
comportamento sem memória livre, determinismo da redistribuição e
execução dos três cenários nos dois modos.

## Resultados esperados (ilustrativos)

- **basic**: demanda estável com memória suficiente; sem déficits, sem
  operações de balão; taxa de atendimento 100 % nos dois modos.
- **dynamic**: demanda flutuante; o balonamento redistribui memória e
  reduz/elimina a demanda não atendida em relação ao modo sem balão.
- **overload**: demanda total excede a memória física disponível; não há
  memória livre nem doadores, então o balonamento não pode aliviar o
  déficit (resultado idêntido e honesto nos dois modos).

## Restrições de trabalho

- Projeto de simulação didática: não implementa um driver real de kernel.
- Sem interface gráfica nem aplicação web.
- A soma do backing físico das VMs mais a reserva do host nunca excede
  a RAM física total.
