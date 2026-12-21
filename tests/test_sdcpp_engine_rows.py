"""stable-diffusion.cpp engine rows (bud-runtime spec 035, CONTRACTS C11, WP-IG1.3, TC-IG-04).

A diffusion checkpoint (SD1.x, SD2.x, SDXL) has no root ``config.json`` naming an HF architecture class. budmodel
detects the family from ``model_index.json`` or the tensor names and budsim asks ``/engine/get-compatible-engines``
for ``model_architecture = "diffusion:<family>"``, keeping only the rows whose engine is ``sdcpp``. These rows are
what makes that lookup answer. They are dormant on any budsim that does not ask for ``diffusion:*``.

The seed file is read as data and ``engine/crud.py`` as source, as ``test_decision_engine_rows`` does: the CRUD
reaches the ORM and cannot be imported standalone.
"""

import json
import pathlib

import pytest


ROOT = pathlib.Path(__file__).parent.parent / "budconnect"
ENGINES_JSON = ROOT / "seeders" / "data" / "engines.json"
CRUD = ROOT / "engine" / "crud.py"

#: the engine name budsim's `engine_ops/sdcpp.py` and budcluster's `ENGINE_PROCESSORS` both key on
ENGINE_NAME = "sdcpp"
#: spec 035 IG1: the UNet families the simulator calibrates (served on CUDA and CPU)
UNET = ["diffusion:sd1", "diffusion:sd2", "diffusion:sdxl"]
#: spec 035 IG3 (D-16) and IG4.2 (D-20): the DiT families; FLUX.1-schnell, FLUX.2 klein and Z-Image-Turbo have CPU
#: runs, Qwen Image is GPU-only
CPU_DIT = ["diffusion:flux1", "diffusion:flux2", "diffusion:zimage"]
DIT = CPU_DIT + ["diffusion:qwenimage"]
#: spec 035 IG4.3 (FR-IG-22): the newer families, each entered after its own L40S run; PixArt and ERNIE-Image also
#: have CPU runs. `diffusion:sd3` (SD3 in diffusers layout) stays out (D-18); SD3.5 enters as `sd35` (IG4.2 imports).
IG43_CPU = ["diffusion:pixart", "diffusion:ernie"]
IG43_CUDA = [
    "diffusion:pixart",
    "diffusion:longcat",
    "diffusion:ernie",
    "diffusion:chroma",
    "diffusion:boogu",
    "diffusion:hidream",
    "diffusion:ovis",
    "diffusion:qwenimage21",
    "diffusion:krea2",
    "diffusion:flux1dev",
    "diffusion:sd35",
    "diffusion:flux3",
    "diffusion:moss",
    "diffusion:fibo2",
    "diffusion:lens",
    "diffusion:radiance",
    "diffusion:l2p",
    "diffusion:minit2i",
    "diffusion:ph3",
    "diffusion:minimaxh3",
    "diffusion:anima",
    "diffusion:mage",
    "diffusion:ideogram4",
    "diffusion:llada",
    "diffusion:ming",
    "diffusion:iris",
    "diffusion:nucleus",
]
ARCHITECTURES = {"CUDA": UNET + DIT + IG43_CUDA, "CPU": UNET + CPU_DIT + IG43_CPU}
#: `bud-v0.3.0`: bud/main with upstream bb5af6a merged and gaia's patches ported (IG4.1, D-19)
VERSIONS = {"CUDA": "0.3.0", "CPU": "0.3.0"}
IMAGES = {
    "CUDA": f"registry.bud.studio/runtime/sdcpp-cuda:{VERSIONS['CUDA']}",
    "CPU": f"registry.bud.studio/runtime/sdcpp-cpu:{VERSIONS['CPU']}",
}


def _engines():
    return json.loads(ENGINES_JSON.read_text())


def _engine(name):
    for entry in _engines():
        if entry.get("name") == name:
            return entry
    raise AssertionError(f"{name} is not in engines.json")


def test_the_engine_is_listed_once():
    assert [e["name"] for e in _engines()].count(ENGINE_NAME) == 1


def test_the_engine_is_listed_for_cuda_and_cpu_at_the_fork_images():
    versions = _engine(ENGINE_NAME)["versions"]
    assert len(versions) == 2
    assert {v["device_architecture"]: v["container_image"] for v in versions} == IMAGES
    assert {v["device_architecture"]: v["version"] for v in versions} == VERSIONS


def test_every_version_lists_exactly_the_diffusion_family_keys():
    for version in _engine(ENGINE_NAME)["versions"]:
        (compatibility,) = version["compatibilities"]
        assert compatibility["architecture"] == ARCHITECTURES[version["device_architecture"]]
        assert compatibility["supported_endpoints"] == ["IMAGE_GENERATION"]
        # No KV feature, no parser rule: the engine holds no KV cache and answers no chat
        assert compatibility["features"] == []
        assert "kv_features" not in version
        assert not any(k.endswith("parser_type") for k in compatibility)


def test_the_engine_carries_no_parser_rules():
    assert not _engine(ENGINE_NAME).get("parser_rules")


@pytest.mark.parametrize("engine", ["vllm", "latentbud", "bud-decision", "tensorzero"])
def test_no_llm_or_other_engine_lists_a_diffusion_key(engine):
    """TC-IG-04: no LLM architecture gets sdcpp, and no other engine answers `diffusion:*`."""
    for version in _engine(engine)["versions"]:
        for compatibility in version["compatibilities"]:
            assert not any(str(a).startswith("diffusion:") for a in compatibility.get("architecture", []))


def test_the_keys_name_no_hf_architecture_class():
    classes = {
        arch
        for version in _engine("vllm")["versions"]
        for compatibility in version["compatibilities"]
        for arch in compatibility["architecture"]
    }
    assert not classes & set(UNET + DIT)


def test_the_rows_are_architecture_matched_never_endpoint_matched():
    """A non-empty architecture list keeps these rows off the endpoint query.

    Were they endpoint-matched, every model whose endpoints include IMAGE_GENERATION (a hosted DALL-E entry, a
    multimodal LLM) would be offered sdcpp.
    """
    for version in _engine(ENGINE_NAME)["versions"]:
        for compatibility in version["compatibilities"]:
            assert compatibility["architecture"]
    source = CRUD.read_text()
    endpoint_query = source[source.index("# Query 2: Endpoint-based matching") : source.index("# Apply optional")]
    assert "jsonb_array_length" in endpoint_query and "== 0" in endpoint_query


def test_the_architecture_match_is_exact_string_containment():
    """budsim asks for `diffusion:<family>` lowercased; the CRUD matches `%"<arch>"%`, so `diffusion:sd1` never
    matches a hypothetical `diffusion:sd1x` and the quotes are part of the pattern."""
    source = CRUD.read_text()
    arch_query = source[: source.index("# Query 2: Endpoint-based matching")]
    assert '%"' in arch_query and '"%' in arch_query
