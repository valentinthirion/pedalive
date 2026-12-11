# PédaLive - Protocole série Pico → Mac

Version 1.1 - 12/12/2026

Référence pour le firmware du Pico (bloc 2). Le serveur (bloc 3) lit ce format.

## Format

Une ligne ASCII par envoi, terminée par `\n`, toutes les 100 ms :

```
t_ms,c1,c2,c3,c4
```

- `t_ms` : millisecondes depuis le démarrage du Pico (`time.ticks_ms()`), entier ≥ 0.
- `c1..c4` : nombre **cumulé** d'impulsions de chaque vélo depuis le démarrage, entier ≥ 0. Une impulsion = un tour de pédale.

Exemple : `15300,42,0,57,61`

## Règles

- Compteurs cumulés plutôt que deltas : une ligne perdue ne fait perdre aucun tour.
- Toute ligne qui ne respecte pas ce format (bannière MicroPython, ligne tronquée, ligne vide) est ignorée par le serveur. Le firmware peut donc afficher des messages de démarrage sans gêner.
- Si `t_ms` diminue, le Pico a redémarré : on repart des nouvelles valeurs sans perdre la distance déjà acquise.
- Si un compteur diminue alors que `t_ms` augmente, la ligne est corrompue : elle est ignorée.
- Côté serveur, la première ligne lue après l'ouverture du port et toute ligne sans `\n` final sont ignorées (lignes coupées).
- Le niveau de résistance n'est pas transmis (pas de capteur pour l'instant).
