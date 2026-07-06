"""
Módulo de Monitoramento de Memória — Chamadas Diretas ao Sistema
Disciplina: Sistemas Operacionais

Abordagem: em vez da biblioteca psutil, usamos comandos do sistema
que leem as estruturas internas do kernel:

  - sysctl:  chamada de sistema que acessa a MIB (Management
             Information Base) do kernel, expondo valores como
             hw.memsize (total de RAM física)
  - vm_stat: utilitário que faz chamada Mach host_statistics()
             para ler a tabela de páginas do gerenciador de
             memória virtual do kernel

Assim como o psutil lê /proc/... no Linux ou chama estas mesmas
APIs no macOS, aqui fazemos o "caminho mais baixo" possível sem
usar bibliotecas de terceiros.
"""

import subprocess
import re


def _run_cmd(cmd):
    """Executa um comando e retorna stdout como string."""
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=5
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Comando {' '.join(cmd)} falhou: {result.stderr.strip()}"
            )
        return result.stdout
    except FileNotFoundError as e:
        raise RuntimeError(f"Comando não encontrado: {e}")
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Comando {' '.join(cmd)} excedeu timeout")


def _parse_vm_stat():
    """
    Parseia a saída do utilitário 'vm_stat'.

    vm_stat lê as estatísticas de memória virtual do kernel
    através da chamada Mach host_statistics() com o flavor
    HOST_VM_INFO. O kernel retorna uma estrutura vm_statistics_data_t
    contendo contadores de páginas em cada estado.

    Estados das páginas no macOS:
      - free:     páginas completamente livres
      - active:   páginas mapeadas por processos e acessadas recentemente
      - inactive: páginas que foram usadas mas não estão mais ativas;
                  podem ser reclamadas se necessário (similar ao page cache)
      - wired:    páginas pinadas na RAM (nunca podem ser paginadas para swap),
                  usadas pelo kernel, drivers, etc.
      - speculative: páginas recém-alocadas que ainda podem se tornar ativas
      - purgeable:  páginas que podem ser descartadas sob pressão de memória
      - compressed: páginas comprimidas no memory compressor (macOS 10.9+)
    """
    stdout = _run_cmd(["vm_stat"])
    stats = {}

    # Extrai page size da primeira linha
    # "Mach Virtual Memory Statistics: (page size of 16384 bytes)"
    m = re.search(r"page size of (\d+)", stdout)
    if m:
        stats["page_size"] = int(m.group(1))
    else:
        raise RuntimeError("Não foi possível identificar page size no vm_stat")

    # Parseia as linhas de "Pages X: valor."
    for line in stdout.strip().split("\n"):
        # Ex: "Pages free:                              168927."
        m = re.match(r"Pages\s+([a-zA-Z\s]+?):\s+(\d+)\.", line)
        if m:
            key = m.group(1).strip().lower().replace(" ", "_")
            stats[key] = int(m.group(2))

    return stats


def _parse_sysctl_memsize():
    """Obtém total de RAM física via sysctl hw.memsize."""
    stdout = _run_cmd(["sysctl", "hw.memsize"])
    # hw.memsize: 8589934592
    m = re.search(r"hw\.memsize:\s+(\d+)", stdout)
    if m:
        return int(m.group(1))
    raise RuntimeError("sysctl hw.memsize retornou formato inesperado")


def _parse_swapusage():
    """
    Obtém informações de swap via sysctl vm.swapusage.

    Formato (macOS com locale pt_BR usa vírgula como separador decimal):
      vm.swapusage: total = 3072,00M  used = 1379,00M  free = 1693,00M
    """
    stdout = _run_cmd(["sysctl", "vm.swapusage"])
    # Normaliza vírgula decimal para ponto
    stdout = stdout.replace(",", ".")
    m = re.search(
        r"total\s*=\s*([\d.]+)(\w)\s+"
        r"used\s*=\s*([\d.]+)(\w)\s+"
        r"free\s*=\s*([\d.]+)(\w)",
        stdout,
    )
    if not m:
        # Swap pode estar desativado
        return {"total": 0, "used": 0, "free": 0}

    def _to_bytes(val, unit):
        unit = unit.upper()
        if unit == "K":
            return int(float(val) * 1024)
        elif unit == "M":
            return int(float(val) * 1024 * 1024)
        elif unit == "G":
            return int(float(val) * 1024 * 1024 * 1024)
        return int(float(val))

    return {
        "total": _to_bytes(m.group(1), m.group(2)),
        "used": _to_bytes(m.group(3), m.group(4)),
        "free": _to_bytes(m.group(5), m.group(6)),
    }


def get_memory_info_direct():
    """
    Retorna informações de memória obtidas via sysctl e vm_stat.

    Cálculos:
      - total  = hw.memsize (sysctl)
      - used   = (active + wired + compressed) * page_size
      - free   = free_pages * page_size
      - available ≈ (free + inactive + purgeable + speculative) * page_size
        (similar ao conceito de "disponível" no Linux: inclui páginas
        que podem ser liberadas sob pressão)
    """
    total = _parse_sysctl_memsize()
    vm = _parse_vm_stat()
    swap = _parse_swapusage()
    ps = vm["page_size"]

    free_bytes = vm.get("free", 0) * ps
    active_bytes = vm.get("active", 0) * ps
    inactive_bytes = vm.get("inactive", 0) * ps
    wired_bytes = vm.get("wired_down", 0) * ps
    speculative_bytes = vm.get("speculative", 0) * ps
    purgeable_bytes = vm.get("purgeable", 0) * ps
    compressed_bytes = vm.get("pages_occupied_by_compressor", 0) * ps

    used_bytes = active_bytes + wired_bytes + compressed_bytes
    available_bytes = (free_bytes + inactive_bytes +
                       purgeable_bytes + speculative_bytes)

    percent = (used_bytes / total) * 100 if total > 0 else 0.0
    swap_percent = (
        (swap["used"] / swap["total"]) * 100 if swap["total"] > 0 else 0.0
    )

    return {
        "total": total,
        "available": available_bytes,
        "used": used_bytes,
        "free": free_bytes,
        "percent": percent,
        "swap_total": swap["total"],
        "swap_used": swap["used"],
        "swap_free": swap["free"],
        "swap_percent": swap_percent,
        "_raw_vm": vm,
    }


def format_bytes(n_bytes):
    """Converte bytes para unidade legível (KB, MB, GB)."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n_bytes < 1024:
            return f"{n_bytes:.1f} {unit}"
        n_bytes /= 1024
    return f"{n_bytes:.1f} PB"


def display_memory():
    """Exibe dados de memória formatados no terminal."""
    info = get_memory_info_direct()

    print("=" * 50)
    print("      MEMÓRIA (chamadas diretas: sysctl + vm_stat)")
    print("=" * 50)
    print(f"  Total:      {format_bytes(info['total'])}")
    print(f"  Usada:      {format_bytes(info['used'])}  "
          f"({info['percent']:.1f}%)")
    print(f"  Livre:      {format_bytes(info['free'])}")
    print(f"  Disponível: {format_bytes(info['available'])}")
    print()
    print("  -> Dados obtidos via sysctl hw.memsize e vm_stat")
    print("     (o vm_stat lê host_statistics() do kernel Mach)")
    print()

    print("--- SWAP (sysctl vm.swapusage) ---")
    if info["swap_total"] == 0:
        print("  Swap não configurado / desativado.")
    else:
        print(f"  Total:      {format_bytes(info['swap_total'])}")
        print(f"  Usada:      {format_bytes(info['swap_used'])}  "
              f"({info['swap_percent']:.1f}%)")
        print(f"  Livre:      {format_bytes(info['swap_free'])}")
    print("=" * 50)

    # Mostra dados brutos do vm_stat para análise
    print("\n[DEBUG] vm_stat raw:")
    for k, v in info["_raw_vm"].items():
        if k != "page_size":
            print(f"  {k}: {v} páginas ({format_bytes(v * info['_raw_vm']['page_size'])})")
    print()


if __name__ == "__main__":
    display_memory()
