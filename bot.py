"""
Bot Vinted -> Discord
Surveille des recherches Vinted et poste les nouvelles annonces pas chères
dans un salon Discord (via webhook). Repère les "bonnes affaires" :
annonces nettement moins chères que le prix médian de la recherche.
"""
import json
import os
import statistics
import sys
import time
from urllib.parse import urlparse, parse_qs

import requests

import analyse

WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
CONFIG_FILE = "recherches.json"
SEEN_FILE = "seen.json"
MAX_POSTS_PAR_RECHERCHE = 15  # évite d'inonder le salon

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

# Paramètres d'un lien de recherche Vinted -> paramètres de l'API
PARAM_MAP = {
    "catalog[]": "catalog_ids",
    "brand_ids[]": "brand_ids",
    "size_ids[]": "size_ids",
    "status_ids[]": "status_ids",
    "color_ids[]": "color_ids",
    "material_ids[]": "material_ids",
}


def lien_vers_params(lien):
    u = urlparse(lien)
    q = parse_qs(u.query)
    params = {"page": 1, "per_page": 96, "order": "newest_first"}
    for k, v in q.items():
        if k in PARAM_MAP:
            params[PARAM_MAP[k]] = ",".join(v)
        elif k in ("search_text", "price_from", "price_to", "currency"):
            params[k] = v[0]
    domaine = f"{u.scheme or 'https'}://{u.netloc or 'www.vinted.fr'}"
    return domaine, params


class Vinted:
    def __init__(self):
        self.sessions = {}

    def _session(self, domaine, neuve=False):
        if neuve or domaine not in self.sessions:
            s = requests.Session()
            s.headers.update({
                "User-Agent": UA,
                "Accept-Language": "fr-FR,fr;q=0.9",
                "Accept-Encoding": "gzip, deflate",  # pas de brotli (illisible sur iPhone)
            })
            # page d'accueil : récupère les cookies de session
            r0 = s.get(domaine, timeout=20, headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
            print(f"  (accueil Vinted : {r0.status_code}, cookies : {len(s.cookies)})")
            self.sessions[domaine] = s
        return self.sessions[domaine]

    def chercher(self, lien):
        domaine, params = lien_vers_params(lien)
        for essai in range(2):
            try:
                s = self._session(domaine, neuve=essai > 0)
                r = s.get(f"{domaine}/api/v2/catalog/items", params=params, timeout=20,
                          headers={"Accept": "application/json, text/plain, */*"})
            except requests.RequestException as e:
                print(f"  Pas de connexion à Vinted ({type(e).__name__}), essai {essai + 1}")
                time.sleep(3)
                continue
            if r.status_code == 200:
                try:
                    return domaine, r.json().get("items", [])
                except ValueError:
                    debut = r.text[:120].replace("\n", " ")
                    print(f"  Réponse illisible de Vinted (essai {essai + 1}) : {debut!r}")
                    time.sleep(3)
                    continue
            debut = r.text[:100].replace("\n", " ")
            print(f"  Vinted a répondu {r.status_code} (essai {essai + 1}) : {debut!r}")
            time.sleep(3)
        return domaine, None


def prix(item):
    p = item.get("price")
    if isinstance(p, dict):
        p = p.get("amount")
    try:
        return float(p)
    except (TypeError, ValueError):
        return None


def prix_total(item):
    p = item.get("total_item_price")
    if isinstance(p, dict):
        p = p.get("amount")
    try:
        return float(p)
    except (TypeError, ValueError):
        return None


def envoyer_discord(item, domaine, nom_recherche, mediane, bonne_affaire):
    p = prix(item)
    total = prix_total(item)
    url = item.get("url") or f"{domaine}/items/{item['id']}"
    if url.startswith("/"):
        url = domaine + url
    photo = (item.get("photo") or {}).get("url")

    champs = [{"name": "💶 Prix", "value": f"{p:.2f} €", "inline": True}]
    if total and total != p:
        champs.append({"name": "🛡️ Avec protection", "value": f"{total:.2f} €", "inline": True})
    if item.get("size_title"):
        champs.append({"name": "📏 Taille", "value": item["size_title"], "inline": True})
    if item.get("brand_title"):
        champs.append({"name": "🏷️ Marque", "value": item["brand_title"], "inline": True})
    if item.get("status"):
        champs.append({"name": "✨ État", "value": str(item["status"]), "inline": True})
    if mediane:
        reduc = round((1 - p / mediane) * 100)
        champs.append({"name": "📊 Prix moyen", "value": f"{mediane:.2f} € ({reduc:+d} %)".replace("+-", "-"), "inline": True})

    titre = item.get("title", "Annonce")[:240]
    embed = {
        "title": ("🔥 BONNE AFFAIRE — " if bonne_affaire else "") + titre,
        "url": url,
        "color": 0xFF4500 if bonne_affaire else 0x09B1BA,
        "fields": champs,
        "footer": {"text": f"Recherche : {nom_recherche}"},
    }
    if photo:
        embed["image"] = {"url": photo}

    r = requests.post(WEBHOOK, json={"username": "Vinted Bot", "embeds": [embed]}, timeout=20)
    if r.status_code == 429:  # limite Discord : on attend et on réessaie
        time.sleep(float(r.json().get("retry_after", 2)) + 0.5)
        requests.post(WEBHOOK, json={"username": "Vinted Bot", "embeds": [embed]}, timeout=20)
    time.sleep(1)


def main():
    if not WEBHOOK:
        sys.exit("DISCORD_WEBHOOK_URL manquant (à mettre dans les Secrets GitHub).")

    with open(CONFIG_FILE, encoding="utf-8") as f:
        recherches = json.load(f)
    try:
        with open(SEEN_FILE, encoding="utf-8") as f:
            seen = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        seen = {}

    vinted = Vinted()
    suivi = analyse.charger()
    for rech in recherches:
        if not rech.get("active", True):
            continue
        nom = rech["nom"]
        print(f"🔎 {nom}")
        domaine, items = vinted.chercher(rech["lien"])
        if items is None:
            print("  ⚠️ Impossible de lire Vinted pour cette recherche.")
            continue

        analyse.enregistrer(suivi, items, nom, domaine, prix)

        prix_max = rech.get("prix_max")
        reduc_min = rech.get("reduction_min_pourcent", 30)
        que_affaires = rech.get("seulement_bonnes_affaires", False)

        tous_prix = [p for p in (prix(i) for i in items) if p]
        mediane = statistics.median(tous_prix) if len(tous_prix) >= 5 else None

        deja_vus = set(seen.get(nom, []))
        premier_passage = nom not in seen
        nouveaux = [i for i in items if i.get("id") not in deja_vus]

        postes = 0
        for item in nouveaux:
            p = prix(item)
            if p is None or (prix_max is not None and p > prix_max):
                continue
            bonne = bool(mediane and p <= mediane * (1 - reduc_min / 100))
            if que_affaires and not bonne:
                continue
            if premier_passage:
                continue  # 1er lancement : on mémorise sans spammer
            if postes >= MAX_POSTS_PAR_RECHERCHE:
                break
            envoyer_discord(item, domaine, nom, mediane, bonne)
            postes += 1

        ids = [i["id"] for i in items if "id" in i]
        seen[nom] = (ids + [x for x in seen.get(nom, []) if x not in ids])[:500]
        print(f"  {len(items)} annonces lues, {postes} envoyées sur Discord"
              + (" (1er passage : mémorisation)" if premier_passage else ""))
        time.sleep(2)

    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(seen, f)

    # Analyse : vérifie les ventes, puis rapport à l'heure prévue
    analyse.verifier(suivi, vinted._session)
    analyse.nettoyer(suivi)
    if analyse.doit_envoyer(suivi) or os.environ.get("FORCER_RAPPORT") == "true":
        analyse.envoyer_rapport(suivi, WEBHOOK)
    analyse.sauver(suivi)


if __name__ == "__main__":
    main()
