# Arquitetura de Software — Simulação de Memory Ballooning

**Projeto:** Simulação de Memory Ballooning para Rebalanceamento de Memória em Virtualização
**Linguagem:** Python (execução por terminal)
**Unidade padrão:** GB
**Etapa:** Modelagem (sem implementação)

---

## 1. Princípios de projeto

* **Simulação, não driver de kernel:** nenhum código é executado no espaço de kernel. Tudo roda em modo usuário por terminal.
* **Responsabilidades independentes:** cada módulo tem um papel bem definido e se comunica por interfaces simples (funções/métodos e estruturas de dados).
* **Arquitetura simples e didática:** adequada a um trabalho acadêmico de dois integrantes; sem frameworks, dependências externas ou camadas desnecessárias.
* **Entrada/saída por terminal:** parâmetros de execução via argumentos de linha de comando (`main.py`); resultados gravados em `results/`.
* **Determinismo:** dado o mesmo cenário e a mesma sequência de demandas, o simulador deve produzir os mesmos resultados (útil para testes e comparação de cenários).

---

## 2. Diagrama de componentes (Mermaid)

```mermaid
graph TD
    %% Módulos de negócio
    VM[virtual_machine.py<br/>VM: estado C, B, D, L]
    BD[balloon_driver.py<br/>Driver: inflar/deflar por VM]
    HYP[hypervisor.py<br/>Hipervisor: política global, ciclo]
    SIM[simulator.py<br/>Simulador: orquestra ciclos e cenários]
    MET[metrics.py<br/>Métricas: coleta e relatórios]
    MAIN[main.py<br/>CLI: entry point]

    %% Estruturas auxiliares
    S[scenarios/<br/>definições JSON de cenários]
    R[results/<br/>saídas: CSV, logs, relatórios]
    T[tests/<br/>testes unitários]

    MAIN --> SIM
    SIM --> S
    SIM --> HYP
    SIM --> MET
    HYP --> BD
    HYP --> VM
    BD --> VM
    MET --> VM
    MET --> HYP
    SIM --> R

    style MAIN fill:#f9f,stroke:#333
    style SIM fill:#bbf,stroke:#333
    style HYP fill:#bbf,stroke:#333
    style BD fill:#bfb,stroke:#333
    style VM fill:#bfb,stroke:#333
    style MET fill:#ffb,stroke:#333
```

**Fluxo de execução por ciclo:**
`main.py` → `simulator.py` (inicia/avança ciclo) → `hypervisor.py` (executa política de ballooning) → `balloon_driver.py` (opera `inflar`/`deflar` nas VMs) → `virtual_machine.py` (atualiza estado `B`, `L`) → `metrics.py` (registra métricas) → `results/`.

---

## 3. Módulos e responsabilidades

### 3.1 `virtual_machine.py`
**Responsabilidade:** representar o estado e as invariantes de uma única VM. É um "modelo de dados com validação", não contém política de ballooning.

**Atributos:** `id`, `C` (configurada), `m` = `min_memory_gb` (mínimo operacional), `B` (respaldada), `D` (demanda), `L` (balão).

**Interface proposta:**
* `VM(id, C, B_inicial, D_inicial, m_inicial)` — construtor; valida `0 <= m <= C`, `m <= B_inicial` (piso operacional respeitado no estado inicial) e `B + L <= C` (com `L=0` inicialmente).
* `atualizar_demanda(nova_D: float)`
* `inflar(delta: float)` — aplica `B -= delta; L += delta`; levanta exceção se violar pré-condição do modelo de memória (`delta <= B - D` e `delta <= B - m`; após a operação `B >= max(D, m)`).
* `deflar(delta: float)` — aplica `B += delta; L -= delta`; valida contra `H` (recebido como parâmetro) e `C`.
* `propriedades derivadas:` `disponivel_apps`, `demanda_nao_atendida`, `superavit_recuperavel` (usa `max(0, min(B - D, B - m))`), `espaco_configurado_livre`, `deficit_atendivel`.
* `esta_consistente()` — retorna booleano verificando todos os invariantes do `docs/memory_model.md`, incluindo `m <= B <= C` e `0 <= L` com `B + L <= C`.

### 3.2 `balloon_driver.py`
**Responsabilidade:** encarna o driver de balão *dentro* de cada VM. Expõe apenas as operações primitivas `inflar` e `deflar`, com validação de pré-condições (memória não necessária à demanda; respeito ao mínimo operacional `m`; limite do balão). Não decide quem é doadora ou necessitada.

**Interface proposta:**
* `inflar(vm: VM, delta: float)` → bool (True se executado); valida `delta <= vm.B - vm.D` e `delta <= vm.B - vm.m`.
* `deflar(vm: VM, delta: float, host_livre: float)` → bool
* `superavit_recuperavel(vm: VM)` → float (`max(0, min(vm.B - vm.D, vm.B - vm.m))`; respeita demanda e mínimo operacional)
* `espaco_recebimento(vm: VM)` → float

### 3.3 `hypervisor.py`
**Responsabilidade:** detém a política global de rebalanceamento. Identifica doadoras e necessitadas, ordena alocações, chama o driver de balão e controla o uso da memória física livre do host. Não sabe como as métricas são armazenadas (delega ao `metrics.py`).

**Interface proposta:**
* `Hipervisor(vms: list[VM], backing_max: float)`
* `memoria_livre_host()` → float
* `identificar_doadoras()` → list[VM] (ordenadas por superávit decrescente)
* `identificar_necessitadas()` → list[VM] (ordenadas por déficit decrescente)
* `executar_ciclo(demandas: dict[id, float])` → None (executa as 8 etapas do algoritmo)

### 3.4 `simulator.py`
**Responsabilidade:** orquestração de simulações completas. Carrega um cenário de `scenarios/`, avança ciclo a ciclo aplicando a sequência de demandas, aciona o hipervisor, coleta métricas e grava saídas em `results/`.

**Interface proposta:**
* `carregar_cenario(caminho_arquivo)` → dados do cenário
* `executar(cenario)` → resultados (coleção de métricas por ciclo)
* `executar_varios(cenarios)` → comparativo entre cenários

### 3.5 `metrics.py`
**Responsabilidade:** cálculo, acumulação e exportação de métricas quantitativas. Não altera o estado da simulação.

**Interface proposta:**
* `registrar_ciclo(ciclo: int, vms: list[VM], host_livre: float)`
* `metricas_ciclo()` → dict
* `metricas_globais()` → dict (médias, totais, taxas)
* `exportar_csv(caminho)` / `exportar_relatorio_texto(caminho)`

### 3.6 `main.py`
**Responsabilidade:** ponto de entrada por terminal (CLI). Argumentos: qual cenário executar, quantos ciclos, arquivo de saída. Imprime resumo no terminal e gera arquivos em `results/`.

**Interface proposta:** `python main.py --cenario scenarios/basic.json --saida results/`

---

## 4. Estrutura de diretórios proposta

```
ballooning-virt-sim/
├── .gitignore              (mantido, não alterar)
├── README.md               (visão geral do projeto)
├── docs/
│   ├── architecture.md     (este documento)
│   ├── memory_model.md     (modelo de memória, invariantes, fórmulas)
│   └── algorithm.md        (pseudocódigo e regras)
├── scenarios/              (definições de cenários — dados JSON, não código Python)
│   ├── README.md
│   ├── basic.json          (cenário A: básico)
│   ├── dynamic.json        (cenário B: dinâmico)
│   └── overload.json       (cenário C: sobrecarga)
├── tests/                  (testes unitários — código Python, etapa futura)
│   └── README.md
├── results/                (saídas da simulação: CSV, logs, relatórios)
│   └── README.md
└── src/ ou raiz/           (código Python da etapa de implementação)
    ├── virtual_machine.py
    ├── balloon_driver.py
    ├── hypervisor.py
    ├── simulator.py
    ├── metrics.py
    └── main.py
```

> Nenhum arquivo `.py` será criado nesta etapa (conforme restrição). Os arquivos em `scenarios/` são **dados de configuração** (JSON), não código executável.

### 4.1 Interfaces entre módulos (fluxo de dados)

```
main.py
  └── carrega scenario JSON
      └── simulator.iniciar(cenario)
            └── para cada ciclo:
                  hypervisor.executar_ciclo(demandas_do_ciclo)
                        ├─ balloon_driver.inflar(vm, delta)   → altera VM.B, VM.L
                        └─ balloon_driver.deflar(vm, delta)   → altera VM.B, VM.L
                  metrics.registrar_ciclo(...)
            └── resultados → results/ (CSV/texto)
```

---

## 5. Diagramas de sequência (Mermaid)

### 5.1 Um ciclo de ballooning

```mermaid
sequenceDiagram
    participant SIM as simulator.py
    participant HYP as hypervisor.py
    participant BD as balloon_driver.py
    participant VM as virtual_machine.py
    participant MET as metrics.py

    SIM->>HYP: executar_ciclo(demandas)
    HYP->>HYP: identificar doadoras (S_i > 0)
    HYP->>HYP: identificar necessitadas (Nec_i > 0)
    loop enquanto houver déficit e superávit
        HYP->>BD: inflar(doadora, delta)
        BD->>VM: B -= delta; L += delta
        VM-->>BD: estado atualizado
        HYP->>HYP: redistribuir H para necessitada (B += delta; H -= delta)
    end
    HYP->>BD: deflar(vm, delta)  (quando apropriado)
    BD->>VM: B += delta; L -= delta
    HYP-->>SIM: ciclo concluído
    SIM->>MET: registrar_ciclo(...)
    MET-->>SIM: métricas do ciclo
```

---

## 6. Restrições de arquitetura

* Sem dependências externas (apenas biblioteca padrão do Python).
* Sem acesso a `/dev/mem`, módulos de kernel ou privilégios de root.
* Graus de liberdade para os dois integrantes: cada módulo pode ser implementado e testado independentemente com stubs dos demais.

---

## 7. Ambiguidades a resolver antes da implementação

1. **Critério de desempate entre múltiplas doadoras e múltiplas necessitadas:** o pseudocódigo (`docs/algorithm.md`) adota "maior superávit primeiro" e "maior déficit primeiro". Pode-se optar por alocação proporcional; a decisão afeta métricas mas não a corretude.
2. **Unidade de granularidade:** GB com valores decimais é aceitável para simulação, mas páginas reais são em KB/GB inteiros. Definir se o simulador trabalha com frações de GB (contínuo) ou quantiza em páginas.
3. **Política de deflação:** quando exatamente desinflar (apenas quando a VM doadora volta a ter demanda, ou também reequilíbrio periódico quando `H > 0`?). Afeta o número de operações e métricas.

> Regras já decididas e, portanto, removidas desta lista de ambiguidades:
> * Mínimo de backing por VM: definido como `min_memory_gb` (`m_i`) por VM, parte integrante do modelo (`docs/memory_model.md`, seção 9).
> * Demanda acima do configurado (`D_i > C_i`): não é resolvida pelo ballooning; é não atendível por definição de configuração (`docs/memory_model.md`, seções 4.1 e 8, item 1).