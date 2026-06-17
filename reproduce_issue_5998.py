#!/usr/bin/env python
"""Reproduction for beets issue #5998 — lyrics import errors (tekstowo).

https://github.com/beetbox/beets/issues/5998

Run from the beets repo root inside the dev venv:

    .venv/bin/python reproduce_issue_5998.py

It demonstrates three things, using beets' own code:

1. tekstowo.pl returns HTTP 403 for the beets User-Agent (the real defect).
2. Sending an empty User-Agent avoids the 403 (the proposed fix works).
3. The scary `AttributeError: module 'requests' has no attribute
   'JSONDecodeError'` from the original report only happens on an *outdated*
   `requests`; on a supported install (requests >= 2.32.5) the error handler
   degrades the failure to a single warning instead of crashing the import.
"""

import logging
import sys

import requests

import beets.logging as beets_logging
from beetsplug._utils.requests import TimeoutAndRetrySession
from beetsplug.lyrics import LyricsRequestHandler

SEARCH_URL = "https://www.tekstowo.pl/szukaj,School+Supertramp.html"

# beets uses a {}-style logger; mirror that so warn("...{}", exc) formats cleanly.
logging.basicConfig(level=logging.WARNING, format="    [%(levelname)s] %(message)s")


def banner(n, text):
    print(f"\n{'=' * 70}\n{n}. {text}\n{'=' * 70}")


def main():
    print(f"beets uses requests {requests.__version__} "
          f"(JSONDecodeError present: {hasattr(requests, 'JSONDecodeError')})")

    session = TimeoutAndRetrySession()
    beets_ua = session.headers["User-Agent"]

    # ---- 1. Reproduce the 403 with the beets User-Agent -------------------
    banner(1, "tekstowo blocks the beets User-Agent")
    print(f"    User-Agent sent by beets: {beets_ua!r}")
    try:
        session.get(SEARCH_URL)
        print("    UNEXPECTED: request succeeded (ban may have been lifted)")
    except requests.exceptions.HTTPError as exc:
        print(f"    -> reproduced: HTTP {exc.response.status_code} for {SEARCH_URL}")

    # ---- 2. The proposed fix: send an empty User-Agent --------------------
    banner(2, "Empty User-Agent avoids the ban (proposed fix)")
    try:
        r = session.get(SEARCH_URL, headers={"User-Agent": ""})
        print(f"    -> success: HTTP {r.status_code} (final url: {r.url})")
    except requests.exceptions.HTTPError as exc:
        print(f"    still blocked: HTTP {exc.response.status_code}")

    # A throwaway handler so we can exercise handle_request() directly.
    class _Handler(LyricsRequestHandler):
        _log = beets_logging.getLogger("repro")

    handler = _Handler()

    # ---- 3a. On modern requests the handler degrades gracefully -----------
    banner("3a", "Supported install: failure becomes one warning")
    with handler.handle_request():
        raise requests.exceptions.HTTPError("403 Client Error: Forbidden")
    print("    -> import continued; only a warning was logged (no crash)")

    # ---- 3b. Simulate the reporter's outdated requests --------------------
    banner("3b", "Outdated requests: the handler itself crashes")
    saved = requests.JSONDecodeError
    del requests.JSONDecodeError  # pretend we are on requests < 2.27
    try:
        with handler.handle_request():
            raise requests.exceptions.HTTPError("403 Client Error: Forbidden")
        print("    no crash")
    except AttributeError as exc:
        print(f"    -> reproduced original crash: {type(exc).__name__}: {exc}")
    finally:
        requests.JSONDecodeError = saved


if __name__ == "__main__":
    sys.exit(main())
