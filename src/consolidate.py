"""Consolidation : du brut immuable vers la table dédupliquée.

Relit les observations des derniers jours, les fusionne en un article par URL
canonique, et réécrit les fichiers Parquet des jours de publication concernés.

Rejouable sans risque : la table est entièrement reconstruite à partir du
brut, donc deux exécutions de suite donnent le même résultat. C'est la
propriété qui permet de corriger une règle de fusion après coup et de
reconstruire tout l'historique — `python src/consolidate.py --all`.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from store import (  # noqa: E402
    data_root, merge_observations, read_raw, rebuild_window, write_articles,
)


def all_raw_days() -> list[str]:
    directory = data_root() / "raw"
    if not directory.exists():
        return []
    return sorted(path.stem for path in directory.glob("*.jsonl"))


def consolidate(days: list[str] | None = None) -> dict[str, int]:
    days = days or rebuild_window()
    print(f"Consolidation sur {len(days)} jours d'observation : {days[-1]} → {days[0]}")

    observations = read_raw(days)
    if not observations:
        print("Aucune observation à consolider")
        return {}

    articles = merge_observations(observations)
    print(f"{len(observations)} observations → {len(articles)} articles distincts")

    # Un article publié avant la fenêtre relue mais vu dedans appartient à un
    # fichier dont on n'a pas tout le contenu sous les yeux : le réécrire
    # effacerait le reste de sa journée. On ne garde donc que les articles
    # dont le jour de publication est entièrement couvert par la relecture.
    covered = set(days)
    in_window = [a for a in articles if a["day_mg"] in covered]
    dropped = len(articles) - len(in_window)
    if dropped:
        print(f"  {dropped} articles hors fenêtre, laissés à une reconstruction complète")

    written = write_articles(in_window)
    for day in sorted(written):
        print(f"  {day} : {written[day]} articles")

    return written


if __name__ == "__main__":
    if "--all" in sys.argv:
        days = all_raw_days()
        if not days:
            print("Aucun fichier brut")
            sys.exit(0)
        print(f"Reconstruction complète : {len(days)} jours de brut")
        consolidate(days)
    else:
        consolidate()
