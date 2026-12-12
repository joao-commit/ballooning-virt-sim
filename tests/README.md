# Pasta `tests/`

Contém a **suíte automatizada de testes** do simulador, executada com `pytest`:

```bash
source .venv/bin/activate
python -m pytest tests/ -v
```

## Arquivos

* `test_basic.py` — 48 testes unitários: criação e limites de VM, inflação/deflação do balão, impossibilidade de desinflar memória não cedida, alocação de backing pelo hipervisor, restrição física do host, invariante `B + L <= C`, comportamento dos três cenários nos dois modos e lógica de recuperação (memória livre primeiro, inflação apenas para o restante).
* `test_experiments.py` — 12 testes de integração dos experimentos e do `summary.json`: `demand_total_gb` nunca nulo; agregados do summary correspondem às somas dos CSVs; sinais dos deltas seguem a convenção documentada (`demand_unmet_reduction_gb = baseline − ballooning`, `service_rate_delta_pp = ballooning − baseline`, demais diffs = `ballooning − baseline`); estoque atual do balão separado dos volumes acumulados.

Total: 60 testes passando.

---
