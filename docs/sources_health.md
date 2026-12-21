# Santé des flux

Relevé du 2026-12-21 11:48 UTC. **54 flux sur 70 répondent**, dont **7 suivis n'ont rien publié depuis plus de 60 jours.**

Produit par `src/check_sources.py`, une fois par semaine. Ne pas modifier à la main : le fichier est réécrit à chaque passage.

> Répondre et publier sont deux choses différentes. Un serveur peut servir poliment un flux figé depuis des mois : le code HTTP est bon, la source est morte. C'est pourquoi la colonne « âge » compte, et pas seulement la colonne « état ».

## Flux suivis qui ne publient plus

Répondent normalement, mais leur entrée la plus récente est ancienne. À arbitrer un par un : une rubrique peut publier rarement sans être morte.

| Flux | Média | Rubrique | Dernière publication | Âge |
|---|---|---|---|---|
| `euronews-madagascar` | Euronews | Madagascar | 2026-02-11 | 312 j |
| `ledevoir-madagascar` | Le Devoir | Madagascar | 2026-03-07 | 289 j |
| `midi-appels-offres` | Midi Madagasikara | appels d'offres et recrutement | 2026-04-30 | 235 j |
| `barijaona-blog` | Étonnements rapides et durables (Barijaona) | blog | 2026-08-06 | 137 j |
| `tribune-crise-sociopolitique` | Madagascar Tribune | crise socio-politique | 2026-09-18 | 94 j |
| `theconversation-madagascar` | The Conversation | Madagascar | 2026-10-08 | 74 j |
| `courrierinternational-madagascar` | Courrier international | Madagascar | 2026-10-21 | 61 j |

## Flux à reprendre

| Flux | Média | Rubrique | Problème |
|---|---|---|---|
| `newsmada-nouvelles` | Newsmada | les nouvelles | ReadTimeout: HTTPSConnectionPool(host='newsmada.com', port=443): Read timed out. (read timeout=20) |
| `newsmada-politique` | Newsmada | politique | ReadTimeout: HTTPSConnectionPool(host='newsmada.com', port=443): Read timed out. (read timeout=20) |
| `newsmada-economie` | Newsmada | économie | HTTP 429 |
| `newsmada-societe` | Newsmada | société | HTTP 429 |
| `newsmada-faits-divers` | Newsmada | faits divers | HTTP 429 |
| `newsmada-regions` | Newsmada | régions | HTTP 429 |
| `newsmada-culture` | Newsmada | culture | ReadTimeout: HTTPSConnectionPool(host='newsmada.com', port=443): Read timed out. (read timeout=20) |
| `newsmada-sport` | Newsmada | sport | HTTP 429 |
| `newsmada-editorial` | Newsmada | éditorial | ReadTimeout: HTTPSConnectionPool(host='newsmada.com', port=443): Read timed out. (read timeout=20) |
| `newsmada-chronique` | Newsmada | chronique | ReadTimeout: HTTPSConnectionPool(host='newsmada.com', port=443): Read timed out. (read timeout=20) |
| `newsmada-breve` | Newsmada | brève | ReadTimeout: HTTPSConnectionPool(host='newsmada.com', port=443): Read timed out. (read timeout=20) |
| `newsmada-tir-en-lair` | Newsmada | tir en l'air | ReadTimeout: HTTPSConnectionPool(host='newsmada.com', port=443): Read timed out. (read timeout=20) |
| `newsmada-sante` | Newsmada | santé et bien-être | HTTP 429 |
| `newsmada-video` | Newsmada | vidéo | HTTP 429 |
| `newsmada-video-investigation` | Newsmada | vidéo — investigation | HTTP 429 |
| `newsmada-video-nouvelles` | Newsmada | vidéo — les nouvelles | HTTP 429 |

## Tous les flux

La colonne « extraits » compte les entrées qui portent un chapô, et « dates » celles qui portent une date de publication réelle plutôt qu'estimée. Un flux qui répond mais ne donne ni l'un ni l'autre reste utilisable, avec moins de profondeur d'analyse.

| Flux | Média | Rubrique | Suivi | État | Entrées | Extraits | Dates | Plus récente | Âge |
|---|---|---|---|---|---|---|---|---|---|
| `courrierinternational-madagascar` | Courrier international | Madagascar | oui | répond | 20 | 20 | 20 | 2026-10-21 | 61 j |
| `diapason-madagascar-podcast` | Diapason Madagascar | podcast | non | répond | 20 | 20 | 20 | 2026-12-08 | 13 j |
| `euronews-madagascar` | Euronews | Madagascar | oui | répond | 50 | 50 | 50 | 2026-02-11 | 312 j |
| `flipboard-madagascar` | Flipboard | Madagascar | non | répond | 30 | 29 | 30 | 2026-12-21 | 0 j |
| `france24-madagascar` | France 24 | Madagascar | oui | répond | 24 | 24 | 24 | 2026-12-17 | 3 j |
| `genz-madagascar-youtube` | Gen Z Madagascar | chaîne YouTube | non | répond | 15 | 14 | 15 | 2026-10-04 | 77 j |
| `googlenews-madagascar` | Google Actualités | recherche « Madagascar » | non | répond | 100 | 100 | 100 | 2026-12-21 | 0 j |
| `lexpress-chronique` | L'Express de Madagascar | chronique | oui | répond | 25 | 25 | 25 | 2026-12-21 | 0 j |
| `lexpress-bluesky` | L'Express de Madagascar | compte Bluesky | non | répond | 0 | 0 | 0 | — | — |
| `lexpress-culture` | L'Express de Madagascar | culture | oui | répond | 25 | 25 | 25 | 2026-12-21 | 0 j |
| `lexpress-faits-divers` | L'Express de Madagascar | faits divers | oui | répond | 25 | 25 | 25 | 2026-12-18 | 3 j |
| `lexpress-general` | L'Express de Madagascar | général | oui | répond | 25 | 25 | 25 | 2026-12-21 | 0 j |
| `lexpress-notes-du-passe` | L'Express de Madagascar | notes du passé | oui | répond | 25 | 25 | 25 | 2026-12-21 | 0 j |
| `lexpress-politique` | L'Express de Madagascar | politique | oui | répond | 25 | 25 | 25 | 2026-12-21 | 0 j |
| `lexpress-regions` | L'Express de Madagascar | régions | oui | répond | 25 | 25 | 25 | 2026-12-21 | 0 j |
| `lexpress-societe` | L'Express de Madagascar | société | oui | répond | 25 | 25 | 25 | 2026-12-21 | 0 j |
| `lexpress-sport` | L'Express de Madagascar | sport | oui | répond | 25 | 25 | 25 | 2026-12-21 | 0 j |
| `lexpress-economie` | L'Express de Madagascar | économie | oui | répond | 25 | 25 | 25 | 2026-12-19 | 2 j |
| `lexpress-editorial` | L'Express de Madagascar | éditorial | oui | répond | 25 | 25 | 25 | 2026-12-19 | 2 j |
| `lacroix-madagascar` | La Croix | Madagascar | oui | répond | 50 | 50 | 50 | 2026-12-04 | 16 j |
| `ledevoir-madagascar` | Le Devoir | Madagascar | oui | répond | 50 | 50 | 50 | 2026-03-07 | 289 j |
| `lemonde-madagascar` | Le Monde | Madagascar | oui | répond | 20 | 20 | 20 | 2026-12-14 | 6 j |
| `liberation-madagascar` | Libération | Madagascar | oui | répond | 50 | 50 | 50 | 2026-12-08 | 13 j |
| `madagascar-airlines-youtube` | Madagascar Airlines | chaîne YouTube | non | répond | 15 | 13 | 15 | 2026-11-13 | 38 j |
| `madagascar-musique-agenda` | Madagascar Musique | agenda | non | répond | 1 | 1 | 1 | 2026-09-08 | 104 j |
| `tribune-crise-sociopolitique` | Madagascar Tribune | crise socio-politique | oui | répond | 10 | 10 | 10 | 2026-09-18 | 94 j |
| `tribune-general` | Madagascar Tribune | général | oui | répond | 10 | 10 | 10 | 2026-12-21 | 0 j |
| `tribune-politique` | Madagascar Tribune | politique | oui | répond | 10 | 10 | 10 | 2026-12-21 | 0 j |
| `tribune-libre` | Madagascar Tribune | tribune libre | oui | répond | 10 | 10 | 10 | 2026-12-21 | 0 j |
| `tribune-economie` | Madagascar Tribune | économie | oui | répond | 10 | 10 | 10 | 2026-12-11 | 10 j |
| `tribune-editorial` | Madagascar Tribune | éditorial | oui | répond | 10 | 10 | 10 | 2026-12-21 | 0 j |
| `midi-appels-offres` | Midi Madagasikara | appels d'offres et recrutement | oui | répond | 14 | 14 | 14 | 2026-04-30 | 235 j |
| `midi-faits-divers` | Midi Madagasikara | faits divers | oui | répond | 30 | 30 | 30 | 2026-12-21 | 0 j |
| `midi-general` | Midi Madagasikara | général | oui | répond | 30 | 30 | 30 | 2026-12-21 | 0 j |
| `midi-monde` | Midi Madagasikara | monde | oui | répond | 30 | 30 | 30 | 2026-11-23 | 28 j |
| `midi-necrologie` | Midi Madagasikara | nécrologie | oui | répond | 30 | 30 | 30 | 2026-12-19 | 2 j |
| `midi-politique` | Midi Madagasikara | politique | oui | répond | 30 | 30 | 30 | 2026-12-21 | 0 j |
| `midi-societe` | Midi Madagasikara | société | oui | répond | 30 | 30 | 30 | 2026-12-21 | 0 j |
| `midi-sports` | Midi Madagasikara | sport | oui | répond | 30 | 30 | 30 | 2026-12-21 | 0 j |
| `midi-a-lire` | Midi Madagasikara | à lire | oui | répond | 30 | 30 | 30 | 2026-12-21 | 0 j |
| `midi-economie` | Midi Madagasikara | économie | oui | répond | 30 | 30 | 30 | 2026-12-21 | 0 j |
| `midi-edito` | Midi Madagasikara | éditorial | oui | répond | 30 | 30 | 30 | 2026-10-26 | 56 j |
| `musee-photographie-youtube` | Musée de la Photographie de Madagascar | chaîne YouTube | non | répond | 15 | 15 | 15 | 2026-11-11 | 39 j |
| `meteo-madagascar-youtube` | Météo Madagascar | chaîne YouTube | non | répond | 15 | 13 | 15 | 2026-12-20 | 0 j |
| `namana-studio-youtube` | Namana Studio | chaîne YouTube | non | répond | 15 | 14 | 15 | 2026-12-14 | 6 j |
| `namana-studio-site` | Namana Studio | site | non | répond | 10 | 10 | 10 | 2026-09-10 | 101 j |
| `newsmada-breve` | Newsmada | brève | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-youtube` | Newsmada | chaîne YouTube | non | répond | 15 | 12 | 15 | 2026-12-16 | 5 j |
| `newsmada-chronique` | Newsmada | chronique | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-culture` | Newsmada | culture | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-faits-divers` | Newsmada | faits divers | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-nouvelles` | Newsmada | les nouvelles | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-politique` | Newsmada | politique | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-regions` | Newsmada | régions | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-sante` | Newsmada | santé et bien-être | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-societe` | Newsmada | société | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-sport` | Newsmada | sport | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-tir-en-lair` | Newsmada | tir en l'air | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-video` | Newsmada | vidéo | non | échec | 0 | 0 | 0 | — | — |
| `newsmada-video-investigation` | Newsmada | vidéo — investigation | non | échec | 0 | 0 | 0 | — | — |
| `newsmada-video-nouvelles` | Newsmada | vidéo — les nouvelles | non | échec | 0 | 0 | 0 | — | — |
| `newsmada-economie` | Newsmada | économie | oui | échec | 0 | 0 | 0 | — | — |
| `newsmada-editorial` | Newsmada | éditorial | oui | échec | 0 | 0 | 0 | — | — |
| `osc-malagasy-peertube` | OSC Malagasy | chaîne PeerTube | non | répond | 3 | 3 | 3 | 2026-02-11 | 312 j |
| `rfi-madagascar` | RFI | Madagascar | oui | répond | 24 | 24 | 24 | 2026-12-21 | 0 j |
| `tvplus-madagascar-youtube` | TV Plus Madagascar | chaîne YouTube | non | répond | 15 | 15 | 15 | 2026-12-20 | 1 j |
| `theconversation-madagascar` | The Conversation | Madagascar | oui | répond | 25 | 25 | 25 | 2026-10-08 | 74 j |
| `tibijones-madagascar-youtube` | Tibi Jones | playlist Madagascar | non | répond | 3 | 3 | 3 | 2026-10-11 | 70 j |
| `unicef-madagascar-youtube` | UNICEF Madagascar | chaîne YouTube | non | répond | 15 | 15 | 15 | 2026-12-10 | 10 j |
| `barijaona-blog` | Étonnements rapides et durables (Barijaona) | blog | oui | répond | 8 | 8 | 8 | 2026-08-06 | 137 j |
