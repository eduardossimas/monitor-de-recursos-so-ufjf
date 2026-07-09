# Monitor de Recursos do Sistema

Trabalho prático desenvolvido para a disciplina de **Sistemas Operacionais**. O objetivo deste projeto é implementar um monitor de CPU, memória e processos utilizando **duas abordagens distintas** em Python, demonstrando na prática conceitos fundamentais como escalonamento, gerência de memória e estados de processo.

---

## 👥 Grupo 10 - Integrantes
* **Bernardo Silva Sant’ Ana de Oliveira**
* **Dayane Guimarães Godoy**
* **Eduardo Salzer Simas**
* **Kauã Pinto Silveira**
* **Rafael Melo Pires**

---

## Abordagens Implementadas

### 1. Biblioteca psutil (alto nível)
Arquivos com `_monitor.py` e `main.py` usam a biblioteca [psutil](https://github.com/giampaolo/psutil), que abstrai chamadas de sistema específicas de cada plataforma em uma API Python uniforme.

### 2. Chamadas Diretas ao Sistema (baixo nível)
Arquivos com `_direct.py` e `main_direct.py` acessam manualmente as interfaces do kernel:

| Componente | Chamada utilizada | O que lê no kernel |
|---|---|---|
| Memória | `sysctl hw.memsize` + `vm_stat` | Tabela de páginas via `host_statistics()` (Mach) |
| CPU total | `top -l 2 -n 0` | Contadores de idle/user/sys com delta entre amostras |
| CPU por núcleo | `host_processor_info()` via ctypes | `processor_cpu_load_info` do escalonador XNU |
| Processos | `ps axo pid,comm,state,%cpu,%mem` | Tabela de processos via `sysctl(KERN_PROC)` / `libproc` |

---

## Como Executar

### Pré-requisitos
```bash
pip install -r requirements.txt
```

### Monitor com psutil
```bash
python3 main.py
```

### Monitor com chamadas diretas
```bash
python3 main_direct.py
```

### Comparação entre as duas abordagens
```bash
python3 comparacao.py
```

### Módulos individuais (modo texto sem rich)
```bash
python3 cpu_monitor.py
python3 mem_monitor.py
python3 process_monitor.py

python3 cpu_monitor_direct.py
python3 mem_monitor_direct.py
python3 process_monitor_direct.py
```

---

## Estrutura do Projeto

```
.
├── requirements.txt          # Dependências
├── README.md                 # Este arquivo
│
├── main.py                   # Dashboard rich (psutil)
├── cpu_monitor.py            # CPU via psutil
├── mem_monitor.py            # Memória via psutil
├── process_monitor.py        # Processos via psutil
│
├── main_direct.py            # Dashboard rich (chamadas diretas)
├── cpu_monitor_direct.py     # CPU via sysctl + top + Mach API/ctypes
├── mem_monitor_direct.py     # Memória via sysctl + vm_stat
├── process_monitor_direct.py # Processos via ps aux
│
└── comparacao.py             # Compara resultados das duas abordagens
```

---

## Conceitos de SO Abordados

### CPU
- **Escalonamento**: o kernel mantém contadores de ticks por estado (user, system, idle) para cada CPU. O percentual de uso é calculado como `(total_delta - idle_delta) / total_delta * 100`.
- **Time slices**: a alternância entre processos é invisível para o monitor, mas o cálculo por amostragem captura o efeito agregado.
- **Hyper-Threading / SMT**: núcleos lógicos vs. físicos — quando lógicos > físicos, cada núcleo físico executa duas threads concorrentes.

### Memória
- **Memória livre**: páginas físicas completamente desocupadas.
- **Memória disponível**: livre + páginas do *page cache* / buffers que podem ser realocadas sob pressão. `disponível >= livre` sempre.
- **Swap**: área em disco usada quando a RAM está cheia. *Swap alto + RAM cheia = thrashing* (o SO gasta mais tempo trocando páginas do que executando processos).
- **Estados de página no macOS**: active, inactive, wired, speculative, purgeable, compressed.

### Processos
- **PCB (Process Control Block)**: cada processo tem uma entrada na tabela de processos do kernel com PID, estado, uso de CPU, memória, etc.
- **Estados**: running (R), sleeping (S), disk sleep (D), zombie (Z), stopped (T), idle (I).
- **Processos zumbi**: o filho terminou mas o pai não chamou `wait()` para coletar o exit code. O kernel mantém o PCB minimamente — se acumulam, indicam bug no pai.
- **Race conditions**: em monitores, um processo pode terminar entre a listagem e a leitura dos dados — tratamos com `try/except NoSuchProcess` e `AccessDenied`.

---

## Tratamento de Erros

Ambas as abordagens tratam:

- **`NoSuchProcess` / `ZombieProcess`**: processo morreu durante a leitura.
- **`AccessDenied`**: processo de sistema sem permissão de acesso.
- **Timeouts**: leitura de comandos do sistema com limite de tempo.
- **Locale**: macOS em português usa vírgula como separador decimal — normalizado para ponto.

---

## Licença

Projeto acadêmico — livre uso para estudos.
