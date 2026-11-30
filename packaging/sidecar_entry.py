"""Frozen entry point for the OWVN JSON-RPC sidecar."""

from __future__ import annotations

import multiprocessing

from owvn_core.rpc import main


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
