"""Installe (ou met à jour) le bot Vinted sur iPhone (a-Shell) puis le lance."""
import os
import urllib.request

BASE = "https://raw.githubusercontent.com/leloupnathan1-alt/vinted-bot/main/"
FICHIERS = ["bot.py", "analyse.py", "lancer.py"]

dossier = os.path.join(os.path.expanduser("~"), "Documents", "vinted-bot")
os.makedirs(dossier, exist_ok=True)
os.chdir(dossier)

for nom in FICHIERS + ([] if os.path.exists("recherches.json") else ["recherches.json"]):
    print("⬇️  " + nom)
    urllib.request.urlretrieve(BASE + nom, nom)

print("\n✅ Installé dans Documents/vinted-bot\n")
exec(open("lancer.py", encoding="utf-8").read(), {"__file__": os.path.abspath("lancer.py"), "__name__": "__main__"})
