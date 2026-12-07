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

"""The decision-model catalog API (bud-runtime spec 031 DM5, FRD D-51).

``GET /decision-models/{repo}`` is budmodel's lookup when a model is added by repository id: a hit means the
repository is a Bud-Decision-Runtime model, whatever its root ``config.json`` says.
"""

from typing import Optional

from budmicroframe.commons import logging
from fastapi import APIRouter, HTTPException, Query, status

from .schemas import DecisionModelListResponse, DecisionModelResponse
from .services import DecisionCatalogService


logger = logging.get_logger(__name__)

decision_catalog_router = APIRouter(prefix="/decision-models", tags=["Decision models"])


@decision_catalog_router.get("/", response_model=DecisionModelListResponse)
async def list_decision_models(
    family: Optional[str] = Query(None, description="Only this Bud-Decision-Runtime family"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
) -> DecisionModelListResponse:
    """List the catalogued decision models."""
    items, total = DecisionCatalogService.list(family=family, page=page, page_size=page_size)
    return DecisionModelListResponse(
        models=[DecisionModelResponse(**m) for m in items], total=total, page=page, page_size=page_size
    )


@decision_catalog_router.get("/{repo:path}", response_model=DecisionModelResponse)
async def get_decision_model(repo: str) -> DecisionModelResponse:
    """Return the catalog entry of a Hugging Face repository; 404 when the runtime does not serve it."""
    found = DecisionCatalogService.get(repo)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{repo} is not a catalogued decision model")
    return DecisionModelResponse(**found)
