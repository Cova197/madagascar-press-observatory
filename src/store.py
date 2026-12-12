"""Stockage des articles : brut immuable, puis table dérivée.

DEUX NIVEAUX, ET POURQUOI

  data/raw/AAAA-MM-JJ.jsonl
      Une ligne JSON par observation : ce qu'un flux a montré, au moment où
      il l'a montré. Ce fichier n'est jamais réécrit, seulement complété.
      C'est la source de vérité : s'il reste, tout le reste peut être
      reconstruit. On y garde même les doublons évidents, parce que savoir
      qu'un article est passé par trois flux à trois moments est une donnée
      en soi.

  data/articles/AAAA-MM-JJ.parquet
      La table dédupliquée, un fichier par jour de PUBLICATION. C'est un
      dérivé : supprimable et reconstructible à tout moment depuis le brut.

Ce découpage n'est pas de la coquetterie, il résout un problème concret. Le
dépôt est public et versionné par Git, qui conserve chaque version de chaque
fichier. Un fichier mensuel réécrit à chaque collecte ferait grossir
l'historique de plusieurs dizaines de mégaoctets par mois, pour des données
qui ne changent pas. Un JSONL qui ne fait que s'allonger se compresse très
bien en delta, et un Parquet journalier n'est réécrit que le jour où il bouge,
puis figé pour toujours.

ARTICLE VU EN RETARD

Un article publié le 1er peut n'apparaître dans un flux que le 2. Il
appartient au fichier du 1er. La consolidation reconstruit donc toujours les
derniers jours glissants, pas seulement celui du jour.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from normalize import mg_day

# Nombre de jours reconstruits à chaque consolidation. Sept jours couvrent
# largement le retard observé des flux, tout en gardant la consolidation
# rapide et le nombre de fichiers réécrits faible.
REBUILD_WINDOW_DAYS = 7

SCHEMA = pa.schema([
    ("article_id", pa.string()),
    ("url", pa.string()),
    ("outlet", pa.string()),
    ("source_ids", pa.list_(pa.string())),
    ("sections", pa.list_(pa.string())),
    ("feed_categories", pa.list_(pa.string())),
    ("title", pa.string()),
    ("summary", pa.string()),
    ("published_utc", pa.timestamp("us", tz="UTC")),
    ("published_is_estimated", pa.bool_()),
    ("day_mg", pa.string()),
    ("first_seen_utc", pa.timestamp("us", tz="UTC")),
    ("last_seen_utc", pa.timestamp("us", tz="UTC")),
    ("lang", pa.string()),
    ("kind", pa.string()),
    ("editorial", pa.bool_()),
])


def data_root(root: Path | None = None) -> Path:
    return (root or Path(__file__).resolve().parent.parent) / "data"


def raw_path(day: str, root: Path | None = None) -> Path:
    return data_root(root) / "raw" / f"{day}.jsonl"


def articles_path(day: str, root: Path | None = None) -> Path:
    return data_root(root) / "articles" / f"{day}.parquet"


# ───────────────────────────── niveau brut ──────────────────────────────────

def append_raw(observations: Iterable[dict], root: Path | None = None) -> int:
    """Ajoute des observations au fichier brut du jour d'observation.

    Les lignes sont écrites telles quelles, sans déduplication : c'est le rôle
    de la consolidation. Le fichier est ouvert en ajout, donc une collecte
    interrompue laisse un fichier valide, tronqué à la dernière ligne
    complète.
    """
    observations = list(observations)
    if not observations:
        return 0

    today = mg_day(datetime.now(timezone.utc))
    path = raw_path(today, root)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("a", encoding="utf-8") as handle:
        for obs in observations:
            handle.write(json.dumps(obs, ensure_ascii=False, sort_keys=True) + "\n")

    return len(observations)


def read_raw(days: list[str], root: Path | None = None) -> list[dict]:
    """Relit les observations brutes de plusieurs jours d'observation.

    Une ligne illisible (collecte coupée en plein écriture, disque plein) est
    ignorée et signalée, sans faire échouer la lecture : perdre une
    observation est préférable à perdre la journée.
    """
    observations: list[dict] = []
    for day in days:
        path = raw_path(day, root)
        if not path.exists():
            continue
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                observations.append(json.loads(line))
            except json.JSONDecodeError:
                print(f"  ! ligne illisible ignorée : {path.name}:{line_number}")
    return observations


# ───────────────────────── niveau dédupliqué ────────────────────────────────

def merge_observations(observations: Iterable[dict]) -> list[dict]:
    """Fusionne les observations en un article par URL canonique.

    Les règles de fusion, et leur raison :

      source_ids, sections, feed_categories
          Union. C'est tout l'intérêt de suivre les flux par rubrique : un
          article vu dans « politique » et dans « général » garde l'étiquette
          « politique », qui vient du journal lui-même.

      title, summary
          La version la plus longue. Les flux de rubrique tronquent parfois
          le titre ou le chapô ; la version longue est la plus informative, et
          jamais fautive.

      published_utc
          La date réelle la plus ancienne. Une date estimée (absente du flux,
          remplacée par l'heure d'observation) ne chasse jamais une date
          réelle.

      editorial
          Vrai dès qu'un seul flux éditorial l'a montré. Un article vu à la
          fois dans « société » et dans « nécrologie » est traité comme un
          article.
    """
    grouped: dict[str, list[dict]] = defaultdict(list)
    for obs in observations:
        if obs.get("article_id"):
            grouped[obs["article_id"]].append(obs)

    merged: list[dict] = []
    for article_id, group in grouped.items():
        source_ids, sections, categories = set(), set(), set()
        for obs in group:
            source_ids.add(obs["source_id"])
            if obs.get("section"):
                sections.add(obs["section"])
            for category in obs.get("feed_categories") or []:
                categories.add(category)

        title = max((obs.get("title") or "" for obs in group), key=len)
        summary = max((obs.get("summary") or "" for obs in group), key=len)

        real_dates = [
            obs["published_utc"] for obs in group
            if obs.get("published_utc") and not obs.get("published_is_estimated")
        ]
        if real_dates:
            published, estimated = min(real_dates), False
        else:
            published = min(
                (obs["published_utc"] for obs in group if obs.get("published_utc")),
                default=min(obs["seen_utc"] for obs in group),
            )
            estimated = True

        seen = [obs["seen_utc"] for obs in group]

        merged.append({
            "article_id": article_id,
            "url": group[0]["url"],
            "outlet": group[0]["outlet"],
            "source_ids": sorted(source_ids),
            "sections": sorted(sections),
            "feed_categories": sorted(categories),
            "title": title,
            "summary": summary,
            "published_utc": published,
            "published_is_estimated": estimated,
            "day_mg": mg_day(_parse(published)),
            "first_seen_utc": min(seen),
            "last_seen_utc": max(seen),
            "lang": group[0]["lang"],
            "kind": group[0]["kind"],
            "editorial": any(obs.get("editorial", True) for obs in group),
        })

    return merged


def _parse(value) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def read_articles(days: list[str] | None = None, root: Path | None = None) -> pd.DataFrame:
    """Relit la table dédupliquée. days=None pour tout l'historique."""
    directory = data_root(root) / "articles"
    if not directory.exists():
        return pd.DataFrame(columns=SCHEMA.names)

    if days is None:
        files = sorted(directory.glob("*.parquet"))
    else:
        files = [articles_path(day, root) for day in days]
        files = [f for f in files if f.exists()]

    if not files:
        return pd.DataFrame(columns=SCHEMA.names)

    return pq.read_table(files, schema=SCHEMA).to_pandas()


def write_articles(articles: list[dict], root: Path | None = None) -> dict[str, int]:
    """Écrit les articles dans les fichiers de leur jour de publication.

    Chaque fichier touché est entièrement réécrit à partir de ce qui lui est
    donné : l'appelant doit donc fournir l'intégralité des articles de chaque
    jour concerné, ce que fait la consolidation en relisant le brut. Écrire
    partiellement effacerait le reste de la journée.
    """
    if not articles:
        return {}

    frame = pd.DataFrame(articles)
    frame["published_utc"] = pd.to_datetime(frame["published_utc"], utc=True)
    frame["first_seen_utc"] = pd.to_datetime(frame["first_seen_utc"], utc=True)
    frame["last_seen_utc"] = pd.to_datetime(frame["last_seen_utc"], utc=True)

    written: dict[str, int] = {}
    for day, chunk in frame.groupby("day_mg", sort=True):
        chunk = chunk.sort_values(["published_utc", "article_id"])
        path = articles_path(str(day), root)
        path.parent.mkdir(parents=True, exist_ok=True)
        table = pa.Table.from_pandas(chunk[SCHEMA.names], schema=SCHEMA, preserve_index=False)
        # zstd : environ 20 % plus compact que snappy sur du texte court, pour
        # un temps de lecture équivalent. Le dépôt est public et versionné,
        # chaque octet y reste pour toujours.
        pq.write_table(table, path, compression="zstd", compression_level=9)
        written[str(day)] = len(chunk)

    return written


def rebuild_window(reference: datetime | None = None, days: int = REBUILD_WINDOW_DAYS) -> list[str]:
    """Les jours d'observation à relire lors d'une consolidation."""
    reference = reference or datetime.now(timezone.utc)
    return [mg_day(reference - timedelta(days=offset)) for offset in range(days)]
