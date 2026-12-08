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
    ]),
    ("🛍️ ANNONCES", [
        ("toutes", "🚨-toutes-les-annonces", "Toutes les nouvelles annonces repérées"),
        ("affaires", "🔥-bonnes-affaires", "Au moins 30 % moins cher que le prix moyen"),
        ("petits", "💸-moins-de-10-euros", "Les annonces à 10 € ou moins"),
        ("neuf", "🏷️-neuf-avec-étiquette", "Articles neufs avec étiquette : faciles à revendre"),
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
CATEGORIE_MARQUES = "🏷️ PAR MARQUE"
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
    def installer(self):
        """Crée ce qui manque (catégories, salons, forum, message d'accueil)."""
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

        if not self.etat.get("bienvenue_postee") and "bienvenue" in self.etat["salons"]:
            r = self._req("POST", f"/channels/{self.etat['salons']['bienvenue']}/messages",
                          json={"content": BIENVENUE})
            if r.status_code < 300:
                self._req("PUT", f"/channels/{self.etat['salons']['bienvenue']}/pins/{r.json()['id']}")
                self.etat["bienvenue_postee"] = True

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


def router(item, bonne_affaire, prix, categorie):
    """Liste des salons où envoyer l'annonce."""
    cles = ["toutes"]
    if bonne_affaire:
        cles.append("affaires")
    if prix is not None and prix <= 10:
        cles.append("petits")
    if "avec étiquette" in str(item.get("status") or "").lower():
        cles.append("neuf")
    if categorie:
        cles.append(f"cat:{categorie}")
    return cles
