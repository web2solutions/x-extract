"""One compound per chemistry key. A shared stem is not identity."""

from dataclasses import dataclass

from x_extract.evidence import IdentityRecord


@dataclass(frozen=True, slots=True)
class Cluster:
    identity: str
    record_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ClusterResult:
    clusters: tuple[Cluster, ...]
    collisions: tuple[tuple[str, str], ...]
    non_compounds: tuple[str, ...]


def normalize_name(name: str) -> str:
    return " ".join(name.casefold().replace("-", " ").split())


def cluster_records(records: tuple[IdentityRecord, ...]) -> ClusterResult:
    compounds = [record for record in records if record.kind == "compound"]
    non_compounds = tuple(record.record_id for record in records if record.kind != "compound")
    parent = list(range(len(compounds)))
    collisions: list[tuple[str, str]] = []

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    for left in range(len(compounds)):
        for right in range(left + 1, len(compounds)):
            if _keys_contradict(compounds[left], compounds[right]):
                if _same_name(compounds[left], compounds[right]):
                    collisions.append((compounds[left].record_id, compounds[right].record_id))
                continue
            if _shared_key(compounds[left], compounds[right]) or _same_name(
                compounds[left], compounds[right]
            ):
                union(left, right)

    grouped: dict[int, list[IdentityRecord]] = {}
    for index, record in enumerate(compounds):
        grouped.setdefault(find(index), []).append(record)
    clusters = tuple(
        Cluster(
            identity=_identity_of(members),
            record_ids=tuple(item.record_id for item in members),
        )
        for members in grouped.values()
    )
    return ClusterResult(clusters, tuple(collisions), non_compounds)


def _key(record: IdentityRecord, attr: str) -> str | None:
    value = getattr(record, attr)
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _keys_contradict(left: IdentityRecord, right: IdentityRecord) -> bool:
    for attr in ("cid", "cas", "inchikey"):
        left_key = _key(left, attr)
        right_key = _key(right, attr)
        if left_key is not None and right_key is not None and left_key != right_key:
            return True
    return False


def _shared_key(left: IdentityRecord, right: IdentityRecord) -> bool:
    for attr in ("cid", "cas", "inchikey"):
        left_key = _key(left, attr)
        right_key = _key(right, attr)
        if left_key is not None and left_key == right_key:
            return True
    return False


def _same_name(left: IdentityRecord, right: IdentityRecord) -> bool:
    name = normalize_name(left.name)
    return name != "" and name == normalize_name(right.name)


def _identity_of(members: list[IdentityRecord]) -> str:
    for attr, prefix in (("cid", "cid"), ("cas", "cas"), ("inchikey", "inchikey")):
        for member in members:
            key = _key(member, attr)
            if key is not None:
                return f"{prefix}:{key}"
    return f"name:{normalize_name(members[0].name)}"
