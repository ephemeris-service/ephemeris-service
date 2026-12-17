# -*- coding: utf-8 -*-
"""TCP_NODELAY change: a fixed set of synthetic requests whose raw replies (status, content type, length, body bytes) are
recorded from the code BEFORE the change (tests/golden_nodelay.json) and must stay bit-for-bit identical after it.
Regenerate (only ever on purpose): python -m tests.nodelay_cases --write
All inputs are synthetic."""
import hashlib
import http.client
import json
import os
import sys

from ephemeris_service.core import Engine
from tests.common import ALL_BODIES, EPHE, FLAGS, SYN_PLACES, SYN_TIMES, Running

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden_nodelay.json")

# (name, method, path, body) — every route, every kind of error reply, a house request and a larger batch
CASES = [
    ("health", "GET", "/health", None),
    ("version", "GET", "/version", None),
    ("julday", "POST", "/v1/julday", {"year": 2026, "month": 12, "day": 17, "hour": 0.0}),
    ("julday_hour", "POST", "/v1/julday", {"year": 1990, "month": 6, "day": 15, "hour": 9.5}),
    ("revjul", "POST", "/v1/revjul", {"jd_ut": 2461026.5}),
    ("compute_all_bodies", "POST", "/v1/compute", {"times": SYN_TIMES[:4], "bodies": ALL_BODIES, "flags": FLAGS}),
    ("compute_houses", "POST", "/v1/compute", {"times": SYN_TIMES[2:5], "bodies": ALL_BODIES[:3], "flags": FLAGS,
                                              "lat": SYN_PLACES[1][0], "lon": SYN_PLACES[1][1], "house_system": "P"}),
    ("compute_batch_200", "POST", "/v1/compute", {"times": [2451545.0 + i * 3.25 for i in range(200)], "bodies": ALL_BODIES[:2], "flags": FLAGS}),
    ("bad_json", "POST", "/v1/julday", "{not json"),
    ("bad_input", "POST", "/v1/julday", {"year": "x"}),
    ("not_found_get", "GET", "/nope", None),
    ("not_found_post", "POST", "/v1/nope", {}),
]


def collect(run):
    """→ {name: {status, content_type, content_length, body_sha256, body_len, body (text if short)}} over ONE persistent connection."""
    out = {}
    for name, method, path, body in CASES:
        if isinstance(body, str):
            payload = body.encode("utf-8")
        elif body is None:
            payload = None
        else:
            payload = json.dumps(body, allow_nan=False).encode("utf-8")
        run.conn.request(method, path, body=payload, headers={"Content-Type": "application/json"} if payload is not None else {})
        r = run.conn.getresponse()
        data = r.read()
        out[name] = {"status": r.status, "content_type": r.getheader("Content-Type"), "content_length": r.getheader("Content-Length"),
                     "body_sha256": hashlib.sha256(data).hexdigest(), "body_len": len(data),
                     "body": data.decode("utf-8") if len(data) <= 400 else None}
    return out


def main():
    if "--write" not in sys.argv:
        print(__doc__)
        return
    run = Running(Engine(EPHE))
    try:
        got = collect(run)
    finally:
        run.close()
    with open(GOLDEN, "w", encoding="utf-8", newline="\n") as f:
        json.dump(got, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote", GOLDEN, len(got), "cases")


if __name__ == "__main__":
    main()
