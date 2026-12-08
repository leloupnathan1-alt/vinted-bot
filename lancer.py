"""
Lance le bot en boucle sur iPhone (app a-Shell) ou sur un Mac.
Le lien du webhook Discord est lu dans le fichier webhook.txt (à côté de ce fichier).
Laisse l'app ouverte, écran allumé : le bot passe toutes les 5 minutes.
"""
import os
import sys
import time
import traceback

DOSSIER = os.path.dirname(os.path.abspath(__file__))
os.chdir(DOSSIER)
sys.path.insert(0, DOSSIER)

MINUTES_ENTRE_PASSAGES = 5

try:
    with open("webhook.txt", encoding="utf-8") as f:
        os.environ["DISCORD_WEBHOOK_URL"] = f.read().strip()
except FileNotFoundError:
    sys.exit("Il manque le fichier webhook.txt (voir le guide).")

if not os.environ["DISCORD_WEBHOOK_URL"].startswith("https://discord.com/api/webhooks/"):
    sys.exit("webhook.txt ne contient pas un lien de webhook Discord valide.")

import bot  # noqa: E402

if "--rapport" in sys.argv:
    os.environ["FORCER_RAPPORT"] = "true"

print("✅ Bot Vinted lancé. Laisse l'app ouverte (Ctrl+C pour arrêter).")
while True:
    debut = time.time()
    print(time.strftime("\n⏱️ %H:%M"))
    try:
        bot.main()
    except Exception:
        traceback.print_exc()
    os.environ.pop("FORCER_RAPPORT", None)
    if "--une-fois" in sys.argv:
        break
    time.sleep(max(30, MINUTES_ENTRE_PASSAGES * 60 - (time.time() - debut)))
