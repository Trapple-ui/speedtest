"""
Юнит-тесты для speedtest.py — сеть не нужна, всё замоканo.

Запуск: pytest tests/test_speedtest.py -v
"""

import sys
import unittest
from unittest.mock import patch

# делаем модуль импортируемым из корня репозитория
sys.path.insert(0, ".")

from speedtest import (
    BenchmarkReport,
    RequestResult,
    fetch_url,
    run_benchmark,
)


# ─────────────────────────────────────────────
# Тесты BenchmarkReport
# ─────────────────────────────────────────────

class TestBenchmarkReport(unittest.TestCase):
    def _report(self, *pairs) -> BenchmarkReport:
        """Вспомогательный метод: собирает отчёт из пар (длительность, байты)."""
        r = BenchmarkReport()
        for duration, nbytes in pairs:
            r.results.append(RequestResult(duration, nbytes))
        return r

    def test_total_bytes(self):
        """Суммарный объём считается по всем результатам."""
        r = self._report((1.0, 100), (2.0, 200))
        self.assertEqual(r.total_bytes, 300)

    def test_total_seconds(self):
        """Суммарное время считается по всем результатам."""
        r = self._report((1.5, 100), (0.5, 50))
        self.assertAlmostEqual(r.total_seconds, 2.0)

    def test_avg_latency(self):
        """Средняя задержка — среднее арифметическое по запросам."""
        r = self._report((1.0, 10), (3.0, 10))
        self.assertAlmostEqual(r.avg_latency_seconds, 2.0)

    def test_speed_mbps_basic(self):
        # 10 МБ за 5 с → 2 МБ/с
        r = self._report((5.0, 10 * 1024 * 1024))
        self.assertAlmostEqual(r.speed_mbps, 2.0)

    def test_speed_mbps_zero_duration_is_safe(self):
        """Нулевое время не вызывает ZeroDivisionError — возвращаем 0."""
        r = BenchmarkReport()
        r.results.append(RequestResult(duration_seconds=0, bytes_downloaded=1000))
        self.assertEqual(r.speed_mbps, 0.0)

    def test_empty_report_has_zero_bytes(self):
        """Пустой отчёт без результатов должен возвращать 0 байт."""
        r = BenchmarkReport()
        self.assertEqual(r.total_bytes, 0)


# ─────────────────────────────────────────────
# Тесты fetch_url (сеть замокана)
# ─────────────────────────────────────────────

class _FakeResponse:
    """Минимальный контекстный менеджер, имитирующий HTTP-ответ чанками."""
    def __init__(self, chunks: list[bytes]):
        self._chunks = list(chunks)
        self._idx = 0

    def read(self, size: int) -> bytes:
        if self._idx >= len(self._chunks):
            return b""
        chunk = self._chunks[self._idx]
        self._idx += 1
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class TestFetchUrl(unittest.TestCase):
    @patch("speedtest.urllib.request.urlopen")
    def test_returns_correct_byte_count(self, mock_urlopen):
        """Функция корректно суммирует байты из нескольких чанков."""
        data = b"x" * 1024
        mock_urlopen.return_value = _FakeResponse([data, data, b""])
        result = fetch_url("http://example.com/image.jpg")
        self.assertEqual(result.bytes_downloaded, 2048)

    @patch("speedtest.urllib.request.urlopen")
    def test_duration_is_positive(self, mock_urlopen):
        """Время выполнения всегда положительное."""
        mock_urlopen.return_value = _FakeResponse([b"hello", b""])
        result = fetch_url("http://example.com/image.jpg")
        self.assertGreater(result.duration_seconds, 0)

    @patch("speedtest.urllib.request.urlopen", side_effect=TimeoutError("превышен таймаут"))
    def test_propagates_timeout(self, _mock):
        """TimeoutError пробрасывается наружу без подавления."""
        with self.assertRaises(TimeoutError):
            fetch_url("http://example.com/image.jpg")


# ─────────────────────────────────────────────
# Интеграционные тесты run_benchmark (замокано)
# ─────────────────────────────────────────────

class TestRunBenchmark(unittest.TestCase):
    def _make_result(self, duration=1.0, nbytes=1024 * 1024):
        """Создаёт тестовый RequestResult с заданными параметрами."""
        return RequestResult(duration_seconds=duration, bytes_downloaded=nbytes)

    @patch("speedtest.fetch_url")
    def test_aggregates_all_successful_results(self, mock_fetch):
        """Все успешные запросы попадают в отчёт."""
        mock_fetch.return_value = self._make_result()
        report = run_benchmark("http://example.com/img", num_requests=3)
        self.assertIsNotNone(report)
        self.assertEqual(len(report.results), 3)

    @patch("speedtest.fetch_url", side_effect=OSError("соединение отклонено"))
    def test_returns_none_when_all_fail(self, _mock):
        """Если все запросы упали — возвращается None."""
        report = run_benchmark("http://bad.example.com/img", num_requests=3)
        self.assertIsNone(report)

    @patch("speedtest.fetch_url")
    def test_partial_failures_still_return_report(self, mock_fetch):
        """Частичные ошибки не роняют прогон — успешные результаты сохраняются."""
        import urllib.error
        mock_fetch.side_effect = [
            self._make_result(),
            urllib.error.URLError("ошибка сети"),
            self._make_result(),
        ]
        report = run_benchmark("http://example.com/img", num_requests=3)
        self.assertIsNotNone(report)
        self.assertEqual(len(report.results), 2)


if __name__ == "__main__":
    unittest.main()