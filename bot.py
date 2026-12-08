"""
Bot Vinted -> Discord
Surveille des recherches Vinted et poste les nouvelles annonces pas chères
dans un salon Discord (via webhook). Repère les "bonnes affaires" :
annonces nettement moins chères que le prix médian de la recherche.
"""
import json
import re
import os
import statistics
import sys
import time
from urllib.parse import urlparse, parse_qs

import requests

try:  # journal écrit au fil de l'eau (utile sur le serveur)
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

import analyse
import serveur_discord

WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
# Webhook d'un salon Forum : le bot y crée un fil par marque (facultatif)
WEBHOOK_MARQUES = os.environ.get("DISCORD_WEBHOOK_MARQUES", "").strip()
FILS_FILE = "fils.json"
FIL_AFFAIRES = "🔥 Bonnes affaires"
# Compte bot Discord : le bot organise alors le serveur tout seul (facultatif)
BOT_TOKEN = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
CONFIG_FILE = "recherches.json"
SEEN_FILE = "seen.json"
MAX_POSTS_PAR_RECHERCHE = 40  # évite d'inonder le salon

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

# Paramètres d'un lien de recherche Vinted -> paramètres de la nouvelle API (sept. 2026)
PARAM_MAP = {
    "catalog[]": "attribute_ids[catalog]",
    "brand_ids[]": "attribute_ids[brand]",
    "size_ids[]": "attribute_ids[size]",
    "status_ids[]": "attribute_ids[status]",
    "color_ids[]": "attribute_ids[color]",
    "material_ids[]": "attribute_ids[material]",
}


def lien_vers_params(lien):
    u = urlparse(lien)
    q = parse_qs(u.query)
    params = {"page": 1, "per_page": 96, "order": "newest_first"}
    for k, v in q.items():
        if k in PARAM_MAP:
            params[PARAM_MAP[k]] = ",".join(v)
        elif k in ("search_text", "price_from", "price_to", "currency", "order"):
            params[k] = v[0]
    # la nouvelle API refuse les filtres vides
    params = {k: v for k, v in params.items() if v not in ("", None)}
    domaine = f"{u.scheme or 'https'}://{u.netloc or 'www.vinted.fr'}"
    return domaine, params


def hote_api(domaine):
    """https://www.vinted.fr -> https://api.vinted.fr"""
    hote = urlparse(domaine).netloc
    if hote.startswith("www."):
        hote = hote[4:]
    return f"https://api.{hote}"


def normaliser(item, domaine):
    """Remet les champs de la nouvelle API dans la forme utilisée par le bot."""
    titre = item.get("title") or ""
    box = item.get("item_box") or {}
    l1, l2 = box.get("first_line"), box.get("second_line") or ""
    if not item.get("brand_title") and l1 and l1 != titre:
        item["brand_title"] = l1
    if " · " in l2:
        taille, _, etat = l2.partition(" · ")
        item.setdefault("size_title", taille)
        item.setdefault("status", etat)
    elif l2 and not item.get("status"):
        item["status"] = l2
    url = item.get("url") or ""
    if url.startswith("/"):
        item["url"] = domaine + url
    return item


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
        url_api = f"{hote_api(domaine)}/svc-catalogue/items"
        for essai in range(3):
            try:
                s = self._session(domaine, neuve=essai > 0)
                jeton = s.cookies.get("access_token_web")
                entetes = {
                    "Accept": "application/json",
                    "Referer": domaine + "/",
                    "Origin": domaine,
                }
                if jeton:
                    entetes["Authorization"] = f"Bearer {jeton}"
                if s.cookies.get("anon_id"):
                    entetes["x-anon-id"] = s.cookies.get("anon_id")
                r = s.get(url_api, params=params, timeout=20, headers=entetes)
            except requests.RequestException as e:
                print(f"  Pas de connexion à Vinted ({type(e).__name__}), essai {essai + 1}")
                time.sleep(3)
                continue
            if r.status_code == 200:
                try:
                    data = r.json()
                    items = data.get("items", [])
                    if not items:
                        print(f"  (réponse vide : {r.text[:160]!r})")
                    return domaine, [normaliser(i, domaine) for i in items]
                except ValueError:
                    pass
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


def devise(item):
    p = item.get("price")
    return (p.get("currency_code") if isinstance(p, dict) else None) or "EUR"


def prix_total(item):
    p = item.get("total_item_price")
    if isinstance(p, dict):
        p = p.get("amount")
    try:
        return float(p)
    except (TypeError, ValueError):
        return None


SYMBOLES = {"EUR": "€", "USD": "$", "GBP": "£", "PLN": "zł", "CZK": "Kč", "SEK": "kr", "DKK": "kr"}


def _eur_fr(x, cur="EUR"):
    return f"{x:,.2f} {SYMBOLES.get(cur, cur)}".replace(",", " ").replace(".", ",", 1)


def prix_ttc(item, p):
    """Prix avec la protection acheteur (0,70 € + 5 %), ou celui donné par Vinted."""
    total = prix_total(item)
    if total and total > p:
        return total
    return round(p + 0.70 + p * 0.05, 2)


LOURD = ("doudoune", "manteau", "parka", "veste", "blouson", "sweat", "hoodie", "pull", "polaire", "jacket")
BOOTS = ("ugg", "boots", "bottes", "dr martens", "doc martens", "timberland")


def frais_port_estimes(item, categorie=None):
    """Estimation du port en point relais (Mondial Relay / Vinted Go) selon le type d'article."""
    t = (item.get("title") or "").lower() + " " + str(item.get("brand_title") or "").lower()
    if categorie == "chaussures" or any(m in t for m in BOOTS):
        return 6.90, "colis lourd (boots)"
    if categorie in ("sneakers", "outdoor") or any(m in t for m in LOURD):
        return 5.50, "colis moyen"
    return 3.50, "petit colis"


# ---------- Filtre qualité ----------
MOTS_FAUX = ("réplique", "replique", "replica", "inspiré", "inspire", "inspired", "copie", "fake",
             "dupe", "imitation", "contrefa", "style ", "type ", "façon ", "facon ")
MOTS_ENFANT = ("enfant", "bébé", "bebe", "kids", "kid ", "junior", "fille", "garçon", "garcon",
               "baby", "naissance", "youth", " gs", "(gs)", "toddler")
MOTS_ABIME = ("trou", "troué", "tache", "taché", "abîmé", "abime", "déchiré", "dechire",
              "défaut", "defaut", "pour pièces", "hs ", "cassé", "casse")
RE_TAILLE_ENFANT = re.compile(r"\b(\d{1,2}\s?(ans|mois|m)|\d{1,2}t|\d{2,3}\s?cm)\b", re.I)
MARGE_MIN = 5.0  # en euros, si on connaît le prix moyen


def _norm(t):
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalnum() or c == " " else " " for c in t).replace(" s ", "s ").split()).replace("levi s", "levis").replace("arc teryx", "arcteryx")


def bonne_marque(item, marques):
    """La marque officielle de l'annonce doit correspondre à celle recherchée."""
    if not marques:
        return True
    m = _norm(item.get("brand_title"))
    return bool(m) and any(_norm(x) in m for x in marques)


def refuser(item, total, mediane, bonne, marques=None):
    """Renvoie la raison du refus, ou None si l'annonce est intéressante."""
    if not bonne_marque(item, marques):
        return "autre marque"
    titre = " " + (item.get("title") or "").lower() + " "
    taille = str(item.get("size_title") or "").lower()
    etat = str(item.get("status") or "").lower()
    if any(m in titre for m in MOTS_FAUX):
        return "faux possible"
    if any(m in titre for m in MOTS_ENFANT) or RE_TAILLE_ENFANT.search(taille) or "ans" in taille:
        return "enfant"
    if "satisfaisant" in etat or any(m in titre for m in MOTS_ABIME):
        return "abîmé"
    if mediane and not bonne and (mediane - total) < MARGE_MIN:
        return "marge faible"
    return None


TAILLES_GRANDES = {"L", "XL", "XXL", "XXXL", "2XL", "3XL"}
DELAIS = {}  # délai médian de revente (h) par recherche, rempli au début de chaque passage


def note_sur_10(item, p, total, mediane, nom_recherche):
    """Note l'intérêt de l'annonce pour l'achat-revente."""
    n = 0
    if mediane:
        reduc = (1 - p / mediane) * 100
        n += 4 if reduc >= 50 else 3 if reduc >= 30 else 2 if reduc >= 15 else 1 if reduc > 0 else 0
        marge = mediane - total
        n += 3 if marge >= 30 else 2 if marge >= 15 else 1 if marge >= 5 else 0
    etat = str(item.get("status") or "").lower()
    n += 2 if "avec étiquette" in etat else 1 if ("sans étiquette" in etat or "très bon" in etat) else 0
    if str(item.get("size_title") or "").strip().upper() in TAILLES_GRANDES:
        n += 1
    d = DELAIS.get(nom_recherche)
    if d is not None and d <= 48:
        n += 1
    return min(10, n)


def _duree_h(h):
    return f"{round(h)} h" if h < 48 else f"{round(h / 24)} jours"


def _photos(item):
    urls = []
    for ph in [item.get("photo")] + list(item.get("photos") or []):
        u = (ph or {}).get("url") or (ph or {}).get("full_size_url")
        if u and u not in urls:
            urls.append(u)
    return urls[:4]


def _poster(payload, webhook=None, thread_id=None, thread_name=None):
    """Envoie sur Discord (boutons si possible). Renvoie le message créé, ou None."""
    webhook = webhook or WEBHOOK
    for avec_boutons in (True, False):
        data = dict(payload)
        params = {"wait": "true"}
        if avec_boutons:
            params["with_components"] = "true"
        else:
            data.pop("components", None)
        if thread_id:
            params["thread_id"] = thread_id
        if thread_name:
            data["thread_name"] = thread_name[:100]
        r = None
        for _ in range(3):
            r = requests.post(webhook, params=params, json=data, timeout=20)
            if r.status_code == 429:
                time.sleep(float(r.json().get("retry_after", 2)) + 0.5)
                continue
            break
        if r.status_code < 300:
            try:
                return r.json()
            except ValueError:
                return {}
        if r.status_code == 400 and avec_boutons:
            continue  # on réessaie sans les boutons
        print(f"  Discord a répondu {r.status_code} : {r.text[:120]!r}")
        return None
    return None


def poster_dans_fil(payload, fils, nom_fil):
    """Poste dans le fil du salon Forum (le crée au premier message)."""
    if not WEBHOOK_MARQUES:
        return
    fid = fils.get(nom_fil)
    if fid:
        msg = _poster(payload, WEBHOOK_MARQUES, thread_id=fid)
        if msg is not None:
            return
        fils.pop(nom_fil, None)  # fil supprimé : on le recrée
    msg = _poster(payload, WEBHOOK_MARQUES, thread_name=nom_fil)
    if msg and msg.get("channel_id"):
        fils[nom_fil] = msg["channel_id"]


def envoyer_discord(item, domaine, nom_recherche, mediane, bonne_affaire, fils=None,
                    serveur=None, categorie=None, page=None):
    p = prix(item)
    url = item.get("url") or f"{domaine}/items/{item['id']}"
    if url.startswith("/"):
        url = domaine + url
    vendeur = item.get("user") or {}
    ts = int(item.get("_vu") or time.time())

    champs = [
        {"name": "⏳ Publié", "value": f"<t:{ts}:R>", "inline": False},
        {"name": "🏷️ Marque", "value": item.get("brand_title") or "—", "inline": False},
        {"name": "📏 Taille", "value": item.get("size_title") or "—", "inline": False},
        {"name": "💎 État", "value": str(item.get("status") or "—"), "inline": False},
        {"name": "💰 Prix", "value": f"{_eur_fr(p)} | ≈ {_eur_fr(prix_ttc(item, p))} (TTC)", "inline": False},
    ]
    port, type_colis = frais_port_estimes(item, categorie)
    total = round(prix_ttc(item, p) + port, 2)
    champs.append({"name": "📦 Livraison estimée", "value": f"≈ {_eur_fr(port)} ({type_colis}, point relais)", "inline": False})
    champs.append({"name": "🧾 Total à payer estimé", "value": f"**≈ {_eur_fr(total)}**", "inline": False})
    note = note_sur_10(item, p, total, mediane, nom_recherche)
    champs.insert(0, {"name": "⭐ Note", "value": f"**{note}/10** " + "★" * (note // 2) + "☆" * (5 - note // 2), "inline": False})
    if DELAIS.get(nom_recherche) is not None:
        champs.append({"name": "⏱️ Se revend en moyenne en", "value": _duree_h(DELAIS[nom_recherche]), "inline": False})
    if mediane:
        reduc = round((1 - p / mediane) * 100)
        if reduc > 0:
            champs.append({"name": "📊 Prix moyen de la recherche",
                           "value": f"{_eur_fr(mediane)} → **-{reduc} %**", "inline": False})
        marge = round(mediane - total, 2)
        champs.append({"name": "📈 Marge si revendu au prix moyen",
                       "value": (f"**+{_eur_fr(marge)}** ✅" if marge >= 5 else
                                 f"{'+' if marge >= 0 else ''}{_eur_fr(marge)} ⚠️ faible"),
                       "inline": False})

    titre = (item.get("title") or "Annonce")[:240]
    embed = {
        "title": ("🔥 " if bonne_affaire else "") + titre,
        "url": url,
        "color": 0xFF4500 if bonne_affaire else 0x1ABC9C,
        "fields": champs,
        "footer": {"text": f"Bot Vinted | {nom_recherche}"},
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    if vendeur.get("login"):
        embed["author"] = {"name": f"👤 {vendeur['login']}",
                           "url": vendeur.get("profile_url") or url}
        if (vendeur.get("photo") or {}).get("url"):
            embed["author"]["icon_url"] = vendeur["photo"]["url"]
    photos = _photos(item)
    embeds = [embed]
    if photos:
        embed["image"] = {"url": photos[0]}
        # Discord regroupe en galerie les embeds qui ont le même lien
        embeds += [{"url": url, "image": {"url": u}} for u in photos[1:]]

    payload = {
        "username": "Bot Vinted",
        "embeds": embeds,
        "components": [{
            "type": 1,
            "components": [
                {"type": 2, "style": 5, "label": "💳 Payer",
                 "url": f"{domaine}/transaction/buy/new?source_screen=item&transaction%5Bitem_id%5D={item['id']}"},
                {"type": 2, "style": 5, "label": "👀 Voir l'annonce", "url": url},
            ] + ([{"type": 2, "style": 5, "label": "👤 Vendeur", "url": vendeur["profile_url"]}]
                 if (vendeur.get("profile_url") or "").startswith("http") else []),
        }],
    }
    if serveur is not None:
        payload.pop("username", None)
        if mediane and p < mediane:
            serveur_discord.noter_top(serveur.etat, item, round((1 - p / mediane) * 100), p, nom_recherche)
        for cle in serveur_discord.router(item, bonne_affaire, p, categorie, nom_recherche):
            serveur.poster(cle, payload)
        if note >= 8:
            serveur.poster("pepites", dict(payload, content=f"@everyone ⭐ Pépite {note}/10 !",
                                           allowed_mentions={"parse": ["everyone"]}))
        if not serveur.poster("page:" + (page or nom_recherche), payload):
            serveur.poster_marque(nom_recherche, payload)  # secours : fil du forum
        time.sleep(0.3)
        return
    _poster(payload)  # salon « toutes les annonces »
    if fils is not None:
        poster_dans_fil(payload, fils, nom_recherche)
        if bonne_affaire:
            poster_dans_fil(payload, fils, FIL_AFFAIRES)
    time.sleep(0.5)


def main():
    if not WEBHOOK and not BOT_TOKEN:
        sys.exit("DISCORD_WEBHOOK_URL ou DISCORD_BOT_TOKEN manquant (à mettre dans les Secrets GitHub).")

    with open(CONFIG_FILE, encoding="utf-8") as f:
        recherches = json.load(f)
    try:
        with open(SEEN_FILE, encoding="utf-8") as f:
            seen = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        seen = {}

    try:
        with open(FILS_FILE, encoding="utf-8") as f:
            fils = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        fils = {}

    serveur = None
    if BOT_TOKEN:
        try:
            serveur = serveur_discord.ServeurDiscord(BOT_TOKEN, fils.setdefault("_serveur", {}))
            serveur.installer(pages=[r.get("page") or r["nom"] for r in recherches if r.get("active", True)])
        except Exception as e:
            print(f"⚠️ Organisation du serveur Discord impossible : {e}")
            serveur = None
            if not WEBHOOK:
                sys.exit(1)

    vinted = Vinted()
    suivi = analyse.charger()
    DELAIS.clear()
    DELAIS.update(analyse.delais_par_recherche(suivi))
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
        for i in nouveaux:
            i["_vu"] = time.time()

        postes = 0
        refus = {}
        for item in nouveaux:
            p = prix(item)
            if p is None or (prix_max is not None and p > prix_max):
                continue
            if devise(item) != "EUR":
                continue  # annonce à l'étranger, souvent impossible à acheter depuis la France
            bonne = bool(mediane and p <= mediane * (1 - reduc_min / 100))
            if que_affaires and not bonne:
                continue
            total = prix_ttc(item, p) + frais_port_estimes(item, rech.get("categorie"))[0]
            raison = refuser(item, total, mediane, bonne, rech.get("marque"))
            if raison:
                refus[raison] = refus.get(raison, 0) + 1
                continue
            if premier_passage:
                continue  # 1er lancement : on mémorise sans spammer
            if postes >= MAX_POSTS_PAR_RECHERCHE:
                break
            envoyer_discord(item, domaine, nom, mediane, bonne, fils,
                            serveur=serveur, categorie=rech.get("categorie"), page=rech.get("page"))
            postes += 1

        ids = [i["id"] for i in items if "id" in i]
        seen[nom] = (ids + [x for x in seen.get(nom, []) if x not in ids])[:500]
        if refus:
            print("  écartées : " + ", ".join(f"{n} {r}" for r, n in refus.items()))
        print(f"  {len(items)} annonces lues, {postes} envoyées sur Discord"
              + (" (1er passage : mémorisation)" if premier_passage else ""))
        time.sleep(1)

    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(seen, f)
    with open(FILS_FILE, "w", encoding="utf-8") as f:
        json.dump(fils, f, ensure_ascii=False)

    if serveur is not None:
        try:
            serveur_discord.nettoyer(serveur)
        except Exception as e:
            print(f"(nettoyage impossible : {e})")

    # Analyse : vérifie les ventes, puis rapport à l'heure prévue
    analyse.verifier(suivi, vinted._session)
    analyse.nettoyer(suivi)
    if analyse.doit_envoyer(suivi) or os.environ.get("FORCER_RAPPORT") == "true":
        if serveur is not None:
            serveur_discord.poster_top(serveur)
        analyse.envoyer_rapport(suivi, WEBHOOK, serveur)
    analyse.sauver(suivi)


if __name__ == "__main__":
    main()
