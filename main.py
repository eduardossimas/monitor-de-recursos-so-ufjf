"""
Monitor de Recursos do Sistema - Ponto de Entrada Principal
Disciplina: Sistemas Operacionais

Usa a biblioteca 'rich' para exibir dados formatados em tempo real
no terminal, atualizando a cada N segundos.

Conceitos de SO aplicados:
  - CPU: escalonamento, time slices, medição de uso por amostragem
  - Memória: gerência de memória, page cache, swapping
  - Processos: PCB, estados (running/sleeping/zombie), escalonamento
"""

import time
import signal
import sys
from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.live import Live
from rich.text import Text
from rich import box

from cpu_monitor import get_cpu_info
from mem_monitor import get_memory_info, format_bytes
from process_monitor import get_process_list, STATE_DESCRIPTION

console = Console()


def build_cpu_panel():
    """Painel com informações de CPU."""
    info = get_cpu_info()
    table = Table(show_header=False, box=box.SIMPLE, padding=(0, 1))
    table.add_column("Métrica", style="cyan")
    table.add_column("Valor", style="green")

    table.add_row("Uso total", f"{info['percent']:.1f}%")
    table.add_row("Núcleos físicos", str(info["physical_cores"]))
    table.add_row("Núcleos lógicos", str(info["logical_cores"]))
    table.add_row("Frequência", f"{info['freq_current']:.0f} MHz")

    # Barras por core
    core_text = Text()
    for i, pct in enumerate(info["per_core"]):
        bar = "█" * int(pct // 5) + "░" * (20 - int(pct // 5))
        core_text.append(f"\n  CPU{i}: {bar} {pct:.1f}%",
                         style="bold" if pct > 50 else "default")
    table.add_row("Por núcleo", core_text)

    return Panel(table, title="[bold]CPU[/bold]",
                 border_style="blue")


def build_memory_panel():
    """Painel com informações de memória RAM e Swap."""
    info = get_memory_info()
    table = Table(show_header=False, box=box.SIMPLE, padding=(0, 1))
    table.add_column("Métrica", style="cyan")
    table.add_column("Valor", style="green")

    # RAM
    table.add_row("RAM Total", format_bytes(info["total"]))
    table.add_row("RAM Usada", f"{format_bytes(info['used'])} "
                  f"({info['percent']:.1f}%)")
    table.add_row("RAM Livre", format_bytes(info["free"]))
    table.add_row("RAM Disponível", format_bytes(info["available"]))

    # Swap
    if info["swap_total"] > 0:
        table.add_row("Swap Total", format_bytes(info["swap_total"]))
        table.add_row("Swap Usado", f"{format_bytes(info['swap_used'])} "
                      f"({info['swap_percent']:.1f}%)")

    return Panel(table, title="[bold]Memória[/bold]",
                 border_style="yellow")


def build_process_table(top_n=20):
    """Tabela com processos ativos ordenados por CPU."""
    processos = get_process_list()

    table = Table(box=box.SIMPLE, padding=(0, 1))
    table.add_column("PID", style="cyan", justify="right")
    table.add_column("Nome", style="white")
    table.add_column("Estado", style="magenta")
    table.add_column("CPU%", justify="right", style="green")
    table.add_column("MEM%", justify="right", style="green")

    count = 0
    for p in processos:
        if count >= top_n:
            break
        estilo_estado = "red" if p["status"] == "zombie" else "magenta"
        estado = STATE_DESCRIPTION.get(p["status"], p["status"])
        table.add_row(
            str(p["pid"]),
            p["name"][:20],
            Text(estado, style=estilo_estado),
            f"{p['cpu_percent']:.1f}",
            f"{p['memory_percent']:.1f}",
        )
        count += 1

    # Nota sobre zumbis
    tem_zumbi = any(p["status"] == "zombie" for p in processos)
    footer = ""
    if tem_zumbi:
        footer += "\n⚠ Processo(s) zumbi detectado(s)!"

    processos_note = Text(f"\nTotal de processos lidos: {len(processos)}"
                          f"{footer}", style="dim")
    table.caption = processos_note  # type: ignore

    return Panel(table, title="[bold]Processos[/bold] (top por CPU)",
                 border_style="green")


def build_layout():
    """Monta o layout completo do dashboard."""
    layout = Layout()
    layout.split_column(
        Layout(name="top", size=12),
        Layout(name="bottom"),
    )
    layout["top"].split_row(
        Layout(name="cpu"),
        Layout(name="memory"),
    )
    layout["cpu"].update(build_cpu_panel())
    layout["memory"].update(build_memory_panel())
    layout["bottom"].update(build_process_table())
    return layout


def handle_resize(signum, frame):
    """Ignora redimensionamento de terminal silenciosamente."""
    pass


def main():
    """
    Loop principal do monitor.

    A atualização usa um intervalo de amostragem (REFRESH_SECONDS)
    que determina a cada quantos segundos os dados são coletados
    e exibidos novamente.
    """
    REFRESH_SECONDS = 2

    signal.signal(signal.SIGWINCH, handle_resize)

    try:
        with Live(build_layout(), refresh_per_second=1 / REFRESH_SECONDS,
                  screen=True) as live:
            while True:
                live.update(build_layout())
                time.sleep(REFRESH_SECONDS)
    except KeyboardInterrupt:
        console.print("\n[bold green]Monitor encerrado.[/bold green]")
        sys.exit(0)


if __name__ == "__main__":
    main()
