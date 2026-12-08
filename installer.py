"""Installe (ou met à jour) le bot Vinted sur iPhone (a-Shell) puis le lance."""
import json
import os
import time
import urllib.request

DEPOT = "leloupnathan1-alt/vinted-bot"
FICHIERS = ["bot.py", "analyse.py", "lancer.py", "serveur_discord.py"]

# On prend toujours la toute dernière version (sans cache)
try:
    with urllib.request.urlopen(f"https://api.github.com/repos/{DEPOT}/commits/main", timeout=20) as r:
        version = json.load(r)["sha"]
except Exception:
    version = "main"
BASE = f"https://raw.githubusercontent.com/{DEPOT}/{version}/"

dossier = os.path.join(os.path.expanduser("~"), "Documents", "vinted-bot")
os.makedirs(dossier, exist_ok=True)
os.chdir(dossier)

for nom in FICHIERS + ([] if os.path.exists("recherches.json") else ["recherches.json"]):
    print("⬇️  " + nom)
    urllib.request.urlretrieve(f"{BASE}{nom}?t={int(time.time())}", nom)

print(f"\n✅ Installé (version {version[:7]}) dans Documents/vinted-bot\n")
exec(open("lancer.py", encoding="utf-8").read(), {"__file__": os.path.abspath("lancer.py"), "__name__": "__main__"})
