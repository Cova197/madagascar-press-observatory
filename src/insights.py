"""Analyses automatiques : ce que la presse a raconté, recalculé à chaque collecte.

Écrit site/insights.json, que la page site/analyses.html affiche. Comme
site/articles.json, ce fichier n'est pas versionné : il se reconstruit à
chaque déploiement du site, donc après chaque collecte (D-04, D-15).

CINQ ANALYSES

  en bref        quelques phrases écrites à partir des chiffres ci-dessous
  sujets         les sujets repris par plusieurs rédactions cette semaine
  baromètre      la part de chaque thème cette semaine, et son évolution
                 par rapport à la semaine précédente
  couverture     ce que chaque rédaction traite plus que les autres, ce
                 qu'elle ne traite pas, et les régions dont personne ne parle
  rythme         combien chaque rédaction publie par jour, et depuis quand
                 elle n'a plus rien publié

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
    return {
        "periode": [debut, s["aujourd_hui"]],
        "articles": len(articles),
        "repris": sum(g["n"] for g in resultat),
        "sujets": resultat[:SUJETS_MAX],
        "nb_sujets": len(resultat),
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


# ─────────────────────────────── ensemble ───────────────────────────────────

def build(frame, maintenant: datetime | None = None, grid=None) -> dict:
    """Toutes les analyses, à partir d'une table déjà étiquetée."""
    grid = grid or default_grid()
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
    for phrase in resultat["en_bref"]:
        print("  ·", phrase)
    return resultat


if __name__ == "__main__":
    main()
