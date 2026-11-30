#!/bin/bash
# =============================================================
# ADV_TECH — Atualização rápida no servidor Oracle Cloud
#
# Uso: ssh ubuntu@<IP_DA_VM> 'cd ADV_TECH && ./deploy/atualizar.sh'
#  ou: execute direto na VM
# =============================================================
set -euo pipefail

cd "$(dirname "$0")/.."

echo "=== Baixando atualizações ==="
git pull origin main

echo "=== Reconstruindo container ==="
docker compose -f docker-compose.prod.yml up -d --build

echo "=== Limpando imagens antigas ==="
docker image prune -f

echo ""
echo "Atualização concluída! Sua esposa pode recarregar a página."
