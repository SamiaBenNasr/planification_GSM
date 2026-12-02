# Planification d'un réseau mobile GSM en Python — Mini-projet 2 (RT5)

Outil de planification radio : bilan de liaison, rayon de cellule, distance de réutilisation,
SIR co-canal, capacité par cellule, allocation des canaux et plan cellulaire hexagonal (PNG).

## 1. Installation

Prérequis : Python 3.9 ou plus récent.

```bash
cd planification_reseau_mobile
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

L'interface graphique est une application web locale **Streamlit** (installée par `requirements.txt`).
Au premier lancement, Streamlit peut demander un e-mail : appuyer simplement sur Entrée.

## 2. Commandes à exécuter

| Commande | Effet |
|---|---|
| `python main.py calc` | Affiche R, D, SIR, abonnés/cellule, canaux/cellule, **diagnostic SIR** + tableau N = 3, 4, 7, 9 |
| `python main.py calc --patterns 3,7,9` | Choisir les motifs comparés |
| `python main.py calc --N 9` | Même chose pour un autre motif |
| `python main.py calc --set Dst_ab=50 --set Pathloss_exp=3` | Surcharge de paramètres sans éditer le JSON |
| `python main.py plan --N 7 --png outputs/plan_N7.png` | Plan cellulaire 7×7 (PNG) + CSV d'allocation par cellule |
| `python main.py plan --alloc contigue` | Allocation contiguë au lieu d'entrelacée |
| `python main.py map --clusters 7` | **Clusters positionnés automatiquement sur carte / GPS** : PNG, HTML (fond OpenStreetMap), GeoJSON, CSV des coordonnées des BTS |
| `python main.py map --lat 36.8 --lon 10.18 --rotation 15` | Origine GPS (réelle ou fictive) et rotation du réseau |
| `python main.py report` | **Tous les livrables du PowerPoint** dans `outputs/` (N = 3, 7, 9 du sujet + N = 4 en extension) |
| `python main.py gui` | Interface web Streamlit (s'ouvre dans le navigateur) : modifier / sauvegarder params.json, plan, comparaisons, diagnostic, exports |
| `python main.py calc --set N=9 --save` | Sauvegarde les paramètres modifiés dans params.json |
| `python -m pytest -q` | Lance les tests de validation |

## 3. Structure du dépôt

```
planification_reseau_mobile/
├── params.json            # paramètres d'entrée (modifiables)
├── main.py                # CLI : calc / plan / report / gui
├── requirements.txt
├── back_end/              # cœur de calcul (aucune dépendance graphique)
│   ├── params.py          # classe Params, lecture/validation/sauvegarde JSON, ENVIRONMENTS
│   ├── radio.py           # §4.1-4.4 : MAPL, PL(d), R, D, SIR, surface, abonnés, capacité
│   ├── hexgrid.py         # motifs N=i²+ij+j², grille hexagonale, coloration par groupe
│   ├── geo.py             # placement automatique de clusters + projection GPS (lat/lon)
│   ├── allocation.py      # §4.5 : allocation contiguë / entrelacée des Nf canaux
│   └── analysis.py        # comparaisons (motifs, environnements, densité) + diagnostic SIR
├── front_end/             # interface et visualisation
│   ├── plot.py            # figures matplotlib (plan légendé, études)
│   ├── geo_map.py         # carte folium (OpenStreetMap), figure GPS hors ligne, GeoJSON, CSV
│   ├── report.py          # exports PNG / CSV / Markdown / JSON
│   └── streamlit_app.py   # interface web Streamlit
├── tests/test_planning.py # tests unitaires
└── outputs/               # résultats générés par `python main.py report`
```

## 4. Paramètres (params.json)

Clés du sujet : `P_BTS_dBm`, `P_MS_dBm`, `P_sens_dBm`, `Nf`, `f_port_MHz`, `N`, `SIR_min_dB`,
`Dst_ab`, `T_act`, `Pathloss_exp`, `d0_km`, `G_ant`.
Clés additionnelles (documentées ici, comme le permet le sujet) :

- `PL_d0_dB` : `null` = PL(d0) calculé en **espace libre** (32,44 + 20·log10(d0_km) + 20·log10(f_MHz)) ; sinon valeur imposée.
- `allocation` : `"entrelacee"` ou `"contigue"`.
- `grid_rows`, `grid_cols` : taille de la grille du plan (7×7 par défaut).
- `zone_area_km2` : zone à couvrir, pour estimer le nombre de sites.
- `n_clusters` : nombre de clusters de N cellules posés automatiquement (1, 3, 7, 19... → rosace compacte).
- `geo_lat`, `geo_lon` : origine GPS du déploiement (réelle ou fictive) ; `geo_rotation_deg` : rotation du réseau.

## 5. Modèles implémentés

- **MAPL** = P_TX + G_ant − P_sens, avec P_TX = min(P_BTS, P_MS) (sens le plus défavorable).
- **Log-distance** : PL(d) = PL(d0) + 10·n·log10(d/d0) ; **R = d0 · 10^((MAPL − PL(d0)) / (10·n))**.
- **Réutilisation** : D/R = √(3N) ⇒ D = R·√(3N), avec N = i² + i·j + j² (3, 7, 9 étudiés).
- **SIR** = (1/6)·(D/R)^n, en dB : 10·log10(...) ; critère SIR ≥ SIR_min_dB.
- **Variante du cours (complément)** : le cours (diapo 31) écrit C/I = 1 / (K1·(q−1)^−n) avec q = D/R, soit
  SIR = (1/6)·(D/R − 1)^n. Elle est plus pessimiste (interféreur le plus proche à D − R). Le critère officiel du
  mini-projet reste la formule du sujet (§4.3) ; la variante est affichée en colonne supplémentaire
  (`SIR_cours_dB`) pour l'analyse de sensibilité : avec les paramètres d'exemple, N = 9 donne alors ≈ 14,0 dB < 17 dB.
- **Capacité** : surface = (3√3/2)·R², abonnés = surface·Dst_ab, actifs = abonnés·T_act, canaux/cellule = Nf/N
  (les Nf mod N canaux restants vont aux premiers groupes ; la capacité est testée sur la cellule la moins dotée, floor(Nf/N)).
- **Allocation** : N groupes ; chaque cellule de la carte reçoit son groupe **et** la liste exacte de ses canaux.
  La coloration est calculée par réduction modulo le réseau de décalage (i, j) : la distance minimale entre
  cellules du même groupe dans la grille est exactement D (vérifié par les tests et par `main.py report`).

## 6. Résultats avec les paramètres d'exemple (Nf = 124, 900 MHz, n = 3,5, SIR_min = 17 dB, 20 ab./km², T_act = 0,1)

P_TX = 23 dBm, MAPL = 125 dB, PL(d0) = 91,52 dB, **R = 9,05 km**, surface = 212,6 km².

| Motif (N) | R (km) | D (km) | SIR (dB) | SIR ≥ 17 dB | Canaux / cellule | Abonnés / cellule | Actifs / cellule |
|---|---|---|---|---|---|---|---|
| 3 | 9,05 | 27,14 | 8,92 | NON | 41–42 | 4252 | 425 |
| 7 | 9,05 | 41,45 | 15,36 | NON | 17–18 | 4252 | 425 |
| 9 | 9,05 | 47,00 | 17,27 | **oui** | 13–14 | 4252 | 425 |

Lecture : seul N = 9 respecte le critère de SIR. Mais ~425 utilisateurs actifs par cellule pour 13–14 canaux :
la **capacité est très insuffisante**. Pistes à discuter dans le rapport : réduire R (cellules plus petites,
rayon max pour la capacité affiché par `calc`), sectorisation, plus de spectre, densité plus faible.
Environnement : un n plus petit (rural) donne un R plus grand (moins de sites) mais un SIR plus faible,
donc un motif N plus grand (voir `outputs/etude_environnement.csv`, colonne `N_min_pour_SIR`).
Hypothèses d'exposants (modifiables dans `back_end/params.py`) : urbain 3,5 ; suburbain 3,0 ; rural 2,5.

## 7. Livrables générés par `python main.py report` (dossier outputs/)

| Fichier | Utilisation dans le PowerPoint |
|---|---|
| `tableau_comparatif.md / .csv` | Tableau du sujet, N = 3, 7, 9 |
| `tableau_comparatif_etendu.md / .csv` | Option d'amélioration : N = 3, 4, 7, 9 |
| `diagnostic_sir.txt` | Si SIR < seuil : motif minimal, n requis, effet de R, contreparties (capacité) |
| `plan_cellulaire_N3/N4/N7/N9.png` | Graphique du plan 7×7 légendé (cellules co-canal à distance D encadrées en rouge) |
| `allocation_N*.csv` | Groupe + liste exacte des canaux de chaque cellule |
| `etude_densite.png / .csv` | Impact de la densité d'abonnés sur les canaux nécessaires |
| `etude_environnement.png / .csv` | Impact urbain / suburbain / rural sur R et le nombre de sites |
| `resultats.json` | Toutes les valeurs numériques |



## 9. Diagnostic SIR (quand le critère n'est pas respecté)

`python main.py calc` (et l'interface graphique) affichent automatiquement les solutions :
motif minimal N qui respecte le seuil, exposant n requis pour garder le motif courant, effet de R,
contreparties sur la capacité. Remarque importante : SIR = (1/6)·(√(3N))^n ne dépend **que de N et n** ;
réduire R n'améliore pas le SIR, seulement la capacité.

## 10. Positionnement automatique de plusieurs clusters sur une carte

`python main.py map --clusters 7` (ou l'onglet **Carte & clusters** de l'interface) :

- **Placement** : les centres de clusters sont les `n_clusters` points du réseau de réutilisation (vecteurs
  (i, j) et (−j, i+j)) les plus proches de l'origine ; chaque cellule rejoint le cluster dont le centre est le
  plus proche. Résultat : N cellules par cluster, une par groupe de fréquences, et distance co-canal minimale = D
  (vérifié par les tests).
- **Projection GPS** : (x, y) en km → latitude/longitude autour de (`geo_lat`, `geo_lon`) avec rotation
  `geo_rotation_deg` (projection plane locale : lat = lat0 + y/110,574 ; lon = lon0 + x/(111,320·cos lat0)).
- **Fond de carte réel** : fichier HTML folium (OpenStreetMap / satellite Esri, calques activables, infobulle
  groupe + canaux par cellule). Les tuiles se chargent à l'ouverture du HTML : Internet requis, `pip install folium`.
- **Hors ligne** : figure matplotlib en longitude/latitude (coordonnées GPS fictives ou réelles), PNG.
- **Exports** (dossier `outputs/`) : `carte_clusters_N<N>_<k>clusters.png / .html / .geojson / _gps.csv`
  (le GeoJSON s'ouvre dans QGIS, geojson.io, Google My Maps). `python main.py report` les génère pour chaque motif.