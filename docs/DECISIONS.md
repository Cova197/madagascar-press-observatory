# Registre des décisions

Chaque choix de méthode, daté, avec ce qui a été écarté et pourquoi. Un choix
qui n'est pas ici n'a pas été fait : il a été subi.

Ce fichier n'est pas de la documentation d'accompagnement. C'est le document
qu'il faut pouvoir défendre : n'importe qui peut écrire un collecteur de flux,
mais la valeur d'un observatoire tient entièrement à la justesse de ses règles
de comptage.

---

## D-01 — La clé d'identité d'un article est son URL canonique

**2026-12-12**

**Question.** Un même article arrive plusieurs fois, par le flux général du
journal et par le flux de sa rubrique. Sur quoi reconnaître qu'il s'agit du
même article ?

**Écarté : le titre.** Il est corrigé après publication, tronqué différemment
selon le flux, et deux articles distincts portent couramment le même titre
(« Éditorial », « Communiqué », « Nécrologie »). Une clé sur le titre fusionne
des articles différents et sépare des articles identiques.

**Écarté : le `guid` du flux.** Il est propre à chaque flux. Le même article
reçoit un `guid` différent dans le flux général et dans celui de sa rubrique,
donc il ne permet aucun rapprochement.

**Retenu : l'URL, mise en forme canonique.** Stable chez les quatorze
rédactions suivies, jamais partagée entre deux articles, et identique d'un
flux à l'autre pour un même article.

**Mise en forme canonique.** Schéma et hôte en minuscules, port par défaut
retiré, ancre retirée, paramètres de campagne retirés (liste explicite de
40 paramètres connus), paramètres restants triés, slash final retiré sauf à
la racine.

**Conséquence acceptée.** Si un journal change l'URL d'un article après
publication, l'observatoire le comptera deux fois. C'est rare, visible dans
les données (deux articles de même titre, même minute, même journal), et
préférable au risque inverse.

---

## D-02 — Les paramètres d'URL vides sont conservés

**2026-12-12**

**Question.** Faut-il jeter les paramètres d'URL sans valeur lors de la mise
en forme canonique ?

**Décision : non, jamais.** SPIP, le moteur de Madagascar Tribune, peut servir
un article sous la forme `spip.php?article12345`, où l'identifiant est un
paramètre **sans valeur**. Jeter les paramètres vides réduit alors toutes les
URL du site à `spip.php`, donc à une seule clé : **tous les articles du
journal fusionneraient en un seul**.

**Pourquoi c'est noté ici.** La façon la plus naturelle d'écrire ce nettoyage
en Python — `parse_qsl(query)`, dont le défaut est `keep_blank_values=False`
— produit exactement ce comportement. Il a été écrit, puis attrapé par un
test avant la mise en ligne.

**Ce que la première collecte a appris, et qui nuance ce qui précède.** Sur
les données réelles, Madagascar Tribune publie dans ses flux des URL
réécrites (`/Titre-de-l-article.html`), pas la forme à paramètre. Le défaut
ne se serait donc **pas** manifesté sur ce site tel qu'il est configuré
aujourd'hui : 13 articles collectés, 13 identifiants distincts.

La règle est maintenue malgré cela, pour trois raisons : SPIP sert les deux
formes selon sa configuration et celle-ci peut changer sans préavis ; d'autres
moteurs mettent aussi l'identifiant dans un paramètre vide ; et le coût de
conserver ces paramètres est nul. Mais il faut dire les choses comme elles
sont — c'est un garde-fou, pas une catastrophe évitée de justesse.

Le test qui garde la porte fermée :
`tests/test_pipeline.py::test_normalize_url_keeps_spip_identifier`.

---

## D-03 — Les flux par rubrique sont suivis en plus du flux général

**2026-12-12**

**Question.** Suivre les onze rubriques de Midi Madagasikara en plus de son
flux général semble produire onze fois le même doublon. Pourquoi le faire ?

**Décision : les suivre, et garder l'union des rubriques à la fusion.**

**Raison.** La rubrique est une étiquette posée par le journal lui-même. En
fusionnant les observations sans perdre les rubriques, chaque article porte sa
catégorie éditoriale d'origine. L'observatoire se constitue donc tout seul un
jeu d'entraînement annoté, qui grandit chaque jour, sans annotation manuelle
et sans étiquetage approximatif par un modèle.

**Conséquence.** Le classifieur de rubriques pourra être supervisé, avec une
évaluation honnête sur des étiquettes humaines, au lieu d'un classement à zéro
exemple impossible à mesurer.

**Coût accepté.** Environ quatre fois plus de requêtes HTTP. Compensé par les
en-têtes `ETag` et `If-Modified-Since` : un flux inchangé répond 304 sans
corps.

---

## D-04 — Deux niveaux de stockage : brut immuable, table dérivée

**2026-12-12**

**Question.** Où écrire les articles, dans un dépôt Git public dont
l'historique est définitif ?

**Écarté : un fichier mensuel réécrit à chaque collecte.** Git conserve chaque
version de chaque fichier. Un Parquet mensuel de 3 Mo réécrit quatre fois par
jour ajoute environ 360 Mo par mois à l'historique, pour des données qui ne
changent pas.

**Écarté : une base externe (BigQuery, Postgres hébergé).** Ajoute une
dépendance, des identifiants à gérer, et un point de panne. En mode gratuit,
BigQuery supprime en outre une table 60 jours après sa création — rédhibitoire
pour une série qui doit s'accumuler des années.

**Retenu : deux niveaux.**

- `data/raw/AAAA-MM-JJ.jsonl` — une ligne par observation, **jamais réécrite**,
  seulement complétée. Git compresse très efficacement un fichier texte qui ne
  fait que s'allonger.
- `data/articles/AAAA-MM-JJ.parquet` — la table dédupliquée, un fichier par
  jour de **publication**, écrit pendant son jour puis figé.

**Propriété obtenue.** La table est entièrement reconstructible depuis le
brut (`consolidate.py --all`). Une règle de fusion corrigée dans six mois peut
être appliquée à tout l'historique. Un stockage qui écrase au fil de l'eau
interdit cela définitivement.

**Détail.** Un article publié le 1er mais vu le 2 appartient au fichier du
1er. La consolidation reconstruit donc une fenêtre glissante de sept jours, et
n'écrit un fichier journalier que si elle a relu l'intégralité de ce jour —
sinon elle le laisse à une reconstruction complète, au lieu d'en effacer la
moitié.

---

## D-05 — Les dates sont stockées en UTC, comptées en jours malgaches

**2026-12-12**

**Question.** Madagascar est à UTC+3, sans heure d'été. Dans quel fuseau
compter une journée ?

**Décision.** Stocker tous les horodatages en UTC ; calculer une colonne
`day_mg` qui porte le jour calendaire malgache, et agréger sur elle.

**Raison.** Un article publié à 1 h du matin à Antananarivo tombe la veille en
UTC. Compter par jour UTC décale chaque journée de trois heures : les articles
publiés entre minuit et 3 h du matin sont attribués au jour précédent, et le
volume de chaque journée est faux. L'erreur ne se voit pas — les totaux
restent plausibles — mais elle contamine toute comparaison quotidienne et tout
effet de jour de semaine.

---

## D-06 — Le texte intégral n'est pas conservé

**2026-12-12**

**Question.** Les flux WordPress de Midi Madagasikara et de Newsmada
publient parfois l'article entier dans leur balise `<description>`. Faut-il le
garder ?

**Décision : non.** Sont conservés le titre, un extrait de 400 caractères,
l'URL, la date et les catégories annoncées — ce que l'éditeur publie lui-même
pour être repris.

**Raisons.**
1. Conserver le texte intégral revient à republier un journal dans un dépôt
   public. Ce n'est pas défendable, et le projet serait à juste titre demandé
   en retrait.
2. Ce n'est pas nécessaire. Un chapô de 400 caractères porte le sujet : il
   suffit aux embeddings, à la découverte de thèmes et à l'affichage.
3. Le lien vers l'original est conservé et mis en avant, donc l'observatoire
   envoie des lecteurs aux journaux au lieu de s'y substituer.

**Mesure liée.** L'en-tête `User-Agent` porte le nom du projet et l'adresse du
dépôt, pour qu'un administrateur système qui voit ce trafic sache qui le
produit et comment le faire cesser.

---

## D-07 — Un seul appel à la fois par domaine

**2026-12-12**

**Décision.** Les flux sont groupés par hôte. Les domaines sont interrogés en
parallèle (six au plus), mais les flux d'un même domaine l'un après l'autre,
avec une seconde d'écart.

**Raison.** Suivre onze rubriques de Midi Madagasikara ne doit pas se traduire
par onze requêtes simultanées sur leur serveur. Un observatoire qui dégrade le
service des journaux qu'il observe se fait bloquer, et le mériterait.

**Coût.** Une collecte complète prend une à deux minutes au lieu de vingt
secondes. Sans importance : elle tourne quatre fois par jour sans personne
pour l'attendre.

---

## D-08 — Les flux désactivés sont quand même contrôlés

**2026-12-12**

**Décision.** Le contrôle hebdomadaire interroge **tous** les flux du
catalogue, activés ou non.

**Raison.** Un flux est désactivé pour deux motifs très différents : il est
hors périmètre (vidéo, podcast, agenda), ou il était mort. Dans le second cas,
seul un contrôle régulier permet de s'apercevoir qu'il est revenu. Dans le
premier, savoir qu'il répond encore évite de le chercher le jour où le
périmètre change.

**Décision liée.** Un flux en échec n'est jamais désactivé automatiquement. Les
sites de presse malgaches connaissent des coupures de plusieurs jours ;
désactiver au bout de deux échecs ferait perdre une source qui revient. Au-delà
de cinq échecs consécutifs, le flux est signalé dans le rapport, et un humain
tranche.

---

## D-09 — La typographie des sources est préservée

**2026-12-12**

**Décision.** Le texte stocké conserve l'apostrophe typographique (’) et les
guillemets français, tels que les journaux les publient. L'aplatissement
nécessaire à la recherche — où l'on tape « l'Assemblée » avec une apostrophe
droite — se fera au moment de construire l'index, sur une copie.

**Raison.** Le texte affiché doit être fidèle à la source, et une citation
modifiée n'est plus une citation. Normaliser à l'entrée est irréversible ;
normaliser à l'indexation ne coûte rien et reste rejouable.

---

## D-10 — La reprise d'un sujet par plusieurs journaux n'est pas une déduplication

**2026-12-12**

**Question.** Quand quatre journaux couvrent le même événement, faut-il les
fusionner en un article ?

**Décision : non, jamais.**

**Raison.** Qui a publié quoi est l'information la plus intéressante de
l'observatoire. Fusionner les journaux la détruirait et rendrait impossibles
les questions qui justifient le projet : quels sujets un seul journal traite,
lesquels sont traités par tous, comment un même événement est raconté ici et
ailleurs.

La reprise d'un même sujet est un objet d'étude, traité par similarité
sémantique sur les embeddings — c'est-à-dire une analyse, pas un nettoyage.

---

## D-11 — Un flux qui répond n'est pas un flux vivant

**2026-12-12**

**Constat.** Le premier contrôle de santé, lancé juste après la mise en ligne,
a donné **70 flux sur 70 qui répondent**. Résultat parfait, et trompeur : dix
flux *suivis* n'avaient rien publié depuis plus d'un mois, dont Euronews
Madagascar (dernière entrée vieille de 304 jours) et Le Devoir Madagascar
(280 jours).

**Pourquoi c'est un piège.** Un serveur qui sert poliment un flux figé renvoie
un code HTTP 200 et un XML valide. Un contrôle qui ne regarde que « est-ce que
ça répond » les compte comme des sources vivantes. L'observatoire aurait alors
affiché onze médias étrangers suivis alors que deux d'entre eux ne publient
plus rien, et personne ne s'en serait aperçu — sauf à se demander un jour
pourquoi Euronews n'apparaît jamais dans les résultats.

**Décision.** Le rapport de santé mesure deux choses distinctes :
l'**état** (le flux répond-il ?) et l'**âge** (quand a-t-il publié pour la
dernière fois ?). Une section à part liste les flux suivis endormis.

**Seuil : 60 jours, et pas 30.** Certaines rubriques publient légitimement peu
— éditoriaux, tribunes, « notes du passé ». À 30 jours, le rapport se
remplirait d'alertes sans objet et on cesserait de le lire ; un rapport qu'on
ne lit plus ne protège de rien.

**Jamais automatique.** Un flux endormi n'est pas désactivé par le programme.
Il est signalé, et un humain tranche : une rubrique rare et une source morte
se ressemblent dans les chiffres et se distinguent par le jugement.

---

## D-12 — Le code exécuté par un workflow vit dans un fichier, pas dans le YAML

**2026-12-12**

**Constat.** Le premier passage du workflow de tests a échoué sur une étape
qui tenait en un `python -c "..."` écrit directement dans le YAML, réparti sur
plusieurs lignes pour la lisibilité. YAML recolle un scalaire replié en une
seule ligne **avec un espace en tête** : la commande exécutée était
`python -c " import sys; ..."`, d'où une `IndentationError`.

**Décision.** Tout code exécuté par un workflow vit dans un fichier du dépôt.
Les étapes de workflow appellent des scripts, elles n'en contiennent pas.

**Raisons.** Le script se lance à la main, à l'identique de ce que fait
l'automate ; il est couvert par les tests ; et il échappe aux règles de
repliement de YAML, qui transforment silencieusement un texte valide en
commande invalide.

---

## D-13 — Les tâches planifiées ne sont pas fiables : en demander plus, et dire l'âge des données

**2026-12-14**

**Constat.** Le workflow de collecte demandait quatre passages par jour. Sur
les deux premiers jours de fonctionnement, **deux déclenchements ont eu lieu
sur sept attendus** — et à 09 h 15 et 01 h 17 UTC, alors que les créneaux
demandés étaient 03 h 37, 09 h 37, 15 h 37 et 21 h 37. Soit des retards de
3 h 40 et 5 h 38, et cinq occurrences purement sautées.

Les tâches planifiées de GitHub Actions sont « au mieux » : retardées quand
les files sont chargées, et abandonnées sous forte charge. Aucune expression
cron ne change cela, et choisir de meilleures heures ne fait que déplacer le
problème.

**Ce que le constat a écarté.** L'enquête était partie d'une autre hypothèse :
onze flux de Midi Madagasikara répondaient « inchangé » (HTTP 304) depuis le
12, et l'on soupçonnait un serveur renvoyant ce code à tort — défaut fréquent
derrière un cache mal réglé. Vérification faite directement sur leur serveur :

- avec une date de validation très ancienne, il répond `200` ;
- avec la date exacte de dernière modification, il répond `304` ;
- et son flux ne contenait **aucun** article du 13 décembre.

Le serveur est donc irréprochable, et Midi n'avait simplement rien publié ce
dimanche-là. **Le 304 n'était pas un bug** : c'était la bonne réponse. Seul le
cron était en cause. Noté ici parce qu'une hypothèse plausible et fausse coûte
cher quand on la corrige au lieu de la vérifier.

**Décision, en deux parties.**

*Huit créneaux au lieu de quatre*, toutes les trois heures, à des minutes
variées et jamais rondes. Si les deux tiers sont sautés, il reste deux à trois
collectes par jour. Le coût est nul : dépôt public, minutes illimitées, et un
passage sans nouveauté ne coûte qu'une requête conditionnelle par flux.

*Un voyant de fraîcheur sur le site.* Au-delà de 12 heures sans nouvelle
extraction, la page affiche l'âge des données et prévient que la collecte a
pris du retard ; au-delà de 36 heures, l'avertissement passe en pleine couleur.

**Pourquoi la seconde partie compte plus que la première.** Multiplier les
créneaux réduit le risque sans l'éliminer : la collecte dépendra toujours d'une
infrastructure qui ne garantit rien. Le voyant, lui, rend la panne visible.
Une page qui afficherait sans rien dire des données vieilles de deux jours
donnerait une image fausse de la presse, et personne ne s'en apercevrait —
puisqu'elle continuerait de fonctionner parfaitement.

C'est la même leçon qu'en D-11, un cran plus loin : là, un flux qui répond
n'est pas un flux vivant ; ici, un site qui s'affiche n'est pas un site à jour.

---

## D-14 — Une grille de thèmes à nous, par mots-clés, recalculée à chaque lecture

**2026-12-15**

**Constat.** Les 457 premiers articles portent 398 étiquettes différentes dans
`feed_categories` : les rubriques des journaux mêlées aux mots-clés libres de
leurs rédacteurs, avec des doublons d'écriture (« Sport » et « Sports »,
« Economie » et « Économie ») et des étiquettes vides de sens (« Madagascar »,
« Les nouvelles », « À la une »). Les rubriques du catalogue (`sections`) sont
propres, mais elles ne suffisent pas à tirer des informations utiles :

- elles sont larges : « Société » mêle santé, écoles, météo et religion ;
  « Économie » mêle électricité, mines, girofle et transport aérien ;
- elles mêlent sujets et genres : « Éditorial », « Chronique »,
  « Tir en l'air » disent ce qu'est un texte, pas de quoi il parle ;
- 47 articles n'ont que le flux général (« général », « Madagascar ») ;
- la rubrique « Madagascar » des médias étrangers contient des articles sur
  le Sénégal, le paludisme en Afrique ou un procès à Paris.

**Décision.** Chaque article reçoit trois étiquettes, définies dans
`config/themes.yml` :

- un **thème** principal et jusqu'à deux secondaires, parmi quinze :
  politique, justice et corruption, sécurité, économie, énergie et mines,
  agriculture et pêche, transports, santé, éducation, environnement, social,
  numérique et médias, international, culture, sport ;
- un **genre** : actualité, opinion, brève, nécrologie ou publicité ;
- un **lieu** : Antananarivo, une des 23 régions, « National » ou
  « Étranger », avec un drapeau `hors_madagascar` pour les articles de médias
  étrangers qui ne parlent pas du pays.

Le thème se décide aux points : un mot-clé dans le titre vaut 3, dans
l'extrait 1, et la rubrique du journal 2 quand elle correspond à un thème.

**Écarté : garder les rubriques des journaux en les harmonisant.** Fusionner
« Sport » et « Sports » règle les doublons, pas la largeur des rubriques ni le
mélange des genres, ni les articles sans rubrique.

**Écarté pour l'instant : un modèle (classifieur entraîné ou étiquetage à zéro
exemple).** Il faudrait installer des centaines de mégaoctets dans chaque
exécution, les décisions ne s'expliqueraient pas, et quinze jours de données
ne suffisent pas à entraîner quoi que ce soit. Les mots-clés tiennent dans un
fichier lisible, se corrigent sans programmer, et chaque étiquette s'explique
par un mot du titre. Sur une relecture de 130 articles tirés au hasard, moins
d'un sur dix était mal classé ; c'est assez pour compter les
grands sujets. Le modèle viendra quand la série sera longue, avec cette
grille comme cible et comme point de comparaison.

**Les étiquettes ne sont pas stockées.** Elles sont recalculées à chaque
lecture (`read_classified` dans `src/classify.py`), donc à chaque export du
site. Corriger un mot-clé reclasse alors tout l'historique d'un coup, sans
réécrire un seul fichier Parquet. Les écrire dans la table aurait figé chaque
article avec la règle du jour de sa consolidation : la fenêtre de sept jours
(D-04) ne réécrit pas le passé, et l'historique aurait mélangé plusieurs
versions de la grille sans que rien ne le signale. C'est D-04 appliquée aux
étiquettes : elles sont un dérivé, elles se régénèrent.

**Conséquence acceptée.** Un mot-clé ajouté à la légère peut déplacer des
centaines d'articles d'un coup. `python src/classify.py` affiche la
répartition complète : la relancer avant et après une modification montre
immédiatement ce qu'elle change.

---

## D-15 — Des analyses recalculées après chaque collecte, qui disent quand les données ne suffisent pas

**2026-12-15**

**Question.** Comment l'observatoire peut-il produire seul des informations
utiles, et pas seulement une liste d'articles ?

**Décision.** Une page d'analyses (`site/analyses.html`), nourrie par
`src/insights.py`, qui tourne dans le workflow Site juste après l'export des
articles. Comme le site se reconstruit après chaque collecte réussie, les
analyses suivent sans rien toucher à la collecte. Leur fichier
(`site/insights.json`) n'est pas versionné, pour la même raison que
`site/articles.json` (D-04).

Cinq analyses, toutes calculées sur les étiquettes de D-14 :

- **les sujets de la semaine** : les événements traités par au moins deux
  rédactions sur les sept derniers jours. Deux articles de rédactions
  différentes, à deux jours d'écart au plus, sont reliés quand ils partagent
  assez de mots (au moins 20 % de leurs mots du titre et du début de
  l'extrait, ou 15 % avec deux mots communs dans le titre) ; un sujet est un
  groupe d'articles reliés de proche en proche ;
- **le baromètre des thèmes** : la part de chaque thème dans l'actualité des
  sept derniers jours complets, et son évolution par rapport aux sept jours
  d'avant ;
- **la couverture par rédaction** : la part de chaque thème chez chaque
  rédaction, ses spécialités et ses angles morts ;
- **les régions** : combien d'articles nomment chaque région, et lesquelles
  n'apparaissent jamais ;
- **le rythme** : combien chaque rédaction publie par jour, et si une
  rédaction qui publie d'habitude chaque jour s'est tue.

Une courte liste de phrases (« En bref ») résume ces chiffres en tête de
page. Chaque phrase n'est écrite que si la condition qui la rend vraie est
remplie.

**Dire ce que les données permettent, et pas plus.** Une série de quelques
jours ne dit presque rien d'une tendance, et une page qui afficherait des
flèches dès le troisième jour fabriquerait des tendances avec du bruit. Les
garde-fous sont écrits dans le code et affichés sur la page :

- la série commence au premier jour qui atteint le quart du volume médian :
  le premier jour de la table n'est souvent vu qu'à moitié ;
- le jour en cours est incomplet et n'entre dans aucune comparaison ;
- l'évolution d'un thème n'est calculée qu'avec deux semaines complètes. Avant,
  la page dit à partir de quelle date elle le sera ;
- un thème n'est dit « en hausse » ou « en baisse » que si l'écart passe un
  test de deux proportions (|z| ≥ 2), porte sur au moins cinq articles, et
  multiplie ou divise la part par au moins 1,5 ;
- un « angle mort » n'est signalé que si, au rythme des autres rédactions, on
  attendrait au moins trois articles sur ce thème et qu'il n'y en a aucun ;
- un profil de rédaction n'est dressé qu'à partir de trente articles
  d'actualité, sur les trente derniers jours complets.

On compare des parts et non des nombres d'articles : une collecte sautée par
GitHub (D-13) fait baisser tous les comptes d'un coup, pas les parts.

**Écarté pour l'instant : les embeddings pour rapprocher les articles.** D-10
les prévoit pour l'étude des reprises. Ils demanderaient d'installer un modèle
à chaque déploiement du site. La comparaison de mots trouve déjà les grandes
affaires de la semaine (sur la première semaine : la mise en accusation
d'Andry Rajoelina, reprise par cinq rédactions, les sanctions contre 49
magistrats, par quatre) ; elle manque les récits d'un même fait écrits avec des
mots différents, et peut réunir à tort deux articles qui partagent des noms
propres. Les embeddings la remplaceront le moment venu, sans changer la page.

**Conséquence acceptée.** Les étiquettes se trompent sur environ un article sur
dix (D-14) : les analyses montrent les grands mouvements, pas les nuances.
Les premiers jours d'une rédaction peuvent aussi être incomplets, la première
collecte n'ayant vu que ce que les flux contenaient encore (Newsmada en
décembre 2026) : son rythme et son profil s'en ressentent jusqu'à ce que la
série s'allonge.

## D-16 — Un questionnaire plutôt qu'un tableau de bord (15 décembre 2026)

**Décision.** La page d'analyses devient un questionnaire : neuf questions
posées à la presse, auxquelles les articles répondent. Chaque réponse donne
ses chiffres et quelques articles pour vérifier, puis des pistes « pour
réfléchir », écrites comme des questions.

**Pourquoi.** La première version (D-15) alignait des tableaux : baromètre,
carte de chaleur, rythme de publication. Les chiffres étaient justes, mais il
fallait savoir quoi y chercher. Une question dit d'emblée ce qu'on cherche ;
la réponse donne le fait ; la piste de réflexion indique où chercher le
pourquoi, sans prétendre le connaître. Les données ne disent pas pourquoi
Midi Madagasikara traite dix fois plus la justice que L'Express : elles
permettent de poser la question.

**Ce qui est compté.**

- Les thèmes, les sujets repris, les régions, les profils de rédaction et
  l'évolution reprennent les calculs et les garde-fous de D-15.
- Les acteurs (question 3) et les problèmes du quotidien (question 4) sont
  comptés par mots-clés, dans `config/questions.yml`. Un article compte s'il
  contient un mot-clé dans son titre ou dans les 150 premiers caractères de
  son extrait : plus loin, un mot cité en passant fausse le compte (un
  accident « transporté à l'hôpital » n'est pas un article de santé).
- Un acteur ou un sujet que personne ne cite est nommé : un silence est
  aussi une information.
- Le regard des médias étrangers n'est comparé à la presse malgache qu'à
  partir de cinq articles ; les textes d'opinion, à partir de cinq textes.
- Une piste de réflexion n'est écrite que si le fait qu'elle reprend est
  vrai (par exemple, la question sur l'image du pays à l'étranger n'apparaît
  que si un thème y pèse au moins une fois et demie plus que dans la presse
  malgache).

**Conséquences acceptées.** La liste des acteurs est un choix : elle reflète
ce qu'on pense important de suivre, et un acteur absent de la liste n'est
jamais compté. Elle se modifie sans code. Les mots-clés ratent des articles
et en comptent quelques-uns à tort ; les articles cités sous chaque réponse
permettent de le voir.
