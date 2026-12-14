"""Reading buildings from the InfDB (PostgreSQL/PostGIS). Requires the extra ``infdb``.

Only this module knows SQL. The connection comes from the ``database`` section of the run configuration (see
``connect_to_infdb``); the adapter works on a plain SQLAlchemy engine, so it can also be used with any PostGIS
database holding the same tables. In the simuflex pipeline the orchestrator reads the InfDB itself; this adapter
stays for hochlauf's coupling until it calls simuflex (D5).
"""

import re
from importlib import resources

import pandas as pd
import sqlalchemy
from sqlalchemy import text

from objecttypegenerator.adapters.parameter_files import DatabaseSettings
from objecttypegenerator.application.input_schema import empty_surfaces
from objecttypegenerator.domain.errors import InputValidationError, ObjectTypeGeneratorError

IDENTIFIER_PATTERN = r"[a-z_][a-z0-9_]*"
AGS_PATTERN = r"\d{8}"


class DatabaseError(ObjectTypeGeneratorError):
    """The InfDB could not be read."""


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
    """``BuildingSource`` reading ``basedata.buildings`` and the 100 m Zensus cell values. Where the Solarkataster
    NRW is loaded (infdb-import source ``solarkataster-nrw``), it adds the installable rooftop PV per building.

    It reads no LOD2 surfaces: the InfDB adapter of the orchestrator simuflex provides them, so buildings read here
    have no envelope and their heat pumps stay unsized.
    """

    def __init__(self, engine: sqlalchemy.Engine, *, input_schema: str, opendata_schema: str = "opendata") -> None:
        self._engine = engine
        self._input_schema = identifier(input_schema)
        self._buildings_query = _sql_file("select_buildings.sql").format(
            input_schema=self._input_schema, opendata_schema=identifier(opendata_schema))
        self._opendata_schema = identifier(opendata_schema)
        self._roof_pv_query = _sql_file("select_roof_pv_potential.sql").format(
            input_schema=self._input_schema, opendata_schema=self._opendata_schema)

    def municipalities(self) -> list[str]:
        """Gemeindeschlüssel of all Gemeinden with residential buildings."""
        query = (f"SELECT DISTINCT gemeindeschluessel FROM {self._input_schema}.buildings "
                 "WHERE building_type IS NOT NULL ORDER BY gemeindeschluessel")
        return pd.read_sql(text(query), self._engine)["gemeindeschluessel"].astype(str).tolist()

    def load(self, ags: str) -> pd.DataFrame:
        """Buildings of ``ags``; without the Solarkataster the column ``roof_pv_potential_kwp`` is missing."""
        parameters = {"ags": validated_ags(ags)}
        buildings = pd.read_sql(text(self._buildings_query), self._engine, params=parameters)
        if self._has_roof_pv_potential():
            roof_pv = pd.read_sql(text(self._roof_pv_query), self._engine, params=parameters)
            buildings = buildings.merge(roof_pv, on="objectid", how="left")
        return buildings

    def load_surfaces(self, ags: str) -> pd.DataFrame:
        """No surfaces (see the class docstring)."""
        validated_ags(ags)
        return empty_surfaces()

    def _has_roof_pv_potential(self) -> bool:
        inspector = sqlalchemy.inspect(self._engine)
        return all(inspector.has_table(table, schema=self._opendata_schema)
                   for table in ("solarkataster_nrw_import", "solarkataster_nrw_pv_dach"))


def identifier(name: str) -> str:
    """A schema or table name that is safe to insert into SQL text."""
    if not re.fullmatch(IDENTIFIER_PATTERN, name):
        raise InputValidationError(f"Not a valid SQL identifier: {name!r}")
    return name


def validated_ags(ags: str) -> str:
    if not re.fullmatch(AGS_PATTERN, ags):
        raise InputValidationError(f"Not an 8-digit Gemeindeschlüssel: {ags!r}")
    return ags


def _sql_file(name: str) -> str:
    return (resources.files("objecttypegenerator") / "sql" / name).read_text(encoding="utf-8")
