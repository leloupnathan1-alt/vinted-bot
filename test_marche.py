"""Test temporaire : comment obtenir le marché français depuis un serveur hors de France."""
import collections
import requests
import bot

v = bot.Vinted()
dom = "https://www.vinted.fr"
s = v._session(dom)
print("cookies:", {k: (val[:12] + "…") for k, val in s.cookies.items()})
base = {"search_text": "nike", "per_page": 30, "order": "newest_first"}
essais = {
    "base": ({}, {}),
    "currency=EUR": ({"currency": "EUR"}, {}),
    "country_ids=16": ({"country_ids": "16"}, {}),
    "country_ids=1": ({"country_ids": "1"}, {}),
    "header x-vinted-market FR": ({}, {"x-vinted-market": "fr"}),
    "header x-vinted-portal fr": ({}, {"x-vinted-portal": "fr"}),
    "header x-country-code FR": ({}, {"x-country-code": "FR"}),
}
for nom, (p, h) in essais.items():
    ent = {"Accept": "application/json", "Referer": dom + "/", "Origin": dom,
           "Authorization": "Bearer " + (s.cookies.get("access_token_web") or "")}
    if s.cookies.get("anon_id"):
        ent["x-anon-id"] = s.cookies.get("anon_id")
    ent.update(h)
    try:
        r = s.get("https://api.vinted.fr/svc-catalogue/items", params={**base, **p}, headers=ent, timeout=20)
        its = r.json().get("items", []) if r.status_code == 200 else []
        c = collections.Counter((i.get("price") or {}).get("currency_code") for i in its)
        print(f"TESTMARCHE {nom}: {r.status_code} {dict(c)} {its[0]['title'][:40] if its else r.text[:80]!r}")
    except Exception as e:
        print(f"TESTMARCHE {nom}: erreur {e}")
# pages du site : quelle devise ?
r = s.get(dom + "/catalog?search_text=nike", headers={"Accept": "text/html"}, timeout=20)
import re
print("TESTMARCHE page html:", r.status_code, collections.Counter(re.findall(r'"currency_code":"([A-Z]{3})"', r.text)).most_common(3))
