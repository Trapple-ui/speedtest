"""
Инструмент для измерения скорости интернета.

Скачивает указанный URL заданное количество раз подряд и выводит:
- среднюю задержку на запрос
- суммарный объём скачанных данных
- среднюю скорость загрузки в МБ/с
"""

import argparse
import statistics
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Optional


# ─────────────────────────────────────────────
# Доменная модель
# ─────────────────────────────────────────────

@dataclass
class RequestResult:
    """Результат одного HTTP-запроса."""
    duration_seconds: float   # сколько секунд занял запрос
    bytes_downloaded: int     # сколько байт было скачано


@dataclass
class BenchmarkReport:
    """Агрегированная статистика по всем запросам."""
    results: list[RequestResult] = field(default_factory=list)

    @property
    def total_bytes(self) -> int:
        """Суммарный объём скачанных данных в байтах."""
        return sum(r.bytes_downloaded for r in self.results)

    @property
    def total_seconds(self) -> float:
        """Суммарное время всех запросов в секундах."""
        return sum(r.duration_seconds for r in self.results)

    @property
    def avg_latency_seconds(self) -> float:
        """Средняя задержка одного запроса в секундах."""
        return statistics.mean(r.duration_seconds for r in self.results)

    @property
    def speed_mbps(self) -> float:
        """Средняя скорость загрузки в МБ/с по всем запросам."""
        if self.total_seconds == 0:
            return 0.0
        return (self.total_bytes / self.total_seconds) / (1024 * 1024)


# ─────────────────────────────────────────────
# Основная логика
# ─────────────────────────────────────────────

CHUNK_SIZE = 64 * 1024  # размер читаемого чанка — 64 КБ
DEFAULT_TIMEOUT = 30    # таймаут одного запроса в секундах
NUM_REQUESTS = 10       # количество запросов по умолчанию


def fetch_url(url: str, timeout: int = DEFAULT_TIMEOUT) -> RequestResult:
    """
    Скачивает URL целиком и возвращает время и количество байт.

    Вызывает исключения:
        urllib.error.URLError: при ошибках соединения или HTTP.
        TimeoutError: если сервер не отвечает в течение *timeout* секунд.
    """
    start = time.perf_counter()
    total_bytes = 0

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "speedtest-script/1.0"},
    )

    with urllib.request.urlopen(request, timeout=timeout) as response:
        # читаем ответ чанками, чтобы не грузить всё в память сразу
        while chunk := response.read(CHUNK_SIZE):
            total_bytes += len(chunk)

    duration = time.perf_counter() - start
    return RequestResult(duration_seconds=duration, bytes_downloaded=total_bytes)


def run_benchmark(
    url: str,
    num_requests: int = NUM_REQUESTS,
    timeout: int = DEFAULT_TIMEOUT,
    verbose: bool = False,
) -> Optional[BenchmarkReport]:
    """
    Запускает num_requests последовательных загрузок и собирает статистику.

    Возвращает None только если все запросы завершились ошибкой.
    """
    report = BenchmarkReport()
    failures = 0  # счётчик упавших запросов

    print(f"Адрес  : {url}")
    print(f"Раундов: {num_requests}")
    print("─" * 42)

    for i in range(1, num_requests + 1):
        label = f"  [{i:02d}/{num_requests}]"
        try:
            result = fetch_url(url, timeout=timeout)
            report.results.append(result)

            mb = result.bytes_downloaded / (1024 * 1024)
            speed = mb / result.duration_seconds if result.duration_seconds else 0

            if verbose:
                # подробный режим: байты + задержка + скорость
                print(f"{label}  {mb:.2f} МБ  {result.duration_seconds:.2f}с  {speed:.2f} МБ/с")
            else:
                print(f"{label}  {speed:.2f} МБ/с")

        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            failures += 1
            print(f"{label}  ОШИБКА — {exc}", file=sys.stderr)

    if not report.results:
        return None

    if failures:
        print(f"\n⚠  {failures} запрос(а) завершились ошибкой и исключены из статистики.")

    return report


# ─────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="speedtest",
        description="Измеряет скорость интернета, скачивая URL заданное количество раз.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "url",
        help="URL для скачивания (например, большая картинка или файл).",
    )
    parser.add_argument(
        "-n", "--num-requests",
        type=int,
        default=NUM_REQUESTS,
        metavar="N",
        help="Количество последовательных запросов.",
    )
    parser.add_argument(
        "-t", "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        metavar="СЕК",
        help="Таймаут одного запроса в секундах.",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Показывать байты и задержку по каждому запросу.",
    )
    return parser


def print_report(report: BenchmarkReport) -> None:
    """Выводит итоговую сводку после всех запросов."""
    mb_total = report.total_bytes / (1024 * 1024)
    print("─" * 42)
    print(f"  Успешных запросов  : {len(report.results)}")
    print(f"  Скачано всего      : {mb_total:.2f} МБ")
    print(f"  Средняя задержка   : {report.avg_latency_seconds:.2f}с")
    print(f"  Средняя скорость   : {report.speed_mbps:.2f} МБ/с")
    print("─" * 42)


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    report = run_benchmark(
        url=args.url,
        num_requests=args.num_requests,
        timeout=args.timeout,
        verbose=args.verbose,
    )

    if report is None:
        print("Все запросы завершились ошибкой. Проверьте URL и соединение.", file=sys.stderr)
        return 1

    print_report(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())