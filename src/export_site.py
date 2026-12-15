"""Prépare les données du site de consultation.

Écrit site/articles.json à partir de la table dédupliquée, pour la page
site/index.html qui le charge au démarrage.

CE FICHIER N'EST PAS VERSIONNÉ, ET C'EST VOULU.

Il est reconstruit à chaque déploiement, à partir des données du dépôt. Le
commiter reviendrait à réécrire plusieurs centaines de kilo-octets à chaque
collecte, soit des dizaines de mégaoctets par mois dans un historique Git
définitif — exactement ce que la décision D-04 écarte pour la table elle-même.
Le site est un dérivé d'un dérivé : il se régénère, il ne s'archive pas.

FENÊTRE

Seuls les derniers jours sont exportés. Une page qui charge tout l'historique
deviendrait inutilisable au bout de quelques mois : 60 jours représentent déjà
environ 3 500 articles et 2 Mo. Au-delà, il faudra une recherche côté serveur
ou un découpage par mois — mais ce jour-là, le problème aura changé de nature.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from normalize import mg_day  # noqa: E402
from classify import add_labels  # noqa: E402
from store import read_articles  # noqa: E402

WINDOW_DAYS = 60


def site_path(root: Path | None = None) -> Path:
    root = root or Path(__file__).resolve().parent.parent
    return root / "site" / "articles.json"


def _theme_order() -> list[str]:
    from classify import NON_CLASSE, default_grid
    return default_grid().theme_names + [NON_CLASSE]


def build(window_days: int = WINDOW_DAYS, root: Path | None = None) -> dict:
    frame = read_articles(root=root)
    if len(frame) == 0:
        raise SystemExit("aucun article en base : lancer la collecte d'abord")

    total = len(frame)
    floor = mg_day(datetime.now(timezone.utc) - timedelta(days=window_days))
    frame = frame[frame["day_mg"] >= floor].sort_values("published_utc", ascending=False)
    # Les étiquettes (thème, genre, lieu) sont calculées ici, à chaque export,
    # à partir de config/themes.yml : une règle modifiée s'applique à toute la
    # fenêtre dès le déploiement suivant (D-14).
    frame = add_labels(frame)

    articles = [
        {
            "t": row["title"],
            "s": row["summary"],
            "u": row["url"],
            "o": row["outlet"],
            "d": row["day_mg"],
            "h": row["published_utc"].strftime("%H:%M"),
            "r": sorted(set(row["sections"])),
            "c": sorted(set(row["feed_categories"]))[:5],
            "n": len(row["source_ids"]),
            "e": bool(row["editorial"]),
            "th": list(row["themes"]),
            "g": row["genre"],
            "l": row["lieu"],
            "x": bool(row["hors_madagascar"]),
        }
        for _, row in frame.iterrows()
    ]

    payload = {
        "meta": {
            "articles": len(articles),
            "articles_en_base": total,
            "fenetre_jours": window_days,
            "redactions": sorted(frame["outlet"].unique().tolist()),
            "themes": [t for t in _theme_order() if t in set(frame["theme"])],
            "jours": sorted(frame["day_mg"].unique().tolist()),
            "extraction": max(frame["last_seen_utc"]).strftime("%Y-%m-%d %H:%M UTC"),
            "genere": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        },
        "articles": articles,
    }

    path = site_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    size_kb = round(path.stat().st_size / 1024)
    print(f"{len(articles)} articles exportés sur {total} en base "
          f"({window_days} derniers jours) — {size_kb} Ko")
    print(f"extraction la plus récente : {payload['meta']['extraction']}")

    if size_kb > 4000:
        print("⚠ le fichier dépasse 4 Mo : réduire la fenêtre ou découper par mois")

    return payload


if __name__ == "__main__":
    build()
