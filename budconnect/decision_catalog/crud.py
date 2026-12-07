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

"""CRUD for the decision-model catalog."""

from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from budmicroframe.commons import logging
from budmicroframe.shared.psql_service import CRUDMixin
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from ..commons.upsert import conflict_set_clause
from .models import DecisionModel


logger = logging.get_logger(__name__)

#: the columns an upsert rewrites (everything but the key and the id)
UPDATABLE = (
    "repo",
    "name",
    "revision",
    "decision_family",
    "keeps_state",
    "runtime_version",
    "licence",
    "decision_options",
)


class DecisionModelCRUD(CRUDMixin[DecisionModel, None, None]):
    """CRUD for ``decision_model``."""

    __model__ = DecisionModel

    def __init__(self) -> None:
        """Initialise with the model class."""
        super().__init__(self.__model__)

    def upsert_many(self, rows: Iterable[Dict[str, Any]]) -> int:
        """Insert or update rows by ``repo_key``; returns how many were written."""
        rows = list(rows)
        if not rows:
            return 0
        session = self.get_session()
        try:
            stmt = insert(self.__model__).values(rows)
            changes = {col: getattr(stmt.excluded, col) for col in UPDATABLE}
            stmt = stmt.on_conflict_do_update(
                index_elements=["repo_key"], set_=conflict_set_clause(stmt, changes, ["repo_key"])
            )
            session.execute(stmt)
            session.commit()
            return len(rows)
        except SQLAlchemyError:
            session.rollback()
            logger.exception("Failed to upsert decision models")
            raise
        finally:
            self.cleanup_session(session)

    def delete_absent(self, keep: Set[str]) -> int:
        """Delete the rows whose ``repo_key`` a newer catalog no longer lists."""
        session = self.get_session()
        try:
            result = session.execute(delete(self.__model__).where(self.__model__.repo_key.notin_(keep)))
            session.commit()
            return int(result.rowcount or 0)
        except SQLAlchemyError:
            session.rollback()
            logger.exception("Failed to delete absent decision models")
            raise
        finally:
            self.cleanup_session(session)

    def get_by_key(self, repo_key: str) -> Optional[DecisionModel]:
        """Return the row of one repository, or None."""
        session = self.get_session()
        try:
            return session.query(self.__model__).filter(self.__model__.repo_key == repo_key).one_or_none()
        finally:
            self.cleanup_session(session)

    def page(self, family: Optional[str], page: int, page_size: int) -> Tuple[List[DecisionModel], int]:
        """Return a page of rows, optionally of one family, ordered by repository."""
        session = self.get_session()
        try:
            query = session.query(self.__model__)
            if family:
                query = query.filter(self.__model__.decision_family == family)
            total = query.count()
            items = query.order_by(self.__model__.repo_key).offset((page - 1) * page_size).limit(page_size).all()
            return items, total
        finally:
            self.cleanup_session(session)
