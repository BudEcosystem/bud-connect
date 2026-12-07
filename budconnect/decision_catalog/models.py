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

"""The decision-model catalog table (bud-runtime spec 031 DM5, CONTRACTS C11)."""

from typing import Any, Dict, Optional
from uuid import uuid4

from budmicroframe.shared.psql_service import PSQLBase, TimestampMixin
from sqlalchemy import Boolean, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column


class DecisionModel(PSQLBase, TimestampMixin):
    """One Hugging Face repository Bud-Decision-Runtime serves, as its pinned ``models.json`` lists it.

    ``repo_key`` is the repository id lower-cased (Hugging Face ids are case-insensitive), the lookup key.
    ``decision_options`` is the block budapp stores on its model (FRD D-52).
    """

    __tablename__ = "decision_model"

    id: Mapped[str] = mapped_column(UUID, primary_key=True, default=uuid4, nullable=False)
    repo: Mapped[str] = mapped_column(String, nullable=False)
    repo_key: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    revision: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    decision_family: Mapped[str] = mapped_column(String, nullable=False, index=True)
    keeps_state: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    runtime_version: Mapped[str] = mapped_column(String, nullable=False)
    licence: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    decision_options: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
