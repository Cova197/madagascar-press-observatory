"""Analyses automatiques : ce que la presse a raconté, recalculé à chaque collecte.

Écrit site/insights.json, que la page site/analyses.html affiche. Comme
site/articles.json, ce fichier n'est pas versionné : il se reconstruit à
chaque déploiement du site, donc après chaque collecte (D-04, D-15).

LE QUESTIONNAIRE

La page affiche neuf questions posées à la presse (questionnaire), chacune
avec sa réponse chiffrée, quelques articles pour vérifier, et des pistes
« pour réfléchir » qui sont des questions, jamais des conclusions (D-16).
Les réponses s'appuient sur des calculs intermédiaires, gardés dans le JSON :

  sujets         les sujets repris par plusieurs rédactions cette semaine
  baromètre      la part de chaque thème cette semaine, et son évolution
                 par rapport à la semaine précédente
  couverture     ce que chaque rédaction traite plus que les autres, et les
                 régions dont personne ne parle
  rythme         combien chaque rédaction publie par jour

Les acteurs suivis et les problèmes du quotidien viennent de
config/questions.yml.

DIRE CE QUE LES DONNÉES PERMETTENT, ET PAS PLUS

Une série de quelques jours ne dit presque rien d'une tendance. Chaque
analyse porte donc sa propre condition, et la page affiche cette condition au
lieu d'un chiffre trompeur :

  — le jour en cours est incomplet : il n'entre dans aucune comparaison ;
  — l'évolution d'un thème n'est calculée qu'avec deux semaines complètes, et
    n'est signalée que si l'écart est net (test de deux proportions, |z| ≥ 2)
    et porte sur assez d'articles ;
  — un « angle mort » n'est signalé que si la rédaction aurait dû publier au
    moins trois articles sur ce thème au rythme des autres, et n'en a publié
    aucun ;
  — un profil de rédaction n'est dressé qu'à partir de trente articles.

Toutes ces analyses partent des étiquettes de config/themes.yml, qui se
trompent sur environ un article sur dix (D-14) : elles comptent les grands
mouvements, pas les nuances.
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from classify import NON_CLASSE, default_grid, plain, read_classified  # noqa: E402
from normalize import mg_day  # noqa: E402

SEMAINE = 7
FENETRE_COUVERTURE = 30       # jours complets lus pour la couverture
DEBUT_PART_MINIMALE = 0.25    # un jour à moins de 25 % du volume médian ouvre mal la série
TENDANCE_Z = 2.0              # écart net entre deux semaines
TENDANCE_MIN = 5              # articles au moins dans la semaine la plus forte
TENDANCE_RAPPORT = 1.5        # et une part multipliée ou divisée par 1,5 au moins
PROFIL_MIN = 30               # articles d'actualité pour dresser le profil d'une rédaction
ANGLE_MORT_ATTENDU = 3.0      # articles attendus au rythme des autres, pour parler d'angle mort
SPECIALITE_RAPPORT = 2.0      # part au moins double de celle de l'ensemble
SPECIALITE_MIN = 5
SILENCE_JOURS = 2             # jours sans article pour une rédaction qui publie d'habitude chaque jour
SUJETS_MAX = 8
SUJET_ARTICLES_MAX = 15

ANTANANARIVO = "Antananarivo"

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def insights_path(root: Path | None = None) -> Path:
    root = root or Path(__file__).resolve().parent.parent
    return root / "site" / "insights.json"


def _d(day: str) -> date:
    return date.fromisoformat(day)


def lisible(day: str, avec_jour: bool = False) -> str:
    d = _d(day)
    texte = f"{1 if d.day == 1 else d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]}"
    return f"{JOURS[d.weekday()]} {texte}" if avec_jour else texte


def _plage(debut: str, fin: str) -> list[str]:
    a, b = _d(debut), _d(fin)
    return [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


def pct(part: float) -> str:
    """Un pourcentage à la française : « 12 % », « 0,8 % »."""
    valeur = 100 * part
    texte = f"{valeur:.0f}" if valeur >= 10 or valeur == 0 else f"{valeur:.1f}"
    return texte.replace(".", ",") + "\u00a0%"   # espace insécable : « 11 % » ne se coupe pas


def _liste(mots: list[str]) -> str:
    mots = [m for m in mots if m]
    if len(mots) <= 1:
        return "".join(mots)
    return ", ".join(mots[:-1]) + " et " + mots[-1]


# ─────────────────────────────── la série ───────────────────────────────────

def serie(frame, aujourd_hui: str) -> dict:
    """Où commence la série, et quels jours sont complets.

    Le premier jour de la table est souvent un jour à moitié vu : la première
    collecte ne remonte que ce que les flux contiennent encore. La série
    commence donc au premier jour qui atteint le quart du volume médian. Le
    jour en cours n'est jamais complet.
    """
    jours = frame.loc[frame["day_mg"] < aujourd_hui, "day_mg"]
    if len(jours) == 0:
        return {"debut": None, "dernier_complet": None, "jours": [], "aujourd_hui": aujourd_hui}
    volume = jours.value_counts()
    tous = _plage(volume.index.min(), max(volume.index))
    par_jour = [int(volume.get(j, 0)) for j in tous]
    mediane = sorted(par_jour)[len(par_jour) // 2]
    seuil = DEBUT_PART_MINIMALE * mediane
    debut = next(j for j, n in zip(tous, par_jour) if n >= seuil)
    veille = (_d(aujourd_hui) - timedelta(days=1)).isoformat()
    return {
        "debut": debut,
        "dernier_complet": veille,
        "jours": _plage(debut, veille),
        "aujourd_hui": aujourd_hui,
    }


def _actualite(frame):
    """Les articles qui parlent de Madagascar et rapportent un fait : ni
    opinion, ni brève, ni publicité, ni article de média étranger sur un
    autre pays."""
    return frame[(frame["genre"] == "Actualité") & (~frame["hors_madagascar"])
                 & (frame["editorial"])]


# ───────────────────────────── le baromètre ─────────────────────────────────

def z_deux_proportions(a: int, n_a: int, b: int, n_b: int) -> float:
    """Écart entre deux parts, en nombre d'écarts-types (test classique de
    deux proportions, avec la part commune sous l'hypothèse d'égalité)."""
    if n_a == 0 or n_b == 0:
        return 0.0
    commune = (a + b) / (n_a + n_b)
    ecart = math.sqrt(commune * (1 - commune) * (1 / n_a + 1 / n_b))
    if ecart == 0:
        return 0.0
    return (a / n_a - b / n_b) / ecart


def tendance(a: int, n_a: int, b: int, n_b: int) -> str:
    """« hausse », « baisse », « stable » ou « peu » (trop peu d'articles)."""
    if max(a, b) < TENDANCE_MIN:
        return "peu"
    z = z_deux_proportions(a, n_a, b, n_b)
    part_a, part_b = a / n_a, b / n_b
    if z >= TENDANCE_Z and (part_b == 0 or part_a / part_b >= TENDANCE_RAPPORT):
        return "hausse"
    if z <= -TENDANCE_Z and (part_a == 0 or part_b / part_a >= TENDANCE_RAPPORT):
        return "baisse"
    return "stable"


def barometre(actu, s: dict, themes: list[str]) -> dict:
    jours = s["jours"]
    if not jours:
        return {"disponible": False, "themes": []}
    cette = jours[-SEMAINE:]
    avant = jours[-2 * SEMAINE:-SEMAINE] if len(jours) >= 2 * SEMAINE else []
    comparaison = bool(avant)

    a = actu[actu["day_mg"].isin(cette)]
    b = actu[actu["day_mg"].isin(avant)]
    n_a, n_b = len(a), len(b)
    compte_a = a["theme"].value_counts()
    compte_b = b["theme"].value_counts()
    par_jour = actu[actu["day_mg"].isin(jours)].groupby(["theme", "day_mg"]).size()
    aujourd_hui = actu[actu["day_mg"] == s["aujourd_hui"]]["theme"].value_counts()

    lignes = []
    for theme in themes:
        x, y = int(compte_a.get(theme, 0)), int(compte_b.get(theme, 0))
        if not x and not y and theme == NON_CLASSE:
            continue
        ligne = {
            "theme": theme,
            "n": x,
            "part": round(x / n_a, 4) if n_a else 0,
            "jours": [int(par_jour.get((theme, j), 0)) for j in jours],
            "aujourd_hui": int(aujourd_hui.get(theme, 0)),
        }
        if comparaison:
            ligne["n_avant"] = y
            ligne["part_avant"] = round(y / n_b, 4) if n_b else 0
            ligne["tendance"] = tendance(x, n_a, y, n_b)
            ligne["z"] = round(z_deux_proportions(x, n_a, y, n_b), 2)
        lignes.append(ligne)
    lignes.sort(key=lambda l: -l["n"])

    debut = _d(s["debut"])
    return {
        "disponible": True,
        "semaine": [cette[0], cette[-1]],
        "semaine_avant": [avant[0], avant[-1]] if avant else None,
        "articles": n_a,
        "articles_avant": n_b,
        "comparaison": comparaison,
        "comparaison_des_le": (debut + timedelta(days=2 * SEMAINE)).isoformat(),
        "jours": jours,
        "themes": lignes,
    }


# ───────────────────────────── la couverture ────────────────────────────────

def couverture(actu, s: dict, themes: list[str], grid) -> dict:
    jours = s["jours"][-FENETRE_COUVERTURE:]
    if not jours:
        return {"disponible": False}
    f = actu[actu["day_mg"].isin(jours)]
    total = len(f)
    ensemble = f["theme"].value_counts()
    parts = {t: ensemble.get(t, 0) / total for t in themes} if total else {}

    profils, trop_peu = [], []
    for outlet, groupe in f.groupby("outlet"):
        n = len(groupe)
        if n < PROFIL_MIN:
            trop_peu.append({"redaction": outlet, "n": n})
            continue
        compte = groupe["theme"].value_counts()
        cellules, angles, specialites = [], [], []
        for t in themes:
            if t == NON_CLASSE:
                continue
            c = int(compte.get(t, 0))
            part = c / n
            attendu = n * parts.get(t, 0)
            cellules.append({"theme": t, "n": c, "part": round(part, 4)})
            if c == 0 and attendu >= ANGLE_MORT_ATTENDU:
                angles.append({"theme": t, "attendu": round(attendu, 1)})
            if c >= SPECIALITE_MIN and parts.get(t, 0) and part >= SPECIALITE_RAPPORT * parts[t]:
                specialites.append({"theme": t, "part": round(part, 4),
                                    "part_ensemble": round(parts[t], 4)})
        specialites.sort(key=lambda x: -x["part"] / x["part_ensemble"])
        profils.append({"redaction": outlet, "n": n, "themes": cellules,
                        "angles_morts": angles, "specialites": specialites})
    profils.sort(key=lambda p: -p["n"])

    # Régions : un article compte pour chaque région qu'il nomme, dans le titre
    # ou l'extrait — pas seulement la première, qui sert d'étiquette de lieu.
    textes = [plain(t) + " " + plain(e) for t, e in zip(f["title"], f["summary"])]
    regions = []
    for lieu, motif in grid.places:
        touches = [i for i, texte in enumerate(textes) if motif.search(texte)]
        redactions = Counter(f["outlet"].iloc[i] for i in touches)
        regions.append({
            "region": lieu,
            "n": len(touches),
            "part": round(len(touches) / total, 4) if total else 0,
            "redactions": len(redactions),
        })
    capitale = next((r for r in regions if r["region"] == ANTANANARIVO), None)
    autres = [r for r in regions if r["region"] != ANTANANARIVO]
    autres.sort(key=lambda r: (-r["n"], r["region"]))
    hors_capitale = sum(
        1 for texte in textes
        if any(m.search(texte) for lieu, m in grid.places if lieu != ANTANANARIVO)
    )
    return {
        "disponible": True,
        "periode": [jours[0], jours[-1]],
        "nb_jours": len(jours),
        "articles": total,
        "parts_ensemble": {t: round(p, 4) for t, p in parts.items() if t != NON_CLASSE},
        "profils": profils,
        "trop_peu": sorted(trop_peu, key=lambda x: -x["n"]),
        "capitale": capitale,
        "regions": autres,
        "regions_absentes": [r["region"] for r in autres if r["n"] == 0],
        "part_hors_capitale": round(hors_capitale / total, 4) if total else 0,
    }


# ─────────────────────────────── le rythme ──────────────────────────────────

def rythme(frame, s: dict) -> dict:
    jours = s["jours"]
    if not jours:
        return {"disponible": False}
    f = frame[frame["editorial"]]
    lignes = []
    for outlet, groupe in f.groupby("outlet"):
        par_jour = groupe["day_mg"].value_counts()
        serie_jours = [int(par_jour.get(j, 0)) for j in jours]
        actifs = sum(1 for n in serie_jours if n)
        dernier = max(groupe["day_mg"])
        silence = (_d(s["aujourd_hui"]) - _d(dernier)).days
        # « Quotidienne » : a publié au moins six jours sur sept depuis le début.
        quotidienne = actifs >= 0.8 * len(jours) and len(jours) >= SEMAINE
        lignes.append({
            "redaction": outlet,
            "jours": serie_jours,
            "total": int(sum(serie_jours)),
            "moyenne": round(sum(serie_jours) / len(jours), 1),
            "jours_actifs": actifs,
            "dernier": dernier,
            "silence": quotidienne and silence > SILENCE_JOURS,
        })
    lignes.sort(key=lambda l: -l["total"])
    total = [int(sum(l["jours"][i] for l in lignes)) for i in range(len(jours))]
    return {"disponible": True, "jours": jours, "total": total, "redactions": lignes}


# ─────────────────────────────── les sujets ─────────────────────────────────

# Mots trop courants pour signaler un même sujet. Les autres mots de quatre
# lettres ou plus du titre et du début de l'extrait servent à comparer.
VIDES = set("""
le la les des du de un une et en au aux pour par sur dans avec sans sous entre
vers contre chez est sont ont ete etre plus moins tres tout tous toute toutes
cette ces cet son ses leur leurs qui que quoi dont mais pas elle elles nous
vous lui apres avant depuis lors comme aussi deja encore fait faire selon jour
jours annee annees mois semaine hier demain aujourd madagascar malgache
malgaches malagasy pays nouveau nouvelle nouveaux nouvelles grand grande
premier premiere deux trois quatre quand ainsi alors toujours afin cours
fois face pres bien sera seront peut doit avoir partir ceux celle celui
lundi mardi mercredi jeudi vendredi samedi dimanche janvier fevrier mars avril
juin juillet aout septembre octobre novembre decembre
izay ireo amin ary tsy any eto mba iray ho fa no
""".split())

SIMILITUDE = 0.20             # part de mots communs (Jaccard) pour deux articles
SIMILITUDE_TITRE = 0.15       # suffit si les titres partagent deux mots
ECART_JOURS = 2


def mots(texte: str) -> set[str]:
    return {m for m in re.findall(r"[a-z0-9]+", plain(texte))
            if len(m) >= 4 and m not in VIDES and not m.isdigit()}


def meme_sujet(a: dict, b: dict) -> bool:
    """Deux articles de rédactions différentes, à deux jours d'écart au plus,
    qui partagent assez de mots pour parler du même événement."""
    if a["outlet"] == b["outlet"]:
        return False
    if abs((_d(a["day_mg"]) - _d(b["day_mg"])).days) > ECART_JOURS:
        return False
    union = a["_m"] | b["_m"]
    if not union:
        return False
    jaccard = len(a["_m"] & b["_m"]) / len(union)
    return jaccard >= SIMILITUDE or (jaccard >= SIMILITUDE_TITRE and len(a["_t"] & b["_t"]) >= 2)


def sujets(frame, s: dict) -> dict:
    """Les sujets repris par au moins deux rédactions sur les sept derniers
    jours, jour en cours compris.

    C'est une comparaison de mots, pas de sens : deux titres qui décrivent le
    même fait avec des mots différents ne sont pas reliés, et deux articles
    qui partagent des noms propres peuvent l'être à tort. Les embeddings
    prévus (D-10) feront mieux ; ceci donne déjà les grandes affaires.
    """
    debut = (_d(s["aujourd_hui"]) - timedelta(days=SEMAINE - 1)).isoformat()
    f = frame[(frame["day_mg"] >= debut) & (frame["editorial"])
              & (~frame["hors_madagascar"]) & (frame["genre"] != "Publicité")]
    articles = f.sort_values("published_utc").to_dict("records")
    for a in articles:
        a["_t"] = mots(a["title"])
        a["_m"] = a["_t"] | mots((a["summary"] or "")[:200])

    parent = list(range(len(articles)))

    def racine(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    liens = Counter()
    for i in range(len(articles)):
        for j in range(i + 1, len(articles)):
            if meme_sujet(articles[i], articles[j]):
                parent[racine(i)] = racine(j)
                liens[i] += 1
                liens[j] += 1

    groupes: dict[int, list[int]] = {}
    for i in range(len(articles)):
        groupes.setdefault(racine(i), []).append(i)

    resultat = []
    for membres in groupes.values():
        redactions = sorted({articles[i]["outlet"] for i in membres})
        if len(redactions) < 2:
            continue
        # Le titre qui représente le sujet : celui de l'article le plus relié
        # aux autres, à égalité le plus ancien.
        central = max(membres, key=lambda i: (liens[i], -i))
        themes = Counter(articles[i]["theme"] for i in membres)
        jours = sorted({articles[i]["day_mg"] for i in membres})
        resultat.append({
            "titre": articles[central]["title"],
            "theme": themes.most_common(1)[0][0],
            "redactions": redactions,
            "n": len(membres),
            "du": jours[0],
            "au": jours[-1],
            "articles": [
                {"o": articles[i]["outlet"], "t": articles[i]["title"],
                 "u": articles[i]["url"], "d": articles[i]["day_mg"]}
                for i in sorted(membres, key=lambda i: articles[i]["published_utc"])
            ][:SUJET_ARTICLES_MAX],
        })
    resultat.sort(key=lambda g: g["au"], reverse=True)
    resultat.sort(key=lambda g: (-len(g["redactions"]), -g["n"]))

    # Pour chaque rédaction : combien de ses articles parlent d'un sujet qu'une
    # autre rédaction a aussi traité. Le reste, ce sont ses sujets à elle.
    repris_par = Counter()
    for membres in groupes.values():
        if len({articles[i]["outlet"] for i in membres}) >= 2:
            repris_par.update(articles[i]["outlet"] for i in membres)
    total_par = Counter(a["outlet"] for a in articles)
    par_redaction = sorted(
        ({"redaction": o, "n": n, "repris": repris_par[o]} for o, n in total_par.items()),
        key=lambda x: -x["n"],
    )
    return {
        "periode": [debut, s["aujourd_hui"]],
        "articles": len(articles),
        "repris": sum(g["n"] for g in resultat),
        "sujets": resultat[:SUJETS_MAX],
        "nb_sujets": len(resultat),
        "par_redaction": par_redaction,
    }


# ─────────────────────────────── en bref ────────────────────────────────────

def en_bref(s, baro, couv, ryth, suj) -> list[str]:
    """Quelques phrases tirées des chiffres. Chacune n'est écrite que si la
    condition qui la rend vraie est remplie."""
    phrases = []
    if baro.get("disponible") and baro["articles"]:
        a, b = baro["semaine"]
        tete = [l for l in baro["themes"] if l["theme"] != NON_CLASSE][:3]
        phrases.append(
            f"Du {lisible(a)} au {lisible(b)}, {baro['articles']} articles d'actualité. "
            "Les thèmes les plus traités : "
            + _liste([f"{l['theme'].lower()} ({pct(l['part'])})" for l in tete]) + "."
        )
    if suj["sujets"]:
        premier = suj["sujets"][0]
        phrases.append(
            f"Le sujet le plus repris cette semaine : « {premier['titre']} », "
            f"traité par {len(premier['redactions'])} rédactions ({premier['n']} articles)."
        )
    if baro.get("disponible"):
        if baro["comparaison"]:
            hausse = [l["theme"].lower() for l in baro["themes"] if l.get("tendance") == "hausse"]
            baisse = [l["theme"].lower() for l in baro["themes"] if l.get("tendance") == "baisse"]
            if hausse or baisse:
                morceaux = []
                if hausse:
                    morceaux.append("en nette hausse : " + _liste(hausse))
                if baisse:
                    morceaux.append("en nette baisse : " + _liste(baisse))
                phrases.append("Par rapport à la semaine précédente, "
                               + " ; ".join(morceaux) + ".")
            else:
                phrases.append("Aucun thème ne change nettement de place par rapport "
                               "à la semaine précédente.")
        else:
            phrases.append(
                "La série est trop courte pour comparer deux semaines : les tendances "
                f"s'afficheront à partir du {lisible(baro['comparaison_des_le'])}."
            )
    if couv.get("disponible") and couv["articles"]:
        absentes = couv["regions_absentes"]
        if absentes:
            phrases.append(
                f"{len(absentes)} régions sur {len(couv['regions'])} n'apparaissent dans "
                f"aucun article depuis le {lisible(couv['periode'][0])}, dont "
                + _liste(absentes[:3]) + "."
            )
        capitale = couv["capitale"]
        if capitale:
            phrases.append(
                f"{pct(capitale['part'])} des articles nomment Antananarivo, "
                f"{pct(couv['part_hors_capitale'])} une autre région."
            )
    if ryth.get("disponible"):
        muets = [l["redaction"] for l in ryth["redactions"] if l["silence"]]
        if muets:
            phrases.append(
                "Plus rien de " + _liste(muets) + " depuis plus de "
                f"{SILENCE_JOURS} jours : soit la rédaction s'est tue, soit son flux "
                "ne répond plus. Voir le rapport de santé des flux."
            )
    return phrases


# ───────────────────────────── le questionnaire ─────────────────────────────
#
# La page pose des questions à la presse et y répond avec les articles. Une
# réponse ne dit que ce que les chiffres montrent ; les pistes « pour
# réfléchir » sont des questions, jamais des conclusions : c'est au lecteur de
# chercher le pourquoi. Une question sans assez d'articles le dit, au lieu de
# répondre avec trois cas.

ETRANGER_MIN = 5              # articles de médias étrangers pour les comparer
OPINION_MIN = 5               # textes d'opinion pour en parler
CONTRASTE_MIN = 5             # articles au moins chez la rédaction qui en publie le plus
CONTRASTE_RAPPORT = 3.0       # et une part au moins trois fois plus forte que chez l'autre
EXEMPLES = 3


def questions_path(root: Path | None = None) -> Path:
    root = root or Path(__file__).resolve().parent.parent
    return root / "config" / "questions.yml"


def charger_questions(path: Path | None = None) -> dict:
    """Les acteurs et les sujets du quotidien de config/questions.yml, chacun
    avec son expression de recherche."""
    import yaml
    from classify import _pattern

    path = path or questions_path()
    if not path.exists():
        return {"acteurs": [], "quotidien": []}
    brut = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    resultat = {}
    for cle in ("acteurs", "quotidien"):
        resultat[cle] = [
            (entree["nom"], motif)
            for entree in brut.get(cle) or []
            if (motif := _pattern(entree.get("mots") or [])) is not None
        ]
    return resultat


def _n(n: int, singulier: str, pluriel: str | None = None) -> str:
    return f"{n} {singulier if n == 1 else (pluriel or singulier + 's')}"


def _exemples(f, n: int = EXEMPLES) -> list[dict]:
    """Les articles les plus récents, pour aller lire soi-même."""
    recents = f.sort_values("published_utc", ascending=False).head(n)
    return [{"o": r["outlet"], "t": r["title"], "u": r["url"], "d": r["day_mg"]}
            for r in recents.to_dict("records")]


def _question(cle: str, question: str, **champs) -> dict:
    q = {"id": cle, "question": question, "disponible": True, "periode": None,
         "reponse": [], "chiffres": [], "exemples": [], "reflexion": []}
    q.update(champs)
    return q


def _indisponible(cle: str, question: str, raison: str) -> dict:
    return _question(cle, question, disponible=False, reponse=[raison])


def _du_au(debut: str, fin: str) -> str:
    return f"du {lisible(debut)} au {lisible(fin)}"


def _fenetre_mois(s: dict) -> list[str]:
    """Les trente derniers jours de la série, jour en cours compris."""
    if not s["debut"]:
        return [s["aujourd_hui"]]
    return (s["jours"] + [s["aujourd_hui"]])[-FENETRE_COUVERTURE:]


DEBUT_EXTRAIT = 150           # caractères d'extrait lus pour une mention


def _cherche(f, motif) -> list[bool]:
    """Le titre et le début de l'extrait : plus loin, un mot cité en passant
    ferait compter l'article à tort."""
    return [bool(motif.search(plain(t) + " " + plain((e or "")[:DEBUT_EXTRAIT])))
            for t, e in zip(f["title"], f["summary"])]


def _theme(t: str) -> str:
    return f"« {t[:1].lower()}{t[1:]} »"


def _nom(label: str) -> str:
    """« L'Assemblée nationale » au milieu d'une phrase : « l'Assemblée nationale »."""
    if re.match(r"^(Le |La |Les |L')", label):
        return label[:1].lower() + label[1:]
    return label


def q_themes(actu, s: dict, themes: list[str]) -> dict:
    question = "De quoi la presse parle-t-elle le plus cette semaine ?"
    jours = (s["jours"] + [s["aujourd_hui"]])[-SEMAINE:]
    f = actu[actu["day_mg"].isin(jours)]
    n = len(f)
    if n < 20:
        return _indisponible("themes", question,
                             "Pas encore assez d'articles cette semaine pour répondre.")
    compte = f["theme"].value_counts()
    lignes = [(t, int(compte.get(t, 0))) for t in themes if t != NON_CLASSE]
    lignes.sort(key=lambda x: -x[1])
    tete, queue = lignes[:3], lignes[-1]
    reponse = [
        f"{_du_au(jours[0], jours[-1]).capitalize()}, {n} articles d'actualité. En tête : "
        + _liste([f"{t.lower()} ({pct(c / n)})" for t, c in tete]) + ".",
        f"Le thème le moins traité : {_theme(queue[0])}, avec {_n(queue[1], 'article')}.",
    ]
    reflexion = [
        f"Le thème {_theme(tete[0][0])} occupe {pct(tete[0][1] / n)} des articles, "
        f"le thème {_theme(queue[0])} {pct(queue[1] / n)}. Cette place reflète-t-elle ce qui "
        "compte pour les Malgaches, ou ce qui est le plus facile à couvrir ?",
    ]
    return _question(
        "themes", question, periode=[jours[0], jours[-1]], reponse=reponse,
        chiffres=[{"label": t, "n": c, "part": round(c / n, 4)} for t, c in lignes],
        exemples=_exemples(f[f["theme"] == tete[0][0]]),
        reflexion=reflexion,
    )


def q_unanimite(suj: dict) -> dict:
    question = "Quels événements ont mobilisé plusieurs rédactions ?"
    if not suj["sujets"]:
        return _indisponible("unanimite", question,
                             "Aucun sujet n'a été traité par deux rédactions cette semaine.")
    premier = suj["sujets"][0]
    part = suj["repris"] / suj["articles"] if suj["articles"] else 0
    reponse = [
        f"{_n(suj['nb_sujets'], 'événement')} traités par au moins deux rédactions "
        f"{_du_au(*suj['periode'])}. Le plus suivi : « {premier['titre']} », par "
        f"{len(premier['redactions'])} rédactions ({_n(premier['n'], 'article')}).",
        f"Au total, {pct(part)} des articles portent sur un sujet qu'une autre "
        "rédaction a aussi traité.",
    ]
    reflexion = [
        f"Pourquoi « {premier['titre']} » a-t-il mobilisé autant de rédactions, et "
        "de quoi a-t-on moins parlé pendant ce temps ?",
    ]
    if part < 0.5:
        reflexion.append(
            f"Plus de la moitié des articles ({pct(1 - part)}) ne sont repris nulle part "
            "ailleurs. Les journaux couvrent-ils des réalités différentes, ou chacun "
            "suit-il ses propres sources ?")
    return _question(
        "unanimite", question, periode=suj["periode"], reponse=reponse,
        chiffres=[{"label": g["titre"], "n": len(g["redactions"]), "unite": "rédactions",
                   "detail": ", ".join(g["redactions"])} for g in suj["sujets"][:5]],
        exemples=[{"o": a["o"], "t": a["t"], "u": a["u"], "d": a["d"]}
                  for a in premier["articles"][:EXEMPLES]],
        reflexion=reflexion,
    )


def _mentions(f, liste) -> list[dict]:
    lignes = []
    for nom, motif in liste:
        touche = f[_cherche(f, motif)] if len(f) else f
        lignes.append({"label": nom, "n": len(touche),
                       "redactions": int(touche["outlet"].nunique()) if len(touche) else 0,
                       "_f": touche})
    lignes.sort(key=lambda l: (-l["n"], l["label"]))
    return lignes


def _sans_f(lignes):
    return [{k: v for k, v in l.items() if k != "_f"} for l in lignes]


def q_acteurs(presse, s: dict, liste) -> dict:
    question = "Qui est au centre de l'actualité ?"
    if not liste:
        return _indisponible("acteurs", question,
                             "Aucun acteur à suivre dans config/questions.yml.")
    jours = _fenetre_mois(s)
    f = presse[presse["day_mg"].isin(jours)]
    lignes = _mentions(f, liste)
    cites = [l for l in lignes if l["n"]]
    if not cites:
        return _indisponible("acteurs", question,
                             "Aucun des acteurs suivis n'est encore cité.")
    tete = cites[:3]
    reponse = [
        f"Les plus cités {_du_au(jours[0], jours[-1])} : "
        + _liste([f"{_nom(l['label'])} ({_n(l['n'], 'article')}, {_n(l['redactions'], 'rédaction')})"
                  for l in tete]) + ".",
    ]
    absents = [l["label"] for l in lignes if not l["n"]]
    reflexion = [
        f"Dans les articles qui citent {_nom(tete[0]['label'])}, qui a la parole, "
        "et qui n'est jamais interrogé ?",
    ]
    if absents:
        reponse.append("Aucun article ne cite " + _liste([_nom(a) for a in absents]) + ".")
        reflexion.append(
            "Ce silence sur " + _liste([_nom(a) for a in absents[:2]])
            + " veut-il dire qu'il ne se passe rien, ou que personne ne regarde ?")
    return _question(
        "acteurs", question, periode=[jours[0], jours[-1]], reponse=reponse,
        chiffres=_sans_f(lignes), exemples=_exemples(tete[0]["_f"]),
        reflexion=reflexion,
    )


def q_quotidien(presse, s: dict, liste) -> dict:
    question = "Quels problèmes du quotidien apparaissent dans la presse ?"
    if not liste:
        return _indisponible("quotidien", question,
                             "Aucun sujet du quotidien dans config/questions.yml.")
    jours = _fenetre_mois(s)
    f = presse[presse["day_mg"].isin(jours)]
    n = len(f)
    if n < 20:
        return _indisponible("quotidien", question,
                             "Pas encore assez d'articles pour répondre.")
    lignes = _mentions(f, liste)
    for l in lignes:
        l["part"] = round(l["n"] / n, 4)
    tete, queue = lignes[0], lignes[-1]
    reponse = [
        f"Sur {n} articles {_du_au(jours[0], jours[-1])}, le sujet du quotidien le plus "
        f"présent est {_theme(tete['label'])} ({_n(tete['n'], 'article')}), "
        f"le moins présent {_theme(queue['label'])} ({_n(queue['n'], 'article')}).",
    ]
    reflexion = [
        f"{tete['label']} revient dans {_n(tete['n'], 'article')}. La presse en parle-t-elle "
        "à partir de ce que vivent les gens, ou à partir des annonces officielles ?",
        f"{queue['label']} n'apparaît que dans {_n(queue['n'], 'article')}. Le problème "
        "est-il moins grave, ou moins visible depuis les rédactions ?",
    ]
    return _question(
        "quotidien", question, periode=[jours[0], jours[-1]], reponse=reponse,
        chiffres=_sans_f(lignes), exemples=_exemples(tete["_f"]),
        reflexion=reflexion,
    )


def q_lieux(couv: dict) -> dict:
    question = "Où se passe l'actualité, et quelles régions la presse oublie-t-elle ?"
    if not couv.get("disponible") or not couv["articles"]:
        return _indisponible("lieux", question, "Pas encore assez d'articles pour répondre.")
    capitale = couv["capitale"] or {"part": 0, "n": 0}
    absentes = couv["regions_absentes"]
    tete = [r for r in couv["regions"] if r["n"]][:3]
    reponse = [
        f"{pct(capitale['part'])} des articles {_du_au(*couv['periode'])} nomment "
        f"Antananarivo, {pct(couv['part_hors_capitale'])} une autre région.",
    ]
    if tete:
        reponse.append("Les régions les plus citées après la capitale : "
                       + _liste([f"{r['region']} ({r['n']})" for r in tete]) + ".")
    if absentes:
        reponse.append(f"{_n(len(absentes), 'région')} sur {len(couv['regions'])} "
                       "n'apparaissent dans aucun article : " + _liste(absentes) + ".")
    reflexion = []
    if absentes:
        reflexion.append(f"Que se passe-t-il à {absentes[0]} ou à "
                         f"{absentes[-1]} que personne ne raconte ?"
                         if len(absentes) > 1 else
                         f"Que se passe-t-il à {absentes[0]} que personne ne raconte ?")
    reflexion.append("Les régions citées le sont-elles pour leur vie quotidienne, ou "
                     "seulement quand survient un drame ou une visite officielle ?")
    return _question(
        "lieux", question, periode=couv["periode"], reponse=reponse,
        chiffres=[{"label": ANTANANARIVO, "n": capitale["n"]}]
        + [{"label": r["region"], "n": r["n"]} for r in couv["regions"]],
        reflexion=reflexion,
    )


def q_redactions(couv: dict, suj: dict) -> dict:
    question = "Chaque rédaction a-t-elle ses propres sujets ?"
    profils = couv.get("profils") or []
    if len(profils) < 2:
        return _indisponible(
            "redactions", question,
            f"Il faut au moins deux rédactions avec {PROFIL_MIN} articles pour comparer.")
    # Le plus fort contraste entre deux rédactions sur un même thème.
    contrastes = []
    for t in couv["parts_ensemble"]:
        cellules = []
        for p in profils:
            c = next(c for c in p["themes"] if c["theme"] == t)
            cellules.append((p["redaction"], c["n"], c["part"]))
        haut = max(cellules, key=lambda x: x[2])
        bas = min(cellules, key=lambda x: x[2])
        if haut[1] >= CONTRASTE_MIN and haut[2] >= CONTRASTE_RAPPORT * max(bas[2], 1e-9):
            contrastes.append((haut[2] / max(bas[2], 0.005), t, haut, bas))
    contrastes.sort(key=lambda x: -x[0])

    reponse, reflexion, chiffres = [], [], []
    for _, t, haut, bas in contrastes[:2]:
        reponse.append(
            f"{haut[0]} consacre {pct(haut[2])} de ses articles au thème {_theme(t)}, "
            f"contre {pct(bas[2])} pour {bas[0]}.")
    if contrastes:
        _, t, haut, bas = contrastes[0]
        reflexion.append(
            f"Pourquoi {bas[0]} traite-t-il si peu le thème {_theme(t)} ? Choix éditorial, "
            "manque de correspondants, ou lectorat différent ?")
    for p in profils:
        for sp in p["specialites"][:1]:
            if not any(sp["theme"] == c[1] and p["redaction"] == c[2][0] for c in contrastes[:2]):
                reponse.append(
                    f"{p['redaction']} traite plus que les autres le thème {_theme(sp['theme'])} "
                    f"({pct(sp['part'])} de ses articles, contre {pct(sp['part_ensemble'])} "
                    "pour l'ensemble).")
    propres = [x for x in suj.get("par_redaction", []) if x["n"] >= 10]
    for x in propres:
        chiffres.append({"label": x["redaction"], "n": x["n"] - x["repris"],
                         "part": round(1 - x["repris"] / x["n"], 4),
                         "unite": "articles que personne d'autre n'a repris"})
    if propres:
        seul = max(propres, key=lambda x: 1 - x["repris"] / x["n"])
        reponse.append(
            f"Cette semaine, {pct(1 - seul['repris'] / seul['n'])} des articles de "
            f"{seul['redaction']} portent sur des sujets qu'aucune autre rédaction n'a traités.")
        reflexion.append(
            f"Ces sujets propres à {seul['redaction']} sont-ils des enquêtes et des "
            "informations exclusives, ou des communiqués que les autres ont laissés de côté ?")
    if not reponse:
        reponse.append("Aucune rédaction ne se distingue nettement des autres pour l'instant.")
    return _question("redactions", question, periode=couv["periode"], reponse=reponse,
                     chiffres=chiffres, reflexion=reflexion)


def q_etranger(frame, s: dict, themes: list[str]) -> dict:
    question = "Que retiennent de Madagascar les médias étrangers ?"
    jours = _fenetre_mois(s)
    f = frame[frame["day_mg"].isin(jours) & frame["editorial"]
              & (frame["genre"].isin(["Actualité", "Opinion"]))]
    dehors = f[(f["kind"] == "international") & (~f["hors_madagascar"])]
    dedans = f[f["kind"] == "press"]
    if len(dehors) < ETRANGER_MIN or not len(dedans):
        return _indisponible(
            "etranger", question,
            f"Les médias étrangers n'ont publié que {_n(len(dehors), 'article')} sur "
            f"Madagascar {_du_au(jours[0], jours[-1])} : trop peu pour comparer.")
    compte = dehors["theme"].value_counts()
    local = dedans["theme"].value_counts()
    t, c = compte.index[0], int(compte.iloc[0])
    part, part_local = c / len(dehors), local.get(t, 0) / len(dedans)
    medias = dehors["outlet"].value_counts()
    reponse = [
        f"{_n(len(dehors), 'article')} de médias étrangers sur Madagascar "
        f"{_du_au(jours[0], jours[-1])} ("
        + ", ".join(f"{o} {k}" for o, k in medias.items()) + ").",
        f"{pct(part)} portent sur le thème {_theme(t)}, contre {pct(part_local)} "
        "dans la presse malgache.",
    ]
    reflexion = []
    if part >= 1.5 * part_local:
        reflexion.append(
            f"Vu de l'étranger, Madagascar se résume-t-il au thème {_theme(t)} ? "
            "Qu'est-ce que les lecteurs étrangers ne voient jamais du pays ?")
    else:
        reflexion.append("Les médias étrangers et la presse malgache racontent-ils les "
                         "mêmes faits de la même façon ?")
    return _question(
        "etranger", question, periode=[jours[0], jours[-1]], reponse=reponse,
        chiffres=[{"label": th, "n": int(compte.get(th, 0)),
                   "part": round(compte.get(th, 0) / len(dehors), 4),
                   "part_local": round(local.get(th, 0) / len(dedans), 4)}
                  for th in themes if compte.get(th, 0)],
        exemples=_exemples(dehors), reflexion=reflexion,
    )


def q_opinions(frame, s: dict) -> dict:
    question = "Sur quels sujets les journaux donnent-ils leur avis ?"
    jours = _fenetre_mois(s)
    f = frame[frame["day_mg"].isin(jours) & frame["editorial"] & (frame["kind"] == "press")]
    avis = f[f["genre"] == "Opinion"]
    if len(avis) < OPINION_MIN:
        return _indisponible(
            "opinions", question,
            f"Seulement {_n(len(avis), 'texte')} d'opinion {_du_au(jours[0], jours[-1])} : "
            "trop peu pour répondre.")
    compte = avis["theme"].value_counts()
    classes = compte.drop(NON_CLASSE, errors="ignore")
    par = avis["outlet"].value_counts()
    sans = int(compte.get(NON_CLASSE, 0))
    reponse = [
        f"{_n(len(avis), 'texte')} d'opinion (éditoriaux, chroniques, tribunes) "
        f"{_du_au(jours[0], jours[-1])}, sur {_n(len(f), 'article')}.",
        "Par journal : " + ", ".join(f"{o} {k}" for o, k in par.items()) + ".",
    ]
    reflexion = []
    if len(classes) and classes.iloc[0] >= 2:
        t, c = classes.index[0], int(classes.iloc[0])
        reponse.insert(1, f"Le thème le plus commenté : {_theme(t)} ({c} textes)."
                       + (f" {_n(sans, 'texte')} ne se rattachent à aucun thème reconnu."
                          if sans else ""))
        reflexion.append(
            f"Les journaux prennent position surtout sur le thème {_theme(t)}. Sur quels "
            "sujets se contentent-ils de rapporter les faits sans jamais les commenter ?")
    else:
        reflexion.append("Sur quels sujets les journaux prennent-ils position, et sur "
                         "lesquels se contentent-ils de rapporter les faits ?")
    return _question(
        "opinions", question, periode=[jours[0], jours[-1]], reponse=reponse,
        chiffres=[{"label": th, "n": int(k)} for th, k in compte.items()],
        exemples=_exemples(avis), reflexion=reflexion,
    )


def q_evolution(baro: dict) -> dict:
    question = "Qu'est-ce qui monte ou baisse d'une semaine à l'autre ?"
    if not baro.get("disponible"):
        return _indisponible("evolution", question, "Pas encore de série à comparer.")
    if not baro["comparaison"]:
        return _indisponible(
            "evolution", question,
            "Il faut deux semaines complètes pour comparer : la réponse arrivera le "
            f"{lisible(baro['comparaison_des_le'])}.")
    hausse = [l for l in baro["themes"] if l.get("tendance") == "hausse"]
    baisse = [l for l in baro["themes"] if l.get("tendance") == "baisse"]
    reponse, reflexion = [], []
    for mot, liste in (("En nette hausse", hausse), ("En nette baisse", baisse)):
        if liste:
            reponse.append(f"{mot} : " + _liste(
                [f"{l['theme'].lower()} ({pct(l['part_avant'])} → {pct(l['part'])})"
                 for l in liste]) + ".")
    if hausse:
        reflexion.append(f"Qu'est-ce qui a fait monter le thème {_theme(hausse[0]['theme'])} "
                         "cette semaine : un événement, ou un sujet qui s'installe ?")
    if baisse:
        reflexion.append(f"Le thème {_theme(baisse[0]['theme'])} recule : le sujet est-il réglé, ou "
                         "simplement chassé par d'autres ?")
    if not reponse:
        reponse.append("Aucun thème ne change nettement de place par rapport à la "
                       "semaine précédente.")
    return _question(
        "evolution", question, periode=baro["semaine"], reponse=reponse,
        chiffres=[{"label": l["theme"], "n": l["n"], "part": l["part"],
                   "part_avant": l["part_avant"], "tendance": l["tendance"]}
                  for l in baro["themes"] if l["theme"] != NON_CLASSE],
        reflexion=reflexion,
    )


def questionnaire(frame, actu, s, baro, couv, suj, themes, liste) -> list[dict]:
    presse = frame[frame["editorial"] & (~frame["hors_madagascar"])
                   & (~frame["genre"].isin(["Publicité", "Nécrologie"]))]
    return [
        q_themes(actu, s, themes),
        q_unanimite(suj),
        q_acteurs(presse, s, liste["acteurs"]),
        q_quotidien(presse, s, liste["quotidien"]),
        q_lieux(couv),
        q_redactions(couv, suj),
        q_etranger(frame, s, themes),
        q_opinions(frame, s),
        q_evolution(baro),
    ]


# ─────────────────────────────── ensemble ───────────────────────────────────

def build(frame, maintenant: datetime | None = None, grid=None, questions=None) -> dict:
    """Toutes les analyses, à partir d'une table déjà étiquetée."""
    grid = grid or default_grid()
    questions = questions if questions is not None else charger_questions()
    maintenant = maintenant or datetime.now(timezone.utc)
    aujourd_hui = mg_day(maintenant)
    themes = grid.theme_names + [NON_CLASSE]

    s = serie(frame, aujourd_hui)
    actu = _actualite(frame)
    baro = barometre(actu, s, themes)
    couv = couverture(actu, s, themes, grid)
    ryth = rythme(frame, s)
    suj = sujets(frame, s)

    return {
        "meta": {
            "genere": maintenant.strftime("%Y-%m-%d %H:%M UTC"),
            "extraction": (max(frame["last_seen_utc"]).strftime("%Y-%m-%d %H:%M UTC")
                           if len(frame) else None),
            "articles_en_base": len(frame),
            "serie_debut": s["debut"],
            "dernier_jour_complet": s["dernier_complet"],
            "jours_complets": len(s["jours"]),
            "aujourd_hui": aujourd_hui,
            "themes": [t for t in themes if t != NON_CLASSE],
            "seuils": {
                "tendance_z": TENDANCE_Z, "tendance_min": TENDANCE_MIN,
                "tendance_rapport": TENDANCE_RAPPORT, "profil_min": PROFIL_MIN,
                "angle_mort_attendu": ANGLE_MORT_ATTENDU,
                "fenetre_couverture": FENETRE_COUVERTURE,
            },
        },
        "questionnaire": questionnaire(frame, actu, s, baro, couv, suj, themes, questions),
        "en_bref": en_bref(s, baro, couv, ryth, suj),
        "sujets": suj,
        "barometre": baro,
        "couverture": couv,
        "rythme": ryth,
    }


def main(root: Path | None = None) -> dict:
    frame = read_classified(root=root)
    if len(frame) == 0:
        raise SystemExit("aucun article en base : lancer la collecte d'abord")
    resultat = build(frame)
    path = insights_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(resultat, ensure_ascii=False, separators=(",", ":")),
                    encoding="utf-8")
    meta = resultat["meta"]
    print(f"analyses écrites : {path.name}, {round(path.stat().st_size / 1024)} Ko")
    print(f"série depuis le {meta['serie_debut']}, {meta['jours_complets']} jours complets")
    for q in resultat["questionnaire"]:
        print("  ?", q["question"])
        for phrase in q["reponse"]:
            print("     ", phrase)
    return resultat


if __name__ == "__main__":
    main()
