"""
Módulo de Monitoramento de Processos
Disciplina: Sistemas Operacionais

Conceitos de SO abordados:
- Estados de processo (running, sleeping, zombie, stopped, etc.)
- Bloco de Controle de Processo (PCB) e informações que o SO mantém
- Escalonamento e alternância de contexto entre processos
- Processos zumbis e órfãos
"""

import psutil
import os


# Mapeamento dos estados do processo para descrições amigáveis
# O psutil retorna os estados do kernel do SO.
# No Linux, os estados comuns são:
#   R (running)     - processo executando ou pronto para executar na fila
#   S (sleeping)    - processo esperando por algum evento (I/O, timer, etc.)
#   D (disk sleep)  - espera ininterrupta por I/O (não responde a sinais)
#   Z (zombie)      - processo filho terminou, mas pai ainda não coletou
#                     o status de saída (wait()). O PCB parcialmente
#                     mantido até o pai ler o exit code.
#   T (stopped)     - processo parado por sinal (SIGSTOP, SIGTSTP)
#   t (tracing)     - parado por debugger (ptrace)
STATE_DESCRIPTION = {
    "running": "Executando / Pronto",
    "sleeping": "Esperando (sle￿ep)",
    "disk-sleep": "I/O ininterrupto",
    "zombie": "Zumbi (aguardando wait())",
    "stopped": "Parado (SIGSTOP)",
    "tracing-stop": "Parado (debugger)",
    "dead": "Morto",
    "wake-kill": "Waking (recebendo kill)",
    "waking": "Acordando",
    "idle": "Idle (inativo)",
    "locked": "Travado",
    "waiting": "Esperando",
    "suspended": "Suspenso",
}


def get_process_list():
    """
    Retorna lista de processos ativos no sistema.

    Para cada processo, o SO mantém um PCB (Process Control Block)
    com informações como:
      - PID (Process ID): identificador único do processo
      - Nome do executável
      - Estado atual (running, sleeping, zombie, etc.)
      - Uso de CPU e memória
      - Prioridade, dono (UID), etc.

    Tratamento de erros:
      - NoSuchProcess: o processo terminou entre a listagem e a leitura
        dos dados (race condition comum em monitores).
      - AccessDenied: processos de outros usuários ou do sistema que
        o usuário atual não tem permissão para inspecionar.
    """
    processos = []
    for proc in psutil.process_iter(["pid", "name", "status",
                                     "cpu_percent", "memory_percent"]):
        try:
            info = proc.info
            # Trata valores None (comuns em processos que terminam)
            if info["cpu_percent"] is None:
                info["cpu_percent"] = 0.0
            if info["memory_percent"] is None:
                info["memory_percent"] = 0.0

            estado = info["status"] or "unknown"
            descricao = STATE_DESCRIPTION.get(estado, estado)

            processos.append({
                "pid": info["pid"],
                "name": info["name"] or "?",
                "status": estado,
                "status_desc": descricao,
                "cpu_percent": info["cpu_percent"],
                "memory_percent": info["memory_percent"],
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied,
                psutil.ZombieProcess):
            # NoSuchProcess: processo morreu entre a iteração e a leitura
            # AccessDenied: processo do sistema sem permissão de acesso
            # ZombieProcess: processo zumbi (já terminou, sem dados úteis)
            continue

    # Ordena por uso de CPU (decrescente)
    processos.sort(key=lambda p: p["cpu_percent"], reverse=True)
    return processos


def display_processes(top_n=15):
    """Exibe lista de processos ativos no terminal."""
    processos = get_process_list()

    print("=" * 90)
    print("                    PROCESSOS ATIVOS")
    print("=" * 90)
    print(f"{'PID':<7} {'NOME':<20} {'ESTADO':<20} "
          f"{'CPU%':<8} {'MEM%':<8}")
    print("-" * 90)

    count = 0
    for p in processos:
        if count >= top_n:
            break

        # Destaque visual para processos zumbis
        status_display = p["status_desc"]
        if p["status"] == "zombie":
            status_display = f"⚠ ZOMBIE: {status_display}"

        print(f"{p['pid']:<7} {p['name'][:19]:<20} {status_display:<20} "
              f"{p['cpu_percent']:<8.1f} {p['memory_percent']:<8.1f}")
        count += 1

    if len(processos) > top_n:
        print(f"  ... e mais {len(processos) - top_n} processos")
    print()

    # Explicação dos estados especiais
    zombies = [p for p in processos if p["status"] == "zombie"]
    if zombies:
        print("  ⚠ Processos ZUMBI detectados!")
        print("     -> O processo filho terminou mas o pai ainda não")
        print("        chamou wait() para coletar o status de saída.")
        print("     -> O SO mantém o PCB minimamente para o pai ler")
        print("        o exit code. Pais que não chamam wait() criam")
        print("        zumbis acumulados (vazamento de entrada na PCB).")
        print()

    print("  * Estados de processo representam em que situação o")
    print("    escalonador da CPU encontra cada processo no momento")
    print("    da amostragem. Eles mudam constantemente.")
    print("=" * 90)


if __name__ == "__main__":
    display_processes()
