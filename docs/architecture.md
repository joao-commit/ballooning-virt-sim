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

**Atributos:** `id`, `C` (configurada), `B` (respaldada), `D` (demanda), `L` (balão).

**Interface proposta:**
* `VM(id, C, B_inicial, D_inicial)` — construtor; valida `0 <= B <= C` e `B + L <= C` (com `L=0` inicialmente).
* `atualizar_demanda(nova_D: float)`
* `inflar(delta: float)` — aplica `B -= delta; L += delta`; levanta exceção se violar pré-condição do modelo de memória.
* `deflar(delta: float)` — aplica `B += delta; L -= delta`; valida contra `H` (recebido como parâmetro) e `C`.
* `propriedades derivadas:` `disponivel_apps = B`, `demanda_nao_atendida = max(0, D-B)`, `superavit_recuperavel = max(0, B-D)`, `espaco_recebimento = max(0, C-B-L)`, `deficit_atendivel = max(0, min(D,C)-B)`.
* `esta_consistente()` — retorna booleano verificando todos os invariantes do `docs/memory_model.md`, inclusive `B + L <= C`.
* `B` e `L` são persistentes entre ciclos; o construtor apenas define o estado inicial com `L = 0`.

### 3.2 `balloon_driver.py`
**Responsabilidade:** encarna o driver de balão *dentro* de cada VM. Expõe apenas as operações primitivas `inflar` e `deflar`, com validação de pré-condições (memória não necessária à demanda; limite do balão). Não decide quem é doadora ou necessitada.

**Interface proposta:**
* `inflar(vm: VM, delta: float)` → bool (True se executado)
* `deflar(vm: VM, delta: float, host_livre: float)` → bool
* `superavit_recuperavel(vm: VM)` → float
* `espaco_recebimento(vm: VM)` → float (`max(0, C - B - L)`)

### 3.3 `hypervisor.py`
**Responsabilidade:** detém a política global de rebalanceamento. Identifica doadoras e necessitadas, ordena alocações, chama o driver de balão e controla o uso da memória física livre do host. Não sabe como as métricas são armazenadas (delega ao `metrics.py`).

**Interface proposta:**
* `Hipervisor(vms: list[VM], backing_max: float)`
* `memoria_livre_host()` → float
* `identificar_doadoras()` → list[VM] (ordenadas por superávit decrescente; empate por `id`)
* `identificar_necessitadas()` → list[VM] (ordenadas por déficit atendível decrescente; empate por `id`)
* `executar_ciclo(demandas: dict[id, float])` → None (executa as 7 etapas do algoritmo: atualizar demandas, calcular `H`, classificar, usar `H` existente, recuperar apenas o necessário, alocar/deflacionar e registrar métricas)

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
                        ├─ balloon_driver.inflar(vm, delta)   → altera VM.B, VM.L (recupera H)
                        ├─ hypervisor.alocar(vm, delta)        → altera VM.B, H (respeita C-B-L)
                        └─ balloon_driver.deflar(vm, delta)    → altera VM.B, VM.L (consome H)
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
    HYP->>HYP: identificar doadoras (S_i > 0) e necessitadas (Nec_i > 0)
    HYP->>HYP: ordenar por maior S_i / maior Nec_i (empate: id)
    HYP->>HYP: usar H existente para alocação direta (limite C-B-L)
    loop enquanto a_recuperar > 0 e houver doadora com superávit
        HYP->>BD: inflar(doadora, min(S_i, a_recuperar))
        BD->>VM: B -= delta; L += delta
        VM-->>BD: estado atualizado
    end
    HYP->>HYP: distribuir H por alocação direta (B += delta; H -= delta; limite C-B-L)
    opt deflação necessária (L_i > 0, D_i > B_i, H > 0)
        HYP->>BD: deflar(vm, delta)
        BD->>VM: B += delta; L -= delta
    end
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

## 7. Decisões de modelagem fixadas

Estas decisões são normativas e devem ser idênticas em `docs/memory_model.md`, `docs/algorithm.md` e nos cenários JSON:

1. **Granularidade:** GB contínuo; não há quantização em páginas nesta etapa. Os cenários canônicos usam inteiros em GB por simplicidade.
2. **Backing mínimo:** `0 GB`; não há parâmetro `min_backing_i`.
3. **Desempate:** maior superávit recuperável para doadoras, maior déficit atendível para necessitadas; empates pelo `id` crescente. Sem alocação proporcional ou round-robin.
4. **Política de deflação:** somente quando `L_i > 0`, `D_i > B_i` e `H > 0`; nunca para "limpar" balão de VM com demanda atendida. Se `B_i + L_i = C_i`, a deflação do próprio balão é o único caminho para aumentar `B_i`, e o algoritmo pode inflar uma doadora para criar o `H` necessário.
5. **Limite de alocação direta:** `Esp_i = max(0, C_i - B_i - L_i)`, pois o balão ocupa parte da memória configurada.
6. **Demanda acima do configurado:** `D_i > C_i` não é atendível acima de `C_i`; o excedente é reportado separadamente do não atendimento por limitação física.
7. **Persistência:** `B_i` e `L_i` persistem entre ciclos; não há transferência direta VM→VM, apenas `VM doadora → H → VM necessitada`.

**Fora do escopo desta etapa:** código Python, testes, resultados experimentais, paginação/fragmentação, swap do guest, reconfiguração de `C_i` e backing mínimo.