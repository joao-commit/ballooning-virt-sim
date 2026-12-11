# Pasta `scenarios/`

Contém as **definições de cenário** da simulação, em formato JSON. São **dados de configuração**, não código Python executável.

Cada cenário define:
* Parâmetros do host (RAM total, reserva do host).
* VMs: memória configurada, memória respaldada inicial e demanda por ciclo.
* Sequência de ciclos com demandas que mudam ao longo do tempo (cenário dinâmico).

Cenários canônicos (as definições e os `resultado_esperado` são normativos e devem coincidir com `docs/memory_model.md` e `docs/algorithm.md`):

* `basic.json` — Cenário A (básico): uma VM necessita de mais memória física; outra possui capacidade subutilizada. Esperado: 1 inflação, 0 deflações, `H = 0`, sem demanda não atendida.
* `dynamic.json` — Cenário B (dinâmico): a demanda muda entre ciclos, exigindo inflação, alocação e deflação. Esperado: 3 inflações, 1 deflação, `H = 0` ao final, sem demanda não atendida; o JSON detalha o estado esperado de cada ciclo.
* `overload.json` — Cenário C (sobrecarga): a demanda total excede a capacidade física disponível (14 GB de backing), demonstrando as limitações do ballooning. Esperado: 0 operações, 4 GB não atendidos (2 GB acima do configurado em VM3 + 2 GB por limitação física em VM1).

Nenhum arquivo `.py` deve ser colocado nesta pasta nesta etapa de modelagem. As regras de arredondamento não se aplicam aos cenários canônicos, que usam valores inteiros em GB.