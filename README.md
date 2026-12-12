# ballooning-virt-sim

Simulação de Memory Ballooning (Driver de Balão) para Rebalanceamento de Memória em Virtualização — Trabalho final da disciplina de Sistemas Operacionais.

## Status

**Etapa atual: modelagem (arquitetura e documentação). Nenhum código Python do simulador foi implementado ainda.** Esta etapa produz apenas a especificação técnica que será implementada na próxima etapa.

## Conteúdo desta etapa

* `docs/memory_model.md` — modelo de memória: memória configurada, respaldada (backing) e disponível para aplicações; invariantes; fórmulas; cenário base (16 GB RAM, 2 GB reserva, 3 VMs).
* `docs/architecture.md` — arquitetura modular (`virtual_machine.py`, `balloon_driver.py`, `hypervisor.py`, `simulator.py`, `metrics.py`, `main.py`), diagramas Mermaid e estrutura de diretórios.
* `docs/algorithm.md` — regras formais (inflação, deflação, recuperação, redistribuição, doadoras, necessitadas, limites) e pseudocódigo do algoritmo de gerenciamento, com rastreamento exemplificado do Cenário A.
* `scenarios/` — definições de cenário em JSON (dados, não código): básico, dinâmico e sobrecarga.
* `tests/` e `results/` — pastas planejadas para a etapa de implementação.

## Restrições desta etapa

* Sem implementação de código Python.
* Sem instalação de dependências.
* `.gitignore` mantido sem alterações.
* Unidade padrão: GB.
* Arquitetura simples e didática.

## Próxima etapa

Implementar os módulos Python listados em `docs/architecture.md` seguindo o pseudocódigo de `docs/algorithm.md` e o modelo de `docs/memory_model.md`, executar os três cenários de `scenarios/` e produzir métricas em `results/`.