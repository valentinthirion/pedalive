# PédaLive - Document de conception

Version 1.0 - 12/12/2026

## Contexte

Défi caritatif de l'ASBL des parents de l'école : 5 h de vélo en relais non-stop. L'an passé : 2 vélos d'appartement, file d'attente désordonnée.
Objectifs pour la prochaine édition : plus visuel, plus ludique, mieux organisé (file d'attente prévisible). Projet de bricolage, pas commercial : rester simple.

## 1. Matériel

- 4 vélos d'appartement (dont 1 Domyos EB 120 existant, les autres d'occasion, modèles mixtes acceptés).
- Par vélo : aimant sur la manivelle + capteur à effet Hall (type A3144) sur le cadre, 1 impulsion par tour de pédale. Le capot n'est pas ouvert.
- 1 Raspberry Pi Pico (MicroPython) dans un boîtier près des vélos : 4 entrées GPIO, comptage par interruption, envoi des compteurs au Mac plusieurs fois par seconde via le port série USB.
- Câble 3 fils (alimentation, masse, signal) entre chaque capteur et le boîtier.
- USB passif : environ 5 m maximum, au-delà rallonge USB active.
- Le Mac est serveur et régie, sortie HDMI vers le grand écran.

## 2. Calculs

- Cadence (tr/min) sur une fenêtre glissante de quelques secondes.
- Vitesse virtuelle = cadence × développement fictif (ex. 6 m par tour de pédale, soit environ 22 km/h à 60 tr/min). Facteur réglable par vélo.
- Distance = nombre de tours × développement.
- Niveau de résistance : champ optionnel prévu dans les données, sans capteur pour l'instant (évolution possible : potentiomètre sur la molette + ADS1115).

## 3. Logiciel

### Serveur (Python, sur le Mac)

- FastAPI + uvicorn, SQLite.
- Lecture du port série du Pico, calculs, enregistrement, diffusion en direct par WebSocket vers les pages web.
- Simulateur de vélos intégré pour développer et tester sans matériel.
- Pages web en HTML/JS simple (Canvas pour la piste), sans étape de compilation, utilisées dans Google Chrome.

### Données

- Événement (nom, date, durée, objectif, montant des dons).
- Catégories (enfants, ados, adultes ; tranches d'âge réglables par événement).
- Équipes (mixtes adultes / enfants).
- Participants (nom, catégorie, équipe optionnelle).
- Vélos (numéro, couleur, développement).
- Relais (participant, vélo, début, fin, durée prévue, distance, vitesse max, cadence moyenne, niveau de résistance optionnel, course optionnelle).
- Courses (type, distance cible, début, fin, vainqueur).

### Page régie (Mac)

- Inscription en quelques secondes : nom, catégorie, équipe optionnelle. Saisie faite par l'animateur (pas de bénévole ni de libre-service la première année ; la même page peut être ouverte sur un second appareil en cas de besoin).
- File unique : le suivant est attribué automatiquement au premier vélo libre, modifiable à la main.
- Relais de 5 min par défaut, prolongeable ou arrêtable en un clic.
- Lancement des courses, saisie des dons, création et sélection des événements.

### Page grand écran (Chrome plein écran, sans interaction)

- Bandeau : dons récoltés, temps restant, km cumulés, nombre de relais.
- Centre : piste 2D avec les 4 coureurs.
- Bas : 4 tuiles vélo (nom, vitesse, cadence, distance, compte à rebours du relais).
- Côté : classements en rotation (par catégorie, par équipe, record de vitesse) et « Prochains au départ ».

## 4. Modes de jeu

- Relais continu (par défaut) : la distance s'ajoute au score individuel, à l'équipe et au total de l'événement.
- Course : 2 à 4 coureurs, premier à X mètres. Variante équipes : les membres d'une équipe se relaient jusqu'à la distance cible.
- Équité : classements par catégorie et équipes mixtes. Pas de handicap.

## Hors périmètre (première édition)

Caméras POV et multi-view, inscription en libre-service (QR code), capteur de molette, graphismes 3D, plusieurs Raspberry Pi ou réseau.

## Blocs de travail

1. Mécanique et capteurs (aimants, Hall, câblage, boîtier).
2. Firmware Pico (comptage, protocole série).
3. Serveur : lecture série, simulateur, calculs.
4. Base de données et API (événements, participants, file, relais, courses).
5. Page régie.
6. Page grand écran.
7. Répétition générale avec les 4 vélos.
