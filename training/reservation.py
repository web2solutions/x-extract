"""One local lease shared by MLX, evaluation and the Go reader."""

import fcntl
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

DIRECTORY = Path.home() / ".cache" / "xcoach-lake"


@contextmanager
def reserve(directory: Path = DIRECTORY):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "model.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if sys.platform == "darwin":
            pressure = subprocess.check_output(
                ["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"], text=True
            )
            if pressure.strip() != "1":
                raise SystemExit("Deferred under memory pressure")
        os.nice(15)
        os.environ.update(OMP_NUM_THREADS="2", VECLIB_MAXIMUM_THREADS="2")
        yield directory
