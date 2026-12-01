# Guia rápido: usando Cloudflare Tunnel (Argo Tunnel) no **ADV_TECH**

## Visão geral
O **Cloudflare Tunnel** (anteriormente *Argo Tunnel*) permite expor um serviço local (por exemplo, um servidor FastAPI rodando em um computador conectado a um Wi‑Fi diferente) à internet através da rede da Cloudflare, sem abrir portas no roteador e sem precisar de um IP público.  
A camada grátis da Cloudflare oferece até **3 túneis simultâneos** e **50 GB de transferência** por mês, suficiente para uso de desenvolvimento ou demonstrações.

---
## Pré‑requisitos
1. **Conta Cloudflare** (gratuita) – <https://dash.cloudflare.com/>.
2. **Domínio** registrado no Cloudflare (pode ser um sub‑domínio temporário como `example.com`).
3. **Computador alvo** (onde o serviço ADV_TECH roda) com acesso à internet (qualquer Wi‑Fi).
4. **Permissões de admin** no computador para instalar o cliente `cloudflared`.
5. (Opcional) **Cloudflare Access** – para proteger o túnel com login SSO.

---
## Passo a passo de instalação
### 1️⃣ Instalar o cliente `cloudflared`
```powershell
# Baixe o binário para Windows
Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile "$env:USERPROFILE\cloudflared.exe"
# Mova para um diretório no PATH (ex.: C:\Program Files\cloudflared)
Move-Item "$env:USERPROFILE\cloudflared.exe" "C:\Program Files\cloudflared\cloudflared.exe"
# Adicione ao PATH (executar uma vez)
[Environment]::SetEnvironmentVariable("Path", $env:Path + ";C:\Program Files\cloudflared", "User")
```
Verifique a instalação:
```powershell
cloudflared --version
```

### 2️⃣ Autenticar no Cloudflare
```powershell
cloudflared tunnel login
```
Isso abrirá o navegador; faça login na sua conta Cloudflare e autorize o cliente.

### 3️⃣ Criar um túnel
```powershell
# Substitua <NAME> por um nome amigável, ex.: advtech-tunnel
cloudflared tunnel create advtech-tunnel
```
A saída exibirá um **Tunnel UUID** – guarde‑o, pois será usado no arquivo de configuração.

### 4️⃣ Configurar o túnel (arquivo `config.yml`)
Crie `C:\Users\flavi\.cloudflared\config.yml` com o conteúdo abaixo (ajuste o caminho e a porta do seu serviço):
```yaml
# config.yml – Cloudflare Tunnel para ADV_TECH

tunnel: <TUNNEL_UUID>   # cole o UUID obtido no passo 3
credentials-file: C:\Users\flavi\.cloudflared\<TUNNEL_UUID>.json

ingress:
  # Exponha o serviço FastAPI rodando na porta 8000
  - hostname: advtech.example.com   # sub‑domínio que você configurou no Cloudflare DNS
    service: http://localhost:8000
  # Default para página 404 da Cloudflare
  - service: http_status:404
```
> **Observação:** o `hostname` deve apontar para um registro **CNAME** ou **A** já criado no painel DNS do seu domínio.

### 5️⃣ Criar/ajustar o registro DNS
No Dashboard → *DNS* → adicione:
```
Type: CNAME
Name: advtech   (ou o que preferir)
Target: <TUNNEL_UUID>.cfargotunnel.com
TTL: Auto
Proxy status: Proxied (nuvem laranja)
```
O `cloudflared` preenche esse alvo automaticamente quando o túnel rodar.

### 6️⃣ Iniciar o túnel (modo de serviço)
```powershell
# Executar em segundo‑plano como serviço Windows
cloudflared service install
cloudflared tunnel run advtech-tunnel
```
Para depuração, rode sem o serviço:
```powershell
cloudflared tunnel run advtech-tunnel --loglevel debug
```
O túnel ficará ativo enquanto o processo estiver rodando; ele reconecta automaticamente se a conexão de rede mudar (ex.: trocar de Wi‑Fi).

---
## Segurança opcional – Cloudflare Access
1. No Dashboard → *Zero Trust* → *Access* → *Applications* → **Add an application**.
2. Tipo: **Self‑hosted**; URL: `https://advtech.example.com`.
3. Configure identidade (ex.: Google Workspace, GitHub) e políticas (ex.: `allow` somente usuários do time).
4. Salve. Agora, ao acessar o URL, será solicitado login SSO antes de encaminhar ao seu serviço.

---
## Testando a conexão
1. No computador **alvo**, garanta que o serviço da ADV_TECH está escutando (ex.: `uvicorn main:app --port 8000`).
2. De outro dispositivo (outro Wi‑Fi, celular, ou VM), abra o navegador e acesse `https://advtech.example.com`.
3. Se configurou **Access**, faça login; caso contrário, verá a resposta da sua API.

---
## Limitações da camada grátis
| Recurso | Limite gratuito | Comentário |
|---------|----------------|------------|
| Número de túneis simultâneos | 3 | Adequado para desenvolvimento. |
| Transferência mensal | 50 GB | Boa para testes; exceder gera cobrança automática. |
| Tempo de vida do túnel | Ilimitado (mantido ativo enquanto o cliente roda). |
| WAF/Rate‑limiting avançado | Não incluído – somente regras básicas do Cloudflare. |

---
## Resumo rápido
| Etapa | Comando | Resultado |
|------|--------|----------|
| Instalar cliente | `Invoke-WebRequest … cloudflared-windows-amd64.exe` | Binário `cloudflared` no PATH |
| Login | `cloudflared tunnel login` | Autorização na conta Cloudflare |
| Criar túnel | `cloudflared tunnel create advtech-tunnel` | UUID do túnel |
| Configurar DNS | CNAME → `<UUID>.cfargotunnel.com` | Nome público apontando para o túnel |
| Configurar `config.yml` | (ver acima) | Mapeamento host → serviço local |
| Iniciar | `cloudflared tunnel run advtech-tunnel` | Exposição segura via Cloudflare |

---
### Próximos passos recomendados
1. **Adicionar monitoramento** – use o painel *Zero Trust* → *Analytics* para observar tráfego.
2. **Automatizar** – inclua o comando de início do túnel no script de start da sua aplicação (`start-advtech.ps1`).
3. **Revisar limites** – se precisar de mais largura de banda, considere o plano *Pro* (US$ 20 / mês) ou *Business*.

---
**Pronto!** Agora seu computador que está em outra rede Wi‑Fi pode ser acessado de forma segura através do domínio configurado, sem mexer nas rotas do roteador ou expor IPs públicos.
