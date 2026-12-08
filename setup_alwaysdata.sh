#!/bin/bash
# Installe le bot Vinted sur un compte alwaysdata (ou tout serveur Linux en France).
set -e
D="$HOME/vinted-bot"
mkdir -p "$D"
cd "$D"
B="https://raw.githubusercontent.com/leloupnathan1-alt/vinted-bot/main"

echo "⬇️  Téléchargement du bot…"
for f in bot.py analyse.py serveur_discord.py recherches.json; do
  curl -fsSL "$B/$f?t=$(date +%s)" -o "$f"
done
echo "📦 Installation de requests…"
python3 -m pip install --user --quiet requests 2>/dev/null || python3 -m pip install --user --quiet --break-system-packages requests

if [ ! -s webhook.txt ]; then
  read -rp "👉 Colle l'URL du webhook Discord puis Entrée : " W </dev/tty
  echo "$W" > webhook.txt
fi
if [ ! -f bot_token.txt ]; then
  read -rp "🤖 Colle le token du bot Discord (ou juste Entrée pour passer) : " T </dev/tty
  echo "$T" > bot_token.txt
fi
chmod 600 webhook.txt bot_token.txt

cat > run.sh <<'EOS'
#!/bin/bash
# Lancé par la tâche planifiée : met à jour le bot puis fait un passage.
cd "$HOME/vinted-bot"
B="https://raw.githubusercontent.com/leloupnathan1-alt/vinted-bot/main"
for f in bot.py analyse.py serveur_discord.py recherches.json; do
  curl -fsSL "$B/$f" -o "$f.tmp" 2>/dev/null && mv "$f.tmp" "$f" || rm -f "$f.tmp"
done
[ "$(stat -c%s bot.log 2>/dev/null || echo 0)" -gt 2000000 ] && : > bot.log
export DISCORD_WEBHOOK_URL="$(cat webhook.txt)"
export DISCORD_BOT_TOKEN="$(cat bot_token.txt)"
echo "===== $(date '+%d/%m %H:%M:%S')" >> bot.log
exec python3 bot.py >> bot.log 2>&1
EOS
chmod +x run.sh

echo ""
echo "🧪 Premier passage (mémorisation des annonces, environ 1 à 2 minutes)…"
./run.sh || true
grep -E "annonces lues|répondu|Impossible|➕" bot.log | tail -6
echo ""
echo "✅ Installé ! Commande à mettre dans la tâche planifiée :"
echo "   $D/run.sh"
