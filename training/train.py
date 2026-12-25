"""Serialize Mac training with catalog inference and refuse memory pressure."""

import fcntl
import os
import subprocess
import sys
from pathlib import Path

directory = Path.home() / ".cache" / "xcoach-lake"
directory.mkdir(mode=0o700, parents=True, exist_ok=True)
with (directory / "model.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if sys.platform == "darwin":
        pressure = subprocess.check_output(
            ["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"], text=True
        )
        if pressure.strip() != "1":
            raise SystemExit("Training deferred under memory pressure")
    os.nice(15)
    os.environ.update(OMP_NUM_THREADS="2", VECLIB_MAXIMUM_THREADS="2")
    subprocess.run(
        [
            "mlx_lm.lora",
            "--train",
            "--mask-prompt",
            "--grad-checkpoint",
            "--batch-size",
            "1",
            "--num-layers",
            "4",
            "--max-seq-length",
            "192",
            "--iters",
            "120",
            "--learning-rate",
            "0.00006",
            "--steps-per-eval",
            "30",
            "--val-batches",
            "18",
            "--save-every",
            "30",
            "--seed",
            "352",
            "--model",
            sys.argv[1],
            "--data",
            sys.argv[2],
            "--adapter-path",
            sys.argv[3],
        ],
        check=True,
    )
