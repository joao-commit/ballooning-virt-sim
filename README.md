# ballooning-virt-sim

Simulador didático de **Memory Ballooning** (driver de balão) para
rebalanceamento de memória em virtualização.

O projeto modela um hipervisor que gerencia a memória física de um host e
a distribui entre várias máquinas virtuais (VMs) usando o mecanismo de
balonamento. A simulação é executada por ciclos discretos e compara dois
modos de execução: com Memory Ballooning (redistribuição ativa) e sem
Memory Ballooning (backup inicial mantido, sem recuperação/redistribuição).

<<<<<<< HEAD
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

=======
**Etapa atual: Testes e Experimentos.** O simulador está totalmente implementado em `src/` e os experimentos foram executados para os três cenários (basic, dynamic, overload) nos dois modos (com e sem Memory Ballooning), totalizando seis execuções experimentais. Os resultados (CSVs, JSONs, `summary.json` e gráficos) estão em `results/` e a suíte de testes em `tests/` passa integralmente.

## Conteúdo do projeto

| Pasta/Arquivo | Conteúdo |
|---|---|
| `src/` | Código-fonte do simulador: `virtual_machine.py`, `balloon_driver.py`, `hypervisor.py`, `simulator.py`, `metrics.py`, `main.py` |
| `tests/` | Testes automatizados (60 testes) com `pytest` |
| `scenarios/` | Definições de cenário em JSON: `basic.json`, `dynamic.json`, `overload.json` |
| `docs/` | Documentação conceitual: `memory_model.md`, `architecture.md`, `algorithm.md`, `analise_experimental.md` |
| `results/` | Resultados dos experimentos (dados brutos CSV/JSON, summary JSON e gráficos PNG) |
| `run_experiments.py` | Script para executar os seis experimentos e gerar todos os resultados |

## Requisitos

- Python 3.10+
- `matplotlib` (para geração de gráficos estáticos)
- `pytest` (para execução dos testes)

## Instalação

>>>>>>> feature/experimentos
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
<<<<<<< HEAD
```

## Execução dos cenários
=======
pip install pytest
```

## Execução dos cenários (simulador)
>>>>>>> feature/experimentos

```bash
python -m src.main --scenario basic
python -m src.main --scenario dynamic
python -m src.main --scenario overload
```

<<<<<<< HEAD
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
=======
Cada execução roda ambos os modos (com e sem Memory Ballooning) e gera gráficos em `results/`.

## Execução dos seis experimentos

O script `run_experiments.py` executa os três cenários nos dois modos (com ballooning e baseline/sem ballooning), salva dados brutos em CSV/JSON, gera `summary.json` por cenário e produz 5 gráficos por cenário em `results/plots/<cenario>/`.

```bash
python3 run_experiments.py
```

## Estrutura dos resultados

```
results/
    basic/
        ballooning.csv      # dados brutos com ballooning
        ballooning.json
        baseline.csv        # dados brutos sem ballooning (referência)
        baseline.json
        summary.json        # resumo comparativo
    dynamic/
        (idem)
    overload/
        (idem)
    plots/
        basic/
            01_unmet_demand.png
            02_backing_by_vm.png
            03_host_free_memory.png
            04_balloon_reclaimed.png
            05_operations.png
        dynamic/
            (mesmos 5 gráficos)
        overload/
            (mesmos 5 gráficos)
```

Os gráficos antigos (raiz de `results/`) são gerados pela execução direta de `src.main` e mantidos para compatibilidade.

## Execução dos testes

```bash
source .venv/bin/activate
python -m pytest tests/ -v
```

Os 60 testes cobrem: criação e limites de VM, inflação/deflação do balão, impossibilidade de desinflar memória não cedida, alocação de backing pelo hipervisor, restrição física do host, invariante `B + L <= C`, comportamento dos três cenários nos dois modos, lógica de recuperação (memória livre primeiro, inflação apenas para o restante) e consistência dos `summary.json` com os CSVs.

## Invariantes do modelo

Em todo instante da simulação, para cada VM `i` e para o host:

1. `0 <= B_i <= C_i` (backing entre 0 e configurado)
2. `0 <= L_i` e `B_i + L_i <= C_i` (balão dentro do configurado)
3. `soma(B_i) <= BACKING_MAX = RAM_TOTAL - RESERVA_HOST` (limite físico do host)
4. `H = BACKING_MAX - soma(B_i) >= 0` (memória livre do host não negativa)

## Percentuais de atendimento: último ciclo vs. agregado do experimento

O `summary.json` apresenta **duas** formas de taxa de atendimento e elas não são necessariamente iguais:

* **`aggregate.weighted_service_rate`** — taxa ponderada de todo o experimento: `soma(atendida) / soma(demandada)` sobre todos os ciclos. Representa o experimento inteiro.
* **`last_cycle.service_rate`** — taxa apenas do último ciclo.

Exemplo concreto (cenário `dynamic`, sem ballooning):
* taxa ponderada dos 3 ciclos: **90,625%** (29/32 GB);
* taxa do **último ciclo** (ciclo 3): **90%** (9/10 GB).

Ao ler o summary ou os gráficos, verifique se o número diz respeito ao último ciclo ou ao agregado de todos os ciclos.

## Resultados dos experimentos (dados gerados)

| Cenário | Modo | Ciclos | Demanda total | Atendida | Não atendida | Taxa ponderada | Último ciclo (taxa) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| basic | ballooning | 3 | 30 GB | 30 GB | 0 GB | 100% | 100% |
| basic | baseline | 3 | 30 GB | 27 GB | 3 GB | 90% | 90% |
| dynamic | ballooning | 3 | 32 GB | 32 GB | 0 GB | 100% | 100% |
| dynamic | baseline | 3 | 32 GB | 29 GB | 3 GB | 90,625% | 90% |
| overload | ballooning | 5 | 90 GB | 70 GB | 20 GB | 77,78% | 77,78% |
| overload | baseline | 5 | 90 GB | 70 GB | 20 GB | 77,78% | 77,78% |

No overload, por ciclo são 18 GB demandados e 4 GB não atendidos (idem em ambos os modos, pois o balonamento não cria memória física).
>>>>>>> feature/experimentos

## Restrições de trabalho

- Projeto de simulação didática: não implementa um driver real de kernel.
- Sem interface gráfica nem aplicação web.
<<<<<<< HEAD
- A soma do backing físico das VMs mais a reserva do host nunca excede
  a RAM física total.
=======
- A soma do backing físico das VMs mais a reserva do host nunca excede a RAM física total.

---
>>>>>>> feature/experimentos
