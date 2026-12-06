from x_extract.evidence import IdentityRecord
from x_extract.identity import cluster_records, normalize_name


def test_testosterone_and_enanthate_stay_two() -> None:
    records = (
        IdentityRecord("a", "testosterone", "compound", cas="58-22-0"),
        IdentityRecord("b", "testosterone enanthate", "compound", cas="315-37-7"),
    )
    result = cluster_records(records)
    assert len(result.clusters) == 2


def test_same_cid_clusters() -> None:
    records = (
        IdentityRecord("a", "peptide one", "compound", cid="1"),
        IdentityRecord("b", "peptide two", "compound", cid="1"),
    )
    result = cluster_records(records)
    assert len(result.clusters) == 1
    assert len(result.clusters[0].record_ids) == 2


def test_normalize_name() -> None:
    assert normalize_name("Peptide-One") == normalize_name("peptide one")



def test_similar_names_without_keys_stay_apart() -> None:
    records = (
        IdentityRecord("a", "Alpha Compound", "compound"),
        IdentityRecord("b", "Alpha-Compound", "compound"),
    )
    result = cluster_records(records)
    assert len(result.clusters) == 2