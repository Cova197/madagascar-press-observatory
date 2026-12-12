"""Contrôle de santé des flux.

Interroge TOUS les flux du catalogue, y compris ceux désactivés, et écrit un
rapport lisible dans docs/sources_health.md.

Pourquoi aussi les désactivés : un flux l'est soit par choix de périmètre
(vidéo, podcast), soit parce qu'il était mort. Dans le second cas, seul un
contrôle régulier permet de s'apercevoir qu'il est revenu. Et dans le premier,
savoir qu'un flux hors périmètre répond encore évite de le chercher le jour
où le périmètre change.

Ce contrôle est le premier verrou du projet : tant qu'il n'est pas vert, rien
ne sert d'investir dans l'analyse. Il tourne une fois par semaine.
"""

from __future__ import annotations

import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from collect import fetch_feed  # noqa: E402
from sources import load_sources  # noqa: E402

VERDICTS = {
    "ok": "répond",
    "unchanged": "inchangé (304)",
    "error": "échec",
    "unparsable": "illisible",
}

# Au-delà de ce nombre de jours sans nouvelle publication, un flux suivi est
# signalé comme endormi.
#
# Ce seuil est né du premier contrôle, qui a montré que « répond » et « publie
# encore » sont deux choses différentes : les 70 flux répondaient tous, et
# pourtant dix d'entre eux n'avaient rien publié depuis plus d'un mois — l'un
# depuis dix mois. Un serveur qui renvoie poliment un flux figé est invisible
# pour un contrôle qui ne regarde que le code HTTP, et l'observatoire aurait
# compté ces sources comme vivantes.
#
# 60 jours, et pas 30 : certaines rubriques publient légitimement peu
# (éditoriaux, « notes du passé », tribunes). En deçà, le rapport se remplirait
# d'alertes sans objet et on cesserait de le lire.
STALE_AFTER_DAYS = 60


def check_all() -> list[dict]:
    sources = load_sources(enabled_only=False)
    print(f"Contrôle de {len(sources)} flux (activés et désactivés)\n")

    results = []
    for source in sources:
        # État vide : on force un téléchargement complet, sans ETag. Le but
        # est de savoir si le flux répond et ce qu'il contient, pas d'être
        # économe. C'est pour cela que ce contrôle est hebdomadaire.
        state, observations = fetch_feed(source, {})
        results.append({
            "source": source,
            "status": state.get("last_status", "error"),
            "http": state.get("last_http_status"),
            "entries": len(observations),
            "error": state.get("last_error"),
            "malformed": state.get("malformed", False),
            "with_summary": sum(1 for o in observations if o["summary"]),
            "with_real_date": sum(1 for o in observations if not o["published_is_estimated"]),
            "newest": max((o["published_utc"] for o in observations), default=None),
        })

    return results


def write_report(results: list[dict], path: Path | None = None) -> Path:
    path = path or Path(__file__).resolve().parent.parent / "docs" / "sources_health.md"
    path.parent.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)
    counts = Counter(r["status"] for r in results)
    healthy = counts["ok"] + counts["unchanged"]

    for result in results:
        result["age_days"] = _age_in_days(result["newest"], now)

    stale = [
        r for r in results
        if r["source"].enabled
        and r["status"] in ("ok", "unchanged")
        and (r["age_days"] is None or r["age_days"] > STALE_AFTER_DAYS)
    ]

    lines = [
        "# Santé des flux",
        "",
        f"Relevé du {now.strftime('%Y-%m-%d %H:%M')} UTC. "
        f"**{healthy} flux sur {len(results)} répondent**, "
        f"dont **{len(stale)} suivis n'ont rien publié depuis plus de "
        f"{STALE_AFTER_DAYS} jours.**",
        "",
        "Produit par `src/check_sources.py`, une fois par semaine. "
        "Ne pas modifier à la main : le fichier est réécrit à chaque passage.",
        "",
        "> Répondre et publier sont deux choses différentes. Un serveur peut "
        "servir poliment un flux figé depuis des mois : le code HTTP est bon, "
        "la source est morte. C'est pourquoi la colonne « âge » compte, et "
        "pas seulement la colonne « état ».",
        "",
    ]

    if stale:
        lines += [
            "## Flux suivis qui ne publient plus",
            "",
            "Répondent normalement, mais leur entrée la plus récente est "
            "ancienne. À arbitrer un par un : une rubrique peut publier "
            "rarement sans être morte.",
            "",
            "| Flux | Média | Rubrique | Dernière publication | Âge |",
            "|---|---|---|---|---|",
        ]
        for result in sorted(stale, key=lambda r: -(r["age_days"] or 99999)):
            source = result["source"]
            newest = (result["newest"] or "")[:10] or "aucune date"
            age = "—" if result["age_days"] is None else f"{result['age_days']} j"
            lines.append(
                f"| `{source.id}` | {source.outlet} | {source.section} "
                f"| {newest} | {age} |"
            )
        lines.append("")

    if counts["error"] or counts["unparsable"]:
        lines += [
            "## Flux à reprendre",
            "",
            "| Flux | Média | Rubrique | Problème |",
            "|---|---|---|---|",
        ]
        for result in results:
            if result["status"] in ("error", "unparsable"):
                source = result["source"]
                problem = result["error"] or VERDICTS[result["status"]]
                lines.append(
                    f"| `{source.id}` | {source.outlet} | {source.section} | {problem} |"
                )
        lines.append("")

    lines += [
        "## Tous les flux",
        "",
        "La colonne « extraits » compte les entrées qui portent un chapô, et "
        "« dates » celles qui portent une date de publication réelle plutôt "
        "qu'estimée. Un flux qui répond mais ne donne ni l'un ni l'autre reste "
        "utilisable, avec moins de profondeur d'analyse.",
        "",
        "| Flux | Média | Rubrique | Suivi | État | Entrées | Extraits | Dates | Plus récente | Âge |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]

    for result in sorted(results, key=lambda r: (r["source"].outlet, r["source"].section)):
        source = result["source"]
        newest = (result["newest"] or "")[:10] or "—"
        age = "—" if result["age_days"] is None else f"{result['age_days']} j"
        lines.append(
            f"| `{source.id}` | {source.outlet} | {source.section} "
            f"| {'oui' if source.enabled else 'non'} "
            f"| {VERDICTS.get(result['status'], result['status'])} "
            f"| {result['entries']} | {result['with_summary']} "
            f"| {result['with_real_date']} | {newest} | {age} |"
        )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nRapport écrit : {path}")
    print(f"{healthy}/{len(results)} flux répondent")
    if stale:
        print(f"⚠ {len(stale)} flux suivis sans publication depuis plus de "
              f"{STALE_AFTER_DAYS} jours :")
        for result in sorted(stale, key=lambda r: -(r["age_days"] or 99999)):
            age = "aucune date" if result["age_days"] is None else f"{result['age_days']} j"
            print(f"    {age:>12}  {result['source'].id}")
    return path


def _age_in_days(newest: str | None, now: datetime) -> int | None:
    """Jours écoulés depuis l'entrée la plus récente. None si le flux est vide."""
    if not newest:
        return None
    try:
        moment = datetime.fromisoformat(str(newest).replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return max((now - moment).days, 0)


if __name__ == "__main__":
    write_report(check_all())
