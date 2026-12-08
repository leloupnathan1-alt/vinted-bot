# Installer le bot Vinted → Discord (depuis ton téléphone)

Coût : 0 €. Temps : ~20 minutes, une seule fois.

## 1. Créer le webhook Discord
1. Dans ton serveur Discord, va sur le salon où tu veux les annonces.
2. Appui long sur le salon → **Modifier le salon** → **Intégrations** → **Webhooks** → **Nouveau webhook**.
3. **Copier l'URL du webhook**. Garde-la secrète : n'importe qui avec ce lien peut poster dans ton salon.

## 2. Créer le dépôt GitHub
1. Crée un compte sur github.com (dans le navigateur, mode « version ordinateur » plus pratique).
2. **New repository** → nom : `vinted-bot` → choisis **Public** (les minutes gratuites sont illimitées en public ; ton webhook reste caché dans les Secrets).
3. **Add file → Upload files** → envoie `bot.py`, `analyse.py` et `recherches.json`.
4. **Add file → Create new file** → nom exact : `.github/workflows/vinted-bot.yml` → colle le contenu de `vinted-bot.yml` → **Commit**.

## 3. Ajouter le webhook en secret
**Settings → Secrets and variables → Actions → New repository secret**
- Name : `DISCORD_WEBHOOK_URL`
- Secret : l'URL copiée à l'étape 1

## 4. Lancer
Onglet **Actions** → **Vinted Bot** → **Run workflow**.
- 1er lancement : le bot mémorise les annonces existantes, sans rien poster (pour ne pas spammer).
- Ensuite, il tourne tout seul toutes les ~5 à 15 min et poste uniquement les **nouvelles** annonces.

## Modifier tes recherches
Ouvre `recherches.json` sur GitHub (icône crayon) :
- **lien** : fais ta recherche dans Vinted avec tous tes filtres (marque, taille, état, catégorie), puis **Partager → Copier le lien** et colle-le ici.
- **prix_max** : prix maximum en €.
- **seulement_bonnes_affaires** : `true` = ne poste que les annonces bien sous le prix moyen.
- **reduction_min_pourcent** : à partir de combien de % sous le prix moyen c'est une « bonne affaire » (ex. 30).
- **active** : `false` pour mettre une recherche en pause.

Tu peux ajouter autant de blocs `{ ... }` que tu veux (séparés par une virgule).

## Le rapport d'analyse (ce qui se vend le mieux)
Le bot suit toutes les annonces de tes recherches et vérifie régulièrement si elles sont **vendues**. Chaque soir à 20 h, il poste un rapport dans ton salon Discord :
- 🚀 les marques qui se vendent le plus vite (délai, % vendu, prix)
- ⚡ les ventes les plus rapides
- 💰 les opportunités d'achat-revente : prix d'achat bas repéré, prix de revente habituel, marge
- 🐌 ce qui ne part pas (à éviter)

**Recevoir le rapport tout de suite :** onglet **Actions** → **Vinted Bot** → **Run workflow** → coche « Envoyer le rapport d'analyse maintenant ».

**Changer l'heure ou passer en hebdomadaire :** ouvre `analyse.py`. En haut du fichier, modifie `HEURE_RAPPORT` ou mets `FREQUENCE_RAPPORT = "hebdomadaire"` (envoi le dimanche).

Il faut **2 à 3 jours** de données avant que le rapport devienne parlant. Astuce : ajoute des recherches larges (ex. « Carhartt », « Ralph Lauren ») pour comparer les marques.

## Si ça ne marche pas
Onglet **Actions** → clique sur le dernier lancement → lis le journal.
- `Vinted a répondu 403` : Vinted bloque les serveurs de GitHub. Solution : faire tourner le même `bot.py` sur un petit serveur (~4 €/mois) ou sur ton futur MacBook (`pip install requests` puis `python bot.py` en boucle).
- `DISCORD_WEBHOOK_URL manquant` : vérifie le nom exact du secret.
