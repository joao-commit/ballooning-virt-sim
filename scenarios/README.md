# Pasta `scenarios/`

Contém as **definições de cenário** da simulação, em formato JSON. São **dados de configuração**, não código Python executável.

Cada cenário define:
* Parâmetros do host (RAM total, reserva do host).
* VMs: memória configurada, memória respaldada inicial e demanda por ciclo.
* Sequência de ciclos com demandas que mudam ao longo do tempo (cenário dinâmico).

Cenários planejados (documentados em `docs/algorithm.md` e `docs/memory_model.md`):

* `basic.json` — Cenário A (básico): uma VM necessita de mais memória física; outra possui capacidade subutilizada.
* `dynamic.json` — Cenário B (dinâmico): demanda muda entre ciclos, exigindo inflação e deflação do balão.
* `overload.json` — Cenário C (sobrecarga): demanda total excede a capacidade física disponível (14 GB de backing), demonstrando as limitações do ballooning.

Nenhum arquivo `.py` deve ser colocado nesta pasta nesta etapa de modelagem.