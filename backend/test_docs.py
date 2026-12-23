import json
import re
import sqlite3
from pathlib import Path

from fastapi.routing import APIRoute

from app import app
from database import BoardDatabase

BACKEND = Path(__file__).parent
ROOT = BACKEND.parent
FRONTEND_SRC = ROOT / "frontend" / "src"

Schema = dict[str, dict[str, object]]
Relationships = set[tuple[str, str]]


def _documented_schema() -> tuple[Schema, Relationships]:
    document = json.loads((ROOT / "docs" / "database-schema.json").read_text())
    schema = {}
    for table in document["tables"]:
        columns = table["columns"]
        schema[table["name"]] = {
            "columns": [
                (column["name"], column["type"], column.get("primary_key", False), column["nullable"])
                for column in columns
            ],
            "foreign_keys": {
                (column["name"], column["references"]["table"], column["references"]["column"], column["references"]["on_delete"])
                for column in columns
                if "references" in column
            },
            "unique": {tuple(names) for names in table.get("unique_constraints", [])}
            | {(column["name"],) for column in columns if column.get("unique")},
            "indexes": {
                (index["name"], tuple(index["columns"]))
                for index in table.get("indexes", [])
            },
        }
    relationships = {
        (relationship["from"], relationship["to"])
        for relationship in document["relationships"]
    }
    return schema, relationships


def _actual_schema(path: Path) -> tuple[Schema, Relationships]:
    BoardDatabase(path).initialize()
    connection = sqlite3.connect(path)
    tables = [
        name
        for (name,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY rowid"
        )
    ]
    schema = {}
    for table in tables:
        indexes = connection.execute(f"PRAGMA index_list({table})").fetchall()

        def index_columns(name: str) -> tuple[str, ...]:
            return tuple(row[2] for row in connection.execute(f"PRAGMA index_info({name})"))

        schema[table] = {
            "columns": [
                (name, column_type, primary_key > 0, not (not_null or primary_key))
                for _, name, column_type, not_null, _, primary_key in connection.execute(
                    f"PRAGMA table_info({table})"
                )
            ],
            "foreign_keys": {
                (row[3], row[2], row[4], row[6])
                for row in connection.execute(f"PRAGMA foreign_key_list({table})")
            },
            "unique": {index_columns(row[1]) for row in indexes if row[3] == "u"},
            "indexes": {
                (row[1], index_columns(row[1])) for row in indexes if row[3] == "c"
            },
        }
    connection.close()
    relationships = {
        (f"{table}.{source}", f"{target_table}.{target}")
        for table, details in schema.items()
        for source, target_table, target, _ in details["foreign_keys"]
    }
    return schema, relationships


def test_schema_document_matches_the_database(tmp_path: Path) -> None:
    documented, documented_relationships = _documented_schema()
    actual, actual_relationships = _actual_schema(tmp_path / "kanban.sqlite3")

    assert list(documented) == list(actual)
    for table in actual:
        assert documented[table] == actual[table], table
    assert documented_relationships == actual_relationships


def test_backend_guide_lists_exactly_the_api_routes() -> None:
    guide = (BACKEND / "AGENTS.md").read_text()
    documented = set(re.findall(r"`(GET|POST|PATCH|DELETE) (/api/[^`]+)`", guide))
    routes = {
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }

    assert documented == routes


def test_guides_list_every_source_file() -> None:
    backend_guide = (BACKEND / "AGENTS.md").read_text()
    frontend_guide = (ROOT / "frontend" / "AGENTS.md").read_text()
    frontend_files = [
        path
        for folder in ("components", "lib")
        for path in (FRONTEND_SRC / folder).iterdir()
        if ".test." not in path.name
    ]

    assert [
        path.name for path in BACKEND.glob("*.py") if f"`{path.name}`" not in backend_guide
    ] == []
    assert [
        path.name
        for path in frontend_files
        if f"`src/{path.parent.name}/{path.name}`" not in frontend_guide
    ] == []
