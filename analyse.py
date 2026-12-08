"""
Module d'analyse : suit les annonces repérées, détecte celles qui se vendent,
et envoie un rapport sur Discord (ce qui part vite, à quel prix, quoi éviter).
"""
import json
import re
import statistics
import time
from datetime import datetime
from datetime import timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    PARIS = ZoneInfo("Europe/Paris")
except Exception:  # iPhone : pas de base de fuseaux horaires
    PARIS = timezone(timedelta(hours=1))

import requests

# ---------- Réglages (modifiables) ----------
HEURE_RAPPORT = 20               # heure d'envoi du rapport (heure de Paris)
FREQUENCE_RAPPORT = "quotidien"  # "quotidien" ou "hebdomadaire" (envoyé le dimanche)
PERIODE_RAPPORT_JOURS = 7        # le rapport analyse les X derniers jours
VERIFS_PAR_PASSAGE = 60          # annonces revérifiées à chaque passage du bot
DELAI_AVANT_VERIF_MIN = 30       # on attend 30 min avant de revérifier une annonce
GARDER_JOURS = 14                # on oublie les annonces plus vieilles
MAX_ANNONCES_SUIVIES = 2500      # limite pour garder un fichier léger
# --------------------------------------------

FICHIER = "suivi.json"


def charger():
    try:
        with open(FICHIER, encoding="utf-8") as f:
            d = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        d = {}
    d.setdefault("annonces", {})
    d.setdefault("dernier_rapport", None)
    d.setdefault("verifs", {"ok": 0, "inconnu": 0})
    return d


def sauver(d):
    with open(FICHIER, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))


# ---------- 1. Enregistrer les annonces vues ----------
def _date_publication(item, defaut):
    try:
        ts = item["photo"]["high_resolution"]["timestamp"]
        if ts and ts > 1e9:
            return float(ts)
    except (KeyError, TypeError):
        pass
    return defaut


def enregistrer(d, items, recherche, domaine, prix_fn):
    now = time.time()
    for it in items:
        k = str(it.get("id", ""))
        if not k or k in d["annonces"]:
            continue
        p = prix_fn(it)
        if p is None:
            continue
        d["annonces"][k] = {
            "r": recherche,
            "t": (it.get("title") or "")[:80],
            "m": (it.get("brand_title") or "Sans marque").strip() or "Sans marque",
            "s": it.get("size_title") or "",
            "p": p,
            "dom": domaine,
            "vu": _date_publication(it, now),
            "verif": now,
            "etat": "en_ligne",
        }


def nettoyer(d):
    limite = time.time() - GARDER_JOURS * 86400
    a = d["annonces"]
    for k in [k for k, v in a.items() if v["vu"] < limite]:
        del a[k]
    if len(a) > MAX_ANNONCES_SUIVIES:
        for k in sorted(a, key=lambda k: a[k]["vu"])[: len(a) - MAX_ANNONCES_SUIVIES]:
            del a[k]


# ---------- 2. Vérifier si les annonces sont vendues ----------
RE_CLOSED_TRUE = re.compile(r'\\?"is_closed\\?"\s*:\s*true')
RE_CLOSED_FALSE = re.compile(r'\\?"is_closed\\?"\s*:\s*false')
RE_SOLD = re.compile(r'\\?"item_closing_action\\?"\s*:\s*\\?"sold')


def _lire_json(j):
    it = j.get("item", j) if isinstance(j, dict) else None
    if not isinstance(it, dict) or "id" not in it:
        return None
    if it.get("item_closing_action") == "sold" or it.get("is_sold") or it.get("is_closed"):
        return "vendu"
    if it.get("is_hidden") or it.get("is_draft"):
        return "supprime"
    return "en_ligne"


def statut_annonce(session, domaine, item_id):
    """Renvoie 'vendu', 'supprime', 'en_ligne' ou 'inconnu'."""
    # L'ancienne API des annonces a disparu : on lit directement la page de l'annonce
    try:
        r = session.get(f"{domaine}/items/{item_id}", timeout=15)
    except requests.RequestException:
        return "inconnu"
    if r.status_code in (404, 410) or (r.status_code == 200 and "/items/" not in r.url):
        return "supprime"
    if r.status_code != 200:
        return "inconnu"
    if RE_SOLD.search(r.text) or RE_CLOSED_TRUE.search(r.text):
        return "vendu"
    if RE_CLOSED_FALSE.search(r.text):
        return "en_ligne"
    return "inconnu"


def verifier(d, get_session):
    now = time.time()
    a = d["annonces"]
    candidats = sorted(
        (v["verif"], k) for k, v in a.items()
        if v["etat"] == "en_ligne" and now - v["vu"] > DELAI_AVANT_VERIF_MIN * 60
    )
    echecs = 0
    for _, k in candidats[:VERIFS_PAR_PASSAGE]:
        v = a[k]
        try:
            etat = statut_annonce(get_session(v["dom"]), v["dom"], k)
        except Exception:
            etat = "inconnu"
        if etat == "inconnu":
            d["verifs"]["inconnu"] += 1
            echecs += 1
            if echecs >= 3:  # Vinted bloque : on arrête pour ce passage
                break
            continue
        d["verifs"]["ok"] += 1
        v["verif"] = now
        if etat != "en_ligne":
            v["etat"] = etat
            v["fin"] = now
        time.sleep(1)


# ---------- 3. Rapport ----------
def doit_envoyer(d):
    n = datetime.now(PARIS)
    if n.hour < HEURE_RAPPORT:
        return False
    if FREQUENCE_RAPPORT == "hebdomadaire" and n.weekday() != 6:
        return False
    return d.get("dernier_rapport") != n.date().isoformat()


def _duree(sec):
    h = sec / 3600
    if h < 1:
        return f"{max(1, round(sec / 60))} min"
    if h < 48:
        return f"{round(h)} h"
    return f"{round(h / 24)} j"


def _eur(x):
    return f"{x:.0f} €" if x >= 10 else f"{x:.2f} €".replace(".00", "")


def construire_rapport(d, now=None):
    now = now or time.time()
    debut = now - PERIODE_RAPPORT_JOURS * 86400
    annonces = [v for v in d["annonces"].values() if v["vu"] >= debut]
    vendues = [dict(v, _delai=max(60, v["fin"] - v["vu"]))
               for v in annonces if v["etat"] == "vendu" and "fin" in v]

    embeds = []
    titre = f"📊 Rapport Vinted — {datetime.now(PARIS).strftime('%d/%m/%Y')}"

    # Résumé
    total_verifs = d["verifs"]["ok"] + d["verifs"]["inconnu"]
    resume = (
        f"Sur les {PERIODE_RAPPORT_JOURS} derniers jours :\n"
        f"• **{len(annonces)}** annonces suivies\n"
        f"• **{len(vendues)}** vendues"
        + (f" (délai médian : **{_duree(statistics.median(v['_delai'] for v in vendues))}**)" if vendues else "")
        + f"\n• {sum(1 for v in annonces if v['etat'] == 'supprime')} retirées par le vendeur"
    )
    if total_verifs >= 20 and d["verifs"]["inconnu"] / total_verifs > 0.5:
        resume += ("\n\n⚠️ Vinted bloque une bonne partie des vérifications : "
                   "les chiffres de ventes sont incomplets.")
    embeds.append({"title": titre, "description": resume, "color": 0x09B1BA})

    if len(vendues) < 5:
        embeds[0]["description"] += (
            "\n\n⏳ Pas encore assez de ventes détectées pour une vraie analyse. "
            "Laisse tourner le bot 2–3 jours.")
        return embeds

    # Par marque
    marques = {}
    for v in annonces:
        marques.setdefault(v["m"], []).append(v)

    lignes = []
    for m, lst in marques.items():
        vs = [v for v in lst if v["etat"] == "vendu" and "fin" in v]
        if len(vs) >= 3:
            lignes.append((
                statistics.median(max(60, v["fin"] - v["vu"]) for v in vs), m, len(vs), len(lst),
                statistics.median(v["p"] for v in vs),
            ))
    lignes.sort()
    if lignes:
        txt = "\n".join(
            f"**{i}. {m}** — {nv} ventes / {nt} ({round(nv / nt * 100)} %) · "
            f"part en **{_duree(dl)}** · ~{_eur(px)}"
            for i, (dl, m, nv, nt, px) in enumerate(lignes[:8], 1)
        )
        embeds.append({"title": "🚀 Les marques qui se vendent le plus vite", "description": txt, "color": 0x2ECC71})

    # Ventes éclair
    eclair = sorted(vendues, key=lambda v: v["_delai"])[:6]
    txt = "\n".join(
        f"• {v['t'][:55]} — **{_eur(v['p'])}**"
        + (f" · {v['s']}" if v["s"] else "") + f" · vendu en **{_duree(v['_delai'])}**"
        for v in eclair
    )
    embeds.append({"title": "⚡ Ventes les plus rapides", "description": txt, "color": 0xF1C40F})

    # Opportunités d'achat-revente par recherche
    ops = []
    recherches = {}
    for v in annonces:
        recherches.setdefault(v["r"], []).append(v)
    for r, lst in recherches.items():
        vs = [v["p"] for v in lst if v["etat"] == "vendu"]
        tous = sorted(v["p"] for v in lst)
        if len(vs) >= 5 and len(tous) >= 10:
            prix_vente = statistics.median(vs)
            prix_bas = tous[len(tous) // 4]  # les 25 % les moins chers
            marge = prix_vente - prix_bas
            ops.append((marge, r, prix_bas, prix_vente))
    ops.sort(reverse=True)
    if ops:
        txt = "\n".join(
            f"• **{r}** : achat vers **{_eur(bas)}**, revente habituelle **{_eur(vente)}** "
            f"→ marge ≈ **{_eur(marge)}**" + (" ✅" if marge >= 10 else "")
            for marge, r, bas, vente in ops[:6]
        )
        txt += "\n_Marge brute, hors frais d'envoi et de protection acheteur._"
        embeds.append({"title": "💰 Opportunités d'achat-revente", "description": txt, "color": 0xE67E22})

    # À éviter
    lent = []
    for m, lst in marques.items():
        anciennes = [v for v in lst if now - v["vu"] > 3 * 86400]
        if len(anciennes) >= 5:
            taux = sum(1 for v in anciennes if v["etat"] == "vendu") / len(anciennes)
            if taux < 0.15:
                lent.append((taux, m, len(anciennes)))
    lent.sort()
    if lent:
        txt = "\n".join(
            f"• **{m}** — seulement {round(t * 100)} % vendus après 3 jours ({n} annonces)"
            for t, m, n in lent[:6]
        )
        embeds.append({"title": "🐌 Ce qui ne part pas (à éviter)", "description": txt, "color": 0x95A5A6})

    return embeds


def envoyer_rapport(d, webhook, serveur=None):
    embeds = construire_rapport(d)
    if serveur is not None and serveur.poster("rapport", {"embeds": embeds[:10]}):
        print("Rapport envoyé dans #rapport-du-soir")
    else:
        r = requests.post(webhook, json={"username": "Vinted Bot — Analyse", "embeds": embeds[:10]}, timeout=20)
        print(f"Rapport envoyé (Discord : {r.status_code})")
    d["dernier_rapport"] = datetime.now(PARIS).date().isoformat()


def delais_par_recherche(d, mini=3):
    """Délai médian de revente (en heures) pour chaque recherche, si assez de ventes vues."""
    groupes = {}
    for v in d.get("annonces", {}).values():
        if v.get("etat") == "vendu" and "fin" in v:
            groupes.setdefault(v["r"], []).append(max(60, v["fin"] - v["vu"]) / 3600)
    return {r: statistics.median(x) for r, x in groupes.items() if len(x) >= mini}
