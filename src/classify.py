"""Classification des articles : thème, genre, lieu.

Chaque article reçoit trois étiquettes, à partir de son titre, de son extrait
et de la rubrique que le journal lui a donnée :

  theme           le thème principal, parmi les quinze de config/themes.yml
  themes          le thème principal suivi de deux thèmes secondaires au plus
  genre           Actualité, Opinion, Brève, Nécrologie ou Publicité
  lieu            Antananarivo, une des 23 régions, « National » ou « Étranger »
  hors_madagascar vrai pour un article de média étranger qui ne parle pas de
                  Madagascar

POURQUOI UNE GRILLE À NOUS, ET PAS LES RUBRIQUES DES JOURNAUX

Les rubriques des journaux sont la meilleure étiquette gratuite qui existe
(D-03), mais elles ne suffisent pas pour tirer des informations utiles :
  — elles sont larges : « Société » mêle santé, écoles, météo et religion ;
    « Économie » mêle électricité, mines, girofle et transport aérien ;
  — elles mêlent sujets et genres : « Éditorial », « Chronique »,
    « Tir en l'air » disent ce qu'est un texte, pas de quoi il parle ;
  — un article sur dix n'a que le flux général (« Madagascar », « général »).
La rubrique du journal reste un indice : elle compte dans le score.

POURQUOI DES MOTS-CLÉS, ET PAS UN MODÈLE

Les règles tiennent dans un fichier lisible (config/themes.yml), que l'on
corrige sans programmer, et chaque décision s'explique : tel mot dans le
titre. Elles se trompent sur environ un article sur dix, ce qui suffit à
compter les grands sujets. Un classifieur entraîné sur les rubriques des
journaux viendra quand la série sera assez longue ; il aura alors cette grille
comme cible et comme point de comparaison.

POURQUOI LE CLASSEMENT N'EST PAS STOCKÉ

Les étiquettes sont recalculées à chaque lecture (read_classified) au lieu
d'être écrites dans les fichiers Parquet : changer un mot-clé reclasse alors
tout l'historique d'un coup, au prochain export du site, sans réécrire un seul
fichier versionné. Voir docs/DECISIONS.md, D-14.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

NON_CLASSE = "Non classé"
NATIONAL = "National"
ETRANGER = "Étranger"


def plain(text: str | None) -> str:
    """Minuscules, sans accents, apostrophes et tirets uniformisés."""
    text = unicodedata.normalize("NFD", (text or "").lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = text.replace("’", "'").replace("‘", "'").replace("ʼ", "'")
    text = re.sub(r"[‐‑–—]", "-", text)
    return text


def _pattern(keywords: list[str]) -> re.Pattern | None:
    """Une seule expression pour une liste de mots-clés.

    Un mot-clé trouve le mot entier ; une étoile finale trouve toutes les fins
    de mot. Les frontières de mot sont écrites à la main : \\b considère
    l'apostrophe et le tiret comme des séparateurs, ce qui est ce qu'on veut
    (« l'école » contient « école »).
    """
    parts = []
    for raw in keywords:
        word = plain(str(raw)).strip()
        if not word:
            continue
        prefix = word.endswith("*")
        word = word.rstrip("*").strip()
        body = r"\s+".join(re.escape(piece) for piece in word.split())
        parts.append(body + (r"\w*" if prefix else ""))
    if not parts:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(parts) + r")(?!\w)")


@dataclass
class Theme:
    name: str
    sections: set[str]
    pattern: re.Pattern | None


@dataclass
class GenreRule:
    genre: str
    sections: set[str] = field(default_factory=set)
    categories: set[str] = field(default_factory=set)
    titles: re.Pattern | None = None


@dataclass
class Grid:
    themes: list[Theme]
    genre_default: str
    genre_rules: list[GenreRule]
    places: list[tuple[str, re.Pattern]]
    madagascar: re.Pattern
    title_points: int
    summary_points: int
    section_points: int
    secondary_floor: int

    @property
    def theme_names(self) -> list[str]:
        return [theme.name for theme in self.themes]


def grid_path() -> Path:
    return Path(__file__).resolve().parent.parent / "config" / "themes.yml"


def load_grid(path: Path | None = None) -> Grid:
    path = path or grid_path()
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))

    points = raw.get("points", {})
    themes = []
    seen = set()
    for entry in raw["themes"]:
        name = entry["nom"]
        if name in seen:
            raise ValueError(f"{path} : thème « {name} » en double")
        seen.add(name)
        themes.append(Theme(
            name=name,
            sections={plain(s) for s in entry.get("rubriques") or []},
            pattern=_pattern(entry.get("mots") or []),
        ))

    genres = raw.get("genres", {})
    rules = [
        GenreRule(
            genre=rule["genre"],
            sections={plain(s) for s in rule.get("rubriques") or []},
            categories={plain(s) for s in rule.get("categories") or []},
            titles=_pattern(rule.get("titres") or []),
        )
        for rule in genres.get("regles") or []
    ]

    places = [
        (place, _pattern(names))
        for place, names in (raw.get("lieux") or {}).items()
        if names
    ]

    return Grid(
        themes=themes,
        genre_default=genres.get("defaut", "Actualité"),
        genre_rules=rules,
        places=[(p, pat) for p, pat in places if pat is not None],
        madagascar=_pattern(raw.get("madagascar") or ["madagascar"]),
        title_points=int(points.get("titre", 3)),
        summary_points=int(points.get("extrait", 1)),
        section_points=int(points.get("rubrique", 2)),
        secondary_floor=int(points.get("seuil_secondaire", 3)),
    )


@lru_cache(maxsize=1)
def default_grid() -> Grid:
    return load_grid()


def theme_scores(title: str, summary: str, sections, grid: Grid) -> Counter:
    """Points de chaque thème pour un article. Chaque mot-clé compte une fois
    par champ : un extrait qui répète « football » cinq fois ne vaut pas plus
    qu'un extrait qui le dit une fois."""
    title_p, summary_p = plain(title), plain(summary)
    sections_p = {plain(s) for s in sections or []}
    scores: Counter = Counter()
    for theme in grid.themes:
        score = 0
        if theme.pattern is not None:
            score += grid.title_points * len(set(theme.pattern.findall(title_p)))
            score += grid.summary_points * len(set(theme.pattern.findall(summary_p)))
        if theme.sections & sections_p:
            score += grid.section_points
        if score:
            scores[theme.name] = score
    return scores


def pick_themes(scores: Counter, grid: Grid) -> list[str]:
    """Le thème principal, puis deux secondaires au plus.

    À égalité de points, l'ordre du fichier de configuration départage : il
    est stable, donc deux exécutions donnent toujours le même résultat.
    """
    if not scores:
        return [NON_CLASSE]
    order = {name: i for i, name in enumerate(grid.theme_names)}
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], order.get(kv[0], 99)))
    chosen = [ranked[0][0]]
    chosen += [name for name, score in ranked[1:] if score >= grid.secondary_floor][:2]
    return chosen


def pick_genre(title: str, sections, categories, grid: Grid) -> str:
    title_p = plain(title)
    sections_p = {plain(s) for s in sections or []}
    categories_p = {plain(c) for c in categories or []}
    for rule in grid.genre_rules:
        if rule.sections & sections_p or rule.categories & categories_p:
            return rule.genre
        if rule.titles is not None and rule.titles.search(title_p):
            return rule.genre
    return grid.genre_default


def _first_place(text: str, grid: Grid) -> str | None:
    best, best_pos = None, None
    for place, pattern in grid.places:
        match = pattern.search(text)
        if match and (best_pos is None or match.start() < best_pos):
            best, best_pos = place, match.start()
    return best


def pick_place(title: str, summary: str, kind: str, grid: Grid) -> tuple[str, bool]:
    """Le lieu de l'article, et s'il est hors de Madagascar.

    Le premier lieu nommé dans le titre l'emporte, puis le premier de
    l'extrait. Sans lieu nommé, un article de la presse malgache est
    « National » ; un article de média étranger qui ne dit nulle part
    « Madagascar » ni « malgache » est « Étranger ».
    """
    title_p, summary_p = plain(title), plain(summary)
    place = _first_place(title_p, grid) or _first_place(summary_p, grid)
    if place:
        return place, False
    if kind == "international" and not grid.madagascar.search(title_p + " " + summary_p):
        return ETRANGER, True
    return NATIONAL, False


def classify(article: dict, grid: Grid | None = None) -> dict:
    """Les étiquettes d'un article (un dict ou une ligne de la table)."""
    grid = grid or default_grid()
    title = article.get("title") or ""
    summary = article.get("summary") or ""
    sections = list(article.get("sections") if article.get("sections") is not None else [])
    categories = list(article.get("feed_categories") if article.get("feed_categories") is not None else [])

    themes = pick_themes(theme_scores(title, summary, sections, grid), grid)
    place, abroad = pick_place(title, summary, article.get("kind") or "", grid)
    return {
        "theme": themes[0],
        "themes": themes,
        "genre": pick_genre(title, sections, categories, grid),
        "lieu": place,
        "hors_madagascar": abroad,
    }


def add_labels(frame, grid: Grid | None = None):
    """Ajoute les colonnes theme, themes, genre, lieu, hors_madagascar."""
    grid = grid or default_grid()
    frame = frame.copy()
    labels = [classify(row, grid) for row in frame.to_dict("records")]
    for column in ("theme", "themes", "genre", "lieu", "hors_madagascar"):
        frame[column] = [label[column] for label in labels]
    return frame


def read_classified(days: list[str] | None = None, root: Path | None = None):
    """La table des articles, avec ses étiquettes."""
    from store import read_articles
    return add_labels(read_articles(days=days, root=root))


def summary_report(frame) -> str:
    """Répartition par genre, thème et lieu, pour vérifier la grille."""
    lines = [f"{len(frame)} articles"]
    lines.append("\nGenre")
    for name, count in frame["genre"].value_counts().items():
        lines.append(f"  {count:5d}  {name}")
    news = frame[(frame["genre"] == "Actualité") & ~frame["hors_madagascar"]]
    lines.append(f"\nThème principal (actualité sur Madagascar : {len(news)} articles)")
    for name, count in news["theme"].value_counts().items():
        lines.append(f"  {count:5d}  {name}")
    lines.append("\nLieu")
    for name, count in frame["lieu"].value_counts().items():
        lines.append(f"  {count:5d}  {name}")
    return "\n".join(lines)


if __name__ == "__main__":
    # python src/classify.py           répartition de toute la base
    # python src/classify.py --csv F   écrit aussi la table étiquetée dans F
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    table = read_classified()
    print(summary_report(table))
    if "--csv" in sys.argv:
        target = Path(sys.argv[sys.argv.index("--csv") + 1])
        out = table.drop(columns=["summary"]).copy()
        for column in ("themes", "sections", "feed_categories", "source_ids"):
            out[column] = out[column].apply(lambda v: " | ".join(v))
        out.to_csv(target, index=False)
        print(f"\ntable étiquetée écrite dans {target}")
