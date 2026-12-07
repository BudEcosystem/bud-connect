"""The Bud-Decision-Runtime model catalog (bud-runtime spec 031 DM5, CONTRACTS C11, FRD D-49..D-53, TC-DO-26).

The runtime publishes ``models.json`` with each release: every model it serves, with its family, the option values
it was verified with, the base checkpoints it loads beside its own files, and the facts the sizing needs (backbone
counts, layout, limits and precision per device class). bud-connect seeds a pinned copy into its own table and
answers a lookup by Hugging Face repository id, which is how budmodel recognises a decision checkpoint whose root
``config.json`` would otherwise describe a chat model (a Qwen3.5 readout, a Gemma 4 E model).

What is tested here:

* the seed filter (D-49): Hugging Face repositories only, and only licences on the commercial-use list;
* ``decision_options``, the block budapp stores and budsim / budcluster read: the entry's facts plus the family's
  allowed option keys and the engine's features, so nothing downstream needs ``models.json`` itself;
* the seeder upserts by repository and removes the rows a newer pin dropped;
* the lookup route: 200 with ``decision_family`` and ``decision_options``, 404 for an unknown repository;
* the ``bud-decision`` engine rows list a ``decision:<family>`` key for every family the catalog seeds.
"""

import asyncio
import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from budconnect.decision_catalog import catalog as cat


ROOT = Path(__file__).resolve().parents[1] / "budconnect"
PINNED = ROOT / "seeders" / "data" / "decisions" / "runtime" / "models.json"
SOURCE = ROOT / "seeders" / "data" / "decisions" / "runtime" / "SOURCE.json"
ENGINES_JSON = ROOT / "seeders" / "data" / "engines.json"


def _catalog(**overrides: Any) -> Dict[str, Any]:
    """A two-family catalog in the runtime's own shape."""
    base = {
        "schema": "bud-decision-runtime/models/1",
        "engine": {"version": "0.3.0", "features": ["max_row_tokens", "cache_salt"]},
        "families": {
            "code_readout": {"options": ["name", "max_options", "max_questions", "base", "prompt"], "keeps_state": False},
            "kev": {"options": ["name", "base", "max_state", "state_cache_mb"], "keeps_state": True},
        },
        "models": [
            _model("Amber 4B", "MLukauskas/amber-4b", "code_readout", bases={"base": {"repo": "Qwen/Qwen3.5-4B", "revision": "abc"}}),
            _model("Kev 0.8B", "jaredpalmer/kev-0.8b", "kev", keeps_state=True, options={"state_cache_mb": 512}),
            _model("NC model", "someone/nc", "code_readout", licence="cc-by-nc-4.0"),
            _model("GitHub only", "someone/gh", "code_readout", source="github"),
            _model("Unknown licence", "someone/unknown", "code_readout", licence=""),
        ],
        "incomplete": [],
    }
    base.update(overrides)
    return base


def _model(name: str, repo: str, family: str, **over: Any) -> Dict[str, Any]:
    entry = {
        "name": name,
        "repo": repo,
        "revision": "f0e429e79927d3bb1d83ba6a21a333e48255f2bb",
        "family": family,
        "options": {"prompt": "llm2jev"} if family == "code_readout" else {},
        "bases": {},
        "source": "huggingface",
        "licence": "apache-2.0",
        "layout": {"kind": "per_question", "readings": 1, "row_overhead": 81, "rows_packed": True},
        "keeps_state": False,
        "max_row_tokens": 32768,
        "max_state_tokens": 0,
        "max_row_readouts": 255,
        "types": ["choice", "noul"],
        "max_options": 255,
        "max_questions": 64,
        "backbone": {"kind": "qwen3_5", "params_total": 4336263680, "hidden": 2560},
        "precision_by_device": {"gpu_large": "mixed16", "gpu_no_kernels": "float32"},
        "limits_by_device": {"cpu_amx": {"max_auto_backlog_ms": 2000.0}},
        "cost_basis": {"cpu": "layer_width"},
        "measured": {},
    }
    entry.update(over)
    return entry


# --------------------------------------------------------------------------------------------- seed filter (D-49)


def test_only_hugging_face_models_with_a_commercial_licence_are_seeded():
    rows = cat.rows(_catalog())
    assert [r["repo"] for r in rows] == ["MLukauskas/amber-4b", "jaredpalmer/kev-0.8b"]


@pytest.mark.parametrize(
    "licence, seeded",
    [("apache-2.0", True), ("MIT", True), ("bsd-3-clause", True), ("cc-by-nc-4.0", False), ("other", False),
     ("", False), (None, False), ("cc-by-nc-nd-4.0", False)],
)
def test_the_licence_rule(licence, seeded):
    ok, reason = cat.seedable(_model("m", "o/m", "code_readout", licence=licence))
    assert ok is seeded
    assert ok or "licence" in reason


def test_a_github_or_gguf_model_is_skipped_with_its_reason():
    for source in ("github", "gguf"):
        ok, reason = cat.seedable(_model("m", "o/m", "code_readout", source=source))
        assert not ok and source in reason


def test_an_entry_without_a_repository_or_family_is_skipped():
    assert not cat.seedable(_model("m", "", "code_readout"))[0]
    assert not cat.seedable(_model("m", "o/m", ""))[0]


def test_a_model_whose_family_the_catalog_does_not_define_is_skipped():
    catalog = _catalog()
    catalog["models"].append(_model("Orphan", "o/orphan", "nosuchfamily"))
    assert "o/orphan" not in {r["repo"] for r in cat.rows(catalog)}


# --------------------------------------------------------------------------------------- decision_options (C11)


def test_decision_options_carry_the_facts_the_sizing_and_the_render_read():
    catalog = _catalog()
    (amber,) = [r for r in cat.rows(catalog) if r["repo"] == "MLukauskas/amber-4b"]
    opts = amber["decision_options"]
    assert amber["decision_family"] == "code_readout"
    assert opts["family"] == "code_readout"
    assert opts["repo"] == "MLukauskas/amber-4b"
    assert opts["revision"] == "f0e429e79927d3bb1d83ba6a21a333e48255f2bb"
    assert opts["options"] == {"prompt": "llm2jev"}
    assert opts["allowed_options"] == ["name", "max_options", "max_questions", "base", "prompt"]
    assert opts["bases"] == {"base": {"repo": "Qwen/Qwen3.5-4B", "revision": "abc"}}
    assert opts["runtime"] == "0.3.0"
    assert opts["engine_features"] == ["max_row_tokens", "cache_salt"]
    for key in ("backbone", "layout", "precision_by_device", "limits_by_device", "cost_basis", "measured",
                "max_row_tokens", "max_state_tokens", "max_options", "max_questions", "types", "keeps_state"):
        assert key in opts, key
    # Provenance stays out: budapp's model row is not where licences or verification records live
    assert "licence" not in opts and "source" not in opts and "verified" not in opts


def test_keeps_state_follows_the_model_and_falls_back_to_its_family():
    catalog = _catalog()
    by_repo = {r["repo"]: r for r in cat.rows(catalog)}
    assert by_repo["jaredpalmer/kev-0.8b"]["keeps_state"] is True
    assert by_repo["MLukauskas/amber-4b"]["keeps_state"] is False
    # An entry that omits it takes the family's
    catalog["models"][1].pop("keeps_state")
    assert {r["repo"]: r for r in cat.rows(catalog)}["jaredpalmer/kev-0.8b"]["keeps_state"] is True


def test_an_option_value_the_family_does_not_accept_is_dropped_at_seed():
    """budcluster renders only allowed keys too; dropping here keeps the stored block honest."""
    catalog = _catalog()
    catalog["models"][0]["options"] = {"prompt": "llm2jev", "temperature": 1.0}
    (amber,) = [r for r in cat.rows(catalog) if r["repo"] == "MLukauskas/amber-4b"]
    assert amber["decision_options"]["options"] == {"prompt": "llm2jev"}


def test_repository_ids_compare_without_case():
    """Hugging Face ids are case-insensitive; a user typing ``mlukauskas/Amber-4B`` must find the entry."""
    assert cat.repo_key("MLukauskas/amber-4b") == cat.repo_key(" mlukauskas/Amber-4B/ ")
    assert cat.repo_key("https://huggingface.co/MLukauskas/amber-4b") == cat.repo_key("MLukauskas/amber-4b")


def test_a_catalog_of_another_schema_is_refused():
    with pytest.raises(cat.CatalogError, match="schema"):
        cat.rows(_catalog(schema="something/else/9"))


def test_a_catalog_without_an_engine_version_is_refused():
    with pytest.raises(cat.CatalogError, match="engine"):
        cat.rows(_catalog(engine={"features": []}))


# --------------------------------------------------------------------------------------------- the pinned copy


def test_the_pinned_catalog_loads_and_names_its_source():
    source = json.loads(SOURCE.read_text())
    assert source["repository"] == "BudEcosystem/Bud-Decision-Runtime"
    assert len(source["commit"]) == 40
    rows = cat.rows(cat.load(PINNED))
    assert len(rows) > 100
    assert all(r["decision_options"]["allowed_options"] for r in rows)
    assert len({cat.repo_key(r["repo"]) for r in rows}) == len(rows), "one row per repository"


def test_the_pinned_catalog_seeds_no_github_model_and_no_non_commercial_licence():
    raw = cat.load(PINNED)
    seeded = {r["repo"] for r in cat.rows(raw)}
    for model in raw["models"]:
        if model["source"] != "huggingface" or model["licence"] not in cat.COMMERCIAL_LICENCES:
            assert model["repo"] not in seeded


# ------------------------------------------------------------------------------------------------- the seeder


class _FakeCRUD:
    """The CRUD the seeder writes through, in memory."""

    def __init__(self, existing: List[Dict[str, Any]] = ()):
        self.rows: Dict[str, Dict[str, Any]] = {cat.repo_key(r["repo"]): dict(r) for r in existing}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def upsert_many(self, rows):
        for row in rows:
            self.rows[cat.repo_key(row["repo"])] = dict(row)
        return len(rows)

    def delete_absent(self, keep):
        gone = [k for k in self.rows if k not in keep]
        for k in gone:
            del self.rows[k]
        return len(gone)


def test_the_seeder_upserts_and_drops_what_a_newer_pin_left_out(monkeypatch, tmp_path):
    from budconnect.seeders import decision_catalog as seeder_mod

    path = tmp_path / "models.json"
    path.write_text(json.dumps(_catalog()))
    fake = _FakeCRUD(existing=[{"repo": "old/model", "decision_family": "laya"}])
    monkeypatch.setattr(seeder_mod, "DecisionModelCRUD", lambda: fake)
    monkeypatch.setattr(seeder_mod, "CATALOG_PATH", str(path))
    monkeypatch.setattr(seeder_mod, "ENGINES_PATH", _engines(tmp_path, ["code_readout", "kev"]))
    asyncio.run(seeder_mod.DecisionCatalogSeeder().seed())
    assert set(fake.rows) == {cat.repo_key("MLukauskas/amber-4b"), cat.repo_key("jaredpalmer/kev-0.8b")}


def test_the_seeder_leaves_out_a_family_no_engine_row_lists(monkeypatch, tmp_path):
    from budconnect.seeders import decision_catalog as seeder_mod

    path = tmp_path / "models.json"
    path.write_text(json.dumps(_catalog()))
    fake = _FakeCRUD()
    monkeypatch.setattr(seeder_mod, "DecisionModelCRUD", lambda: fake)
    monkeypatch.setattr(seeder_mod, "CATALOG_PATH", str(path))
    monkeypatch.setattr(seeder_mod, "ENGINES_PATH", _engines(tmp_path, ["code_readout"]))
    asyncio.run(seeder_mod.DecisionCatalogSeeder().seed())
    assert set(fake.rows) == {cat.repo_key("MLukauskas/amber-4b")}


def _engines(tmp_path, families: List[str]) -> str:
    """An ``engines.json`` whose one ``bud-decision`` row lists ``families``."""
    path = tmp_path / "engines.json"
    keys = [f"decision:{family}" for family in families]
    path.write_text(json.dumps([{"name": cat.ENGINE_NAME, "versions": [{"compatibilities": [{"architecture": keys}]}]}]))
    return str(path)


def test_the_seeder_is_registered():
    from budconnect.seeders import seeders

    assert "decision_catalog" in seeders


# ------------------------------------------------------------------------------------------------- the route


def _routes(found: Dict[str, Dict[str, Any]], monkeypatch):
    from budconnect.decision_catalog import routes

    class _Service:
        @staticmethod
        def get(repo):
            return found.get(cat.repo_key(repo))

        @staticmethod
        def list(family=None, page=1, page_size=50):
            items = [v for v in found.values() if family in (None, v["decision_family"])]
            return items[(page - 1) * page_size : page * page_size], len(items)

    monkeypatch.setattr(routes, "DecisionCatalogService", _Service)
    return routes


def _row(repo: str, family: str) -> Dict[str, Any]:
    return {"repo": repo, "name": repo, "decision_family": family, "keeps_state": False, "revision": "r",
            "runtime_version": "0.3.0", "decision_options": {"family": family, "repo": repo}}


def test_lookup_by_repository_returns_the_family_and_options(monkeypatch):
    routes = _routes({cat.repo_key("vllm-sr/d3-lite"): _row("vllm-sr/d3-lite", "code_readout")}, monkeypatch)
    body = asyncio.run(routes.get_decision_model("VLLM-SR/d3-lite")).model_dump()
    assert body["decision_family"] == "code_readout"
    assert body["decision_options"]["repo"] == "vllm-sr/d3-lite"


def test_lookup_of_an_unknown_repository_is_a_404(monkeypatch):
    from fastapi import HTTPException

    routes = _routes({}, monkeypatch)
    with pytest.raises(HTTPException) as err:
        asyncio.run(routes.get_decision_model("someone/chat-model"))
    assert err.value.status_code == 404


def test_list_filters_by_family(monkeypatch):
    routes = _routes({cat.repo_key("a/x"): _row("a/x", "laya"), cat.repo_key("b/y"): _row("b/y", "kev")}, monkeypatch)
    body = asyncio.run(routes.list_decision_models(family="kev", page=1, page_size=50)).model_dump()
    assert [m["repo"] for m in body["models"]] == ["b/y"] and body["total"] == 1


def test_the_lookup_route_is_registered_after_the_list():
    """``/{repo:path}`` would swallow ``/`` if it came first; and the app mounts the router."""
    from budconnect.decision_catalog import routes

    paths = [r.path for r in routes.decision_catalog_router.routes]
    assert paths.index("/decision-models/") < paths.index("/decision-models/{repo:path}")
    assert "decision_catalog_router" in (Path(__file__).resolve().parents[1] / "budconnect" / "main.py").read_text()


# ------------------------------------------------------------------------------------------ engine rows (D-55)


def _bud_decision() -> Dict[str, Any]:
    for entry in json.loads(ENGINES_JSON.read_text()):
        if entry.get("name") == "bud-decision":
            return entry
    raise AssertionError("bud-decision is not in engines.json")


def test_the_engine_rows_list_every_family_the_catalog_seeds():
    """A seeded model whose family has no key could be added but never sized: budsim finds no engine for it."""
    raw = cat.load(PINNED)
    families = {r["decision_family"] for r in cat.rows(raw, listed_families=cat.listed_families(ENGINES_JSON))}
    for version in _bud_decision()["versions"]:
        (compat,) = version["compatibilities"]
        keys = set(compat["architecture"])
        assert {f"decision:{f}" for f in families} <= keys
        assert all(k.startswith("decision:") for k in keys)


def _release(version: str) -> tuple:
    return tuple(int(p) for p in version.split("-")[0].split(".") if p.isdigit())


def test_the_engine_rows_never_run_a_release_newer_than_the_catalog():
    """The catalog's facts belong to its release; a row may run an older one (budsim then uses none of its features).

    Each row's image is the release it names, so the version budsim compares is the one that runs.
    """
    raw = cat.load(PINNED)
    for version in _bud_decision()["versions"]:
        assert _release(version["version"]) <= _release(raw["engine"]["version"])
        assert version["container_image"].endswith(":" + version["version"])


def test_state_keeping_families_are_listed_only_with_the_salt():
    """D-43/D-56: a family that keeps states shares them across tenants without the runtime's cache salt.

    A row has the salt only when the catalog lists it AND the row runs the catalog's release: the catalog's features
    are its own release's (Bud-Decision-Runtime#16: v0.2.0 has no salt; v0.2.1 has).
    """
    raw = cat.load(PINNED)
    keeps = {f for f, spec in raw["families"].items() if spec.get("keeps_state")}
    for version in _bud_decision()["versions"]:
        has_salt = "cache_salt" in (raw["engine"].get("features") or []) and _release(version["version"]) >= _release(
            raw["engine"]["version"]
        )
        (compat,) = version["compatibilities"]
        listed = {k.split(":", 1)[1] for k in compat["architecture"]}
        if not has_salt:
            assert not listed & keeps, f"{version['version']} lists state-keeping families without the salt"


def test_only_models_of_a_listed_family_are_seeded():
    """A model whose family no engine row lists could be added but never deployed: it is not seeded (D-55)."""
    catalog = _catalog()
    listed = {"code_readout"}
    rows = cat.rows(catalog, listed_families=listed)
    assert rows and {r["decision_family"] for r in rows} <= listed
    reasons = dict(cat.skipped(catalog, listed_families=listed))
    assert any("no engine row lists" in reason for reason in reasons.values())


def test_the_listed_families_are_those_engines_json_lists():
    listed = cat.listed_families(ENGINES_JSON)
    assert listed == {k.split(":", 1)[1] for v in _bud_decision()["versions"] for c in v["compatibilities"] for k in c["architecture"]}
    assert listed and all(":" not in f for f in listed)




def test_the_rows_run_the_pinned_release_and_list_every_seedable_family():
    """The pin is a release's own asset and the rows run that release, so every family it seeds is deployable.

    That includes the state-keeping ones: the release carries the tenant salt (D-56).
    """
    raw = cat.load(PINNED)
    assert "cache_salt" in raw["engine"]["features"]
    assert json.loads(SOURCE.read_text())["release"] == "v" + raw["engine"]["version"]
    seedable = {r["decision_family"] for r in cat.rows(raw)}
    for version in _bud_decision()["versions"]:
        assert version["version"] == raw["engine"]["version"]
        (compat,) = version["compatibilities"]
        assert {k.split(":", 1)[1] for k in compat["architecture"]} == seedable
