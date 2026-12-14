"""Versionshistorie aus ``CHANGELOG.md`` (TA-V01–V05, HL-003).

``VERSION`` und ``CHANGELOG.md`` im Wurzelverzeichnis des Repositories sind die einzige Quelle.
Im Repository liegen beide zwei Ebenen über diesem Paket, im Container unter ``/`` (siehe
``backend/Dockerfile``).
"""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

ROOT = next(
    (d for d in (Path(__file__).resolve().parents[2], Path("/")) if (d / "VERSION").is_file()),
    Path(__file__).resolve().parents[2],
)

_HEADING = re.compile(
    r"^## \[(?P<version>\d+\.\d+\.\d+)\] - (?P<date>\d{4}-\d{2}-\d{2})(?: – (?P<title>.+))?$"
)
_SECTION = re.compile(r"^### (?P<name>.+)$")
_ITEM = re.compile(r"^- (?P<text>.+)$")


@dataclass(frozen=True)
class Release:
    version: str
    date: str
    title: str
    #: Abschnitt (z. B. „Hinzugefügt“) und Aufzählungspunkte
    sections: tuple[tuple[str, tuple[str, ...]], ...]

    @property
    def changes(self) -> tuple[str, ...]:
        return tuple(item for _, items in self.sections for item in items)


def read_version(root: Path = ROOT) -> str:
    return (root / "VERSION").read_text("utf-8").strip()


def parse(text: str) -> tuple[Release, ...]:
    """Liest Versionen nach „Keep a Changelog“. Text vor der ersten Version wird ignoriert."""
    releases: list[Release] = []
    current: dict | None = None
    section: list | None = None

    def close() -> None:
        if current is not None:
            releases.append(
                Release(
                    current["version"],
                    current["date"],
                    current["title"],
                    tuple((name, tuple(items)) for name, items in current["sections"]),
                )
            )

    for raw in text.splitlines():
        line = raw.rstrip()
        if heading := _HEADING.match(line):
            close()
            current = {
                "version": heading["version"],
                "date": heading["date"],
                "title": heading["title"] or "",
                "sections": [],
            }
            section = None
        elif line.startswith("## [Unreleased]"):
            close()
            current = section = None
        elif line.startswith("## "):
            raise ValueError(
                f"Versionsüberschrift nicht im Format „## [X.Y.Z] - JJJJ-MM-TT – Titel“: {line}"
            )
        elif current is None:
            continue
        elif sec := _SECTION.match(line):
            section = [sec["name"], []]
            current["sections"].append(section)
        elif (item := _ITEM.match(line)) and section is not None:
            section[1].append(item["text"])
    close()
    return tuple(releases)


@cache
def releases(root: Path = ROOT) -> tuple[Release, ...]:
    return parse((root / "CHANGELOG.md").read_text("utf-8"))


def version_key(version: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError:
        return ()


def releases_between(previous: str | None, current: str) -> list[Release]:
    """Bekannte Versionen nach `previous` bis einschließlich `current`, neueste zuerst."""
    low = version_key(previous) if previous else ()
    high = version_key(current)
    return [r for r in releases() if low < version_key(r.version) <= high]
