"""Download of the MaStR bulk export with open-mastr into its SQLite database."""

import sqlite3
from pathlib import Path

import pandas as pd

from objecttypegenerator.adapters.mastr_derive import DEFAULT_DATABASE
from objecttypegenerator.domain.errors import ObjectTypeGeneratorError

MULTI_VALUE_FIELD = "ZusaetzlicheMerkmaleDerFlaecheUndDerAktuellenFlaechennutzung"
EXPECTED_VIEWS = ("solar_extended", "storage_extended", "storage_units")


def download_mastr(database: Path = DEFAULT_DATABASE) -> None:
    """Fails if a table stayed empty: open-mastr logs errors per file and still reports success."""
    from open_mastr import Mastr
    from open_mastr.xml_download import utils_write_to_database as writer

    cleanse = writer.cleanse_bulk_data
    writer.cleanse_bulk_data = lambda df, *args, **kwargs: cleanse(comma_separated_multi_values(df), *args, **kwargs)
    Mastr().download(data=["solar", "storage"])
    require_rows(database)


def comma_separated_multi_values(units: pd.DataFrame) -> pd.DataFrame:
    """The export separates the catalogue ids of this field by spaces (since 26.2), open-mastr 1.0 expects commas."""
    if MULTI_VALUE_FIELD not in units.columns:
        return units
    return units.assign(**{MULTI_VALUE_FIELD: units[MULTI_VALUE_FIELD].astype("string").str.replace(
        r"\s+", ",", regex=True)})


def require_rows(database: Path) -> None:
    with sqlite3.connect(database) as connection:
        for view in EXPECTED_VIEWS:
            if not connection.execute(f"SELECT EXISTS (SELECT 1 FROM {view})").fetchone()[0]:
                raise ObjectTypeGeneratorError(f"MaStR download incomplete: {view} is empty in {database}")
