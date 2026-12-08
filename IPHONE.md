# Faire tourner le bot sur ton iPhone (gratuit)

Vinted bloque les serveurs, mais pas ta connexion à toi. Le bot tourne donc dans l'app **a-Shell**, sur ton téléphone.

## Installation (une seule fois, ~10 min)
1. Installe **a-Shell** (gratuite) depuis l'App Store.
2. Télécharge **vinted-bot-iphone.zip** depuis la conversation avec Claude → **Enregistrer dans Fichiers** → choisis **Sur mon iPhone → a-Shell**.
3. Ouvre a-Shell et tape ces lignes une par une (Entrée après chaque) :
   ```
   unzip vinted-bot-iphone.zip
   cd vinted-bot
   pip install requests
   ```
4. Dans Discord, copie l'URL de ton webhook. Dans a-Shell, tape `echo "` puis colle l'URL, puis tape `" > webhook.txt` et Entrée. Exemple :
   ```
   echo "https://discord.com/api/webhooks/…" > webhook.txt
   ```

## Lancer le bot
Dans a-Shell :
```
cd vinted-bot
python3 lancer.py
```
- Le 1er passage mémorise les annonces existantes sans rien poster.
- Ensuite, toutes les 5 minutes, les nouvelles annonces arrivent sur Discord.
- **Laisse a-Shell ouvert, écran allumé, téléphone en charge.** Réglages → Luminosité et affichage → Verrouillage auto → Jamais (pendant que le bot tourne). Si tu changes d'app, le bot se met en pause.
- Pour arrêter : bouton **Ctrl** puis **C** dans a-Shell.

## Recevoir le rapport d'analyse
Il part tout seul à 20 h si le bot tourne. Pour l'avoir tout de suite :
```
python3 lancer.py --rapport
```

## Changer tes recherches
Ouvre l'app Fichiers → a-Shell → vinted-bot → `recherches.json` (ou demande à Claude de te le préparer).
