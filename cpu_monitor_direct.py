"""
Módulo de Monitoramento de CPU — Chamadas Diretas ao Sistema
Disciplina: Sistemas Operacionais

Abordagem: combinamos diferentes interfaces do kernel:

  1. sysctl: chamada de sistema que lê variáveis do kernel (cores,
     frequência)
  2. top -l 2 -n 0: utilitário que amostra os contadores de CPU
     do kernel em dois momentos e calcula o delta (uso percentual
     total)
  3. Mach API (via ctypes): host_processor_info() para obter os
     ticks de CPU por núcleo diretamente das estruturas do
     escalonador (scheduler) do kernel XNU

O escalonador do XNU (Mac) mantém, para cada CPU, um conjunto de
contadores (ticks) que incrementam a cada interrupção de timer:

  - CPU_STATE_USER:  tempo executando código de usuário
  - CPU_STATE_SYSTEM: tempo executando código do kernel (syscalls)
  - CPU_STATE_IDLE:   tempo ocioso (idle loop)
  - CPU_STATE_NICE:   tempo executando processos com prioridade
                      ajustada (nice)

O percentual é calculado como:
    % = (delta_total - delta_idle) / delta_total * 100
"""

import subprocess
import re
import ctypes
import ctypes.util
import os


# ──────────────────────────────────────────────
# Constantes da API Mach (mach/mach.h)
# ──────────────────────────────────────────────
PROCESSOR_CPU_LOAD_INFO = 2
CPU_STATE_USER = 0
CPU_STATE_SYSTEM = 1
CPU_STATE_IDLE = 2
CPU_STATE_NICE = 3
CPU_STATE_MAX = 4


def _run_cmd(cmd):
    """Executa comando e retorna stdout."""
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


def _get_processor_ticks_direct():
    """
    Obtém os ticks de CPU por núcleo usando host_processor_info()
    da API Mach via ctypes.

    Esta é a mesma chamada que o psutil faz internamente no macOS
    (system_cpu.py -> cext -> host_processor_info).

    O kernel XNU mantém um array global 'processor_t' com um
    elemento por CPU lógica. Cada processor_t contém:
        processor_cpu_load_info -> cpu_ticks[CPU_STATE_MAX]

    host_processor_info() copia estes contadores para o espaço
    do usuário. Precisamos desalocar a memória com vm_deallocate()
    após o uso.
    """
    try:
        libc = ctypes.CDLL(ctypes.util.find_library("c"))
    except (TypeError, OSError) as e:
        raise RuntimeError(f"Não foi possível carregar libSystem: {e}")

    # ── mach_host_self() ──
    libc.mach_host_self.restype = ctypes.c_uint
    host_port = libc.mach_host_self()

    # ── host_processor_info() ──
    libc.host_processor_info.restype = ctypes.c_int
    libc.host_processor_info.argtypes = [
        ctypes.c_uint,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_uint),
        ctypes.POINTER(ctypes.POINTER(ctypes.c_uint)),
        ctypes.POINTER(ctypes.c_uint),
    ]

    count = ctypes.c_uint(0)
    info_array = ctypes.POINTER(ctypes.c_uint)()
    num_cpus = ctypes.c_uint(0)

    result = libc.host_processor_info(
        host_port,
        PROCESSOR_CPU_LOAD_INFO,
        ctypes.byref(count),
        ctypes.byref(info_array),
        ctypes.byref(num_cpus),
    )

    if result != 0:
        raise RuntimeError(
            f"host_processor_info() retornou código {result}. "
            "Sem permissão para acessar estatísticas da CPU."
        )

    ncpu = num_cpus.value
    ticks_per_cpu = []

    for i in range(ncpu):
        base = i * CPU_STATE_MAX
        ticks_per_cpu.append({
            "user": info_array[base + CPU_STATE_USER],
            "system": info_array[base + CPU_STATE_SYSTEM],
            "idle": info_array[base + CPU_STATE_IDLE],
            "nice": info_array[base + CPU_STATE_NICE],
        })

    # ── vm_deallocate() para liberar a memória alocada pelo kernel ──
    # NOTA: Em ARM64 macOS, mach_task_self_ é uma variável global, não
    # uma função. Pulamos a desalocação via ctypes para evitar crash.
    # O kernel libera a memória quando o processo encerra.
    # (O leak é de alguns poucos KB por chamada, aceitável para um monitor)
    try:
        libc.vm_deallocate.restype = ctypes.c_int
        libc.vm_deallocate.argtypes = [
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_uint,
        ]
        # Usamos mach_task_self() (função), NÃO mach_task_self_ (variável)
        libc.mach_task_self.restype = ctypes.c_uint
        task_self = libc.mach_task_self()
        addr = ctypes.cast(info_array, ctypes.c_void_p).value
        if addr:
            size = ncpu * CPU_STATE_MAX * ctypes.sizeof(ctypes.c_uint)
            libc.vm_deallocate(task_self, addr, size)
    except Exception:
        # Falha na desalocação não é crítica
        pass

    return ticks_per_cpu


def _get_cpu_percent_from_top():
    """
    Obtém uso percentual total de CPU parseando saída do comando
    'top -l 2 -n 0'.

    O top com -l 2 faz duas amostras (a primeira é instantânea,
    a segunda calcula delta). A linha "CPU usage" mostra:

      CPU usage: 12.34% user, 45.67% sys, 42.99% idle
    """
    stdout = _run_cmd(["top", "-l", "2", "-n", "0"])
    # Pega a última ocorrência da linha "CPU usage"
    lines = stdout.strip().split("\n")
    cpu_lines = [l for l in lines if "CPU usage" in l]
    if not cpu_lines:
        raise RuntimeError("Não foi possível parsear CPU usage do top")

    # Última linha (segunda amostra)
    line = cpu_lines[-1]
    # Formato: "CPU usage: 12.80% user, 5.35% sys, 81.83% idle"
    # Obs: macOS pode usar ',' ou '.' como decimal, e pode haver
    # espaços entre '%' e o nome do estado.
    m = re.search(
        r"CPU usage:\s+([\d.,]+)%\s*user,\s+([\d.,]+)%\s*sys,\s+([\d.,]+)%\s*idle",
        line,
    )
    if not m:
        raise RuntimeError(f"Formato inesperado de CPU usage: {line}")

    user = float(m.group(1).replace(",", "."))
    system = float(m.group(2).replace(",", "."))
    idle = float(m.group(3).replace(",", "."))
    return user + system, user, system, idle


def get_cpu_info_direct():
    """
    Retorna informações de CPU obtidas via sysctl, top e Mach API.

    A coleta dos ticks Mach é feita em dois momentos (antes e depois
    de uma pausa) para calcular o delta e obter o percentual por núcleo,
    exatamente como o psutil faz.
    """
    # ── Dados estáticos via sysctl ──
    try:
        stdout = _run_cmd(["sysctl", "hw.physicalcpu"])
        m = re.search(r"hw\.physicalcpu:\s+(\d+)", stdout)
        physical_cores = int(m.group(1)) if m else None
    except RuntimeError:
        physical_cores = None

    try:
        stdout = _run_cmd(["sysctl", "hw.logicalcpu"])
        m = re.search(r"hw\.logicalcpu:\s+(\d+)", stdout)
        logical_cores = int(m.group(1)) if m else os.cpu_count()
    except RuntimeError:
        logical_cores = os.cpu_count()

    # Frequência (pode não estar disponível em todos os Macs)
    freq_current = 0.0
    freq_max = 0.0
    try:
        stdout = _run_cmd(["sysctl", "hw.cpufrequency"])
        m = re.search(r"hw\.cpufrequency:\s+(\d+)", stdout)
        if m:
            freq_current = float(m.group(1)) / 1_000_000  # Hz → MHz
    except RuntimeError:
        pass

    # ── Uso percentual total via top ──
    try:
        total_pct, user_pct, sys_pct, idle_pct = _get_cpu_percent_from_top()
    except RuntimeError:
        total_pct = 0.0

    # ── Uso percentual por núcleo via Mach API ──
    # Coletamos ticks, esperamos, coletamos de novo, calculamos delta
    try:
        ticks_before = _get_processor_ticks_direct()
        # Aguarda um intervalo (como psutil faz com interval=0.1 ou 1)
        import time
        time.sleep(1)
        ticks_after = _get_processor_ticks_direct()
    except RuntimeError:
        ticks_before = None
        ticks_after = None

    per_core = []
    if ticks_before and ticks_after and len(ticks_before) == len(ticks_after):
        for tb, ta in zip(ticks_before, ticks_after):
            d_user = ta["user"] - tb["user"]
            d_system = ta["system"] - tb["system"]
            d_idle = ta["idle"] - tb["idle"]
            d_nice = ta["nice"] - tb["nice"]
            d_total = d_user + d_system + d_idle + d_nice

            pct = 0.0
            if d_total > 0:
                pct = (1 - d_idle / d_total) * 100
            per_core.append(pct)

        # host_processor_info pode retornar slots vazios (ex: 32 no M1
        # mas apenas 8 reais). Truncamos para o número lógico de CPUs.
        if logical_cores and len(per_core) > logical_cores:
            per_core = per_core[:logical_cores]
    else:
        # Fallback: se a Mach API falhar, cria lista de zeros
        per_core = [0.0] * (logical_cores or 1)

    info = {
        "percent": total_pct,
        "per_core": per_core,
        "logical_cores": logical_cores,
        "physical_cores": physical_cores,
        "freq_current": freq_current,
        "freq_max": freq_max,
        "_raw_ticks": {
            "before": ticks_before,
            "after": ticks_after,
        },
    }
    return info


def display_cpu():
    """Exibe dados da CPU formatados no terminal."""
    info = get_cpu_info_direct()

    print("=" * 50)
    print("     CPU (chamadas diretas: sysctl + top + Mach API)")
    print("=" * 50)
    print(f"  Uso total:          {info['percent']:.1f}%")
    print(f"  Núcleos físicos:    {info['physical_cores']}")
    print(f"  Núcleos lógicos:    {info['logical_cores']}")
    if info["freq_current"]:
        print(f"  Frequência atual:   {info['freq_current']:.0f} MHz")
    print()

    print("--- Uso por núcleo (host_processor_info / Mach API) ---")
    for i, pct in enumerate(info["per_core"]):
        bar = "█" * int(pct // 5) + "░" * (20 - int(pct // 5))
        print(f"  CPU {i}: {pct:5.1f}%  {bar}")
    print()

    print("  -> Uso total via 'top -l 2 -n 0' (amostragem com delta)")
    print("  -> Uso por núcleo via host_processor_info() da API Mach")
    print("     (ctypes chamando diretamente o kernel XNU)")
    print("=" * 50)


if __name__ == "__main__":
    display_cpu()
