"""LatentBud engine rows (bud-runtime FRD-027 §21, FRD-037).

LatentBud 0.4.0 enforces bounded admission and batching. Its rows list ``bounded_batching`` so budsim sizes it with its
LatentBud plan and budcluster renders the four limits; the 0.3.1 rows stay without it and keep today's behaviour. 0.4.0
also serves ``/v1/rerank`` for a one-label cross-encoder head. 0.5.0 adds similarity rerank for embedders on the same
rows, and comes last so a fresh seed makes it the newest version budsim is offered.
"""

import json
import pathlib

import pytest

from budconnect.engine.schemas import KV_FEATURES, check_kv_features


ENGINES_JSON = pathlib.Path(__file__).parent.parent / "budconnect" / "seeders" / "data" / "engines.json"


def _versions():
    engines = [e for e in json.loads(ENGINES_JSON.read_text()) if e["name"] == "latentbud"]
    assert len(engines) == 1
    return engines[0]["versions"]


def test_bounded_batching_is_a_known_feature():
    """Accept the feature name in seeds and the engine API."""
    assert "bounded_batching" in KV_FEATURES
    assert check_kv_features(["bounded_batching"]) == ["bounded_batching"]


@pytest.mark.parametrize("version", ["0.4.0", "0.5.0"])
def test_bounded_versions_are_listed_for_cuda_and_cpu_at_the_released_images(version):
    """List 0.4.0 and 0.5.0 on CUDA and CPU, bounded, serving rerank."""
    rows = {v["device_architecture"]: v for v in _versions() if v["version"] == version}
    assert set(rows) == {"CUDA", "CPU"}
    for device, row in rows.items():
        assert row["container_image"] == f"registry.bud.studio/runtime/latentbud-{device.lower()}:{version}"
        assert row["kv_features"] == ["bounded_batching"]
        assert row["compatibilities"][0]["supported_endpoints"] == ["EMBEDDING", "CLASSIFY", "RERANK"]


def test_0_5_0_is_seeded_last_for_each_device():
    """Seed 0.5.0 after every other row of its device: the newest row is the version budsim is offered."""
    for device in ("CUDA", "CPU"):
        versions = [v["version"] for v in _versions() if v["device_architecture"] == device]
        assert versions[-1] == "0.5.0"


def test_older_rows_keep_unbounded_behaviour():
    """Keep pre-0.4.0 rows unbounded (D-8)."""
    for row in _versions():
        if row["version"] not in ("0.4.0", "0.5.0"):
            assert "bounded_batching" not in (row.get("kv_features") or [])


def test_vllm_lists_the_llm_reranker_architectures():
    """List the seq-cls architectures vLLM serves decoder rerankers under (FRD-037 §6.1, D-7)."""
    engines = [e for e in json.loads(ENGINES_JSON.read_text()) if e["name"] == "vllm"]
    for row in engines[0]["versions"]:
        if row["version"] == "0.12.0":
            listed = set(row["compatibilities"][0]["architecture"])
            assert {
                "Qwen3ForSequenceClassification",
                "Qwen2ForSequenceClassification",
                "GemmaForSequenceClassification",
            } <= listed
