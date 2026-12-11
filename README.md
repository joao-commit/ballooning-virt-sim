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

## Resultados experimentais (consolidados)

Resultado das execucoes com o codigo da branch `feature/implementacao`,
utilizando os arquivos JSON aprovados em `scenarios/`.

| Cenario | Modo | Ciclos | NA final (GB) | Taxa atendimento | Inflacoes | Deflacoes | Alocacoes |
|---------|------|--------|---------------|------------------|-----------|-----------|-----------|
| basic | com ballooning | 3 | 0.0 | 100.0% | 1 | 0 | 1 |
| basic | sem ballooning | 3 | 1.0 | 90.0% | 0 | 0 | 0 |
| dynamic | com ballooning | 3 | 0.0 | 100.0% | 3 | 1 | 2 |
| dynamic | sem ballooning | 3 | 1.0 | 90.0% | 0 | 0 | 0 |
| overload | com ballooning | 5 | 4.0 | 77.8% | 0 | 0 | 0 |
| overload | sem ballooning | 5 | 4.0 | 77.8% | 0 | 0 | 0 |

Interpretacao objetiva:

- **basic**: VM1 começa com backing 4 GB e demanda 5 GB (déficit de 1 GB);
  VM2 tem excedente. O ballooning recupera 1 GB via inflação do balão de
  VM2 e realoca para VM1 (1 inflação e 1 alocação de backing), reduzindo
  a demanda não atendida de 1.0 GB (baseline) para 0.0 GB.
- **dynamic**: demanda flutua entre 3 ciclos (C=6/6/4 GB, backing
  inicial 4/6/4 GB). O ballooning atende 100% da demanda em todos os
  ciclos (3 inflacoes, 1 deflacao, 2 alocacoes). No baseline, a VM1 fica
  com 1.0 GB nao atendido no ciclo 1 (90.0%). O mesmo balao e inflado
  em um ciclo e desinflado em outro conforme a demanda oscila.
- **overload**: demanda total (18 GB) excede a capacidade fisica de
  backing (14 GB). Nenhum modo cria memoria fisica: ambos atendem 14 GB
  e deixam 4.0 GB nao atendidos (77.8%), com 0 operacoes de ballooning.

## Restrições de trabalho

- Projeto de simulação didática: não implementa um driver real de kernel.
- Sem interface gráfica nem aplicação web.
- A soma do backing físico das VMs mais a reserva do host nunca excede
  a RAM física total.
