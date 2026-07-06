"""
Script de Comparação entre as Duas Abordagens
Disciplina: Sistemas Operacionais

Compara resultados da biblioteca psutil (facade Python sobre APIs
do kernel) com chamadas diretas ao sistema (sysctl, vm_stat, top,
ps, Mach API via ctypes).

O objetivo é demonstrar:
  1. Que ambas as abordagens acessam as mesmas fontes de dados
     no kernel — a diferença é o nível de abstração.
  2. Pequenas discrepâncias devido a tempos de amostragem
     ligeiramente diferentes (os dois métodos não coletam
     os dados exatamente no mesmo instante).
  3. Como o psutil abstrai a complexidade de interfaces de
     sistema diferentes (Linux, macOS, Windows) atrás de uma
     API uniforme.
"""

import time
from tabulate import tabulate
from rich.console import Console
from rich.table import Table
from rich import box
from rich.panel import Panel

from cpu_monitor import get_cpu_info as get_cpu_psutil
from mem_monitor import get_memory_info as get_mem_psutil
from process_monitor import get_process_list as get_proc_psutil

from cpu_monitor_direct import get_cpu_info_direct
from mem_monitor_direct import get_memory_info_direct
from process_monitor_direct import get_process_list_direct

from mem_monitor_direct import format_bytes

console = Console()


def comparar_memoria():
    """Compara métricas de memória entre psutil e chamadas diretas."""
    info_ps = get_mem_psutil()
    info_direct = get_memory_info_direct()

    table = Table(title="Comparação — Memória", box=box.ROUNDED)
    table.add_column("Métrica", style="cyan")
    table.add_column("psutil", style="green")
    table.add_column("sysctl + vm_stat", style="yellow")
    table.add_column("Diferença", style="magenta")

    metrics = [
        ("Total", "total"),
        ("Usada", "used"),
        ("Livre", "free"),
        ("Disponível", "available"),
        ("Swap Total", "swap_total"),
        ("Swap Usado", "swap_used"),
    ]

    for label, key in metrics:
        v1 = info_ps.get(key, 0)
        v2 = info_direct.get(key, 0)
        diff = abs(v1 - v2)
        table.add_row(
            label,
            format_bytes(v1),
            format_bytes(v2),
            format_bytes(diff),
        )

    # Percentuais
    table.add_row(
        "Uso %",
        f"{info_ps['percent']:.1f}%",
        f"{info_direct['percent']:.1f}%",
        f"{abs(info_ps['percent'] - info_direct['percent']):.1f}pp",
    )
    if info_ps["swap_total"] > 0:
        table.add_row(
            "Swap %",
            f"{info_ps['swap_percent']:.1f}%",
            f"{info_direct['swap_percent']:.1f}%",
            f"{abs(info_ps['swap_percent'] - info_direct['swap_percent']):.1f}pp",
        )

    return table


def comparar_cpu():
    """Compara métricas de CPU entre psutil e chamadas diretas."""
    info_ps = get_cpu_psutil()
    info_direct = get_cpu_info_direct()

    table = Table(title="Comparação — CPU", box=box.ROUNDED)
    table.add_column("Métrica", style="cyan")
    table.add_column("psutil", style="green")
    table.add_column("top + Mach API", style="yellow")

    table.add_row("Uso total", f"{info_ps['percent']:.1f}%  vs  "
                               f"{info_direct['percent']:.1f}%")
    table.add_row("Núcleos físicos",
                  str(info_ps["physical_cores"]), str(info_direct["physical_cores"]))
    table.add_row("Núcleos lógicos",
                  str(info_ps["logical_cores"]), str(info_direct["logical_cores"]))

    # Tabela por núcleo (usando tabulate para evitar nested rich tables)
    per_core_ps = info_ps.get("per_core", [])
    per_core_dir = info_direct.get("per_core", [])
    max_cores = max(len(per_core_ps), len(per_core_dir))
    inner_data = []
    for i in range(max_cores):
        v1 = per_core_ps[i] if i < len(per_core_ps) else 0
        v2 = per_core_dir[i] if i < len(per_core_dir) else 0
        diff = abs(v1 - v2)
        inner_data.append([f"CPU {i}", f"{v1:.1f}%", f"{v2:.1f}%",
                           f"{diff:.1f}pp"])
    inner_str = tabulate(inner_data, headers=["Núcleo", "psutil",
                                              "Mach API", "Diferença"],
                         tablefmt="simple")
    table.add_row("Por núcleo", inner_str)

    return table


def comparar_processos():
    """Compara listagem de processos entre psutil e chamadas diretas."""
    procs_ps = get_proc_psutil()
    procs_direct = get_process_list_direct()

    # Cria dicionários indexados por PID
    dict_ps = {p["pid"]: p for p in procs_ps}
    dict_dir = {p["pid"]: p for p in procs_direct}

    pids_comuns = set(dict_ps.keys()) & set(dict_dir.keys())
    pids_somente_ps = set(dict_ps.keys()) - set(dict_dir.keys())
    pids_somente_dir = set(dict_dir.keys()) - set(dict_ps.keys())

    table = Table(title="Comparação — Processos", box=box.ROUNDED)
    table.add_column("Métrica", style="cyan")
    table.add_column("psutil", style="green")
    table.add_column("ps axo ...", style="yellow")
    table.add_column("Observação", style="magenta")

    table.add_row(
        "Total processos",
        str(len(procs_ps)),
        str(len(procs_direct)),
        "Diferença pode ocorrer por race condition e permissões"
    )
    table.add_row(
        "PIDs em comum",
        str(len(pids_comuns)),
        str(len(pids_comuns)),
        "Presentes em ambas listagens"
    )
    if pids_somente_ps:
        table.add_row(
            "PIDs só no psutil",
            str(len(pids_somente_ps)),
            "0",
            f"Ex: {list(pids_somente_ps)[:3]}... "
            "(terminaram ou sem acesso)"
        )
    if pids_somente_dir:
        table.add_row(
            "PIDs só no ps",
            "0",
            str(len(pids_somente_dir)),
            f"Ex: {list(pids_somente_dir)[:3]}..."
        )

    # Compara CPU% e MEM% para os 5 processos que mais consomem
    if pids_comuns:
        top_pids = sorted(
            pids_comuns,
            key=lambda pid: dict_ps[pid]["cpu_percent"],
            reverse=True,
        )[:5]

        inner_data = []
        for pid in top_pids:
            p_ps = dict_ps[pid]
            p_dir = dict_dir[pid]
            inner_data.append([
                str(pid),
                p_ps["name"][:15],
                f"{p_ps['cpu_percent']:.1f}",
                f"{p_dir['cpu_percent']:.1f}",
                f"{p_ps['memory_percent']:.1f}",
                f"{p_dir['memory_percent']:.1f}",
            ])
        inner_str = tabulate(
            inner_data,
            headers=["PID", "Nome", "CPU psutil", "CPU ps",
                     "MEM psutil", "MEM ps"],
            tablefmt="simple",
        )
        table.add_row("Top 5 processos (CPU)", inner_str)

    return table


def main():
    console.print()
    console.print(Panel.fit(
        "[bold]Comparação: psutil vs Chamadas Diretas ao Sistema[/bold]\n"
        "Coletando dados de ambas abordagens...",
        border_style="cyan",
    ))
    console.print()

    # Coleta sequencial (mínimo intervalo entre as duas chamadas)
    console.print("[yellow]Coletando dados de memória...[/yellow]")
    table_mem = comparar_memoria()
    console.print(table_mem)

    console.print()
    console.print("[yellow]Coletando dados de CPU...[/yellow]")
    table_cpu = comparar_cpu()
    console.print(table_cpu)

    console.print()
    console.print("[yellow]Coletando dados de processos...[/yellow]")
    table_proc = comparar_processos()
    console.print(table_proc)

    # ── Análise final ──
    console.print()
    console.print(Panel.fit(
        "[bold cyan]Análise das Diferenças[/bold cyan]\n\n"

        "1. [green]Memória:[/green] Valores muito próximos. Pequenas diferenças\n"
        "   ocorrem porque vm_stat amostra contadores de página em um instante\n"
        "   ligeiramente diferente do psutil. O cálculo de 'disponível' pode\n"
        "   variar conforme a interpretação de quais páginas são reclaimáveis.\n\n"

        "2. [green]CPU:[/green] A maior fonte de diferença é o TEMPO DE AQUISIÇÃO.\n"
        "   psutil usa cpu_percent(interval=0) que retorna o último valor amostrado.\n"
        "   A versão direta com top -l 2 faz duas amostras com ~1s entre elas.\n"
        "   A Mach API também faz uma pausa de 1s entre ticks. Em um sistema\n"
        "   ocioso ou estável, os valores convergem.\n\n"

        "3. [green]Processos:[/green] Leves diferenças na contagem são esperadas:\n"
        "   - psutil itera sobre /proc ou proc_iter() e pode capturar processos\n"
        "     que 'ps' perde (e vice-versa) devido a race conditions.\n"
        "   - psutil trata AccessDenied filtrando, enquanto ps mostra '?'\n"
        "   - O %CPU do psutil e do ps usam janelas de tempo diferentes:\n"
        "     psutil calcula desde a última chamada, ps calcula sobre o\n"
        "     tempo de vida do processo ou uma janela móvel.\n\n"

        "4. [green]Conclusão Pedagógica:[/green]\n"
        "   - psutil é uma biblioteca que CONSOLIDA chamadas de sistema\n"
        "     específicas de cada plataforma em uma API Python uniforme.\n"
        "   - Internamente, psutil chama: sysctl, proc_pidinfo, host_statistics,\n"
        "     host_processor_info, etc. — as mesmas coisas que fizemos 'na mão'.\n"
        "   - A versão direta revela a complexidade que psutil esconde:\n"
        "     parsing de saída de texto, chamadas ctypes, diferenças entre SOs.\n"
        "   - Para um engenheiro de SO: entender as chamadas diretas é essencial;\n"
        "     para um desenvolvedor de aplicações: psutil é mais produtivo.",
        border_style="cyan",
    ))


if __name__ == "__main__":
    main()
