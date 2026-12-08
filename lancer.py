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

MINUTES_ENTRE_PASSAGES = 2

try:
    import requests  # noqa: F401
except ImportError:
    print("Installation de requests…")
    os.system("pip install requests")

PREFIXES = ("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/")
url = ""
if os.path.exists("webhook.txt"):
    with open("webhook.txt", encoding="utf-8") as f:
        url = f.read().strip().strip('"').strip()
while not url.startswith(PREFIXES):
    url = input("\n👉 Colle l'URL du webhook Discord puis appuie sur Entrée :\n").strip().strip('"').strip()
    if not url.startswith(PREFIXES):
        print("❌ Ce n'est pas une URL de webhook Discord. Réessaie.")
with open("webhook.txt", "w", encoding="utf-8") as f:
    f.write(url)
os.environ["DISCORD_WEBHOOK_URL"] = url

# Fichiers dont le bot a besoin (téléchargés s'ils manquent)
BASE = "https://raw.githubusercontent.com/leloupnathan1-alt/vinted-bot/main/"
for nom in ("serveur_discord.py",):
    if not os.path.exists(nom):
        import urllib.request
        urllib.request.urlretrieve(BASE + nom, nom)

# Compte bot Discord : range les annonces dans tous les salons (facultatif)
if os.path.exists("bot_token.txt"):
    with open("bot_token.txt", encoding="utf-8") as f:
        jeton = f.read().strip()
else:
    jeton = input("\n🤖 Colle le token du bot Discord pour ranger les annonces dans les salons\n"
                  "   (ou appuie juste sur Entrée pour tout envoyer dans un seul salon) :\n").strip()
    with open("bot_token.txt", "w", encoding="utf-8") as f:
        f.write(jeton)
if jeton:
    os.environ["DISCORD_BOT_TOKEN"] = jeton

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
