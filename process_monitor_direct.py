"""
Módulo de Monitoramento de Processos — Chamadas Diretas ao Sistema
Disciplina: Sistemas Operacionais

Abordagem: em vez de psutil, usamos o comando 'ps' (process status)
que lê a tabela de processos do kernel através das syscalls
proc_listpidspath() / proc_pidinfo() (libproc) ou do sysctl
kern.proc (dependendo do sistema).

No macOS, 'ps' usa internamente:
  - sysctl(KERN_PROC_ALL) para listar PIDs
  - sysctl(KERN_PROC_PID) para obter o kinfo_proc de cada processo
  - libproc: proc_pidinfo() para uso de CPU e memória

A saída de 'ps axo pid,comm,state,%cpu,%mem' contém:

  PID   COMM              STATE  %CPU  %MEM
  319   logd              S      0.0   0.1
  348   mds               S      0.0   0.2

Estados (campo STATE) no BSD/macOS:
  R (running)    - executando ou pronto na fila do escalonador
  S (sleeping)   - esperando evento (I/O, timer, etc.)
  D (disk)       - I/O ininterrupto (disk sleep)
  Z (zombie)     - terminou, pai não chamou wait()
  T (stopped)    - parado por sinal (SIGSTOP)
  I (idle)       - thread de kernel idle
"""

import subprocess
import re


ESTADOS_PS = {
    "R": "running",
    "S": "sleeping",
    "D": "disk-sleep",
    "Z": "zombie",
    "T": "stopped",
    "I": "idle",
    "W": "waiting",
    "": "unknown",
}


def get_process_list_direct():
    """
    Lista processos usando 'ps axo pid,comm,state,%cpu,%mem'.

    Campos:
      - PID:  ID do processo na tabela de processos do kernel
      - COMM: nome do executável (truncado em geral)
      - STATE: estado atual (R/S/D/Z/T/I)
      - %CPU:  uso de CPU recente (calculado pelo kernel baseado
               no tempo de CPU consumido / tempo real decorrido)
      - %MEM:  fração da RAM física ocupada pelo processo
               (RSS / total RAM * 100)

    Tratamento de erros:
      - Processos podem terminar entre a listagem e a leitura
        (race condition). Ignoramos linhas mal formatadas.
      - Acesso negado a processos de outros usuários aparece
        como "?" no estado ou valor negativo.
    """
    try:
        result = subprocess.run(
            ["ps", "axo", "pid,comm,state,%cpu,%mem"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"ps falhou: {result.stderr.strip()}"
            )
        stdout = result.stdout
    except FileNotFoundError:
        raise RuntimeError("Comando 'ps' não encontrado no sistema")
    except subprocess.TimeoutExpired:
        raise RuntimeError("ps excedeu timeout")

    processos = []
    lines = stdout.strip().split("\n")

    for line in lines[1:]:  # Pula cabeçalho
        # Formato: "    1 /sbin/launchd    Ss     0,0  0,2"
        parts = line.strip().split()
        if len(parts) < 5:
            continue

        try:
            pid = int(parts[0])
        except (ValueError, IndexError):
            continue

        # Nome: tudo entre PID (parts[0]) e estado (parts[-3])
        name_parts = parts[1:-3]
        name = " ".join(name_parts) if name_parts else "?"

        state_raw = parts[-3]
        cpu_str = parts[-2].replace(",", ".")
        mem_str = parts[-1].replace(",", ".")

        estado = ESTADOS_PS.get(state_raw[0], state_raw)
        cpu_pct = _parse_float(cpu_str)
        mem_pct = _parse_float(mem_str)

        processos.append({
            "pid": pid,
            "name": name if name else "?",
            "status": estado,
            "cpu_percent": cpu_pct,
            "memory_percent": mem_pct,
        })

    processos.sort(key=lambda p: p["cpu_percent"], reverse=True)
    return processos


def _parse_float(val):
    """Converte string para float, tratando valores inválidos."""
    try:
        f = float(val)
        return max(0.0, f)
    except (ValueError, TypeError):
        return 0.0


def display_processes(top_n=15):
    """Exibe lista de processos ativos no terminal."""
    processos = get_process_list_direct()

    print("=" * 90)
    print("    PROCESSOS ATIVOS (chamada direta: ps axo ...)")
    print("=" * 90)
    print(f"{'PID':<7} {'NOME':<20} {'ESTADO':<20} "
          f"{'CPU%':<8} {'MEM%':<8}")
    print("-" * 90)

    count = 0
    for p in processos:
        if count >= top_n:
            break

        status_display = p["status"]
        if p["status"] == "zombie":
            status_display = f"⚠ ZOMBIE: {p['status']}"

        print(f"{p['pid']:<7} {p['name'][:19]:<20} {status_display:<20} "
              f"{p['cpu_percent']:<8.1f} {p['memory_percent']:<8.1f}")
        count += 1

    if len(processos) > top_n:
        print(f"  ... e mais {len(processos) - top_n} processos")
    print()

    zombies = [p for p in processos if p["status"] == "zombie"]
    if zombies:
        print("  ⚠ Processos ZUMBI detectados!")
        print("     O processo filho terminou mas o pai não chamou wait()")
        print("     O kernel mantém entrada na tabela de processos.")
        print()

    print("  * Dados lidos via 'ps', que internamente usa sysctl")
    print("    KERN_PROC e libproc para acessar a tabela de processos.")
    print("  * Estados: R=running, S=sleeping, D=disk sleep,")
    print("    Z=zombie, T=stopped, I=idle")
    print("=" * 90)


if __name__ == "__main__":
    display_processes()
