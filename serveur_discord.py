"""
Organise le serveur Discord tout seul grâce à un compte bot (DISCORD_BOT_TOKEN) :
crée les catégories et les salons s'ils n'existent pas, puis range chaque annonce
dans les bons salons.
"""
import time

import requests

API = "https://discord.com/api/v10"

# Structure du serveur : (catégorie, [(clé, nom du salon, sujet)])
STRUCTURE = [
    ("📌 INFOS", [
        ("bienvenue", "📌-comment-ça-marche", "Comment utiliser le bot Vinted"),
        ("rapport", "📊-rapport-du-soir", "Chaque soir à 20 h : ce qui se vend le mieux"),
        ("guide", "📚-guide-achat-revente", "Les règles pour acheter malin et revendre avec marge"),
        ("authenticite", "🛡️-vérifier-l-authenticité", "Les réflexes pour éviter les contrefaçons"),
    ]),
    ("🛍️ ANNONCES", [
        ("toutes", "🚨-toutes-les-annonces", "Toutes les nouvelles annonces repérées"),
        ("pepites", "⭐-pépites-8-sur-10", "Uniquement les annonces notées 8/10 ou plus, avec notification"),
        ("affaires", "🔥-bonnes-affaires", "Au moins 30 % moins cher que le prix moyen"),
        ("petits", "💸-moins-de-10-euros", "Les annonces à 10 € ou moins"),
        ("neuf", "🏷️-neuf-avec-étiquette", "Articles neufs avec étiquette : faciles à revendre"),
        ("luxe", "💎-luxe", "Moncler, Canada Goose, Stone Island, Burberry, Arc'teryx…"),
        ("taillesl", "📏-tailles-l-xl", "Tailles L, XL, XXL : celles qui se revendent le plus vite"),
        ("top", "🏆-top-du-jour", "Chaque soir : les 10 meilleures affaires repérées dans la journée"),
    ]),
    ("👕 PAR CATÉGORIE", [
        ("cat:sneakers", "👟-sneakers", "Nike, Jordan, Adidas, New Balance, Asics, Salomon…"),
        ("cat:streetwear", "🧢-streetwear", "Carhartt, Stüssy, Nike Tech, Stone Island…"),
        ("cat:outdoor", "🏔️-doudounes-et-outdoor", "The North Face, Arc'teryx, Patagonia, Moncler…"),
        ("cat:classique", "👔-classique-premium", "Ralph Lauren, Lacoste, Tommy, Levi's, Burberry…"),
        ("cat:femme", "👗-femme-premium", "Sézane, Maje, Sandro…"),
        ("cat:chaussures", "🥾-boots-et-confort", "Dr. Martens, UGG…"),
    ]),
]
STRUCTURE.append(("🧾 MON BUSINESS", [
    ("achats", "📝-mes-achats", "Note ici ce que tu achètes : prix d'achat, date, état"),
    ("ventes", "💶-mes-ventes", "Note ici tes reventes : prix de vente, délai, marge"),
    ("discussion", "💬-discussion", "Pour discuter, poser des questions, partager des trouvailles"),
]))
CATEGORIE_MARQUES = "🏷️ PAR MARQUE"
CATEGORIE_PAGES = "🏷️ PAGES MARQUES"


def nom_page(page):
    import unicodedata
    t = unicodedata.normalize("NFKD", page).encode("ascii", "ignore").decode().lower()
    return "🏷️-" + "-".join("".join(c if c.isalnum() else " " for c in t).split())
MARQUES_LUXE = {"Moncler", "Canada Goose", "Stone Island", "Burberry", "Arc'teryx"}
TAILLES_L = {"L", "XL", "XXL", "XXXL", "3XL", "2XL"}
FORUM_MARQUES = "marques"

BIENVENUE = """**👋 Bienvenue ! Voici comment utiliser le bot Vinted**

Le bot surveille Vinted en continu et poste ici les nouvelles annonces sous ton prix maximum.

**🛍️ Annonces**
• 🚨 **toutes-les-annonces** : tout ce que le bot repère
• 🔥 **bonnes-affaires** : au moins 30 % sous le prix moyen de la recherche, à regarder en premier
• 💸 **moins-de-10-euros** : les petits prix, idéals pour la revente
• 🏷️ **neuf-avec-étiquette** : les articles les plus faciles à revendre

**👕 Par catégorie** et **🏷️ par marque** (un fil par marque dans le forum)

**⚡ Pour acheter** : appuie sur « Acheter sur Vinted ». Dans Discord, règle le navigateur sur Safari pour ouvrir directement l'app Vinted.

**📊 Chaque soir à 20 h** : le rapport des marques qui se vendent le plus vite et des marges possibles.

**💡 Règle d'or de l'achat-revente** : n'achète que si le prix d'achat fait moins de 30 à 45 % du prix de revente habituel, frais d'envoi compris."""

GUIDE = """**📚 Guide express de l'achat-revente sur Vinted**

**1. Calcule ta marge AVANT d'acheter**
• Prix payé = prix de l'annonce + protection acheteur (environ 0,70 € + 5 %) + livraison
• Marge = prix de revente réaliste − prix payé
• ✅ Bon achat : tu paies moins de 30 à 45 % du prix de revente habituel

**2. Le prix de revente réaliste**
• Regarde les annonces **vendues** de la même marque et du même modèle, pas celles en ligne
• Le 📊 rapport du soir te donne les prix médians et les délais de vente

**3. Ce qui part vite**
• Tailles L/XL, logos visibles, couleurs neutres, état « neuf » ou « très bon état »
• Saison : doudounes et pulls de septembre à février, t-shirts et shorts au printemps

**4. Revendre plus cher**
• Photos à la lumière du jour, sur fond neutre, article repassé
• Titre : marque + modèle + taille + couleur ; description avec mesures
• Republie ou baisse un peu le prix si rien ne bouge au bout de 10 jours

**5. Les pièges**
• Prix trop beau sur une marque de luxe → vérifie l'authenticité (salon 🛡️)
• Vendeur sans évaluations + prix cassé → prudence
• Paie toujours via Vinted, jamais en dehors"""

AUTHENTICITE = """**🛡️ Vérifier l'authenticité avant d'acheter**

**Réflexes généraux**
• Demande des photos de l'étiquette intérieure, de l'étiquette de composition et des coutures
• Coutures droites et régulières, logos nets, pas de fautes d'orthographe sur les étiquettes
• Compare avec une photo officielle du même modèle
• Un prix 70 % sous le marché sur du luxe, c'est presque toujours un faux

**Sneakers (Nike, Jordan, Adidas, New Balance)**
• L'étiquette dans la chaussure porte une référence (ex. Nike : style code) : tape-la sur Google, elle doit correspondre au modèle et au coloris
• Boîte d'origine avec la même étiquette = bon signe

**Doudounes (Moncler, Canada Goose, The North Face)**
• Moncler et Canada Goose ont une étiquette d'authenticité (QR code / hologramme) : demande-la en photo
• Le duvet doit être gonflant et réparti, pas de plumes qui sortent partout

**Polos et pulls (Ralph Lauren, Lacoste)**
• Logo brodé fin et détaillé, pas un pâté de fils
• Boutons gravés au nom de la marque

En cas de doute : pose la question au vendeur, ou passe ton tour. Une bonne affaire ratée vaut mieux qu'un faux sur les bras."""

MESSAGES_UNIQUES = {"bienvenue": BIENVENUE, "guide": GUIDE, "authenticite": AUTHENTICITE}


class ServeurDiscord:
    def __init__(self, token, etat):
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bot {token}", "User-Agent": "VintedBot (github, 1.0)"})
        self.etat = etat  # dict sauvegardé entre deux passages (ids des salons/fils)
        self.etat.setdefault("salons", {})
        self.etat.setdefault("fils", {})
        self.guild = self.etat.get("guild") or self._trouver_serveur()
        self.etat["guild"] = self.guild

    # ---------- appels à l'API Discord ----------
    def _req(self, methode, chemin, **kw):
        for _ in range(5):
            r = self.s.request(methode, API + chemin, timeout=20, **kw)
            if r.status_code == 429:
                time.sleep(float(r.json().get("retry_after", 1)) + 0.3)
                continue
            return r
        return r

    def _trouver_serveur(self):
        r = self._req("GET", "/users/@me/guilds")
        r.raise_for_status()
        serveurs = r.json()
        if not serveurs:
            raise RuntimeError("Le bot n'a été ajouté à aucun serveur Discord.")
        return serveurs[0]["id"]

    # ---------- création de la structure ----------
    def installer(self, pages=()):
        """Crée ce qui manque (catégories, salons, pages marques, message d'accueil)."""
        r = self._req("GET", f"/guilds/{self.guild}/channels")
        r.raise_for_status()
        existants = r.json()
        par_nom = {(c.get("parent_id"), c["name"]): c["id"] for c in existants}
        categories = {c["name"]: c["id"] for c in existants if c["type"] == 4}
        ids_existants = {c["id"] for c in existants}

        # on oublie les salons supprimés à la main
        for cle, cid in list(self.etat["salons"].items()):
            if cid not in ids_existants:
                del self.etat["salons"][cle]

        def categorie(nom):
            if nom not in categories:
                r = self._req("POST", f"/guilds/{self.guild}/channels", json={"name": nom, "type": 4})
                r.raise_for_status()
                categories[nom] = r.json()["id"]
            return categories[nom]

        for nom_cat, salons in STRUCTURE:
            cat_id = categorie(nom_cat)
            for cle, nom, sujet in salons:
                if cle in self.etat["salons"]:
                    continue
                cid = par_nom.get((cat_id, nom))
                if not cid:
                    r = self._req("POST", f"/guilds/{self.guild}/channels",
                                  json={"name": nom, "type": 0, "parent_id": cat_id, "topic": sujet})
                    r.raise_for_status()
                    cid = r.json()["id"]
                    print(f"  ➕ salon créé : #{nom}")
                self.etat["salons"][cle] = cid

        # forum des marques (sinon : un salon texte par marque)
        if "forum" not in self.etat["salons"] and not self.etat.get("pas_de_forum"):
            cat_id = categorie(CATEGORIE_MARQUES)
            cid = par_nom.get((cat_id, FORUM_MARQUES))
            if not cid:
                r = self._req("POST", f"/guilds/{self.guild}/channels",
                              json={"name": FORUM_MARQUES, "type": 15, "parent_id": cat_id,
                                    "topic": "Un fil par marque surveillée"})
                if r.status_code < 300:
                    cid = r.json()["id"]
                    print("  ➕ forum créé : marques")
                else:
                    print(f"  (forum impossible : {r.status_code}, un salon par marque à la place)")
                    self.etat["pas_de_forum"] = True
            if cid:
                self.etat["salons"]["forum"] = cid
        self._cat_marques = categorie(CATEGORIE_MARQUES)
        self._par_nom = par_nom

        # une page (salon) par marque
        if pages:
            cat_pages = categorie(CATEGORIE_PAGES)
            for page in sorted(set(pages)):
                cle = "page:" + page
                if cle in self.etat["salons"]:
                    continue
                nom = nom_page(page)
                cid = par_nom.get((cat_pages, nom))
                if not cid:
                    r = self._req("POST", f"/guilds/{self.guild}/channels",
                                  json={"name": nom, "type": 0, "parent_id": cat_pages,
                                        "topic": f"Toutes les annonces {page} repérées par le bot"})
                    if r.status_code >= 300:
                        print(f"  (page {page} impossible : {r.status_code})")
                        continue
                    cid = r.json()["id"]
                    print(f"  ➕ page créée : #{nom}")
                self.etat["salons"][cle] = cid

        postes = self.etat.setdefault("messages_postes", [])
        if self.etat.get("bienvenue_postee") and "bienvenue" not in postes:
            postes.append("bienvenue")
        for cle, texte in MESSAGES_UNIQUES.items():
            if cle in postes or cle not in self.etat["salons"]:
                continue
            cid = self.etat["salons"][cle]
            deja = self._req("GET", f"/channels/{cid}/messages?limit=1")
            if deja.status_code == 200 and deja.json():
                postes.append(cle)  # le salon a déjà son message
                continue
            r = self._req("POST", f"/channels/{cid}/messages", json={"content": texte[:2000]})
            if r.status_code < 300:
                self._req("PUT", f"/channels/{cid}/pins/{r.json()['id']}")
                postes.append(cle)

    # ---------- envoi ----------
    def poster(self, cle, payload):
        cid = self.etat["salons"].get(cle)
        if not cid:
            return False
        r = self._req("POST", f"/channels/{cid}/messages", json=payload)
        if r.status_code == 404:
            self.etat["salons"].pop(cle, None)
        elif r.status_code >= 300:
            print(f"  Discord ({cle}) : {r.status_code} {r.text[:100]!r}")
        return r.status_code < 300

    def poster_marque(self, nom, payload):
        fid = self.etat["fils"].get(nom)
        if fid:
            r = self._req("POST", f"/channels/{fid}/messages", json=payload)
            if r.status_code < 300:
                return
            self.etat["fils"].pop(nom, None)  # fil/salon supprimé : on le recrée
        forum = self.etat["salons"].get("forum")
        if forum:
            r = self._req("POST", f"/channels/{forum}/threads",
                          json={"name": nom[:100], "message": payload})
            if r.status_code < 300:
                self.etat["fils"][nom] = r.json()["id"]
                return
            print(f"  Discord (forum) : {r.status_code} {r.text[:100]!r}")
        # pas de forum : un salon texte par marque
        nom_salon = "🏷️-" + "".join(ch if ch.isalnum() else "-" for ch in nom.lower()).strip("-")
        r = self._req("POST", f"/guilds/{self.guild}/channels",
                      json={"name": nom_salon, "type": 0, "parent_id": self._cat_marques})
        if r.status_code < 300:
            cid = r.json()["id"]
            self.etat["fils"][nom] = cid
            self._req("POST", f"/channels/{cid}/messages", json=payload)


def router(item, bonne_affaire, prix, categorie, nom=None):
    """Liste des salons où envoyer l'annonce."""
    cles = ["toutes"]
    if nom in MARQUES_LUXE:
        cles.append("luxe")
    if str(item.get("size_title") or "").strip().upper() in TAILLES_L:
        cles.append("taillesl")
    if bonne_affaire:
        cles.append("affaires")
    if prix is not None and prix <= 10:
        cles.append("petits")
    if "avec étiquette" in str(item.get("status") or "").lower():
        cles.append("neuf")
    if categorie:
        cles.append(f"cat:{categorie}")
    return cles


def noter_top(etat, item, reduc, prix, nom):
    """Garde les 10 meilleures affaires de la journée (en % sous le prix moyen)."""
    jour = time.strftime("%Y-%m-%d")
    top = etat.get("top")
    if not top or top.get("jour") != jour:
        top = etat["top"] = {"jour": jour, "items": []}
    top["items"].append({"r": reduc, "t": (item.get("title") or "")[:80], "p": prix,
                         "u": item.get("url") or "", "m": nom})
    top["items"] = sorted(top["items"], key=lambda x: -x["r"])[:10]


def poster_top(serveur):
    top = serveur.etat.get("top") or {}
    items = top.get("items") or []
    if not items:
        return
    lignes = [f"**{i}.** [{x['t']}]({x['u']}) — **{x['p']:.2f} €** · -{x['r']} % · {x['m']}"
              for i, x in enumerate(items, 1)]
    serveur.poster("top", {"embeds": [{
        "title": "🏆 Les 10 meilleures affaires du jour",
        "description": "\n".join(lignes)[:4000],
        "color": 0xF1C40F}]})


# ---------- nettoyage des salons très actifs ----------
A_NETTOYER = ("toutes", "petits", "taillesl", "neuf")
JOURS_GARDES = 3


def _snowflake(ts):
    return str((int(ts * 1000) - 1420070400000) << 22)


def nettoyer(serveur, toutes_les_heures=6):
    """Efface les annonces de plus de 3 jours dans les salons qui reçoivent beaucoup de messages."""
    maintenant = time.time()
    if maintenant - serveur.etat.get("dernier_nettoyage", 0) < toutes_les_heures * 3600:
        return
    serveur.etat["dernier_nettoyage"] = maintenant
    cles = list(A_NETTOYER) + [k for k in serveur.etat["salons"] if k.startswith(("cat:", "page:"))]
    limite = _snowflake(maintenant - JOURS_GARDES * 86400)
    trop_vieux = maintenant - 13.5 * 86400  # Discord n'efface en masse que < 14 jours
    total = 0
    for cle in cles:
        cid = serveur.etat["salons"].get(cle)
        if not cid:
            continue
        for _ in range(5):  # 500 messages max par salon et par nettoyage
            r = serveur._req("GET", f"/channels/{cid}/messages?limit=100&before={limite}")
            if r.status_code != 200 or not r.json():
                break
            ids = [m["id"] for m in r.json()
                   if ((int(m["id"]) >> 22) + 1420070400000) / 1000 > trop_vieux]
            if len(ids) >= 2:
                serveur._req("POST", f"/channels/{cid}/messages/bulk-delete", json={"messages": ids})
            elif len(ids) == 1:
                serveur._req("DELETE", f"/channels/{cid}/messages/{ids[0]}")
            total += len(ids)
            if len(r.json()) < 100 or not ids:
                break
    if total:
        print(f"🧹 {total} anciennes annonces effacées")
