"""Start the SB-70 service with a factory from fake_engine (test helper only).

Usage: python run_service.py <factory name>. Configuration comes from the same
environment variables as the real service. The root logger is set to DEBUG in
this HTTP process; fake_engine.load_debug does the same inside the worker.
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fake_engine  # noqa: E402
import piper_service  # noqa: E402

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG, stream=sys.stderr, force=True)
    sys.exit(piper_service.main(getattr(fake_engine, sys.argv[1])))
