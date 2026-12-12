# Arquitetura de Software — Simulação de Memory Ballooning

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Linguagem:** Python (execução por terminal)
**Unidade padrão:** GB
**Estado:** Implementado em `src/`; experimentos executados e resultados gerados em `results/`; testes automatizados em `tests/`.

---

## 1. Princípios de projeto

* **Simulação, não driver de kernel:** nenhum código é executado no espaço de kernel. Tudo roda em modo usuário por terminal.
* **Responsabilidades independentes:** cada módulo tem um papel bem definido e se comunica por interfaces simples (funções/métodos e estruturas de dados).
* **Arquitetura simples e didática:** adequada a um trabalho acadêmico; sem frameworks, dependências externas desnecessárias ou camadas excessivas.
* **Entrada/saída por terminal:** parâmetros de execução via argumentos de linha de comando (`src/main.py`); resultados gravados em `results/`.
* **Execução de experimentos:** `run_experiments.py` executa os três cenários nos dois modos (com/sem ballooning), grava CSVs/JSONs, `summary.json` por cenário e 5 gráficos por cenário em `results/plots/<cenario>/`.
* **Determinismo:** dado o mesmo cenário e a mesma sequência de demandas, o simulador produz os mesmos resultados (útil para testes e comparação de cenários).

---

## 2. Diagrama de componentes (Mermaid)

```mermaid
graph TD
    %% Módulos de negócio
    VM[src/virtual_machine.py<br/>VM: estado C, B, D, L, min]
    BD[src/balloon_driver.py<br/>Driver: inflar/deflar por VM]
    HYP[src/hypervisor.py<br/>Hipervisor: política global, 3 fases por ciclo]
    SIM[src/simulator.py<br/>Simulador: orquestra ciclos e cenários]
    MET[src/metrics.py<br/>Métricas: coleta, agregado e summary]
    RUN[run_experiments.py<br/>Experimentos: 3 cenários x 2 modos]

    %% Estruturas auxiliares
    S[scenarios/<br/>definições JSON de cenários]
    R[results/<br/>saídas: CSV, JSON, summary, gráficos PNG]
    T[tests/<br/>testes automatizados pytest]

    RUN --> SIM
    SIM --> S
    SIM --> HYP
    SIM --> MET
    HYP --> BD
    HYP --> VM
    BD --> VM
    MET --> VM
    SIM --> R

    style RUN fill:#f9f,stroke:#333
    style SIM fill:#bbf,stroke:#333
    style HYP fill:#bbf,stroke:#333
    style BD fill:#bfb,stroke:#333
    style VM fill:#bfb,stroke:#333
    style MET fill:#ffb,stroke:#333
```

**Fluxo de execução por ciclo:**
`simulator.py` → `hypervisor.py` (executa política de ballooning: 3 fases) → `balloon_driver.py` (opera `inflar`/`deflar` nas VMs) → `virtual_machine.py` (atualiza estado `B`, `L`) → `metrics.py` (registra métricas) → `results/`.

---

## 3. Módulos e responsabilidades

### 3.1 `src/virtual_machine.py`
**Responsabilidade:** representar o estado e as invariantes de uma única VM. Modelo de dados com validação; não contém política de ballooning.

**Atributos:** `id`, `C` (configurada), `B` (respaldada), `D` (demanda), `L` (balão/estoque), `min_memory_gb` (mínimo operacional).

**Interface:**
* `VirtualMachine(id, name, configured_memory_gb, min_memory_gb, initial_backed_gb)` — construtor; valida `0 <= B <= C`, `B >= min`, `B + L <= C`.
* `update_demand(demand_gb)`
* `deficit_gb()` → `max(0, D - B)`
* `surplus_gb()` → `max(0, B - D)`
* `max_reclaimable_gb()` → `max(0, min(B - D, B - min))`
* `can_receive_gb()` → `max(0, min(C - B, L))`
* `status_dict()` → dicionário com o estado atual.

### 3.2 `src/balloon_driver.py`
**Responsabilidade:** encarna o driver de balão *dentro* de cada VM. Expõe apenas as operações primitivas `inflate` e `deflate`, com validação de pré-condições (memória não necessária à demanda; limite do balão). Não decide quem é doadora ou necessitada.

**Interface:**
* `inflate(amount_gb)` → GB efetivamente inflado; atualiza `B`, `L`, estoque do driver e contador de operações.
* `deflate(amount_gb)` → GB efetivamente desinflado; atualiza `B`, `L`, estoque do driver e contador de operações.
* `metrics_dict()` → dicionário com métricas do driver.

### 3.3 `src/hypervisor.py`
**Responsabilidade:** detém a política global de rebalanceamento. Identifica doadoras e necessitadas, executa as 3 fases do ciclo (memória livre primeiro → inflação de doadores → alocação → deflação de balões próprios), controla o uso da memória física livre do host e valida invariantes físicas (`soma(B) + reserva <= RAM` e `B_i + L_i <= C_i`).

**Interface:**
* `host_free_memory_gb()` → `BACKING_MAX - soma(B_i)` (valor bruto, pode ser negativo se a restrição física for violada).
* `allocate_backing(vm_id, amount_gb)` → GB efetivamente alocado.
* `redistribute()` → executa uma rodada completa e retorna dicionário com volumes e contagens (`inflated_total_gb`, `deflated_total_gb`, `allocated_total_gb`, `inflation_ops`, `deflation_ops`, `allocation_ops`, `operations`).
* `snapshot()` → estado atual de todas as VMs.

### 3.4 `src/simulator.py`
**Responsabilidade:** orquestração de simulações completas. Carrega um cenário de `scenarios/`, avança ciclo a ciclo aplicando a sequência de demandas, aciona o hipervisor (modo com/sem ballooning), coleta métricas e retorna um `MetricsCollector`.

**Interface:**
* `run(use_ballooning=True/False)` → `MetricsCollector`
* `run_comparison()` → `(MetricsCollector_com_ballooning, MetricsCollector_sem_ballooning)`

### 3.5 `src/metrics.py`
**Responsabilidade:** cálculo, acumulação e exportação de métricas quantitativas. Não altera o estado da simulação.

**Interface:**
* `record_cycle(...)` — registra um ciclo (incluindo volumes de inflação, deflação e alocação do ciclo).
* `summary()` → dicionário com a estrutura explícita:
  * agregados de todos os ciclos (`total_demand_gb`, `total_demand_met_gb`, `total_demand_unmet_gb`, `weighted_service_rate`);
  * bloco separado do último ciclo (`last_cycle`);
  * pico (`peak_unmet_gb`);
  * operações e volumes acumulados;
  * estoque atual do balão ao final (`balloon_inflated_gb_end` via `last_cycle.total_reclaimed_gb`).
* `latest()` → registro do último ciclo.
* `to_dataframe_dict()` → dados organizados para geração de gráficos.

### 3.6 `src/main.py`
**Responsabilidade:** ponto de entrada por terminal (CLI). Argumento `--scenario` (basic/dynamic/overload). Executa ambos os modos, imprime resumo no terminal e gera 3 gráficos na raiz de `results/`.

**Interface:** `python -m src.main --scenario <nome>`

### 3.7 `run_experiments.py`
**Responsabilidade:** executa os seis experimentos (3 cenários × 2 modos), salva dados brutos em CSV/JSON, gera `summary.json` comparativo por cenário e 5 gráficos por cenário em `results/plots/<cenario>/`.

**Interface:** `python3 run_experiments.py`

---

## 4. Estrutura de diretórios

```
ballooning-virt-sim/
├── .gitignore
├── README.md
├── docs/
│   ├── architecture.md
│   ├── memory_model.md
│   ├── algorithm.md
│   └── analise_experimental.md
├── scenarios/
│   ├── README.md
│   ├── basic.json
│   ├── dynamic.json
│   └── overload.json
├── src/
│   ├── __init__.py
│   ├── virtual_machine.py
│   ├── balloon_driver.py
│   ├── hypervisor.py
│   ├── simulator.py
│   ├── metrics.py
│   └── main.py
├── run_experiments.py
├── tests/
│   ├── __init__.py
│   ├── test_basic.py          (48 testes unitários do simulador)
│   └── test_experiments.py    (12 testes de integração dos experimentos/summary)
└── results/
    ├── README.md
    ├── basic/                 (ballooning.csv/json, baseline.csv/json, summary.json)
    ├── dynamic/               (idem)
    ├── overload/              (idem)
    └── plots/
        ├── basic/01..05.png
        ├── dynamic/01..05.png
        └── overload/01..05.png
    (gráficos na raiz gerados por src.main)
```

> `scenarios/` contém apenas dados de configuração (JSON), não código executável. `tests/` já contém a suíte automatizada (60 testes no total) e é executada com `pytest`.

---

## 5. Interfaces entre módulos (fluxo de dados)

```
run_experiments.py
  └── para cada cenário e modo:
        simulator.run(use_ballooning)
          └── para cada ciclo:
                hypervisor.redistribute()
                  ├─ identificar doadoras (S_i > 0)
                  ├─ identificar necessitadas (Nec_i > 0)
                  ├─ Fase 1: usar H livre, inflar doadores para o restante
                  ├─ Fase 2: alocar backing livre do host às necessitadas
                  ├─ Fase 3: deflacionar balões próprios (quando apropriado)
                  └─ retornar volumes e contagens do ciclo
                metrics.record_cycle(ciclo, vms, H, reclaimed, ops, volumes_inflado/deflado/alocado)
          └── retornar MetricsCollector
        salvar CSV, JSON e summary.json
        gerar gráficos em results/plots/<cenario>/
```

---

## 6. Restrições de arquitetura

* Sem acesso a `/dev/mem`, módulos de kernel ou privilégios de root.
* Graus de liberdade: cada módulo pode ser implementado e testado independentemente.
* Projeto de simulação didática: não implementa um driver real de kernel.
* Sem interface gráfica nem aplicação web.
* A soma do backing físico das VMs mais a reserva do host nunca excede a RAM física total.

---
