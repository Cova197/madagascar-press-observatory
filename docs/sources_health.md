# Santé des flux

Relevé du 2026-12-28 13:01 UTC. **68 flux sur 70 répondent**, dont **9 suivis n'ont rien publié depuis plus de 60 jours.**

Produit par `src/check_sources.py`, une fois par semaine. Ne pas modifier à la main : le fichier est réécrit à chaque passage.

> Répondre et publier sont deux choses différentes. Un serveur peut servir poliment un flux figé depuis des mois : le code HTTP est bon, la source est morte. C'est pourquoi la colonne « âge » compte, et pas seulement la colonne « état ».

## Flux suivis qui ne publient plus

Répondent normalement, mais leur entrée la plus récente est ancienne. À arbitrer un par un : une rubrique peut publier rarement sans être morte.

| Flux | Média | Rubrique | Dernière publication | Âge |
|---|---|---|---|---|
| `euronews-madagascar` | Euronews | Madagascar | 2026-02-11 | 319 j |
| `ledevoir-madagascar` | Le Devoir | Madagascar | 2026-03-07 | 296 j |
| `midi-appels-offres` | Midi Madagasikara | appels d'offres et recrutement | 2026-04-30 | 242 j |
| `newsmada-sante` | Newsmada | santé et bien-être | 2026-06-01 | 210 j |
| `barijaona-blog` | Étonnements rapides et durables (Barijaona) | blog | 2026-08-06 | 144 j |
| `tribune-crise-sociopolitique` | Madagascar Tribune | crise socio-politique | 2026-09-18 | 101 j |
| `theconversation-madagascar` | The Conversation | Madagascar | 2026-10-08 | 81 j |
| `courrierinternational-madagascar` | Courrier international | Madagascar | 2026-10-21 | 68 j |
| `midi-edito` | Midi Madagasikara | éditorial | 2026-10-26 | 63 j |

## Flux à reprendre

| Flux | Média | Rubrique | Problème |
|---|---|---|---|
| `france24-madagascar` | France 24 | Madagascar | HTTP 403 |
| `googlenews-madagascar` | Google Actualités | recherche « Madagascar » | HTTP 503 |

## Tous les flux

La colonne « extraits » compte les entrées qui portent un chapô, et « dates » celles qui portent une date de publication réelle plutôt qu'estimée. Un flux qui répond mais ne donne ni l'un ni l'autre reste utilisable, avec moins de profondeur d'analyse.

| Flux | Média | Rubrique | Suivi | État | Entrées | Extraits | Dates | Plus récente | Âge |
|---|---|---|---|---|---|---|---|---|---|
| `courrierinternational-madagascar` | Courrier international | Madagascar | oui | répond | 20 | 20 | 20 | 2026-10-21 | 68 j |
| `diapason-madagascar-podcast` | Diapason Madagascar | podcast | non | répond | 20 | 20 | 20 | 2026-12-08 | 20 j |
| `euronews-madagascar` | Euronews | Madagascar | oui | répond | 50 | 50 | 50 | 2026-02-11 | 319 j |
| `flipboard-madagascar` | Flipboard | Madagascar | non | répond | 30 | 30 | 30 | 2026-12-28 | 0 j |
| `france24-madagascar` | France 24 | Madagascar | oui | échec | 0 | 0 | 0 | — | — |
| `genz-madagascar-youtube` | Gen Z Madagascar | chaîne YouTube | non | répond | 15 | 14 | 15 | 2026-10-04 | 84 j |
| `googlenews-madagascar` | Google Actualités | recherche « Madagascar » | non | échec | 0 | 0 | 0 | — | — |
| `lexpress-chronique` | L'Express de Madagascar | chronique | oui | répond | 25 | 25 | 25 | 2026-12-26 | 2 j |
| `lexpress-bluesky` | L'Express de Madagascar | compte Bluesky | non | répond | 0 | 0 | 0 | — | — |
| `lexpress-culture` | L'Express de Madagascar | culture | oui | répond | 25 | 25 | 25 | 2026-12-28 | 0 j |
| `lexpress-faits-divers` | L'Express de Madagascar | faits divers | oui | répond | 25 | 25 | 25 | 2026-12-28 | 0 j |
| `lexpress-general` | L'Express de Madagascar | général | oui | répond | 25 | 25 | 25 | 2026-12-28 | 0 j |
| `lexpress-notes-du-passe` | L'Express de Madagascar | notes du passé | oui | répond | 25 | 25 | 25 | 2026-12-28 | 0 j |
| `lexpress-politique` | L'Express de Madagascar | politique | oui | répond | 25 | 25 | 25 | 2026-12-28 | 0 j |
| `lexpress-regions` | L'Express de Madagascar | régions | oui | répond | 25 | 25 | 25 | 2026-12-26 | 2 j |
| `lexpress-societe` | L'Express de Madagascar | société | oui | répond | 25 | 25 | 25 | 2026-12-28 | 0 j |
| `lexpress-sport` | L'Express de Madagascar | sport | oui | répond | 25 | 25 | 25 | 2026-12-28 | 0 j |
| `lexpress-economie` | L'Express de Madagascar | économie | oui | répond | 25 | 25 | 25 | 2026-12-28 | 0 j |
| `lexpress-editorial` | L'Express de Madagascar | éditorial | oui | répond | 25 | 25 | 25 | 2026-12-28 | 0 j |
| `lacroix-madagascar` | La Croix | Madagascar | oui | répond | 50 | 50 | 50 | 2026-12-26 | 1 j |
| `ledevoir-madagascar` | Le Devoir | Madagascar | oui | répond | 50 | 50 | 50 | 2026-03-07 | 296 j |
| `lemonde-madagascar` | Le Monde | Madagascar | oui | répond | 20 | 20 | 20 | 2026-12-14 | 13 j |
| `liberation-madagascar` | Libération | Madagascar | oui | répond | 50 | 50 | 50 | 2026-12-08 | 20 j |
| `madagascar-airlines-youtube` | Madagascar Airlines | chaîne YouTube | non | répond | 15 | 13 | 15 | 2026-11-13 | 45 j |
| `madagascar-musique-agenda` | Madagascar Musique | agenda | non | répond | 3 | 3 | 3 | 2026-12-23 | 5 j |
| `tribune-crise-sociopolitique` | Madagascar Tribune | crise socio-politique | oui | répond | 10 | 10 | 10 | 2026-09-18 | 101 j |
| `tribune-general` | Madagascar Tribune | général | oui | répond | 10 | 10 | 10 | 2026-12-28 | 0 j |
| `tribune-politique` | Madagascar Tribune | politique | oui | répond | 10 | 10 | 10 | 2026-12-28 | 0 j |
| `tribune-libre` | Madagascar Tribune | tribune libre | oui | répond | 10 | 10 | 10 | 2026-12-26 | 2 j |
| `tribune-economie` | Madagascar Tribune | économie | oui | répond | 10 | 10 | 10 | 2026-12-11 | 17 j |
| `tribune-editorial` | Madagascar Tribune | éditorial | oui | répond | 10 | 10 | 10 | 2026-12-23 | 5 j |
| `midi-appels-offres` | Midi Madagasikara | appels d'offres et recrutement | oui | répond | 14 | 14 | 14 | 2026-04-30 | 242 j |
| `midi-faits-divers` | Midi Madagasikara | faits divers | oui | répond | 30 | 30 | 30 | 2026-12-28 | 0 j |
| `midi-general` | Midi Madagasikara | général | oui | répond | 30 | 30 | 30 | 2026-12-28 | 0 j |
| `midi-monde` | Midi Madagasikara | monde | oui | répond | 30 | 30 | 30 | 2026-11-23 | 35 j |
| `midi-necrologie` | Midi Madagasikara | nécrologie | oui | répond | 30 | 30 | 30 | 2026-12-28 | 0 j |
| `midi-politique` | Midi Madagasikara | politique | oui | répond | 30 | 30 | 30 | 2026-12-28 | 0 j |
| `midi-societe` | Midi Madagasikara | société | oui | répond | 30 | 30 | 30 | 2026-12-28 | 0 j |
| `midi-sports` | Midi Madagasikara | sport | oui | répond | 30 | 30 | 30 | 2026-12-28 | 0 j |
| `midi-a-lire` | Midi Madagasikara | à lire | oui | répond | 30 | 30 | 30 | 2026-12-28 | 0 j |
| `midi-economie` | Midi Madagasikara | économie | oui | répond | 30 | 30 | 30 | 2026-12-28 | 0 j |
| `midi-edito` | Midi Madagasikara | éditorial | oui | répond | 30 | 30 | 30 | 2026-10-26 | 63 j |
| `musee-photographie-youtube` | Musée de la Photographie de Madagascar | chaîne YouTube | non | répond | 15 | 15 | 15 | 2026-11-11 | 46 j |
| `meteo-madagascar-youtube` | Météo Madagascar | chaîne YouTube | non | répond | 15 | 13 | 15 | 2026-12-28 | 0 j |
| `namana-studio-youtube` | Namana Studio | chaîne YouTube | non | répond | 15 | 14 | 15 | 2026-12-14 | 14 j |
| `namana-studio-site` | Namana Studio | site | non | répond | 10 | 10 | 10 | 2026-09-10 | 109 j |
| `newsmada-breve` | Newsmada | brève | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `newsmada-youtube` | Newsmada | chaîne YouTube | non | répond | 15 | 12 | 15 | 2026-12-16 | 12 j |
| `newsmada-chronique` | Newsmada | chronique | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `newsmada-culture` | Newsmada | culture | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `newsmada-faits-divers` | Newsmada | faits divers | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `newsmada-nouvelles` | Newsmada | les nouvelles | oui | répond | 5 | 4 | 5 | 2026-12-28 | 0 j |
| `newsmada-politique` | Newsmada | politique | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `newsmada-regions` | Newsmada | régions | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `newsmada-sante` | Newsmada | santé et bien-être | oui | répond | 5 | 5 | 5 | 2026-06-01 | 210 j |
| `newsmada-societe` | Newsmada | société | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `newsmada-sport` | Newsmada | sport | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `newsmada-tir-en-lair` | Newsmada | tir en l'air | oui | répond | 5 | 0 | 5 | 2026-12-28 | 0 j |
| `newsmada-video` | Newsmada | vidéo | non | répond | 5 | 1 | 5 | 2026-12-16 | 12 j |
| `newsmada-video-investigation` | Newsmada | vidéo — investigation | non | répond | 5 | 1 | 5 | 2026-12-03 | 25 j |
| `newsmada-video-nouvelles` | Newsmada | vidéo — les nouvelles | non | répond | 5 | 0 | 5 | 2026-12-16 | 12 j |
| `newsmada-economie` | Newsmada | économie | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `newsmada-editorial` | Newsmada | éditorial | oui | répond | 5 | 5 | 5 | 2026-12-28 | 0 j |
| `osc-malagasy-peertube` | OSC Malagasy | chaîne PeerTube | non | répond | 3 | 3 | 3 | 2026-02-11 | 319 j |
| `rfi-madagascar` | RFI | Madagascar | oui | répond | 24 | 24 | 24 | 2026-12-28 | 0 j |
| `tvplus-madagascar-youtube` | TV Plus Madagascar | chaîne YouTube | non | répond | 15 | 15 | 15 | 2026-12-27 | 0 j |
| `theconversation-madagascar` | The Conversation | Madagascar | oui | répond | 25 | 25 | 25 | 2026-10-08 | 81 j |
| `tibijones-madagascar-youtube` | Tibi Jones | playlist Madagascar | non | répond | 3 | 3 | 3 | 2026-10-11 | 77 j |
| `unicef-madagascar-youtube` | UNICEF Madagascar | chaîne YouTube | non | répond | 15 | 15 | 15 | 2026-12-10 | 17 j |
| `barijaona-blog` | Étonnements rapides et durables (Barijaona) | blog | oui | répond | 8 | 8 | 8 | 2026-08-06 | 144 j |
