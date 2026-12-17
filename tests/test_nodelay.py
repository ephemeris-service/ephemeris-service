# -*- coding: utf-8 -*-
"""Accepted connections run with TCP_NODELAY. The reply is written as headers first, body second (two small writes); with Nagle's
algorithm on, the second write waits for the peer's delayed ACK (about 40 ms) on a kept-alive connection. All inputs are synthetic."""
import json
import socket
import statistics
import time
import unittest

from ephemeris_service.core import Engine
from ephemeris_service.server import _Server, make_handler
from tests import nodelay_cases
from tests.common import EPHE, Running


class NoDelay(unittest.TestCase):
    def test_accepted_connection_has_tcp_nodelay(self):
        seen = []
        base = make_handler(Engine(EPHE))

        class Spy(base):
            def setup(self):
                super().setup()
                seen.append(self.connection.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))

        import threading
        srv = _Server(("127.0.0.1", 0), Spy)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            c = socket.create_connection(("127.0.0.1", srv.server_address[1]), timeout=5)
            c.sendall(b"GET /health HTTP/1.1\r\nHost: x\r\n\r\n")
            c.recv(4096)
            c.close()
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(len(seen), 1)
        self.assertNotEqual(seen[0], 0, "TCP_NODELAY must be on for accepted connections")

    def test_replies_are_bit_for_bit_the_same_as_before_the_change(self):
        with open(nodelay_cases.GOLDEN, encoding="utf-8") as f:
            golden = json.load(f)
        run = Running(Engine(EPHE))
        try:
            got = nodelay_cases.collect(run)
        finally:
            run.close()
        self.assertEqual(sorted(got), sorted(golden))
        for name in golden:
            self.assertEqual(got[name], golden[name], name)

    def test_fifty_requests_on_one_kept_alive_connection_median_within_2ms(self):
        run = Running(Engine(EPHE))
        try:
            run.post("/v1/julday", {"year": 2026, "month": 12, "day": 17, "hour": 0.0})      # warm the connection
            times = []
            for i in range(50):
                t0 = time.perf_counter()
                status, body = run.post("/v1/julday", {"year": 2026, "month": 12, "day": 1 + i % 28, "hour": 0.0})
                times.append((time.perf_counter() - t0) * 1000)
                self.assertEqual(status, 200)
                self.assertIn("jd_ut", body)
        finally:
            run.close()
        median = statistics.median(times)
        self.assertLess(median, 2.0, "median %.2f ms, max %.2f ms" % (median, max(times)))


if __name__ == "__main__":
    unittest.main()
