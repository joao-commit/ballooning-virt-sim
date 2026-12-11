# Pasta `scenarios/`

Contém as **definições de cenário** da simulação, em formato JSON. São **dados de configuração**, não código Python executável. Cada arquivo é consumido diretamente por `src/simulator.py` (`Simulator.__init__`).

## Contrato do arquivo JSON

Cada cenário segue o esquema abaixo (todos os campos de nível superior são obrigatórios, exceto `expected_results`, que é opcional e ignorado pelo simulador):

```json
{
  "name": "<string>",
  "description": "<string>",
  "cycles": <int>,
  "host": {
    "total_ram_gb": <float>,
    "host_reservation_gb": <float>
  },
  "vms": [
    {
      "id": "<string>",
      "name": "<string>",
      "configured_memory_gb": <float>,
      "min_memory_gb": <float>,
      "initial_backed_gb": <float>
    }
  ],
  "demand_schedule": {
    "<vm.id>": [<float>, <float>, ...]  // uma entrada por ciclo, tamanho = cycles
  },
  "expected_results": { ... }  // opcional; ignorado pelo simulador
}
```

### Campos

| Campo | Tipo | Descrição |
|---|---|---|
| `name` | string | Identificador curto do cenário (ex.: `basic`, `dynamic`, `overload`). |
| `description` | string | Descrição livre do cenário. |
| `cycles` | int | Número total de ciclos da simulação. |
| `host.total_ram_gb` | float | RAM física total do host em GB. |
| `host.host_reservation_gb` | float | Reserva obrigatória do host, nunca alocada a VMs. |
| `vms[].id` | string | Identificador único da VM (usado como chave em `demand_schedule`). |
| `vms[].name` | string | Nome legível da VM. |
| `vms[].configured_memory_gb` | float | Memória configurada (`C_i`), teto de backing da VM. |
| `vms[].min_memory_gb` | float | Mínimo operacional de backing (`m_i`); `0 <= m_i <= configured_memory_gb`. Decisão formal do prompt MOD-01: faz parte do modelo. |
| `vms[].initial_backed_gb` | float | Backing inicial (`B_i` no ciclo 0); deve respeitar `min_memory_gb <= initial_backed_gb <= configured_memory_gb`. |
| `demand_schedule[<vm.id>]` | lista de float | Demanda da VM em cada ciclo. O índice usado é `ciclo - 1` (ciclos começam em 1). O tamanho da lista deve ser igual a `cycles`. |
| `expected_results` | objeto | Resultado esperado documentado (métricas, operações, observações). Ignorado pelo simulador; serve apenas como referência de teste. |

### Regras de consistência

* `soma(initial_backed_gb de todas as VMs) <= total_ram_gb - host_reservation_gb` (BACKING_MAX).
* Para cada VM: `min_memory_gb <= initial_backed_gb <= configured_memory_gb`.
* Para cada VM em `vms`: deve existir uma entrada em `demand_schedule` com exatamente `cycles` elementos.
* IDs de VM devem ser únicos dentro do cenário.

### Cenários

* `basic.json` — Cenário A (básico): uma VM necessita de mais memória física; outra possui capacidade subutilizada. Host sem memória livre inicialmente (`H = 0`).
* `dynamic.json` — Cenário B (dinâmico): demanda muda entre 3 ciclos, exigindo inflação e deflação do balão (VM2 doa em 1, VM1 doa e VM2 desinfla em 2, VM2 doa novamente em 3).
* `overload.json` — Cenário C (sobrecarga): demanda total excede a capacidade física disponível (14 GB de backing), demonstrando as limitações do ballooning.

Nenhum arquivo `.py` deve ser colocado nesta pasta nesta etapa de modelagem.
