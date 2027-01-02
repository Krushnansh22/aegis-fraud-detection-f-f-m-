# Deploy AEGIS on Azure

One Ubuntu 24.04 VM running the same Docker Compose stack as every other target.
`azuredeploy.json` provisions:

- Ubuntu 24.04 LTS VM (`Standard_B2s`: 2 vCPU / 4 GB RAM, 30 GB StandardSSD)
- Static public IP with a free DNS name `<label>.<region>.cloudapp.azure.com`
- Network security group opening 22 (SSH, restrictable), 80 and 443
- cloud-init that installs Docker, adds your user to the `docker` group and
  clones the repo to `/opt/aegis`

Use the **Azure for Students** $100 credit from the GitHub Student Pack (no
credit card required). `Standard_B2s` costs roughly $30/month, so the credit
lasts ~3 months. `azuredeploy.json` is a standard ARM template.

## Deploy

1. Add your SSH public key:

```bash
cat ~/.ssh/id_ed25519.pub
```

2. Create a resource group and deploy (Azure portal: **Deploy a custom
   template** → **Build your own template in the editor** → paste
   `azuredeploy.json`):

```bash
az group create --name aegis-rg --location centralindia

az deployment group create \
  --resource-group aegis-rg \
  --template-file deploy/azure/azuredeploy.json \
  --parameters sshPublicKey="$(cat ~/.ssh/id_ed25519.pub)" \
               sshSourceAddressPrefix="$(curl -s https://api.ipify.org)/32"
```

The default `dnsLabel` is `aegis-<unique>`; override with
`dnsLabel=my-aegis-demo` (must be globally unique; becomes
`https://my-aegis-demo.<region>.cloudapp.azure.com`).

3. Read the outputs (portal → resource group → **Deployments** → outputs, or):

```bash
az deployment group show -g aegis-rg -n azuredeploy \
  --query properties.outputs
```

4. Connect and bootstrap (replace the FQDN with your `fqdn` output):

```bash
ssh azureuser@<publicIp>
cd /opt/aegis
bash deploy/bootstrap.sh --domain <fqdn> --password 'PickAStrongPassword123'
```

Cloud-init can take a minute after the VM is reachable to finish installing
Docker. If bootstrap reports Docker missing, wait 30 s and rerun. If it reports
a permissions error, log out/in (`newgrp docker`) and rerun.

5. Open the printed URL (`https://<fqdn>`) and log in as `admin@aegis.local`
   (or the `--email` you supplied) with your password.

## Optional: auto-deploy from GitHub

Same as the generic deploy (see `deploy/README.md`):

| Kind | Name | Value |
|---|---|---|
| Variable | `AEGIS_PUBLIC_URL` | `https://<fqdn>` |
| Variable | `AEGIS_DEPLOY_ENABLED` | `true` |
| Secret | `DEPLOY_HOST` | `<publicIp>` |
| Secret | `DEPLOY_USER` | `azureuser` |
| Secret | `DEPLOY_SSH_KEY` | private key matching `sshPublicKey` |

## Useful commands

```bash
ssh azureuser@<publicIp>
cd /opt/aegis
docker compose ps
docker compose logs -f api
docker compose down          # stop; volumes persist
```

Delete everything when done:

```bash
az group delete --name aegis-rg --yes
```
