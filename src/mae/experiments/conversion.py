"""Profil tabulaire réversible JSON–CSV MAE, version 1."""

import csv
import io
import json
from collections.abc import Callable, Iterable
from math import isfinite

PROFILE = "mae.tabular-json-csv/1"
COLUMNS = ("id", "text", "flag", "number")
TYPES = ((int,), (str, type(None)), (bool,), (int, float, type(None)))
MAX_TEXT_LENGTH = 8192
type Cell = int | str | bool | float | None
type Row = dict[str, Cell]


def rows(count: int) -> Iterable[Row]:
    texts = (None, "", 'virgule, guillemet " et retour\r\n', "é漢🙂 \\ n:")
    numbers = (None, 0, 2**60 + 1, -0.0, 1.25, -19)
    for index in range(count):
        yield dict(
            id=index,
            text=texts[index % len(texts)],
            flag=index % 2 == 0,
            number=numbers[index % len(numbers)],
        )


def _unique_pairs(pairs: list[tuple[str, Cell]]) -> Row:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Clé JSON dupliquée")
    return result


def _encode(value: Cell) -> str:
    if value is None:
        return "n:"
    if type(value) is str:
        # Le profil utilise des scalaires Unicode encodables en UTF-8.
        if len(value) > MAX_TEXT_LENGTH:
            raise ValueError("Texte hors des limites du profil")
        value.encode("utf-8")
        return "s:" + value
    if type(value) is bool:
        return "b:1" if value else "b:0"
    if type(value) is int:
        return f"i:{value}"
    if type(value) is float and isfinite(value):
        return f"f:{value!r}"
    raise ValueError("Valeur hors profil")


def _decode(cell: str, types: tuple[type, ...]) -> Cell:
    tag, _, body = cell.partition(":")
    if tag == "n":
        value = None
    elif tag == "s":
        value = body
    elif tag == "b":
        value = body == "1"
    elif tag == "i":
        value = int(body)
    elif tag == "f":
        value = float(body)
    else:
        raise ValueError("Balise CSV inconnue")
    if type(value) not in types or _encode(value) != cell:
        raise ValueError("Cellule CSV hors profil")
    return value


def json_bytes(data: Iterable[Row]) -> bytes:
    return json.dumps(
        list(data),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _checkpoint(index: int, check: Callable[[], None] | None) -> None:
    if check is not None and index % 256 == 0:
        check()


def json_to_csv(data: bytes, check: Callable[[], None] | None = None) -> bytes:
    records = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs)
    if not isinstance(records, list):
        raise ValueError("Tableau JSON requis")
    target = io.StringIO(newline="")
    writer = csv.writer(target, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for index, row in enumerate(records):
        _checkpoint(index, check)
        if not isinstance(row, dict) or row.keys() != set(COLUMNS):
            raise ValueError("Champs hors profil")
        if any(type(row[key]) not in types for key, types in zip(COLUMNS, TYPES)):
            raise ValueError("Type de champ hors profil")
        writer.writerow(_encode(row[key]) for key in COLUMNS)
    return target.getvalue().encode("utf-8")


def csv_to_json(data: bytes, check: Callable[[], None] | None = None) -> bytes:
    reader = csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True)
    try:
        if next(reader, None) != list(COLUMNS):
            raise ValueError("En-tête CSV hors profil")
        records = []
        for index, row in enumerate(reader):
            _checkpoint(index, check)
            if len(row) != len(COLUMNS):
                raise ValueError("Nombre de colonnes invalide")
            records.append(
                {
                    key: _decode(cell, types)
                    for key, cell, types in zip(COLUMNS, row, TYPES)
                }
            )
    except csv.Error as error:
        raise ValueError("CSV invalide") from error
    return json_bytes(records)
