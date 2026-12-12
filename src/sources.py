"""Lecture et validation du catalogue de sources.

Le catalogue (config/sources.yml) est la seule source de vérité sur les flux
suivis. Il est validé au chargement : une faute de frappe dans un identifiant
ou un identifiant en double casserait le lien entre les articles déjà stockés
et leur source, et cette rupture serait silencieuse. Mieux vaut échouer tout
de suite.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

# Un identifiant de source ne contient que des minuscules, des chiffres et des
# tirets : il sert de clé dans les fichiers Parquet et dans les noms de fichier.
ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

VALID_KINDS = {
    "press",          # presse malgache
    "international",  # média étranger avec une rubrique Madagascar
    "aggregator",     # agrégateur, republie d'autres sources
    "blog",
    "video",
    "podcast",
    "agenda",
    "social",
}


@dataclass(frozen=True)
class Source:
    id: str
    outlet: str
    section: str
    url: str
    kind: str
    lang: str
    enabled: bool
    editorial: bool

    @property
    def label(self) -> str:
        """Nom lisible, pour les journaux et les rapports."""
        return f"{self.outlet} — {self.section}"


def catalog_path(root: Path | None = None) -> Path:
    root = root or Path(__file__).resolve().parent.parent
    return root / "config" / "sources.yml"


def load_sources(path: Path | None = None, enabled_only: bool = True) -> list[Source]:
    """Charge le catalogue et le valide.

    enabled_only : ne renvoie que les flux activés. Mettre False pour les
    contrôles de santé, qui doivent aussi vérifier les flux en sommeil — un
    flux désactivé parce qu'il était mort peut être revenu.
    """
    path = path or catalog_path()
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))

    if not isinstance(raw, dict) or "sources" not in raw:
        raise ValueError(f"{path} : clé « sources » absente")

    sources: list[Source] = []
    seen_ids: set[str] = set()
    seen_urls: dict[str, str] = {}

    for index, entry in enumerate(raw["sources"], start=1):
        missing = {"id", "outlet", "section", "url", "kind", "lang"} - entry.keys()
        if missing:
            raise ValueError(
                f"{path} : entrée n°{index} — champs manquants : {sorted(missing)}"
            )

        source_id = entry["id"]
        if not ID_PATTERN.match(source_id):
            raise ValueError(
                f"{path} : identifiant « {source_id} » invalide — minuscules, "
                "chiffres et tirets uniquement"
            )
        if source_id in seen_ids:
            raise ValueError(f"{path} : identifiant « {source_id} » en double")
        seen_ids.add(source_id)

        if entry["kind"] not in VALID_KINDS:
            raise ValueError(
                f"{path} : « {source_id} » — kind « {entry['kind']} » inconnu. "
                f"Valeurs admises : {sorted(VALID_KINDS)}"
            )

        url = entry["url"]
        if url in seen_urls:
            raise ValueError(
                f"{path} : la même URL est déclarée deux fois, par "
                f"« {seen_urls[url]} » et « {source_id} »"
            )
        seen_urls[url] = source_id

        if not url.startswith(("http://", "https://")):
            raise ValueError(f"{path} : « {source_id} » — URL suspecte : {url}")

        sources.append(
            Source(
                id=source_id,
                outlet=entry["outlet"],
                section=entry["section"],
                url=url,
                kind=entry["kind"],
                lang=entry["lang"],
                enabled=bool(entry.get("enabled", True)),
                editorial=bool(entry.get("editorial", True)),
            )
        )

    if enabled_only:
        sources = [s for s in sources if s.enabled]

    return sources


def by_id(sources: list[Source]) -> dict[str, Source]:
    return {s.id: s for s in sources}
