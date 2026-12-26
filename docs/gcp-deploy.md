# GCP Always Free (`e2-micro`) Backend Deployment

## 1. Create the VM (Always Free Tier)
In **Google Cloud Console → Compute Engine → VM instances → Create**:
- **Region:** `us-central1`, `us-west1`, or `us-east1` (required for Always Free)
- **Machine type:** `e2-micro` (2 vCPU shared, 1 GB RAM)
- **Boot disk:** Ubuntu `24.04 LTS`, **30 GB Standard persistent disk** (Always Free limit)
- **Firewall:** Check **Allow HTTP traffic** and **Allow HTTPS traffic**

---

## 2. SSH into the VM & Add 2 GB Swap (Important for 1 GB RAM)
```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

---

## 3. Install Docker & Docker Compose
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker
```

---

## 4. Clone & Configure Environment
```bash
git clone https://github.com/TejasRawool186/Youtube_video_downloader.git
cd Youtube_video_downloader
cp .env.example .env
```

Edit `.env` (`nano .env`) and set:
```env
YTDX_APP_MODE=local_private
YTDX_PUBLIC_BASE_URL=https://YOUR-VERCEL-APP.vercel.app
YTDX_SESSION_SECRET=put-a-long-random-string-here
# Use your domain or <VM_EXTERNAL_IP>.sslip.io for automatic HTTPS via Caddy:
BACKEND_DOMAIN=YOUR-VM-IP.sslip.io
```

---

## 5. Start API, Worker & Caddy HTTPS Proxy
```bash
docker compose -f infra/docker-compose.gcp.yml up -d --build
```

Verify health:
```bash
curl -fsS https://YOUR-VM-IP.sslip.io/api/v2/health/live
```

---

## 6. Connect Vercel Frontend
In **Vercel → Project Settings → Environment Variables**:
- `API_INTERNAL_ORIGIN` = `https://YOUR-VM-IP.sslip.io`
- **Root Directory** = `apps/web`
- Redeploy Vercel.

