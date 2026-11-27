#!/usr/bin/env python3
"""Portable, conservative MySQL configuration suggester (Python 3.9+, stdlib only)."""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def memory_bytes() -> int | None:
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
        except (OSError, ValueError):
            pass
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return status.ullTotalPhys
        except (AttributeError, OSError):
            pass
    # POSIX fallback
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        return pages * page_size
    except (ValueError, OSError, AttributeError):
        return None


def mysql_version() -> str | None:
    try:
        result = subprocess.run(["mysql", "--version"], capture_output=True, text=True, timeout=3)
        return (result.stdout or result.stderr).strip() if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def recommend(ram: int, cpus: int, workload: str) -> dict:
    gib = 1024 ** 3
    # Leave headroom for the OS, connections, and non-InnoDB work. Not a live workload measurement.
    fraction = {"oltp": .60, "mixed": .50, "analytics": .40}[workload]
    buffer = max(128, int(ram * fraction / (1024 ** 2)))
    if ram < 2 * gib:
        buffer = max(64, int(ram * .35 / (1024 ** 2)))
    buffer = min(buffer, max(64, int(ram / gib * 768)))
    connections = max(20, min(200, cpus * 25))
    log_file = min(1024, max(128, int(buffer * .25)))
    return {"innodb_buffer_pool_size_mb": buffer, "innodb_log_file_size_mb": log_file,
            "max_connections": connections, "tmp_table_size_mb": min(64, max(16, buffer // 16)),
            "key_buffer_size_mb": 16, "sort_buffer_size_mb": 2}


def render(version: str, cfg: dict, datadir: str | None) -> str:
    is8 = version == "8.0+"
    lines = ["# Gerado por mysql_tuner.py; revise e ajuste para sua carga antes de aplicar.",
             f"# Perfil conservador para MySQL {version}.", "[mysqld]",
             "# Capacidade do InnoDB e limites de memória sugeridos pela RAM detectada.",
             f"innodb_buffer_pool_size = {cfg['innodb_buffer_pool_size_mb']}M",
             f"innodb_buffer_pool_instances = {max(1, min(8, cfg['innodb_buffer_pool_size_mb'] // 1024))}",
             f"innodb_log_file_size = {cfg['innodb_log_file_size_mb']}M",
             "innodb_flush_method = O_DIRECT" if os.name != "nt" else "# Windows: O_DIRECT não é suportado.",
             "innodb_flush_log_at_trx_commit = 1", "sync_binlog = 1",
             "# Limites por conexão: a memória total pode crescer com conexões simultâneas.",
             f"max_connections = {cfg['max_connections']}",
             f"tmp_table_size = {cfg['tmp_table_size_mb']}M", f"max_heap_table_size = {cfg['tmp_table_size_mb']}M",
             f"sort_buffer_size = {cfg['sort_buffer_size_mb']}M", "join_buffer_size = 256K",
             "thread_cache_size = 16", "table_open_cache = 2000", "# Desative o query cache (removido no MySQL 8.0).",
             "query_cache_type = 0" if not is8 else "# query_cache_type removido no MySQL 8.0.",
             "query_cache_size = 0" if not is8 else "# query_cache_size removido no MySQL 8.0.",
             "# Compatibilidade e segurança", "character_set_server = utf8mb4", "[client]", "default-character-set = utf8mb4"]
    if datadir:
        escaped_datadir = datadir.replace('"', '\\"')
        lines.insert(3, f'datadir = "{escaped_datadir}"')
    if version == "5.5.36":
        lines.insert(3, "# MySQL 5.5 é legado; valide os nomes das opções na distribuição instalada.")
    if is8:
        lines.insert(3, "# MySQL 8.0+: não inclua opções removidas de versões antigas.")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Detecta recursos do host e sugere arquivos my.cnf/my.ini.")
    parser.add_argument("--output-dir", type=Path, default=Path("mysql-tuner-output"), help="Diretório de saída (padrão: ./mysql-tuner-output).")
    parser.add_argument("--workload", choices=("oltp", "mixed", "analytics"), default="mixed", help="Perfil de carga (padrão: mixed).")
    parser.add_argument("--datadir", help="Caminho opcional do diretório de dados para registrar nas sugestões.")
    args = parser.parse_args()
    ram = memory_bytes()
    cpus = os.cpu_count() or 1
    if ram is None:
        parser.error("Não foi possível detectar a memória RAM deste sistema.")
    usage = shutil.disk_usage(args.datadir or Path.cwd())
    detected_mysql = mysql_version()
    facts = {"sistema": platform.platform(), "arquitetura": platform.machine(), "cpu_logica": cpus,
             "ram_gib": round(ram / 1024**3, 2), "disco_livre_gib_no_caminho_avaliado": round(usage.free / 1024**3, 2),
             "caminho_avaliado": str(Path(args.datadir or Path.cwd()).resolve()), "mysql_detectado": detected_mysql,
             "perfil": args.workload}
    cfg = recommend(ram, cpus, args.workload)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    filenames = {"5.5.36": "my-5.5.36.ini", "5.7.44": "my-5.7.44.ini", "8.0+": "my-8.0-plus.ini"}
    for version, filename in filenames.items():
        (args.output_dir / filename).write_text(render(version, cfg, args.datadir), encoding="utf-8")
    report = {"host": facts, "sugestoes": cfg,
              "avisos": ["A coleta não inspeciona métricas de carga, configuração existente, latência ou versão do sistema de arquivos.",
                         "Recomendações iniciais; revise a memória por conexão e valide em ambiente de teste.",
                         "Em upgrades, confira os requisitos oficiais da versão e faça backup antes de reiniciar o serviço."]}
    (args.output_dir / "relatorio.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Host: {facts['sistema']} | CPUs: {cpus} | RAM: {facts['ram_gib']} GiB | Disco livre: {facts['disco_livre_gib_no_caminho_avaliado']} GiB")
    print(f"MySQL detectado: {detected_mysql or 'não encontrado no PATH'}")
    print(f"Arquivos gerados em: {args.output_dir.resolve()}")
    for filename in (*filenames.values(), "relatorio.json"):
        print(f"  - {filename}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
