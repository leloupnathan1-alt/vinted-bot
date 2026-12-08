#!/bin/bash
# Enregistre le token du bot Discord sans l'afficher.
read -rsp "Colle le token puis Entrée (invisible) : " T
echo
T="$(echo "$T" | tr -d '[:space:]')"
N=${#T}
POINTS=$(echo "$T" | tr -cd '.' | wc -c)
if [ "$N" -lt 50 ] || [ "$N" -gt 100 ] || [ "$POINTS" -ne 2 ]; then
  echo "❌ Ce n'est pas un token Discord ($N caractères). Recopie-le avec le bouton Copier, puis relance ./t"
  exit 1
fi
mkdir -p ~/vinted-bot
echo "$T" > ~/vinted-bot/bot_token.txt
chmod 600 ~/vinted-bot/bot_token.txt
echo "✅ Token enregistré ($N caractères). Tu peux fermer a-Shell."
