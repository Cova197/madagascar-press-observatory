# Observatoire de la presse malgache

**Consulter les articles : https://cova197.github.io/madagascar-press-observatory/**

**Questionnaire : https://cova197.github.io/madagascar-press-observatory/analyses.html**

[![Page d'analyses : sujets repris par plusieurs rédactions, baromètre des thèmes](docs/img/analyses.jpg)](https://cova197.github.io/madagascar-press-observatory/analyses.html)


**What this is.** A self-running observatory of the Malagasy press. It reads
51 RSS/Atom feeds from 14 outlets on eight scheduled runs a day, deduplicates articles
across general and section feeds, and stores them as an immutable raw log plus
a derived Parquet table. Everything runs on GitHub Actions — no server, no
machine to keep awake. Each article is labelled
with a topic, a genre and a place from an editable keyword grid, and an
analysis page, recomputed after every run, shows the stories picked up by
several outlets, how topics move week to week, each outlet's blind spots and
the regions nobody covers. Further
natural-language processing (topic discovery, semantic search) builds on this base. Code and documentation
are in French, matching the language of the press it observes.

---

## Ce que c'est

Un observatoire de la presse malgache qui fonctionne tout seul.

Huit fois par jour, à peu près toutes les trois heures, il interroge
**51 flux RSS et Atom** publiés par **14 rédactions** : les quatre grands quotidiens d'Antananarivo
(L'Express de Madagascar, Midi Madagasikara, Newsmada, Madagascar Tribune),
neuf médias étrangers qui ont une rubrique Madagascar, et un blog d'analyse.
Dix-neuf autres flux sont déclarés mais en sommeil — vidéo, podcast, agenda,
agrégateurs, un compte de réseau social et un site — hors du périmètre de la
presse écrite tout en restant documentés. Il reconnaît qu'un article vu dans le flux
« politique » et dans le flux général est le même article, le stocke une seule
fois, et garde la trace de tous les chemins par lesquels il est passé.

Rien ne tourne sur un ordinateur : tout se passe sur GitHub Actions. Le dépôt
est à la fois le code, la base de données et le journal de bord. GitHub ne
garantit pas que chaque créneau planifié parte à l'heure, ni qu'il parte :
c'est pourquoi il y en a huit, et pourquoi le site affiche l'âge de ses
données (voir `docs/DECISIONS.md`, D-13).

## Pourquoi

Il n'existe pas, à ma connaissance, de série temporelle ouverte de ce que la
presse malgache publie. Cet observatoire en construit une, jour après jour, et
permet de poser des questions auxquelles on ne peut pas répondre autrement :

- quels sujets occupent la presse, et pendant combien de temps ;
- quels sujets un seul journal traite, et lesquels sont traités par tous ;
- comment un même événement est raconté à Antananarivo et à Paris ;
- à quel rythme chaque rédaction publie, et sur quoi.

La valeur de ce projet croît avec le temps : plus il tourne, plus la série est
longue, et plus les questions deviennent intéressantes. C'est pourquoi la
collecte a été construite d'abord, et solidement, avant toute analyse.

## Où ça en est

| Étape | État |
|---|---|
| Catalogue des sources (70 flux déclarés, 51 actifs) | fait |
| Collecte, déduplication, stockage | fait, en production |
| Tests (50, sans réseau) | fait |
| Automatisation GitHub Actions | fait, 8 créneaux par jour |
| Rapport de santé des flux, avec mesure de fraîcheur | fait |
| Page de consultation (recherche, filtres) | fait |
| Embeddings et découverte de thèmes | à venir |
| Classification par thème, genre et lieu (mots-clés) | fait |
| Recherche sémantique | à venir |
| Questionnaire : neuf questions posées à la presse, réponses tirées des articles | fait, recalculé après chaque collecte |
| Tableau de bord public | à venir |

## Premiers chiffres

Première collecte, le 12 décembre 2026 : **1 035 observations brutes →
979 articles distincts**, soit 56 doublons retirés (5 %). La plupart de ces
articles sont anciens : certains flux renvoient aussi des entrées vieilles de
plusieurs années. Seuls les **365 articles publiés dans les sept derniers
jours** (du 6 au 12 décembre) sont entrés dans la table à ce passage ; les
614 autres restent dans le brut, en attendant une reconstruction complète
lancée à la main (`python src/consolidate.py --all`).

Sur ces sept jours, 421 observations ont donné 365 articles, soit 13 % de
doublons retirés. Ces doublons ne sont pas du bruit : ce sont les flux par
rubrique, et ils apportent les étiquettes de catégorie (voir plus bas).

Une cinquantaine d'articles par jour en moyenne, sept rédactions
représentées. Aucune date estimée : tous les flux actifs datent
leurs entrées. Extrait médian : 396 caractères — la troncature mord donc bien,
ce qui confirme que plusieurs flux publient l'article entier.

Et un enseignement du premier contrôle de santé : **les 70 flux répondent,
mais dix flux suivis n'avaient rien publié depuis plus de 60 jours**, dont un
depuis dix mois. Répondre et publier sont deux choses différentes ; le rapport
mesure désormais les deux. Au relevé du 14 décembre, 69 flux sur 70 répondent
(France 24 renvoie une erreur 403) et sept flux suivis n'ont rien publié
depuis plus de 60 jours : voir `docs/sources_health.md`.

## Comment c'est construit

```
     14 rédactions, 51 flux RSS/Atom actifs
                  │
                  ▼
     src/collect.py          8 créneaux par jour
     — un appel à la fois par domaine
     — ETag / If-Modified-Since : rien n'est retéléchargé
                  │
                  ▼
     data/raw/AAAA-MM-JJ.jsonl          BRUT, IMMUABLE
     une ligne par observation, jamais réécrite
                  │
                  ▼
     src/consolidate.py      fusion par URL canonique
                  │
                  ▼
     data/articles/AAAA-MM-JJ.parquet   DÉRIVÉ, JETABLE
     un article par ligne, un fichier par jour de publication
```

Le brut est la source de vérité ; la table Parquet n'en est qu'une vue. On
peut la supprimer entièrement et la reconstruire :

```bash
python src/consolidate.py --all
```

Cette propriété n'est pas théorique : elle permet de corriger une règle de
fusion six mois plus tard et de reconstruire l'historique entier avec la
nouvelle règle, ce qu'un stockage qui écrase au fil de l'eau interdit.

## Les trois décisions qui tiennent tout le reste

**1. La clé d'identité d'un article est son URL canonique, jamais son titre.**
Les titres bougent : ils sont corrigés après publication, tronqués
différemment selon le flux, et deux articles distincts peuvent s'appeler
« Éditorial ». L'URL, elle, est stable chez les quatorze rédactions suivies. La
mise en forme canonique retire les paramètres de campagne, l'ancre et le
slash final, et trie ce qui reste.

Un piège y est désamorcé par un test : SPIP, le moteur de Madagascar Tribune,
peut servir un article sous la forme `spip.php?article12345`, où l'identifiant
est un paramètre **sans valeur**. La façon naturelle d'écrire le nettoyage en
Python jette les paramètres vides — et réduirait alors toutes les URL du
journal à `spip.php`, donc à une seule clé, fusionnant tous ses articles en
un.

La première collecte a nuancé l'histoire : Madagascar Tribune publie en fait
des URL réécrites, donc le défaut ne se serait pas déclenché sur ce site tel
qu'il est configuré aujourd'hui. La règle est maintenue — SPIP sert les deux
formes selon sa configuration, et conserver ces paramètres ne coûte rien —
mais c'est un garde-fou, pas une catastrophe évitée de justesse. Voir
`docs/DECISIONS.md`, D-02.

**2. Les flux par rubrique ne sont pas une redondance : ils sont les
étiquettes.** Suivre à la fois le flux général et les dix rubriques de Midi
Madagasikara semble produire du doublon. En réalité, la fusion garde l'union
des rubriques rencontrées, donc chaque article porte la catégorie que le
journal lui a donnée lui-même. C'est un jeu d'entraînement annoté, gratuit,
qui s'agrandit tout seul — là où un classifieur monté sans ces flux devrait
se contenter d'étiquetage à zéro exemple ou d'annotation manuelle.

**3. Les dates sont stockées en UTC mais comptées en jours malgaches.**
Madagascar est à UTC+3. Un article publié à 22 h à Antananarivo tombe le même
jour UTC ; un article publié à 1 h du matin appartient au jour UTC précédent.
Compter par jour UTC décalerait chaque journée de trois heures et fausserait
toute comparaison quotidienne — l'erreur passerait inaperçue tout en biaisant
chaque série.

## Thèmes, genres et lieux

Les rubriques des journaux sont trop larges pour tirer des informations
utiles (« Société » mêle santé, écoles, météo et religion) et mêlent sujets et
genres (« Éditorial », « Tir en l'air »). Chaque article reçoit donc trois
étiquettes, définies dans `config/themes.yml` :

- **un thème** principal, et jusqu'à deux secondaires, parmi quinze :
  Politique et institutions, Justice et corruption, Sécurité et faits divers,
  Économie et finances, Énergie et mines, Agriculture, élevage et pêche,
  Transports et infrastructures, Santé, Éducation et jeunesse, Environnement
  et climat, Social, travail et droits, Numérique et médias, International et
  coopération, Culture et loisirs, Sport ;
- **un genre** : actualité, opinion, brève, nécrologie ou publicité, pour que
  les éditoriaux et les publireportages ne gonflent pas les comptes ;
- **un lieu** : Antananarivo, une des 23 régions, tout le pays, ou l'étranger
  pour les articles de médias étrangers qui ne parlent pas de Madagascar.

Le thème se décide par mots-clés, en français et en malgache, cherchés dans le
titre et l'extrait, avec la rubrique du journal comme indice. Le fichier se
modifie sans toucher au code, et une modification reclasse tout l'historique
au déploiement suivant : les étiquettes ne sont pas stockées, elles sont
recalculées (voir `docs/DECISIONS.md`, D-14).

Sur les 457 premiers articles : 414 d'actualité, 30 d'opinion, et chaque
article d'actualité reçoit un thème. Sport, politique, sécurité et économie
font à eux quatre la moitié de l'actualité ; la santé, six articles seulement.

## Questionnaire

**https://cova197.github.io/madagascar-press-observatory/analyses.html**

La sortie du projet est un questionnaire : neuf questions posées à la presse
malgache, auxquelles les articles répondent. `src/insights.py` recalcule les
réponses après chaque collecte, sans intervention.

1. De quoi la presse parle-t-elle le plus cette semaine ?
2. Quels événements ont mobilisé plusieurs rédactions ?
3. Qui est au centre de l'actualité ?
4. Quels problèmes du quotidien apparaissent dans la presse ?
5. Où se passe l'actualité, et quelles régions la presse oublie-t-elle ?
6. Chaque rédaction a-t-elle ses propres sujets ?
7. Que retiennent de Madagascar les médias étrangers ?
8. Sur quels sujets les journaux donnent-ils leur avis ?
9. Qu'est-ce qui monte ou baisse d'une semaine à l'autre ?

Chaque réponse donne les chiffres et quelques articles pour vérifier. Elle est
suivie de pistes « Pour réfléchir » : des questions, jamais des conclusions,
qui indiquent où chercher le pourquoi. Les acteurs suivis (question 3) et les
problèmes du quotidien (question 4) se règlent dans `config/questions.yml`,
sans toucher au code.

Une question sans assez d'articles le dit au lieu de répondre : il faut deux
semaines complètes pour parler de tendance, trente articles pour décrire une
rédaction, cinq articles de médias étrangers pour les comparer à la presse
malgache (voir `docs/DECISIONS.md`, D-15 et D-16).

## Ce qui n'est pas conservé, et pourquoi

Certains flux WordPress publient **l'article entier** dans leur balise
`<description>`. Le conserver reviendrait à republier un journal dans un dépôt
public.

Sont donc gardés : le titre, un extrait de 400 caractères, l'URL, la date et
les catégories annoncées — c'est-à-dire ce que l'éditeur publie lui-même pour
être repris. L'extrait suffit à l'analyse thématique, aux embeddings et à
l'affichage. Chaque article renvoie à son original, et c'est le lien qui est
mis en avant.

Le projet s'annonce aussi auprès des serveurs qu'il interroge : l'en-tête
`User-Agent` porte le nom du projet et l'adresse de ce dépôt, pour qu'un
administrateur qui voit passer ce trafic sache qui le produit et comment le
faire cesser.

## Consulter les articles

**https://cova197.github.io/madagascar-press-observatory/**

Recherche dans les titres et les extraits, filtres par thème, par genre, par
lieu, par rédaction et par jour, et un lien vers chaque article original.

Elle se met à jour toute seule après chaque collecte, et prévient quand ses
données ont plus de 12 heures. Son fichier de données
(`site/articles.json`) **n'est pas dans le dépôt** : il est reconstruit à
chaque déploiement par `src/export_site.py`, sur une fenêtre de 60 jours. Le
versionner ajouterait des centaines de kilo-octets à l'historique à chaque
collecte, pour des données qui vivent déjà dans `data/articles/` — la décision
D-04 appliquée un cran plus loin : le site est un dérivé d'un dérivé, il se
régénère et ne s'archive pas.

Sans passer par le site, la table se lit directement avec DuckDB (voir plus
bas) ou avec `read_articles()` dans `src/store.py`.

## Utilisation

```bash
pip install -r requirements.txt

python src/check_sources.py        # quels flux répondent, et ce qu'ils contiennent
python src/collect.py              # un passage de collecte
python src/collect.py midi-politique lexpress-general   # un ou deux flux
python src/consolidate.py          # brut → table, 7 derniers jours
python src/consolidate.py --all    # reconstruction complète
python src/export_site.py          # construit site/articles.json pour la page
python src/classify.py             # répartition par thème, genre et lieu
python src/insights.py             # construit site/insights.json pour le questionnaire
python -m pytest tests/ -v         # 53 tests, aucun accès réseau
```

Lire la table avec DuckDB, sans rien installer d'autre :

```sql
SELECT outlet, count(*) AS articles
FROM 'data/articles/*.parquet'
WHERE editorial AND day_mg >= '2026-12-01'
GROUP BY outlet
ORDER BY articles DESC;
```

## Organisation du dépôt

```
config/sources.yml        catalogue des 70 flux, avec le périmètre de chacun
config/themes.yml         grille de thèmes, genres et lieux, modifiable sans code
config/questions.yml      acteurs suivis et problèmes du quotidien, modifiables sans code
src/sources.py            lecture et validation du catalogue
src/normalize.py          URL canoniques, nettoyage du texte, jours malgaches
src/collect.py            interrogation des flux
src/store.py              brut JSONL et table Parquet
src/consolidate.py        brut → table
src/check_sources.py      rapport de santé
src/classify.py           thème, genre et lieu de chaque article
src/export_site.py        données de la page de consultation
src/insights.py           le questionnaire : questions, réponses, pistes de réflexion
site/index.html           la page de consultation (son JSON est régénéré)
site/analyses.html        la page du questionnaire (son JSON est régénéré)
tests/                    53 tests, sur des flux d'exemple
docs/DECISIONS.md         chaque choix de méthode, daté et motivé
docs/sources_health.md    rapport de santé, réécrit chaque semaine
data/raw/                 observations brutes, immuables
data/articles/            table dédupliquée
```

## Licence

Code sous licence MIT.

Les données collectées restent la propriété de leurs éditeurs. Ce dépôt n'en
conserve que les métadonnées et un extrait court, et renvoie à chaque article
original. Toute réutilisation doit citer la source et le lien.
