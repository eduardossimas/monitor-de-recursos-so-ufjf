"""
Módulo de Monitoramento de CPU
Disciplina: Sistemas Operacionais

Conceitos de SO abordados:
- Escalonamento de CPU (CPU Scheduling)
- Fatias de tempo (time slices) e alternância de contexto
- Cálculo de uso de CPU pelo SO
- Núcleos físicos vs. lógicos (Hyper-Threading / SMT)
"""

import psutil
import os


def get_cpu_info():
    """
    Retorna informações de uso da CPU.

    Como o SO calcula o uso de CPU:
    ------------------------------------------
    O kernel mantém contadores de tempo que a CPU passou em cada
    estado (idle, user, system, iowait, etc.). O psutil lê estes
    contadores de /proc/stat (Linux) ou sysctl (macOS).

    O cálculo de USO PERCENTUAL é:

        %_uso = (1 - (idle_delta / total_delta)) * 100

    Onde:
      - idle_delta  = idle_atual - idle_anterior
      - total_delta = total_atual - total_anterior
      - total = user + system + idle + iowait + ...

    O psutil faz esta conta internamente quando chamamos
    cpu_percent(interval=0.1) — ele dorme 100ms, coleta os
    contadores novamente e calcula o delta.

    NOTA SOBRE "TEMPO REAL":
      Não é possível medir uso instantaneous da CPU. Toda medição
      envolve uma **amostragem ao longo de um intervalo**. Quanto
      menor o intervalo, mais "ruído" na medição.
    """

    # Percentual total (soma de todos os núcleos, normalizado 0-100)
    # interval=0 => retorna valor desde última chamada (não bloqueante)
    cpu_percent = psutil.cpu_percent(interval=0)

    # Percentual por núcleo individual
    cpu_per_core = psutil.cpu_percent(interval=0, percpu=True)

    # Contagem de núcleos
    # físicos: núcleos reais no hardware
    # lógicos: inclui Hyper-Threading / SMT
    #   Ex: um CPU com 4 núcleos físicos e HT ativado aparece como 8 lógicos
    logical_cores = os.cpu_count()
    physical_cores = psutil.cpu_count(logical=False)
    if physical_cores is None:
        physical_cores = "N/A"

    # Frequência atual da CPU (pode variar com scaling governors)
    freq = psutil.cpu_freq()
    freq_current = freq.current if freq else 0.0
    freq_max = freq.max if freq else 0.0

    info = {
        "percent": cpu_percent,
        "per_core": cpu_per_core,
        "logical_cores": logical_cores,
        "physical_cores": physical_cores,
        "freq_current": freq_current,
        "freq_max": freq_max,
    }
    return info


def display_cpu():
    """Exibe dados da CPU formatados no terminal."""
    info = get_cpu_info()

    print("=" * 50)
    print("             CPU")
    print("=" * 50)
    print(f"  Uso total:          {info['percent']:.1f}%")
    print(f"  Núcleos físicos:    {info['physical_cores']}")
    print(f"  Núcleos lógicos:    {info['logical_cores']}")
    print(f"  Frequência atual:   {info['freq_current']:.0f} MHz", end="")
    if info["freq_max"]:
        print(f"  (max: {info['freq_max']:.0f} MHz)")
    else:
        print()
    print()

    print("--- Uso por núcleo ---")
    for i, pct in enumerate(info["per_core"]):
        bar = "█" * int(pct // 5) + "░" * (20 - int(pct // 5))
        print(f"  CPU {i}: {pct:5.1f}%  {bar}")
    print()

    print("  -> O uso de CPU é calculado pelo SO medindo o tempo")
    print("     que a CPU passa em cada estado (idle, user, system)")
    print("     em um intervalo de amostragem.")
    print("  -> Núcleos lógicos > físicos indica Hyper-Threading/SMT")
    print("     ativo: cada núcleo físico executa 2 threads.")
    print("=" * 50)


if __name__ == "__main__":
    display_cpu()
