"""Résumé du catalogue de sources, affiché par le workflow de tests.

Tient dans un fichier plutôt que dans un `python -c` écrit à même le YAML :
un scalaire YAML replié sur plusieurs lignes est recollé en une seule avec un
espace en tête, ce qui donne `python -c " import sys; ..."` et une
IndentationError. Le premier passage du workflow est tombé exactement
là-dessus. Un script a une autre vertu : il se lance aussi à la main.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sources import load_sources  # noqa: E402


def main() -> int:
    every = load_sources(enabled_only=False)
    live = load_sources(enabled_only=True)

    print(f"{len(every)} flux déclarés, {len(live)} activés")
    print(f"{len({s.outlet for s in live})} rédactions suivies")
    print()

    for kind, count in sorted(Counter(s.kind for s in live).items()):
        print(f"  {count:3d}  {kind}")

    non_editorial = [s.id for s in live if not s.editorial]
    if non_editorial:
        print(f"\nHors analyse thématique : {', '.join(non_editorial)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
