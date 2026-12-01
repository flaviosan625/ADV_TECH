#!/bin/bash
# =============================================================
# ADV_TECH — Setup inicial para Oracle Cloud Free Tier
# Compatível com Oracle Linux 9 (ARM Ampere A1) e Ubuntu 22.04
#
# Uso:  ssh opc@<IP_DA_VM> 'sudo bash -s' < deploy/oracle-setup.sh
#   ou: copie este arquivo para a VM e execute com sudo bash oracle-setup.sh
# =============================================================
set -euo pipefail

# Detecta usuário padrão da VM
if id "ubuntu" &>/dev/null; then
    VM_USER="ubuntu"
else
    VM_USER="opc"
fi

echo "=== [1/5] Atualizando sistema (usuário: $VM_USER) ==="
if command -v dnf &>/dev/null; then
    dnf update -y
else
    apt-get update -y && apt-get upgrade -y
fi

echo "=== [2/5] Instalando Docker ==="
if command -v dnf &>/dev/null; then
    # Oracle Linux 9 / RHEL
    dnf install -y dnf-plugins-core
    dnf config-manager --add-repo https://download.docker.com/linux/rhel/docker-ce.repo
    dnf install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
else
    # Ubuntu / Debian
    apt-get install -y ca-certificates curl gnupg
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" > /etc/apt/sources.list.d/docker.list
    apt-get update -y
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi
systemctl enable --now docker
usermod -aG docker "$VM_USER"

echo "=== [3/5] Clonando repositório ==="
cd /home/"$VM_USER"
if [ ! -d "ADV_TECH" ]; then
    sudo -u "$VM_USER" git clone https://github.com/flaviosan625/ADV_TECH.git
fi
cd ADV_TECH

echo "=== [4/5] Abrindo firewall (porta 8501) ==="
if command -v firewall-cmd &>/dev/null; then
    # Oracle Linux 9 usa firewalld
    firewall-cmd --permanent --add-port=8501/tcp
    firewall-cmd --reload
else
    # Ubuntu usa iptables
    iptables -I INPUT 6 -m state --state NEW -p tcp --dport 8501 -j ACCEPT
    netfilter-persistent save 2>/dev/null || true
fi

echo "=== [5/5] Iniciando aplicação ==="
sudo -u "$VM_USER" docker compose -f docker-compose.prod.yml up -d --build

echo ""
echo "============================================"
echo "  ADV_TECH rodando!"
echo "  Acesse: http://$(curl -s ifconfig.me):8501"
echo "============================================"
echo ""
echo "IMPORTANTE: Abra a porta 8501 nas Security Lists"
echo "do VCN no painel da Oracle Cloud."
echo ""
echo "Para atualizar: ssh opc@IP 'cd ADV_TECH && ./deploy/atualizar.sh'"
