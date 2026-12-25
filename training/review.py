"""034/T-001. Prepare MLX chat examples from the public compound-name projection only."""

import hashlib
import json
import sys
from pathlib import Path

RULE = (
    "Classifique o nome do catálogo. Responda apenas APOIO se as fontes citam "
    "o nome exato, CONFLITO se divergem e LACUNA se não há citação."
)


def examples(rows):
    groups = {"train": [], "valid": [], "test": []}
    names = {row["name"].strip() for row in rows if row["name"].strip()}
    ordered = sorted(names, key=lambda n: (hashlib.sha256(n.casefold().encode()).digest(), n))
    seen = set()
    for name in ordered:
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        index = len(seen)
        target = "test" if index % 10 == 0 else "valid" if index % 10 == 1 else "train"
        if len(groups[target]) >= (399 if target == "train" else 42):
            continue
        for source, label in (
            ([name, name], "APOIO"),
            ([name, "Outra identidade"], "CONFLITO"),
            ([], "LACUNA"),
            ([name], "APOIO"),
            ([name + " XR", name], "CONFLITO"),
            ([name, name + " 2"], "CONFLITO"),
            ([name, name, name], "APOIO"),
        ):
            prompt = json.dumps({"nome": name, "fontes": source}, ensure_ascii=False)
            groups[target].append(
                {
                    "name": name,
                    "messages": [
                        {"role": "system", "content": RULE},
                        {"role": "user", "content": prompt},
                        {"role": "assistant", "content": label},
                    ],
                }
            )
    if not all(groups.values()):
        raise ValueError("Insufficient distinct names for independent validation")
    return groups


if __name__ == "__main__":
    source = Path(sys.argv[1]) / "tools/seed/data/compounds.json"
    destination = Path(sys.argv[2])
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    for split, items in examples(json.loads(source.read_text())).items():
        with (destination / f"{split}.jsonl").open("w") as out:
            for item in items:
                print(json.dumps({"messages": item["messages"]}, ensure_ascii=False), file=out)
        print(split, len(items))
