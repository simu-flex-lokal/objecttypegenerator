"""Reading buildings from and writing results to the InfDB (PostgreSQL/PostGIS). Requires the extra ``infdb``.

Only this module knows SQL. The connection comes from the ``database`` section of the run configuration (see
``connect_to_infdb``); both adapters work on a plain SQLAlchemy engine, so they can also be used with any PostGIS
database holding the same tables.
"""

import os
import re
from importlib import resources
from typing import TYPE_CHECKING

import pandas as pd
import sqlalchemy
from sqlalchemy import text

from objecttypegenerator.adapters.parameter_files import DatabaseSettings
from objecttypegenerator.domain.errors import InputValidationError, ObjectTypeGeneratorError

if TYPE_CHECKING:
    from objecttypegenerator.application.pipeline import GenerationResult

TOOL_NAME = "objecttypegenerator"
BUILDINGS_TABLE, HOUSEHOLDS_TABLE = "buildings", "households"
PRIMARY_KEYS = {BUILDINGS_TABLE: ("building_objectid",), HOUSEHOLDS_TABLE: ("building_objectid", "haushalt_nr")}
IDENTIFIER_PATTERN = r"[a-z_][a-z0-9_]*"
AGS_PATTERN = r"\d{8}"
INSERT_CHUNK_ROWS = 1_000


class DatabaseError(ObjectTypeGeneratorError):
    """The InfDB could not be read or written."""


def connect_to_infdb(database: DatabaseSettings | None) -> sqlalchemy.Engine:
    """SQLAlchemy engine for the InfDB given in the ``database`` section of the run configuration."""
    if database is None:
        raise DatabaseError("The run configuration has no 'database' section")
    url = sqlalchemy.URL.create("postgresql+psycopg2", username=database.user, password=database.password,
                                host=database.host, port=database.port, database=database.name)
    engine = sqlalchemy.create_engine(url)
    try:
        with engine.connect():
            pass
    except sqlalchemy.exc.OperationalError as error:
        raise DatabaseError(f"Cannot connect to {url.render_as_string()}: {error.orig}") from error
    return engine


class InfdbBuildingSource:
    """``BuildingSource`` reading ``basedata.buildings``, the 100 m Zensus cell values and, where the InfDB tool
    ro-heat has run, the transmission heat loss and window replacement year of each building
    (``<heat_loss_schema>.buildings_rc`` and ``buildings_refurbished_status``). Where the Solarkataster NRW is
    loaded (infdb-import source ``solarkataster-nrw``), it adds the installable rooftop PV per building."""

    def __init__(self, engine: sqlalchemy.Engine, *, input_schema: str, heat_loss_schema: str = "ro_heat",
                 opendata_schema: str = "opendata") -> None:
        self._engine = engine
        self._input_schema = identifier(input_schema)
        self._heat_loss_schema = identifier(heat_loss_schema)
        self._buildings_query = _sql_file("select_buildings.sql").format(
            input_schema=self._input_schema, opendata_schema=identifier(opendata_schema))
        self._heat_loss_query = _sql_file("select_transmission_heat_losses.sql").format(
            input_schema=self._input_schema, heat_loss_schema=self._heat_loss_schema)
        self._opendata_schema = identifier(opendata_schema)
        self._roof_pv_query = _sql_file("select_roof_pv_potential.sql").format(
            input_schema=self._input_schema, opendata_schema=self._opendata_schema)

    def municipalities(self) -> list[str]:
        query = (f"SELECT DISTINCT gemeindeschluessel FROM {self._input_schema}.buildings "
                 "WHERE building_type IS NOT NULL ORDER BY gemeindeschluessel")
        return pd.read_sql(text(query), self._engine)["gemeindeschluessel"].astype(str).tolist()

    def load(self, ags: str) -> pd.DataFrame:
        """Buildings of ``ags``; without ro-heat results the columns ``transmission_heat_loss_w_per_k`` and
        ``window_replacement_year`` are missing, without the Solarkataster the column ``roof_pv_potential_kwp``."""
        parameters = {"ags": validated_ags(ags)}
        buildings = pd.read_sql(text(self._buildings_query), self._engine, params=parameters)
        if self._has_heat_losses():
            heat_losses = pd.read_sql(text(self._heat_loss_query), self._engine, params=parameters)
            buildings = buildings.merge(heat_losses, on="objectid", how="left")
        if self._has_roof_pv_potential():
            roof_pv = pd.read_sql(text(self._roof_pv_query), self._engine, params=parameters)
            buildings = buildings.merge(roof_pv, on="objectid", how="left")
        return buildings

    def _has_heat_losses(self) -> bool:
        return sqlalchemy.inspect(self._engine).has_table("buildings_rc", schema=self._heat_loss_schema)

    def _has_roof_pv_potential(self) -> bool:
        inspector = sqlalchemy.inspect(self._engine)
        return all(inspector.has_table(table, schema=self._opendata_schema)
                   for table in ("solarkataster_nrw_import", "solarkataster_nrw_pv_dach"))


class InfdbResultSink:
    """``ResultSink`` replacing a Gemeinde's rows in ``<output_schema>.buildings`` / ``.households``.

    Tables are created from the first result, so their columns follow the configured technologies; they get a
    primary key and an index on ``gemeindeschluessel``. Every write is one transaction, registered in
    ``public.changelog`` like the other InfDB tools, and recreates the map views ``buildings_map`` (footprints)
    and ``households_map`` (building centroids) that join the geometry of ``<input_schema>.buildings``.
    """

    def __init__(self, engine: sqlalchemy.Engine, *, output_schema: str, input_schema: str) -> None:
        self._engine = engine
        self._schema = identifier(output_schema)
        self._map_views = _sql_file("map_views.sql").format(output_schema=self._schema,
                                                             input_schema=identifier(input_schema))

    def write(self, result: "GenerationResult", ags: str) -> None:
        ags = validated_ags(ags)
        with self._engine.begin() as connection:
            connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {self._schema}"))
            changelog_id = _begin_changelog(connection, ags)
            for table, frame in ((HOUSEHOLDS_TABLE, result.households), (BUILDINGS_TABLE, result.buildings)):
                self._replace(connection, table, frame.assign(changelog_id=changelog_id), ags=ags)
            connection.execute(text(self._map_views))

    def _replace(self, connection: sqlalchemy.Connection, table: str, frame: pd.DataFrame, *, ags: str) -> None:
        existed = sqlalchemy.inspect(connection).has_table(table, schema=self._schema)
        if existed:
            connection.execute(text(f"DELETE FROM {self._schema}.{table} WHERE gemeindeschluessel = :ags"),
                               {"ags": ags})
        frame.to_sql(table, connection, schema=self._schema, if_exists="append", index=False, method="multi",
                     chunksize=INSERT_CHUNK_ROWS)
        if not existed:
            self._add_keys(connection, table)

    def _add_keys(self, connection: sqlalchemy.Connection, table: str) -> None:
        key = ", ".join(PRIMARY_KEYS[table])
        connection.execute(text(f"ALTER TABLE {self._schema}.{table} ADD PRIMARY KEY ({key})"))
        connection.execute(text(f"CREATE INDEX ON {self._schema}.{table} (gemeindeschluessel)"))


def identifier(name: str) -> str:
    """A schema or table name that is safe to insert into SQL text."""
    if not re.fullmatch(IDENTIFIER_PATTERN, name):
        raise InputValidationError(f"Not a valid SQL identifier: {name!r}")
    return name


def validated_ags(ags: str) -> str:
    if not re.fullmatch(AGS_PATTERN, ags):
        raise InputValidationError(f"Not an 8-digit Gemeindeschlüssel: {ags!r}")
    return ags


def _begin_changelog(connection: sqlalchemy.Connection, ags: str) -> int:
    query = text("SELECT public.fn_begin_changelog(:tool, :comment, session_user::TEXT, :ags, :process_id)")
    parameters = {"tool": TOOL_NAME, "comment": "Objekttypen", "ags": ags, "process_id": os.getpid()}
    return int(connection.execute(query, parameters).scalar_one())


def _sql_file(name: str) -> str:
    return (resources.files("objecttypegenerator") / "sql" / name).read_text(encoding="utf-8")
