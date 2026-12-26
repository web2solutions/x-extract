"""Train under the shared model lease."""

import subprocess
import sys

from reservation import reserve

with reserve():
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
