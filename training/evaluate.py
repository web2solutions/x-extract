"""Require exact output on each reserved review example."""

import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

cases = [json.loads(line)["messages"] for line in Path(sys.argv[1]).read_text().splitlines()]
hits = 0
for case in cases:
    body = dict(
        model="xcoach-review:034-v2",
        messages=case[:-1],
        stream=False,
        keep_alive="10s",
        options=dict(temperature=0, num_ctx=512, num_predict=12, num_thread=2),
    )
    with urlopen(
        Request(
            "http://127.0.0.1:11434/api/chat",
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        ),
        timeout=120,
    ) as reply:
        result = json.load(reply)["message"]["content"].strip()
    if result != case[-1]["content"]:
        print(case[-1]["content"], repr(result))
    hits += result == case[-1]["content"]
print(f"{hits}/{len(cases)}")
sys.exit(0 if hits == len(cases) in (18, 42) else 1)
