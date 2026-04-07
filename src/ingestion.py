"""
Data ingestion layer.

Responsibilities:
    - Load raw events, persons, and relationships from source files.
    - In production this would be replaced by connectors to:
        * SEC EDGAR (IPO / acquisition filings)
        * press release wires (PRNewswire, Businesswire)
        * LinkedIn / Apollo / ZoomInfo
        * internal CRM
        * public records APIs
    - The rest of the pipeline only depends on the schemas returned here,
      so swapping sources is a local change.
"""

from __future__ import annotations

import json
from pathlib import Path

from src.schemas import Person, RawEvent, Relationship

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def load_persons(path: Path = DATA_DIR / "persons.json") -> list[Person]:
    return [Person(**row) for row in json.loads(path.read_text())]


def load_events(path: Path = DATA_DIR / "events.json") -> list[RawEvent]:
    return [RawEvent(**row) for row in json.loads(path.read_text())]


def load_relationships(path: Path = DATA_DIR / "relationships.json") -> list[Relationship]:
    return [Relationship(**row) for row in json.loads(path.read_text())]
