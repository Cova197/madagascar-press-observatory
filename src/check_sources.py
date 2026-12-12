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

    lines = [
        "# Santé des flux",
        "",
        f"Relevé du {now.strftime('%Y-%m-%d %H:%M')} UTC. "
        f"**{healthy} flux sur {len(results)} répondent.**",
        "",
        "Produit par `src/check_sources.py`, une fois par semaine. "
        "Ne pas modifier à la main : le fichier est réécrit à chaque passage.",
        "",
    ]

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
        "| Flux | Média | Rubrique | Suivi | État | Entrées | Extraits | Dates | Plus récente |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for result in sorted(results, key=lambda r: (r["source"].outlet, r["source"].section)):
        source = result["source"]
        newest = (result["newest"] or "")[:10] or "—"
        lines.append(
            f"| `{source.id}` | {source.outlet} | {source.section} "
            f"| {'oui' if source.enabled else 'non'} "
            f"| {VERDICTS.get(result['status'], result['status'])} "
            f"| {result['entries']} | {result['with_summary']} "
            f"| {result['with_real_date']} | {newest} |"
        )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nRapport écrit : {path}")
    print(f"{healthy}/{len(results)} flux répondent")
    return path


if __name__ == "__main__":
    write_report(check_all())
