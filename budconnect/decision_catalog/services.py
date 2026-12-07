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

"""Reads of the decision-model catalog."""

from typing import Any, Dict, List, Optional, Tuple

from .catalog import repo_key
from .crud import DecisionModelCRUD
from .schemas import DecisionModelResponse


class DecisionCatalogService:
    """Lookup by repository and listing."""

    @staticmethod
    def get(repo: str) -> Optional[Dict[str, Any]]:
        """Return the catalog entry of a repository (case-insensitive), or None."""
        with DecisionModelCRUD() as crud:
            row = crud.get_by_key(repo_key(repo))
            return DecisionModelResponse.model_validate(row).model_dump() if row is not None else None

    @staticmethod
    def list(family: Optional[str] = None, page: int = 1, page_size: int = 50) -> Tuple[List[Dict[str, Any]], int]:
        """Return a page of entries, optionally of one family."""
        with DecisionModelCRUD() as crud:
            items, total = crud.page(family, page, page_size)
            return [DecisionModelResponse.model_validate(r).model_dump() for r in items], total
