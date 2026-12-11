# ballooning-virt-sim

Simulação de Memory Ballooning (Driver de Balão) para Rebalanceamento de Memória em Virtualização — Trabalho final da disciplina de Sistemas Operacionais.

## Status

**Etapa atual: modelagem consolidada (documentação e cenários canônicos). Nenhum código Python do simulador foi implementado ainda.**

A branch `main` permanece como base estável de modelagem. Nesta etapa foram incorporadas apenas decisões de modelagem revisadas: modelo de memória, regras do algoritmo, arquitetura e cenários JSON canônicos. Código Python, testes e resultados experimentais não fazem parte da `main` nesta etapa.

## Conteúdo desta etapa

* `docs/memory_model.md` — modelo de memória: memória configurada (`C_i`), respaldada/backing (`B_i`), balão (`L_i`) e disponível para aplicações (`E_i = B_i`); invariantes; fórmulas; cenário base (16 GB RAM, 2 GB reserva, 3 VMs).
* `docs/architecture.md` — arquitetura modular (`virtual_machine.py`, `balloon_driver.py`, `hypervisor.py`, `simulator.py`, `metrics.py`, `main.py`), diagramas Mermaid e estrutura de diretórios.
* `docs/algorithm.md` — regras formais (inflação, deflação, recuperação, alocação, doadoras, necessitadas, limites), pseudocódigo determinístico e rastreamentos numéricos dos cenários básico e dinâmico.
* `scenarios/` — cenários canônicos em JSON (dados, não código): `basic.json`, `dynamic.json` e `overload.json`, com os resultados esperados de cada ciclo.
* `tests/` e `results/` — pastas planejadas para a etapa de implementação; contêm apenas READMEs nesta etapa.

## Decisões de modelagem consolidadas

* **Memória:** `B_i` é backing físico do host, não memória livre das aplicações. O balão `L_i` não tem backing físico; `E_i = B_i`. Vale sempre `B_i + L_i <= C_i`.
* **Contabilidade:** `H = BACKING_MAX - soma(B_i)` e `soma(B_i) + H = BACKING_MAX`; não há dupla contagem. Não existe transferência direta VM→VM: o fluxo é `VM doadora → H → VM necessitada`.
* **Operações:** inflação recupera backing para `H`; deflação devolve backing consumindo `H`; alocação direta usa `H` e respeita `C_i - B_i - L_i` (o balão ocupa parte da memória configurada).
* **Política:** atender demanda não atendida tem prioridade. A deflação só ocorre para a própria VM com `L_i > 0` e `D_i > B_i`, limitada por `H`; nunca é feita apenas para "limpar" o balão. Quando `B_i + L_i = C_i`, a deflação é o único caminho para aumentar `B_i`.
* **Determinismo:** doadoras por maior superávit recuperável, necessitadas por maior déficit atendível, empates pelo `id` crescente. O algoritmo recupera apenas o necessário para o déficit atendível remanescente.
* **Escopo numérico:** GB contínuo, sem quantização em páginas; backing mínimo fixado em 0 GB; demanda acima de `C_i` é reportada separadamente como não atendível por configuração.

## Restrições desta etapa

* Sem implementação de código Python.
* Sem instalação de dependências.
* `.gitignore` mantido sem alterações.
* Unidade padrão: GB.
* Arquitetura simples e didática.

## Próxima etapa

Implementar os módulos Python listados em `docs/architecture.md` seguindo o pseudocódigo de `docs/algorithm.md`, o modelo de `docs/memory_model.md` e os resultados esperados dos cenários canônicos de `scenarios/`; em seguida, produzir testes e métricas em `results/`.
