"""
Módulo de Monitoramento de Memória
Disciplina: Sistemas Operacionais

Conceitos de SO abordados:
- Gerência de memória principal (RAM)
- Memória virtual e swapping
- Page cache e buffers
- Diferença entre memória livre e disponível
"""

import psutil


def get_memory_info():
    """
    Retorna informações detalhadas da memória RAM e Swap.

    Conceitos de SO:
    ------------------------------------------
    MEMÓRIA LIVRE (free):
      - Memória fisicamente não alocada no momento.
      - Está completamente desocupada e pronta para uso imediato.

    MEMÓRIA DISPONÍVEL (available):
      - Memória livre + memória ocupada por page cache / buffers
        que pode ser realocada sob demanda.
      - O kernel mantém páginas de arquivos mapeados em cache para
        acelerar acesso a disco. Quando um processo precisa de mais
        memória, o SO descarta / compacta essas páginas primeiro.
      - Por isso, available >= free na prática.
      - É a métrica mais útil para saber se o sistema está
        pressionado por memória.

    SWAP:
      - Área no disco usada como extensão da RAM.
      - Quando a RAM está cheia, o SO move páginas pouco usadas
        para o swap (paginação por demanda / swapping).
      - Swap alto + RAM cheia = sistema extremamente pressionado
        (thrashing: o SO gasta mais tempo trocando páginas do que
        executando processos).
    """

    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()

    info = {
        "total": mem.total,
        "available": mem.available,
        "used": mem.used,
        "free": mem.free,
        "percent": mem.percent,
        "swap_total": swap.total,
        "swap_used": swap.used,
        "swap_free": swap.free,
        "swap_percent": swap.percent,
    }
    return info


def format_bytes(n_bytes):
    """Converte bytes para unidade legível (KB, MB, GB)."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n_bytes < 1024:
            return f"{n_bytes:.1f} {unit}"
        n_bytes /= 1024
    return f"{n_bytes:.1f} PB"


def display_memory():
    """Exibe dados de memória formatados no terminal."""
    info = get_memory_info()

    # --- RAM ---
    print("=" * 50)
    print("          MEMÓRIA RAM")
    print("=" * 50)
    print(f"  Total:      {format_bytes(info['total'])}")
    print(f"  Usada:      {format_bytes(info['used'])}  "
          f"({info['percent']:.1f}%)")
    print(f"  Livre:      {format_bytes(info['free'])}")
    print(f"  Disponível: {format_bytes(info['available'])}")
    print()
    print("  -> Memória disponível > memória livre porque inclui")
    print("     page cache / buffers que podem ser liberados.")
    print()

    # --- SWAP ---
    print("--- SWAP (Memória Virtual em Disco) ---")
    if info["swap_total"] == 0:
        print("  Swap não configurado / desativado.")
    else:
        print(f"  Total:      {format_bytes(info['swap_total'])}")
        print(f"  Usada:      {format_bytes(info['swap_used'])}  "
              f"({info['swap_percent']:.1f}%)")
        print(f"  Livre:      {format_bytes(info['swap_free'])}")
    print("=" * 50)


if __name__ == "__main__":
    display_memory()
