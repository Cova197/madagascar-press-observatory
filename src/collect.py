"""Collecte : interroge les flux et écrit les observations brutes.

PRINCIPES DE POLITESSE

Ce programme interroge les serveurs de journaux qui ne lui ont rien demandé.
Trois règles en découlent, toutes appliquées ici :

  1. S'annoncer. L'en-tête User-Agent donne le nom du projet et l'adresse du
     dépôt, pour qu'un administrateur qui voit ce trafic sache qui le produit
     et comment le faire cesser.
  2. Ne pas retélécharger. Les en-têtes ETag et If-Modified-Since sont
     conservés d'un passage à l'autre : un flux inchangé répond 304 sans
     corps, ce qui ne coûte presque rien aux deux parties.
  3. Un seul appel à la fois par domaine. Les flux sont groupés par hôte ;
     les domaines sont interrogés en parallèle, mais les flux d'un même
     domaine l'un après l'autre. Suivre onze rubriques de Midi Madagasikara
     ne doit pas se traduire par onze requêtes simultanées sur leur serveur.

CE QUI EST CONSERVÉ, ET CE QUI NE L'EST PAS

Sont conservés : le titre, un extrait de la longueur d'un chapô, l'URL, la
date et les catégories annoncées. Autrement dit, ce que l'éditeur publie
lui-même dans son flux pour être repris.

N'est pas conservé : le texte intégral des articles. Certains flux le
fournissent en entier ; le garder reviendrait à republier un journal dans un
dépôt public. L'extrait suffit à tout ce que fait l'observatoire, et chaque
article renvoie à son original.
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import feedparser
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from normalize import (  # noqa: E402
    article_id, clean_text, normalize_url, to_utc, truncate_summary,
)
from sources import Source, load_sources  # noqa: E402
from store import append_raw, data_root  # noqa: E402

PROJECT_URL = "https://github.com/Cova197/madagascar-press-observatory"
USER_AGENT = f"press-observatory/1.0 (+{PROJECT_URL}) feed-reader"

REQUEST_TIMEOUT_SECONDS = 20
MAX_PARALLEL_DOMAINS = 6
DELAY_BETWEEN_FEEDS_SAME_DOMAIN = 1.0

# Au-delà de ce nombre d'échecs consécutifs, le flux est signalé dans le
# rapport de santé comme probablement mort. Il continue d'être interrogé :
# les sites de presse malgaches connaissent des coupures de plusieurs jours,
# et désactiver trop vite ferait perdre une source qui revient.
FAILURE_ALERT_THRESHOLD = 5


def state_path(root: Path | None = None) -> Path:
    return data_root(root) / "feed_state.json"


def load_state(root: Path | None = None) -> dict:
    path = state_path(root)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print("  ! état des flux illisible, repartir de zéro")
        return {}


def save_state(state: dict, root: Path | None = None) -> None:
    path = state_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def fetch_feed(source: Source, previous: dict) -> tuple[dict, list[dict]]:
    """Interroge un flux. Renvoie (nouvel état, observations)."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"}
    if previous.get("etag"):
        headers["If-None-Match"] = previous["etag"]
    if previous.get("last_modified"):
        headers["If-Modified-Since"] = previous["last_modified"]

    now = datetime.now(timezone.utc)
    state = dict(previous)
    state["last_attempt"] = now.isoformat()

    try:
        response = requests.get(
            source.url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS, allow_redirects=True
        )
    except requests.RequestException as error:
        state["last_status"] = "error"
        state["last_error"] = f"{type(error).__name__}: {error}"[:300]
        state["consecutive_failures"] = previous.get("consecutive_failures", 0) + 1
        print(f"  ✗ {source.id} — {state['last_error']}")
        return state, []

    state["last_http_status"] = response.status_code

    if response.status_code == 304:
        state["last_status"] = "unchanged"
        state["consecutive_failures"] = 0
        state["last_success"] = now.isoformat()
        print(f"  = {source.id} — inchangé")
        return state, []

    if response.status_code >= 400:
        state["last_status"] = "error"
        state["last_error"] = f"HTTP {response.status_code}"
        state["consecutive_failures"] = previous.get("consecutive_failures", 0) + 1
        print(f"  ✗ {source.id} — HTTP {response.status_code}")
        return state, []

    parsed = feedparser.parse(response.content)

    # bozo signale un flux mal formé. Ce n'est pas rédhibitoire : feedparser
    # récupère presque toujours les entrées malgré une balise non fermée ou
    # un caractère illégal, fréquents sur les flux de presse. On note
    # l'anomalie et on garde ce qui a pu être lu.
    if parsed.bozo and not parsed.entries:
        state["last_status"] = "unparsable"
        state["last_error"] = str(getattr(parsed, "bozo_exception", "flux illisible"))[:300]
        state["consecutive_failures"] = previous.get("consecutive_failures", 0) + 1
        print(f"  ✗ {source.id} — illisible : {state['last_error'][:80]}")
        return state, []

    observations = [
        obs for obs in (_to_observation(entry, source, now) for entry in parsed.entries)
        if obs is not None
    ]

    state["last_status"] = "ok"
    state["last_success"] = now.isoformat()
    state["consecutive_failures"] = 0
    state["entries_last_seen"] = len(parsed.entries)
    state["malformed"] = bool(parsed.bozo)
    if response.headers.get("ETag"):
        state["etag"] = response.headers["ETag"]
    if response.headers.get("Last-Modified"):
        state["last_modified"] = response.headers["Last-Modified"]

    print(f"  ✓ {source.id} — {len(observations)} entrées")
    return state, observations


def _to_observation(entry, source: Source, now: datetime) -> dict | None:
    """Transforme une entrée de flux en observation prête à stocker."""
    raw_url = entry.get("link") or ""
    url = normalize_url(raw_url)
    if not url:
        return None

    title = clean_text(entry.get("title"))
    if not title:
        return None

    # L'extrait : summary, sinon le premier bloc de contenu. Les deux sont
    # nettoyés puis tronqués (voir normalize.SUMMARY_MAX_CHARS).
    summary_source = entry.get("summary") or ""
    if not summary_source and entry.get("content"):
        summary_source = entry["content"][0].get("value", "")
    summary = truncate_summary(clean_text(summary_source))

    published = to_utc(entry.get("published_parsed")) or to_utc(entry.get("updated_parsed"))
    estimated = published is None
    if estimated:
        # Un flux sans date : on prend l'heure d'observation et on le marque,
        # pour que ces articles puissent être écartés des analyses qui portent
        # sur les dates (rythme de publication, délais de reprise).
        published = now

    categories = sorted({
        clean_text(tag.get("term"))
        for tag in (entry.get("tags") or [])
        if clean_text(tag.get("term"))
    })

    return {
        "article_id": article_id(url),
        "url": url,
        "url_as_published": raw_url if raw_url != url else None,
        "source_id": source.id,
        "outlet": source.outlet,
        "section": source.section,
        "kind": source.kind,
        "lang": source.lang,
        "editorial": source.editorial,
        "title": title,
        "summary": summary,
        "feed_categories": categories,
        "published_utc": published.isoformat(),
        "published_is_estimated": estimated,
        "seen_utc": now.isoformat(),
    }


def collect(only: list[str] | None = None) -> int:
    """Interroge tous les flux activés et écrit les observations."""
    sources = load_sources(enabled_only=True)
    if only:
        sources = [s for s in sources if s.id in only]

    print(f"Collecte de {len(sources)} flux")
    state = load_state()

    by_domain: dict[str, list[Source]] = defaultdict(list)
    for source in sources:
        by_domain[urlsplit(source.url).netloc].append(source)

    print(f"  répartis sur {len(by_domain)} domaines\n")

    def handle_domain(domain_sources: list[Source]) -> tuple[dict, list[dict]]:
        local_state, local_observations = {}, []
        for index, source in enumerate(domain_sources):
            if index:
                time.sleep(DELAY_BETWEEN_FEEDS_SAME_DOMAIN)
            new_state, observations = fetch_feed(source, state.get(source.id, {}))
            local_state[source.id] = new_state
            local_observations.extend(observations)
        return local_state, local_observations

    all_observations: list[dict] = []
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL_DOMAINS) as pool:
        for domain_state, domain_observations in pool.map(handle_domain, by_domain.values()):
            state.update(domain_state)
            all_observations.extend(domain_observations)

    written = append_raw(all_observations)
    save_state(state)

    distinct = len({obs["article_id"] for obs in all_observations})
    failing = [
        source_id for source_id, entry in state.items()
        if entry.get("consecutive_failures", 0) >= FAILURE_ALERT_THRESHOLD
    ]

    print(f"\n{written} observations écrites, {distinct} articles distincts")
    if failing:
        print(f"⚠ {len(failing)} flux en échec répété : {', '.join(sorted(failing))}")

    return written


if __name__ == "__main__":
    only = sys.argv[1:] or None
    collect(only)
