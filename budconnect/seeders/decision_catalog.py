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

"""Seed the decision-model catalog from the pinned ``models.json`` (bud-runtime spec 031 DM5, WP-DM5.2).

The pin is ``data/decisions/runtime/models.json`` (its origin in ``SOURCE.json``). The table follows the pin: rows
a newer pin no longer lists are removed, so a model the runtime dropped cannot be added any more.
"""

import logging
import os

from ..decision_catalog import catalog
from ..decision_catalog.crud import DecisionModelCRUD
from .base import BaseSeeder


logger = logging.getLogger(__name__)

CATALOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "decisions", "runtime", "models.json")
#: the engine rows: a model is seeded only when a ``bud-decision`` row lists its family (D-55)
ENGINES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "engines.json")


class DecisionCatalogSeeder(BaseSeeder):
    """Writes ``decision_model`` from the pinned catalog."""

    async def seed(self) -> None:
        """Upsert every seedable entry and drop the rest."""
        raw = catalog.load(CATALOG_PATH)
        listed = catalog.listed_families(ENGINES_PATH)
        rows = catalog.rows(raw, listed_families=listed)
        for repo, reason in catalog.skipped(raw, listed_families=listed):
            logger.debug("decision catalog: %s not seeded: %s", repo, reason)
        if not listed or not rows:
            # No engine row lists a family, or nothing passed the filter: far likelier a broken engines.json or pin
            # than a runtime that dropped every model, so keep the catalog rather than empty it.
            logger.warning(
                "decision catalog: %d of %d models seedable (%d families listed); not removing any rows",
                len(rows),
                len(raw.get("models") or []),
                len(listed),
            )
        with DecisionModelCRUD() as crud:
            written = crud.upsert_many(rows)
            removed = crud.delete_absent({r["repo_key"] for r in rows}) if listed and rows else 0
        logger.info(
            "decision catalog: %d models from runtime %s (%d skipped, %d removed)",
            written,
            raw["engine"]["version"],
            len(raw.get("models") or []) - len(rows),
            removed,
        )
