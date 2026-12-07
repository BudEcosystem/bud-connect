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

"""Schemas of the decision-model catalog API."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class DecisionModelResponse(BaseModel):
    """One catalogued decision model: what budmodel records for a repository it adds (FRD D-51, D-52)."""

    model_config = ConfigDict(from_attributes=True)

    repo: str
    name: str
    revision: Optional[str] = None
    decision_family: str
    keeps_state: bool = False
    runtime_version: str
    decision_options: Dict[str, Any]


class DecisionModelListResponse(BaseModel):
    """A page of the catalog."""

    models: List[DecisionModelResponse]
    total: int
    page: int
    page_size: int
