"""Normalisation des articles : URL, texte, dates, identifiant.

C'est la pièce la plus importante du projet et la plus facile à rater.

Un même article arrive plusieurs fois : par le flux général du journal et par
le flux de sa rubrique, parfois à quelques minutes d'intervalle, souvent avec
des paramètres d'URL différents (campagnes, identifiants de session, ancres).
Si la déduplication est trop lâche, les volumes sont faux et tout ce qui est
calculé dessus est faux. Si elle est trop stricte, on perd des articles
distincts.

Le choix retenu : la clé d'identité est l'URL normalisée, pas le titre.
  — l'URL est stable chez tous les éditeurs suivis ;
  — deux articles différents n'ont jamais la même URL ;
  — un même article ne change pas d'URL entre le flux général et le flux de
    rubrique.
Le titre, lui, bouge : il est corrigé après publication, tronqué différemment
selon le flux, et deux articles distincts peuvent porter le même titre
(« Éditorial », « Communiqué »). Il ne peut donc pas servir de clé.

La reprise d'un même sujet par plusieurs journaux est un autre problème, qui
se traite par similarité sémantique et non par déduplication. Elle est
volontairement laissée de côté ici : fusionner deux journaux ferait perdre
l'information la plus intéressante de l'observatoire, à savoir qui a publié
quoi.
"""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Fuseau de Madagascar : UTC+3, sans heure d'été.
MG_OFFSET_HOURS = 3

# Paramètres d'URL à supprimer : ils identifient la campagne ou le visiteur,
# jamais l'article. Un paramètre inconnu est conservé, car chez certains
# éditeurs l'identifiant de l'article EST un paramètre (SPIP : ?id_article=...).
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "utm_id", "utm_name", "utm_reader", "utm_social", "utm_social-type",
    "fbclid", "gclid", "dclid", "msclkid", "twclid", "igshid", "mc_cid",
    "mc_eid", "ref", "referrer", "source", "spm", "yclid", "_ga", "_gl",
    "ncid", "cmpid", "sh", "at_medium", "at_campaign", "at_custom1",
    "at_custom2", "at_custom3", "at_custom4", "xtor", "ved", "usg", "oc",
}

# Longueur maximale du résumé conservé.
#
# Les flux WordPress de Midi Madagasikara et de Newsmada publient parfois
# l'article entier dans la balise <description>. Le conserver tel quel
# reviendrait à republier l'intégralité du texte d'un journal dans un dépôt
# public, ce qui n'est ni nécessaire ni défendable. On garde donc un extrait
# de la longueur d'un chapô — assez pour l'analyse thématique, les embeddings
# et l'affichage, pas assez pour se substituer à la lecture de l'article.
# Le lien vers l'original est toujours conservé et mis en avant.
SUMMARY_MAX_CHARS = 400

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def clean_text(raw: str | None) -> str:
    """Retire le balisage HTML et normalise les espaces.

    Les flux mélangent HTML échappé (&lt;p&gt;) et HTML brut, parfois les deux
    dans la même chaîne. On déséchappe deux fois avant de retirer les balises,
    sinon un <p> doublement échappé survit au nettoyage.
    """
    if not raw:
        return ""
    text = html.unescape(html.unescape(raw))
    text = _TAG_RE.sub(" ", text)
    text = text.replace(" ", " ").replace("​", "")
    text = unicodedata.normalize("NFC", text)
    return _WS_RE.sub(" ", text).strip()


def truncate_summary(text: str, limit: int = SUMMARY_MAX_CHARS) -> str:
    """Coupe l'extrait à la limite, sur une frontière de mot."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    if space > limit * 0.6:
        cut = cut[:space]
    return cut.rstrip(" ,;:.—-") + "…"


def normalize_url(url: str) -> str:
    """Forme canonique d'une URL d'article.

    Opérations : schéma et hôte en minuscules, « www. » conservé (certains
    éditeurs servent des contenus différents avec et sans), fragment
    supprimé, paramètres de suivi supprimés, paramètres restants triés,
    slash final retiré sauf à la racine.
    """
    url = (url or "").strip()
    if not url:
        return ""

    parts = urlsplit(url)
    scheme = parts.scheme.lower() or "https"
    netloc = parts.netloc.lower()

    # Port par défaut : inutile dans la forme canonique.
    if netloc.endswith(":80") and scheme == "http":
        netloc = netloc[:-3]
    elif netloc.endswith(":443") and scheme == "https":
        netloc = netloc[:-4]

    path = parts.path
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")

    # keep_blank_values=True est indispensable, et non un détail de confort.
    # Madagascar Tribune tourne sous SPIP, où l'identifiant de l'article est un
    # paramètre SANS valeur : spip.php?article12345. Jeter les paramètres vides
    # réduirait toutes les URL du site à « spip.php », donc à une seule clé :
    # tous les articles du journal fusionneraient en un. C'est le test
    # test_normalize_url_keeps_spip_identifier qui garde cette porte fermée.
    kept = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in TRACKING_PARAMS
    ]
    query = urlencode(sorted(kept))

    return urlunsplit((scheme, netloc, path, query, ""))


def article_id(normalized_url: str) -> str:
    """Identifiant stable d'un article : empreinte de son URL canonique.

    16 caractères hexadécimaux (64 bits) suffisent très largement : la
    probabilité d'une collision reste négligeable bien au-delà du million
    d'articles, et un identifiant court reste lisible dans les fichiers et
    les URL du site.
    """
    digest = hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()
    return digest[:16]


def to_utc(parsed_time) -> datetime | None:
    """Convertit le time.struct_time de feedparser en datetime UTC.

    feedparser fournit déjà *_parsed en UTC quand il a su lire la date.
    """
    if not parsed_time:
        return None
    try:
        return datetime(*parsed_time[:6], tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def mg_day(moment: datetime) -> str:
    """Jour calendaire à Madagascar (UTC+3), au format AAAA-MM-JJ.

    Toutes les dates sont stockées en UTC, mais un observatoire de la presse
    malgache se lit en jours malgaches : un article publié à 23 h à
    Antananarivo est daté du 1er UTC alors qu'il appartient au 2 local, ou
    l'inverse. Compter les articles par jour UTC décalerait chaque journée de
    trois heures et fausserait toute comparaison quotidienne.
    """
    local = moment.astimezone(timezone(_mg_timedelta()))
    return local.strftime("%Y-%m-%d")


def mg_month(moment: datetime) -> str:
    """Mois calendaire à Madagascar, au format AAAA-MM. Sert au partitionnement."""
    return mg_day(moment)[:7]


def _mg_timedelta():
    from datetime import timedelta
    return timedelta(hours=MG_OFFSET_HOURS)
