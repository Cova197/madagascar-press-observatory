"""Tests du socle : normalisation, catalogue, fusion, lecture des flux.

Ces tests ne touchent pas au réseau. Deux fichiers de flux sont stockés dans
tests/fixtures : un RSS façon WordPress et un Atom façon Blogger, les deux
moteurs qui publient les journaux suivis.

Le test central est `test_same_article_two_feeds_one_id` : les deux fixtures
décrivent le même article, l'une avec des paramètres de campagne et un slash
final, l'autre avec une ancre. Si la normalisation d'URL se dégrade un jour,
ce test tombe et les volumes de l'observatoire deviennent faux — c'est
exactement le genre de panne qui, sans test, passe inaperçue pendant des mois.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from collect import _to_observation  # noqa: E402
from normalize import (  # noqa: E402
    article_id, clean_text, mg_day, normalize_url, truncate_summary,
)
from sources import Source, load_sources  # noqa: E402
from store import merge_observations  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def make_source(**overrides) -> Source:
    defaults = dict(
        id="test-source", outlet="Journal d'exemple", section="politique",
        url="https://exemple.mg/feed/", kind="press", lang="fr",
        enabled=True, editorial=True,
    )
    return Source(**{**defaults, **overrides})


# ────────────────────────────── normalisation ───────────────────────────────

@pytest.mark.parametrize("raw, expected", [
    # Paramètres de campagne supprimés
    ("https://exemple.mg/a?utm_source=rss&utm_medium=feed",
     "https://exemple.mg/a"),
    ("https://exemple.mg/a?fbclid=XYZ", "https://exemple.mg/a"),
    # Fragment supprimé
    ("https://exemple.mg/a#comments", "https://exemple.mg/a"),
    # Slash final retiré, sauf à la racine
    ("https://exemple.mg/a/", "https://exemple.mg/a"),
    ("https://exemple.mg/", "https://exemple.mg/"),
    # Schéma et hôte en minuscules
    ("HTTPS://Exemple.MG/A", "https://exemple.mg/A"),
    # Port par défaut retiré
    ("https://exemple.mg:443/a", "https://exemple.mg/a"),
    # Paramètres restants conservés et triés
    ("https://exemple.mg/x?b=2&a=1", "https://exemple.mg/x?a=1&b=2"),
])
def test_normalize_url(raw, expected):
    assert normalize_url(raw) == expected


def test_normalize_url_keeps_spip_identifier():
    """Chez Madagascar Tribune (SPIP), l'identifiant de l'article EST un
    paramètre d'URL. Le supprimer confondrait tous les articles du site."""
    url = "https://www.madagascar-tribune.com/spip.php?article12345&utm_source=rss"
    assert normalize_url(url) == "https://www.madagascar-tribune.com/spip.php?article12345="


def test_normalize_url_empty():
    assert normalize_url("") == ""
    assert normalize_url(None) == ""


def test_article_id_is_stable_and_short():
    first = article_id("https://exemple.mg/a")
    assert first == article_id("https://exemple.mg/a")
    assert first != article_id("https://exemple.mg/b")
    assert len(first) == 16


def test_clean_text_handles_double_escaping():
    """Les flux Blogger échappent deux fois : &lt;p&gt; arrive encodé dans un
    champ lui-même encodé."""
    assert clean_text("&amp;lt;p&amp;gt;Bonjour&amp;lt;/p&amp;gt;") == "Bonjour"
    assert clean_text("<p>Un  texte\n\tespacé</p>") == "Un texte espacé"
    assert clean_text("caf&eacute;") == "café"
    assert clean_text(None) == ""


def test_typographic_marks_are_preserved():
    """Choix assumé : le texte stocké reste celui que le journal a publié.

    Les flux emploient l'apostrophe typographique (’, U+2019) et les
    guillemets français. On ne les remplace pas par leurs équivalents droits,
    pour deux raisons : le texte affiché doit être fidèle à la source, et une
    citation modifiée n'est plus une citation. L'aplatissement nécessaire à la
    recherche (où l'on tape « l'Assemblée » avec une apostrophe droite) se
    fait au moment de construire l'index, sur une copie, jamais sur le texte
    conservé.
    """
    assert clean_text("l&#8217;Assembl&#233;e") == "l’Assemblée"
    assert clean_text("&laquo;&nbsp;citation&nbsp;&raquo;") == "« citation »"


def test_truncate_summary_cuts_on_word_boundary():
    text = "mot " * 200
    cut = truncate_summary(text, limit=50)
    assert len(cut) <= 51
    assert cut.endswith("…")
    assert "mo…" not in cut

    short = "Trop court pour être coupé."
    assert truncate_summary(short, limit=50) == short


def test_mg_day_uses_madagascar_midnight():
    """Un article publié à 22 h à Antananarivo est encore du même jour local,
    alors qu'il est déjà 19 h UTC. Et à 21 h 30 UTC, Madagascar est passé au
    lendemain. Compter par jour UTC décalerait chaque journée de trois heures."""
    assert mg_day(datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc)) == "2026-12-12"
    assert mg_day(datetime(2026, 12, 12, 21, 30, tzinfo=timezone.utc)) == "2026-12-13"
    assert mg_day(datetime(2026, 12, 12, 0, 30, tzinfo=timezone.utc)) == "2026-12-12"


# ──────────────────────────────── catalogue ─────────────────────────────────

def test_real_catalog_loads():
    enabled = load_sources(enabled_only=True)
    everything = load_sources(enabled_only=False)
    assert len(enabled) > 30, "le catalogue devrait suivre plus de 30 flux actifs"
    assert len(everything) > len(enabled)
    assert all(s.url.startswith("https://") for s in everything)


def test_catalog_section_feeds_provide_labels():
    """Les flux par rubrique sont la source des étiquettes de catégorie : au
    moins un média doit en avoir plusieurs, sinon le classifieur n'aura pas de
    jeu d'entraînement."""
    sources = load_sources(enabled_only=True)
    by_outlet: dict[str, set[str]] = {}
    for source in sources:
        by_outlet.setdefault(source.outlet, set()).add(source.section)
    assert any(len(sections) >= 5 for sections in by_outlet.values())


@pytest.mark.parametrize("broken, message", [
    ([{"id": "a", "outlet": "O", "section": "s", "url": "https://x.mg/1", "kind": "press", "lang": "fr"},
      {"id": "a", "outlet": "O", "section": "t", "url": "https://x.mg/2", "kind": "press", "lang": "fr"}],
     "en double"),
    ([{"id": "Bad_ID", "outlet": "O", "section": "s", "url": "https://x.mg/1", "kind": "press", "lang": "fr"}],
     "invalide"),
    ([{"id": "a", "outlet": "O", "section": "s", "url": "https://x.mg/1", "kind": "journal", "lang": "fr"}],
     "inconnu"),
    ([{"id": "a", "outlet": "O", "section": "s", "url": "https://x.mg/1", "kind": "press", "lang": "fr"},
      {"id": "b", "outlet": "O", "section": "t", "url": "https://x.mg/1", "kind": "press", "lang": "fr"}],
     "deux fois"),
    ([{"id": "a", "outlet": "O", "url": "https://x.mg/1", "kind": "press", "lang": "fr"}],
     "manquants"),
])
def test_catalog_rejects_bad_entries(tmp_path, broken, message):
    path = tmp_path / "sources.yml"
    path.write_text(yaml.safe_dump({"version": 1, "sources": broken}), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_sources(path)


# ─────────────────────────── lecture des flux ───────────────────────────────

def parse_fixture(name: str, source: Source) -> list[dict]:
    parsed = feedparser.parse((FIXTURES / name).read_bytes())
    now = datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc)
    return [
        obs for obs in (_to_observation(entry, source, now) for entry in parsed.entries)
        if obs is not None
    ]


def test_wordpress_feed():
    observations = parse_fixture("wordpress_rss.xml", make_source())

    # Quatre entrées, dont une sans titre et une sans lien : deux retenues.
    assert len(observations) == 2

    first = observations[0]
    # Apostrophe typographique (’) et non droite (') : le texte est conservé
    # tel que le journal l'a publié. Voir test_typographic_marks_are_preserved.
    assert first["title"] == "Le budget 2027 présenté à l’Assemblée"
    assert first["url"] == "https://exemple.mg/2026/12/budget-2027-assemblee"
    assert first["feed_categories"] == ["Politique", "Économie"]
    assert first["published_is_estimated"] is False
    assert first["published_utc"].startswith("2026-12-12T16:45")
    assert "<" not in first["summary"] and "&" not in first["summary"]

    # Entrée sans date : l'heure d'observation, et le marqueur qui le dit.
    second = observations[1]
    assert second["published_is_estimated"] is True
    assert second["published_utc"] == "2026-12-12T20:00:00+00:00"


def test_wordpress_full_text_is_truncated():
    """La fixture porte l'article entier dans content:encoded. L'extrait
    conservé doit rester de la longueur d'un chapô."""
    observations = parse_fixture("wordpress_rss.xml", make_source())
    assert all(len(obs["summary"]) <= 401 for obs in observations)


def test_blogger_atom_feed():
    observations = parse_fixture("blogger_atom.xml", make_source(section="général"))
    assert len(observations) == 2
    assert observations[0]["url"] == "https://exemple.mg/2026/12/budget-2027-assemblee"
    assert observations[0]["feed_categories"] == ["Politique", "Régions"]
    assert observations[1]["title"] == "Nouvelle ligne de bus à Toamasina"


# ──────────────────────────────── fusion ────────────────────────────────────

def test_same_article_two_feeds_one_id():
    """Le test qui compte : le même article, vu par le flux « politique » en
    RSS avec des paramètres de campagne et par le flux général en Atom avec
    une ancre, doit donner UN article portant les DEUX rubriques."""
    from_section = parse_fixture("wordpress_rss.xml", make_source(id="x-politique", section="politique"))
    from_general = parse_fixture("blogger_atom.xml", make_source(id="x-general", section="général"))

    merged = merge_observations(from_section + from_general)
    budget = [a for a in merged if "budget" in a["url"]]

    assert len(budget) == 1, "le même article a été compté deux fois"
    article = budget[0]
    assert sorted(article["sections"]) == ["général", "politique"]
    assert sorted(article["source_ids"]) == ["x-general", "x-politique"]
    assert article["feed_categories"] == ["Politique", "Régions", "Économie"]


def test_merge_keeps_longest_title_and_real_date():
    base = dict(
        article_id="abc", url="https://exemple.mg/a", outlet="O", source_id="s1",
        section="politique", kind="press", lang="fr", editorial=True,
        feed_categories=[], seen_utc="2026-12-12T10:00:00+00:00",
    )
    observations = [
        {**base, "title": "Titre tronqué", "summary": "court",
         "published_utc": "2026-12-12T10:00:00+00:00", "published_is_estimated": True},
        {**base, "source_id": "s2", "section": "général",
         "title": "Titre tronqué mais au complet cette fois", "summary": "un extrait plus long",
         "published_utc": "2026-12-12T08:00:00+00:00", "published_is_estimated": False},
    ]
    merged = merge_observations(observations)
    assert len(merged) == 1
    assert merged[0]["title"] == "Titre tronqué mais au complet cette fois"
    assert merged[0]["summary"] == "un extrait plus long"
    # La date réelle gagne contre l'estimée, même si l'estimée est plus ancienne.
    assert merged[0]["published_utc"] == "2026-12-12T08:00:00+00:00"
    assert merged[0]["published_is_estimated"] is False


def test_merge_editorial_is_permissive():
    """Vu une seule fois dans un flux éditorial, l'article est éditorial."""
    base = dict(
        article_id="abc", url="https://exemple.mg/a", outlet="O", title="T", summary="",
        kind="press", lang="fr", feed_categories=[],
        published_utc="2026-12-12T08:00:00+00:00", published_is_estimated=False,
        seen_utc="2026-12-12T10:00:00+00:00",
    )
    merged = merge_observations([
        {**base, "source_id": "necro", "section": "nécrologie", "editorial": False},
        {**base, "source_id": "societe", "section": "société", "editorial": True},
    ])
    assert merged[0]["editorial"] is True


def test_merge_empty():
    assert merge_observations([]) == []


# ───────────────────────── cycle complet de stockage ────────────────────────

def test_raw_to_parquet_roundtrip(tmp_path, monkeypatch):
    """Écrit du brut, consolide, relit : les articles doivent revenir
    identiques, et une seconde consolidation ne doit rien changer."""
    import store
    from datetime import datetime as dt

    monkeypatch.setattr(store, "data_root", lambda root=None: tmp_path / "data")

    observations = (
        parse_fixture("wordpress_rss.xml", make_source(id="x-politique", section="politique"))
        + parse_fixture("blogger_atom.xml", make_source(id="x-general", section="général"))
    )
    assert store.append_raw(observations) == len(observations)

    # Le brut est bien écrit en JSONL, une ligne par observation.
    raw_files = list((tmp_path / "data" / "raw").glob("*.jsonl"))
    assert len(raw_files) == 1
    assert len(raw_files[0].read_text(encoding="utf-8").strip().splitlines()) == len(observations)

    day = raw_files[0].stem
    merged = store.merge_observations(store.read_raw([day]))
    written = store.write_articles(merged)
    assert sum(written.values()) == len(merged)

    frame = store.read_articles()
    assert len(frame) == len(merged)
    assert set(frame.columns) == set(store.SCHEMA.names)

    budget = frame[frame["url"].str.contains("budget")]
    assert len(budget) == 1
    assert sorted(budget.iloc[0]["sections"]) == ["général", "politique"]

    # Rejouable : une seconde passe donne exactement le même contenu.
    before = store.read_articles().sort_values("article_id").to_json(date_format="iso")
    store.write_articles(store.merge_observations(store.read_raw([day])))
    after = store.read_articles().sort_values("article_id").to_json(date_format="iso")
    assert before == after


def test_read_articles_on_empty_store(tmp_path, monkeypatch):
    import store
    monkeypatch.setattr(store, "data_root", lambda root=None: tmp_path / "vide")
    frame = store.read_articles()
    assert len(frame) == 0
    assert list(frame.columns) == list(store.SCHEMA.names)


# ─────────────────── fraîcheur des flux (contrôle de santé) ─────────────────

def test_feed_age_in_days():
    """« Répond » et « publie encore » sont deux choses différentes : un
    serveur peut servir poliment un flux figé depuis des mois. L'âge de
    l'entrée la plus récente est ce qui distingue les deux."""
    from check_sources import _age_in_days

    now = datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc)
    assert _age_in_days("2026-02-11T10:00:00+00:00", now) == 304
    assert _age_in_days("2026-12-12T08:00:00+00:00", now) == 0
    # Une date dans le futur (horloge de serveur en avance) donne 0, pas un
    # âge négatif qui passerait tous les seuils.
    assert _age_in_days("2026-12-13T00:00:00+00:00", now) == 0
    # Flux vide ou date illisible : pas d'âge, donc traité comme suspect.
    assert _age_in_days(None, now) is None
    assert _age_in_days("pas une date", now) is None


# ───────────────────── export des données du site ───────────────────────────

def test_export_site_respects_window(tmp_path, monkeypatch):
    """La fenêtre d'export protège la page : sans elle, le fichier chargé par
    le navigateur grossirait indéfiniment avec l'historique."""
    import store, export_site
    from datetime import datetime as dt, timezone as tz

    monkeypatch.setattr(store, "data_root", lambda root=None: tmp_path / "data")
    monkeypatch.setattr(export_site, "site_path", lambda root=None: tmp_path / "site" / "a.json")

    vieux = dt(2020, 1, 1, 8, tzinfo=tz.utc)
    recent = dt.now(tz.utc)
    base = dict(
        outlet="O", source_ids=["s"], sections=["politique"], feed_categories=["P"],
        title="T", summary="E", published_is_estimated=False, lang="fr",
        kind="press", editorial=True,
    )
    store.write_articles([
        {**base, "article_id": "vieux", "url": "https://x.mg/1", "day_mg": store.mg_day(vieux),
         "published_utc": vieux, "first_seen_utc": vieux, "last_seen_utc": vieux},
        {**base, "article_id": "recent", "url": "https://x.mg/2", "day_mg": store.mg_day(recent),
         "published_utc": recent, "first_seen_utc": recent, "last_seen_utc": recent},
    ], root=tmp_path)

    payload = export_site.build(window_days=60, root=tmp_path)

    assert payload["meta"]["articles_en_base"] == 2
    assert payload["meta"]["articles"] == 1, "l'article de 2020 aurait dû être écarté"
    assert payload["articles"][0]["u"] == "https://x.mg/2"

    # Le format attendu par la page : clés courtes, listes pour les rubriques.
    article = payload["articles"][0]
    assert set(article) == {"t", "s", "u", "o", "d", "h", "r", "c", "n", "e",
                            "th", "g", "l", "x"}
    assert isinstance(article["r"], list) and isinstance(article["n"], int)
    # Les étiquettes de la grille : la rubrique « politique » du journal
    # suffit à donner le thème quand le titre ne dit rien.
    assert article["th"] == ["Politique et institutions"]
    assert article["g"] == "Actualité" and article["l"] == "National"
    assert article["x"] is False
    assert "Politique et institutions" in payload["meta"]["themes"]


# ─────────────────── grille de catégories (thème, genre, lieu) ──────────────
#
# Ces tests tournent sur une petite grille écrite ici, pas sur
# config/themes.yml : on peut ainsi enrichir les mots-clés réels sans casser
# les tests, qui vérifient les RÈGLES (points, frontières de mot, ordre), pas
# le vocabulaire.

GRILLE_TEST = """
points: {titre: 3, extrait: 1, rubrique: 2, seuil_secondaire: 3}
themes:
  - nom: Politique
    rubriques: [politique]
    mots: [député*, assemblée nationale]
  - nom: Économie
    rubriques: [économie]
    mots: [budget, banque*]
  - nom: Énergie
    mots: [jirama, mine]
  - nom: Sécurité
    rubriques: [faits divers]
    mots: [dahalo, maty]
genres:
  defaut: Actualité
  regles:
    - genre: Publicité
      categories: [publireportage]
    - genre: Opinion
      rubriques: [éditorial, chronique]
    - genre: Brève
      titres: [en bref]
lieux:
  Antananarivo: [antananarivo, analakely]
  Vakinankaratra: [antsirabe]
  Diana: [nosy be]
madagascar: [madagascar, malgache*]
"""


@pytest.fixture
def grille(tmp_path):
    from classify import load_grid
    path = tmp_path / "themes.yml"
    path.write_text(GRILLE_TEST, encoding="utf-8")
    return load_grid(path)


def labels(grille, title="", summary="", sections=(), categories=(), kind="press"):
    from classify import classify
    return classify({"title": title, "summary": summary, "sections": list(sections),
                     "feed_categories": list(categories), "kind": kind}, grille)


def test_keywords_ignore_case_and_accents(grille):
    assert labels(grille, "DÉPUTÉS en colère")["theme"] == "Politique"
    assert labels(grille, "Les deputes votent")["theme"] == "Politique"


def test_keyword_is_a_whole_word_unless_starred(grille):
    """« mine » ne doit pas trouver « déterminé » ni « minerai » : sans cette
    frontière, la moitié des articles finirait dans « Énergie »."""
    assert labels(grille, "Un dossier déterminé")["theme"] == "Non classé"
    assert labels(grille, "Le minerai exporté")["theme"] == "Non classé"
    assert labels(grille, "La mine ferme")["theme"] == "Énergie"
    # L'étoile trouve toutes les fins de mot.
    assert labels(grille, "Les banques rurales")["theme"] == "Économie"


def test_title_outweighs_summary(grille):
    article = labels(grille, "Jirama : délestages", "Le budget de la société est en baisse")
    assert article["themes"][0] == "Énergie"


def test_outlet_rubric_counts_but_title_wins(grille):
    # Rien dans le texte : la rubrique du journal donne le thème.
    assert labels(grille, "Une journée chargée", sections=["économie"])["theme"] == "Économie"
    # Le titre (3 points) l'emporte sur la rubrique (2 points).
    assert labels(grille, "Des dahalo abattus", sections=["économie"])["theme"] == "Sécurité"


def test_secondary_themes_need_enough_points(grille):
    # Budget dans le titre (3) : thème secondaire retenu.
    article = labels(grille, "Les députés adoptent le budget", sections=["politique"])
    assert article["themes"] == ["Politique", "Économie"]
    # Budget dans l'extrait seulement (1 point) : pas assez pour un secondaire.
    article = labels(grille, "Les députés en session", "Le budget attendra", sections=["politique"])
    assert article["themes"] == ["Politique"]


def test_unclassified_when_nothing_matches(grille):
    article = labels(grille, "Caverne d'Ali Baba")
    assert article["theme"] == "Non classé" and article["themes"] == ["Non classé"]


def test_genre_rules(grille):
    assert labels(grille, "Apprentis sorciers", sections=["éditorial"])["genre"] == "Opinion"
    assert labels(grille, "Offre de fêtes", categories=["Publireportage"])["genre"] == "Publicité"
    assert labels(grille, "La politique en bref")["genre"] == "Brève"
    assert labels(grille, "Les députés votent")["genre"] == "Actualité"


def test_place_first_in_title_then_summary(grille):
    assert labels(grille, "Antsirabe : un marché rénové")["lieu"] == "Vakinankaratra"
    assert labels(grille, "Un marché rénové", "À Analakely, hier")["lieu"] == "Antananarivo"
    # Deux lieux dans le titre : le premier nommé l'emporte.
    assert labels(grille, "Nosy Be et Antsirabe jumelées")["lieu"] == "Diana"


def test_foreign_outlet_article_not_about_madagascar(grille):
    """Les médias étrangers publient dans leur rubrique Madagascar des
    articles sur le Sénégal ou sur Paris. Ils ne doivent pas gonfler les
    comptes de l'actualité malgache."""
    article = labels(grille, "Sénégal : le président au chevet des familles", kind="international")
    assert article["lieu"] == "Étranger" and article["hors_madagascar"] is True

    article = labels(grille, "Madagascar : le budget voté", kind="international")
    assert article["lieu"] == "National" and article["hors_madagascar"] is False

    # La presse malgache sans lieu nommé parle du pays entier.
    article = labels(grille, "Le budget voté", kind="press")
    assert article["lieu"] == "National" and article["hors_madagascar"] is False


def test_malagasy_keywords(grille):
    assert labels(grille, "Jiolahy maty voatifitra")["theme"] == "Sécurité"


def test_real_grid_loads():
    """Le vrai fichier de configuration se charge, et chacun de ses quinze
    thèmes a des mots-clés : un thème vide ne recevrait jamais d'article."""
    from classify import load_grid
    grid = load_grid()
    assert len(grid.themes) == 15
    assert len(set(grid.theme_names)) == 15
    assert all(theme.pattern is not None for theme in grid.themes)
    assert len(grid.places) >= 23   # Antananarivo et les régions


# ───────────────────────────── analyses (D-15) ──────────────────────────────
#
# Les analyses tournent sur une petite table écrite ici, étiquetée avec la
# grille de test. Ce qui est vérifié, ce sont les garde-fous : rien n'est
# annoncé comme une tendance tant que les données ne le permettent pas.

def table_test(grille, lignes):
    """Une table étiquetée à partir de (rédaction, jour, titre[, extrait])."""
    import pandas as pd
    from classify import add_labels
    from datetime import datetime as dt, timezone as tz
    rows = []
    for i, ligne in enumerate(lignes):
        outlet, jour, titre = ligne[:3]
        extrait = ligne[3] if len(ligne) > 3 else ""
        moment = dt.fromisoformat(jour + "T09:00:00").replace(tzinfo=tz.utc)
        rows.append({
            "outlet": outlet, "day_mg": jour, "title": titre, "summary": extrait,
            "url": f"https://x.mg/{i}", "sections": [], "feed_categories": [],
            "kind": "press", "editorial": True,
            "published_utc": moment, "last_seen_utc": moment,
        })
    return add_labels(pd.DataFrame(rows), grille)


def jours_depuis(debut, n):
    from datetime import date, timedelta
    d = date.fromisoformat(debut)
    return [(d + timedelta(days=i)).isoformat() for i in range(n)]


def test_tendance_needs_enough_articles_and_a_clear_gap():
    from insights import tendance
    assert tendance(3, 50, 1, 50) == "peu", "trop peu d'articles pour conclure"
    assert tendance(20, 100, 5, 100) == "hausse"
    assert tendance(5, 100, 20, 100) == "baisse"
    assert tendance(11, 100, 9, 100) == "stable", "un petit écart n'est pas une tendance"


def test_series_starts_at_first_full_day_and_skips_today(grille):
    from insights import serie
    lignes = [("A", "2026-12-01", "Député")]                       # jour à moitié vu
    for jour in jours_depuis("2026-12-02", 4):
        lignes += [("A", jour, "Député")] * 10
    frame = table_test(grille, lignes)
    s = serie(frame, aujourd_hui="2026-12-05")
    assert s["debut"] == "2026-12-02"
    assert s["jours"] == ["2026-12-02", "2026-12-03", "2026-12-04"], "le jour en cours est incomplet"


def test_barometer_waits_for_two_full_weeks(grille):
    from datetime import datetime as dt, timezone as tz
    from insights import build
    lignes = []
    for jour in jours_depuis("2026-12-01", 8):
        lignes += [("A", jour, "Député élu"), ("A", jour, "Budget voté"), ("B", jour, "Jirama")]
    frame = table_test(grille, lignes)
    resultat = build(frame, dt(2026, 12, 9, 12, tzinfo=tz.utc), grille)
    baro = resultat["barometre"]
    assert baro["comparaison"] is False
    assert baro["comparaison_des_le"] == "2026-12-15"
    assert all("tendance" not in ligne for ligne in baro["themes"])
    assert any("trop courte" in p for p in resultat["en_bref"])
    assert not any("hausse" in p for p in resultat["en_bref"])


def test_barometer_flags_a_clear_rise(grille):
    from datetime import datetime as dt, timezone as tz
    from insights import build
    lignes = []
    jours = jours_depuis("2026-12-01", 14)
    for i, jour in enumerate(jours):
        lignes += [("A", jour, "Budget voté")] * 4
        # L'énergie passe d'un article par jour à cinq la deuxième semaine.
        lignes += [("A", jour, "Jirama délestage")] * (1 if i < 7 else 5)
    frame = table_test(grille, lignes)
    resultat = build(frame, dt(2026, 12, 15, 12, tzinfo=tz.utc), grille)
    baro = {l["theme"]: l for l in resultat["barometre"]["themes"]}
    assert resultat["barometre"]["comparaison"] is True
    assert baro["Énergie"]["tendance"] == "hausse"
    assert baro["Économie"]["tendance"] in {"baisse", "stable"}
    assert any("hausse" in p and "énergie" in p for p in resultat["en_bref"])


def test_blind_spot_and_missing_regions(grille, monkeypatch):
    import insights
    from datetime import datetime as dt, timezone as tz
    monkeypatch.setattr(insights, "PROFIL_MIN", 10)
    lignes = []
    for jour in jours_depuis("2026-12-01", 5):
        lignes += [("A", jour, "Député à Antsirabe"), ("A", jour, "Jirama"), ("A", jour, "Budget")]
        lignes += [("B", jour, "Député"), ("B", jour, "Budget"), ("B", jour, "Budget")]
    frame = table_test(grille, lignes)
    couv = insights.build(frame, dt(2026, 12, 6, 12, tzinfo=tz.utc), grille)["couverture"]
    profils = {p["redaction"]: p for p in couv["profils"]}
    # B ne parle jamais d'énergie alors qu'au rythme de l'ensemble on attendrait
    # 2,5 articles : sous le seuil de 3, ce n'est pas encore un angle mort.
    assert profils["B"]["angles_morts"] == []
    monkeypatch.setattr(insights, "ANGLE_MORT_ATTENDU", 2.0)
    couv = insights.build(frame, dt(2026, 12, 6, 12, tzinfo=tz.utc), grille)["couverture"]
    profils = {p["redaction"]: p for p in couv["profils"]}
    assert [a["theme"] for a in profils["B"]["angles_morts"]] == ["Énergie"]
    regions = {r["region"]: r["n"] for r in couv["regions"]}
    assert regions == {"Vakinankaratra": 5, "Diana": 0}
    assert couv["regions_absentes"] == ["Diana"]


def test_shared_story_needs_two_outlets(grille):
    from datetime import datetime as dt, timezone as tz
    from insights import build
    frame = table_test(grille, [
        ("A", "2026-12-08", "Rajoelina mise en accusation votée par les députés",
         "Assemblée nationale Tsimbazaza haute cour justice"),
        ("B", "2026-12-08", "Mise en accusation de Rajoelina adoptée par les députés",
         "Assemblée nationale haute cour justice vote"),
        ("A", "2026-12-08", "Rajoelina mise en accusation, la suite à Tsimbazaza",
         "Assemblée nationale haute cour justice"),
        ("C", "2026-12-08", "Coupe de football à Mahajanga", "Barea victoire"),
    ])
    suj = build(frame, dt(2026, 12, 9, 12, tzinfo=tz.utc), grille)["sujets"]
    assert suj["nb_sujets"] == 1
    sujet = suj["sujets"][0]
    assert sujet["redactions"] == ["A", "B"] and sujet["n"] == 3


def questions_test(acteurs=(), quotidien=()):
    from classify import _pattern
    return {"acteurs": [(nom, _pattern(mots)) for nom, mots in acteurs],
            "quotidien": [(nom, _pattern(mots)) for nom, mots in quotidien]}


def question(resultat, cle):
    return next(q for q in resultat["questionnaire"] if q["id"] == cle)


def test_questionnaire_says_when_it_cannot_answer_yet(grille):
    from datetime import datetime as dt, timezone as tz
    from insights import build
    lignes = []
    for jour in jours_depuis("2026-12-02", 7):
        lignes += [("A", jour, "Député à Antsirabe")] * 4 + [("B", jour, "Barea en finale")] * 4
    resultat = build(table_test(grille, lignes), dt(2026, 12, 9, 12, tzinfo=tz.utc), grille,
                     questions=questions_test())
    evolution = question(resultat, "evolution")
    assert not evolution["disponible"]
    assert "16 décembre" in evolution["reponse"][0], "la page dit quand la réponse arrivera"
    assert not question(resultat, "etranger")["disponible"], "aucun média étranger"
    assert question(resultat, "themes")["disponible"]
    assert all(q["reflexion"] == [] for q in resultat["questionnaire"] if not q["disponible"])


def test_actors_are_counted_and_silences_named(grille):
    from datetime import datetime as dt, timezone as tz
    from insights import build
    frame = table_test(grille, [
        ("A", "2026-12-08", "La Jirama annonce des délestages"),
        ("B", "2026-12-08", "Délestages : la Jirama s'explique"),
        ("A", "2026-12-08", "Barea en finale"),
    ])
    questions = questions_test(
        acteurs=[("La Jirama", ["jirama"]), ("Le Sénat", ["sénat"])],
        quotidien=[("Électricité", ["délestage*"]), ("École", ["école*"])],
    )
    resultat = build(frame, dt(2026, 12, 9, 12, tzinfo=tz.utc), grille, questions=questions)
    acteurs = question(resultat, "acteurs")
    assert [(c["label"], c["n"], c["redactions"]) for c in acteurs["chiffres"]] == [
        ("La Jirama", 2, 2), ("Le Sénat", 0, 0)]
    assert "la Jirama (2 articles, 2 rédactions)" in acteurs["reponse"][0]
    assert acteurs["reponse"][1] == "Aucun article ne cite le Sénat.", "un silence est signalé"


def test_mentions_ignore_words_far_into_the_excerpt():
    import pandas as pd
    from classify import _pattern
    from insights import _cherche, DEBUT_EXTRAIT
    f = pd.DataFrame({"title": ["Accident sur la RN7", "Hôpital de Befelatanana"],
                      "summary": ["x" * DEBUT_EXTRAIT + " transporté à l'hôpital", ""]})
    assert _cherche(f, _pattern(["hôpital"])) == [False, True]
