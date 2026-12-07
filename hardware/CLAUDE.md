# Banc matériel (phase 2)
Rôles : pia 192.168.32.117 = Pi 1 station sol, Pluto B (RX, série …e9).
        pib 192.168.32.87 = Pi 2 satellite, Pluto A (TX, série …ee09).
        PC = attaquant et pilotage. Pi 4, aarch64, 1,8 Go RAM : rester < 1,5 Go.
Pluto : toujours usb:, jamais pluto.local (les deux ont 192.168.2.1).
Code du banc : bench/ (existant). Tests : tests/. Gelés : data/raw, detect/, trust/, models/, eval/,
attacks/, config.yaml (racine). keys/ : ne jamais lire ni copier la clé privée.
SÉCURITÉ (jamais contourner) :
1. Aucune antenne sur un port TX. Câbles coaxiaux seulement. Pas d'attaque rayonnée.
2. Deux modes d'émission, jamais d'autre :
   a) atténuateurs fixes >= 30 dB par chemin (préféré), gain TX <= -40 dB au premier essai ;
   b) "software_limited" (décision du 7 déc., sans atténuateur) : gain TX plafonné à -40 dB en dur,
      option explicite --no-attenuator-ack, gain relu et vérifié avant d'émettre, remis à -89,75 dB à la fin.
3. Le code refuse d'émettre sans no_antenna: true, le mode déclaré honnêtement dans la config du banc
   (jamais de faux atténuateurs) et l'option explicite --transmit.
4. Chaque séance : une ligne dans out/bench/sessions.jsonl (automatique) + note dans docs/PROGRESS.md.
Niveau RX attendu < -20 dBm (limite absolue du récepteur : +2,5 dBm).
Aucun réentraînement ni changement de seuil sur des données du banc.
Tests : pytest -q tests. Démo : make demo. Ne jamais lancer d'émission : je lance les commandes TX moi-même.
