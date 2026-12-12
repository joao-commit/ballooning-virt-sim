# Pasta `scenarios/`

Contém as **definições de cenário** da simulação, em formato JSON. São **dados de configuração**, não código Python executável.

Cada cenário define:
* Parâmetros do host (RAM total, reserva do host).
* VMs: memória configurada, memória mínima operacional e backing respaldado inicial.
* Cronograma de demanda por VM e ciclo.

## Cenários

* `basic.json` — Cenário básico: vm-1 necessita de mais memória física (déficit de 1 GB); vm-2 possui capacidade subutilizada (superávit recuperável de 4 GB). Rebalanceamento via inflação do balão de vm-2 e alocação de backing livre do host para vm-1, sem transferência direta de memória entre VMs. 3 ciclos, demanda constante de 10 GB/ciclo.
* `dynamic.json` — Cenário dinâmico: demanda flutua entre ciclos, exigindo inflação e deflação do balão. 6 ciclos, demanda total variando de 9 a 12 GB/ciclo (65 GB acumulados).
* `overload.json` — Cenário de sobrecarga: demanda total de 18 GB excede a capacidade física disponível para backing (14 GB). Mesmo com inflação completa de todas as doadoras possíveis, parte da demanda permanece não atendida. Demonstrando as limitações intrínsecas do memory ballooning. 5 ciclos repetidos (90 GB acumulados, 70 GB atendidos, 20 GB não atendidos em ambos os modos).

Nenhum arquivo `.py` deve ser colocado nesta pasta.

---
