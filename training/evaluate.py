"""034/AC-023.2. Only an exact pass for the current local model enables inference."""

import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from reservation import reserve
from review import RULE

MODEL = "xcoach-review:034-v2"
POLICY = "catalog-name-v1-exact-42"


def digest():
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=10) as reply:
        return next(m["digest"] for m in json.load(reply)["models"] if m["name"] == MODEL)


def evaluate(path: Path) -> bool:
    with reserve() as directory:
        record = directory / "evaluation.json"
        record.unlink(missing_ok=True)
        cases = [json.loads(line)["messages"] for line in path.read_text().splitlines()]
        if len(cases) != 42 or any(c[0]["content"] != RULE for c in cases):
            raise ValueError("Expected the 42-case catalog holdout")
        if len({c[1]["content"] for c in cases}) != 42:
            raise ValueError("Repeated holdout case")
        if {c[-1]["content"] for c in cases} != {"APOIO", "CONFLITO", "LACUNA"}:
            raise ValueError("Incomplete labels")
        before = digest()
        hits = 0
        for case in cases:
            body = dict(
                model=MODEL, messages=case[:-1], stream=False, keep_alive=0,
                options=dict(temperature=0, num_ctx=512, num_predict=12, num_thread=2),
            )
            req = Request("http://127.0.0.1:11434/api/chat", json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
            with urlopen(req, timeout=120) as reply:
                result = json.load(reply)["message"]["content"].strip()
            if before != digest():
                raise ValueError("Model changed during evaluation")
            hits += result == case[-1]["content"]
        print(f"{hits}/{len(cases)}")
        report = dict(model=MODEL, digest=before, policy=POLICY, hits=hits, total=len(cases))
        pending = record.with_suffix(".tmp")
        pending.write_text(json.dumps(report))
        pending.replace(record)
        return hits == len(cases)


if __name__ == "__main__":
    sys.exit(0 if evaluate(Path(sys.argv[1])) else 1)
