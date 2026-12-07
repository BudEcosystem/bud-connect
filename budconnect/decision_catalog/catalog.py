#  -----------------------------------------------------------------------------
#  Copyright (c) 2024 Bud Ecosystem Inc.
#  #
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#  #
#      http://www.apache.org/licenses/LICENSE-2.0
#  #
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#  -----------------------------------------------------------------------------

"""Reading Bud-Decision-Runtime's ``models.json`` (bud-runtime spec 031 DM5, CONTRACTS C11).

Pure functions, no database: the seeder and the tests share them. ``rows`` turns a catalog into the rows of the
``decision_model`` table, one per Hugging Face repository that passes the seed filter (FRD D-49), each carrying the
``decision_options`` block budapp stores on its model and budsim / budcluster read (FRD D-52):

* the model's facts as the runtime counted them (``backbone``, ``layout``, limits, precision per device class);
* the option values it was verified with, kept to the keys its family accepts (``allowed_options``);
* the base checkpoints it loads (``bases``) at their pinned revisions (FRD D-53);
* the runtime release the facts belong to (``runtime``, ``engine_features``), so budsim writes a ``[limits]`` key
  only when that release reads it.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, Iterator, List, Mapping, Optional, Set, Tuple


SCHEMA = "bud-decision-runtime/models/1"

#: FRD D-49: licences that allow commercial use. ``other`` and an empty licence are unknown, so they are not seeded.
COMMERCIAL_LICENCES = frozenset(
    {
        "apache-2.0",
        "mit",
        "bsd-2-clause",
        "bsd-3-clause",
        "cc-by-4.0",
        "cc-by-sa-4.0",
        "cc0-1.0",
        "unlicense",
        "mpl-2.0",
        "openrail",
        "openrail++",
    }
)

#: the fields of a catalog entry that ``decision_options`` keeps (provenance -- licence, source, verification
#: records -- stays in bud-connect)
OPTION_FIELDS = (
    "name",
    "repo",
    "revision",
    "family",
    "bases",
    "keeps_state",
    "layout",
    "backbone",
    "max_row_tokens",
    "max_state_tokens",
    "max_row_readouts",
    "max_options",
    "max_questions",
    "types",
    "precision_by_device",
    "limits_by_device",
    "cost_basis",
    "measured",
)


class CatalogError(ValueError):
    """The catalog cannot be read as C11 describes it."""


def load(path: str) -> Dict[str, Any]:
    """Read a ``models.json``."""
    with open(path) as f:
        return json.load(f)


def repo_key(repo: Optional[str]) -> str:
    """Normalise a Hugging Face repository id as the lookup compares it.

    Lower case, no scheme or host (``huggingface.co``, ``hf.co``, ``www.``, ``hf://``), and only ``org/name``: a
    ``/tree/<rev>`` or ``/blob/...`` suffix of a pasted URL is dropped.
    """
    value = str(repo or "").strip().lower()
    value = re.sub(r"^(hf://|(https?://)?(www\.)?(huggingface\.co|hf\.co)/)", "", value)
    return "/".join(value.strip("/ ").split("/")[:2])


def seedable(entry: Mapping[str, Any]) -> Tuple[bool, str]:
    """Whether an entry is seeded (FRD D-49), and why not."""
    if not entry.get("repo"):
        return False, "the entry names no repository"
    if not entry.get("family"):
        return False, "the entry names no family"
    source = str(entry.get("source") or "huggingface").lower()
    if source != "huggingface":
        return False, f"its weights are on {source}, not Hugging Face (NG-15)"
    licence = str(entry.get("licence") or "").strip().lower()
    if licence not in COMMERCIAL_LICENCES:
        return False, f"its licence '{licence or 'unknown'}' is not on the commercial-use list"
    return True, ""


def _check(catalog: Mapping[str, Any]) -> Tuple[str, List[str]]:
    if catalog.get("schema") != SCHEMA:
        raise CatalogError(f"the catalog's schema is '{catalog.get('schema')}', not '{SCHEMA}'")
    engine: Mapping[str, Any] = catalog.get("engine") or {}
    if not isinstance(engine, Mapping):
        engine = {}
    version = str(engine.get("version") or "")
    if not version:
        raise CatalogError("the catalog names no engine version")
    return version, [str(f) for f in engine.get("features") or []]


def decision_options(
    entry: Mapping[str, Any], family: Mapping[str, Any], runtime: str, features: Iterable[str]
) -> Dict[str, Any]:
    """Build the block budapp stores on the model (FRD D-52)."""
    allowed = [str(k) for k in family.get("options") or []]
    out: Dict[str, Any] = {k: entry.get(k) for k in OPTION_FIELDS if k in entry}
    keeps_state = entry.get("keeps_state")
    out["keeps_state"] = bool(family.get("keeps_state", False) if keeps_state is None else keeps_state)
    out["options"] = {k: v for k, v in dict(entry.get("options") or {}).items() if k in allowed}
    out["bases"] = dict(entry.get("bases") or {})
    out["allowed_options"] = allowed
    out["runtime"] = runtime
    out["engine_features"] = list(features)
    return out


#: The engine whose rows list the decision families (``decision:<family>`` architecture keys, FRD D-41).
ENGINE_NAME = "bud-decision"


def listed_families(engines_json: Any) -> Set[str]:
    """Return the decision families some ``bud-decision`` row of ``engines.json`` lists (D-55: a key switches a wave on)."""
    with open(engines_json) as fh:
        engines = json.load(fh)
    out: Set[str] = set()
    for engine in engines if isinstance(engines, list) else []:
        if not isinstance(engine, Mapping) or engine.get("name") != ENGINE_NAME:
            continue
        for version in engine.get("versions") or []:
            for compat in version.get("compatibilities") or []:
                out.update(
                    str(key).split(":", 1)[1]
                    for key in compat.get("architecture") or []
                    if str(key).startswith("decision:")
                )
    return out


def _unlisted(entry: Mapping[str, Any], listed: Optional[Set[str]]) -> Optional[str]:
    if listed is not None and entry.get("family") not in listed:
        return f"no engine row lists its family '{entry.get('family')}' (it could be added but never deployed)"
    return None


def _families(catalog: Mapping[str, Any]) -> Mapping[str, Any]:
    families = catalog.get("families") or {}
    return families if isinstance(families, Mapping) else {}


def _walk(
    catalog: Mapping[str, Any], listed_families: Optional[Set[str]]
) -> Iterator[Tuple[Mapping[str, Any], Optional[Mapping[str, Any]], str]]:
    """Yield ``(entry, family, reason)`` for every entry: ``family`` when it is seeded, else why not (empty reason)."""
    families = _families(catalog)
    seen: Set[str] = set()
    for entry in catalog.get("models") or []:
        ok, reason = seedable(entry)
        family = families.get(entry.get("family")) if ok else None
        if ok and not isinstance(family, Mapping):
            ok, reason = False, f"its family '{entry.get('family')}' is not defined in the catalog"
        unlisted = _unlisted(entry, listed_families) if ok else None
        if unlisted:
            ok, reason = False, unlisted
        if ok:
            key = repo_key(entry["repo"])
            if key in seen:
                ok, reason = False, f"an earlier entry already seeds the repository '{key}'"
            seen.add(key)
        yield entry, (family if ok else None), reason


def rows(catalog: Mapping[str, Any], listed_families: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
    """Return the ``decision_model`` rows of a catalog: seedable entries, one per repository (the first wins).

    ``listed_families``: the families the engine rows list; an entry of any other family is left out (D-55). None
    seeds every family.
    """
    runtime, features = _check(catalog)
    out: List[Dict[str, Any]] = []
    for entry, family, _ in _walk(catalog, listed_families):
        if family is None:
            continue
        opts = decision_options(entry, family, runtime, features)
        out.append(
            {
                "repo": str(entry["repo"]),
                "repo_key": repo_key(entry["repo"]),
                "name": str(entry.get("name") or entry["repo"]),
                "revision": entry.get("revision"),
                "decision_family": str(entry["family"]),
                "keeps_state": opts["keeps_state"],
                "runtime_version": runtime,
                "licence": str(entry.get("licence") or ""),
                "decision_options": opts,
            }
        )
    return out


def skipped(catalog: Mapping[str, Any], listed_families: Optional[Set[str]] = None) -> List[Tuple[str, str]]:
    """``(repo, reason)`` for every entry ``rows`` leaves out, for the seeder's log."""
    return [
        (str(entry.get("repo") or entry.get("name")), reason)
        for entry, family, reason in _walk(catalog, listed_families)
        if family is None
    ]
