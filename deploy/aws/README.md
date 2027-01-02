# Deploy AEGIS on AWS (EC2)

The full stack runs on one EC2 instance with Docker Compose, exactly like the
generic server deploy. `cloudformation.yaml` provisions everything:

- Ubuntu 24.04 LTS EC2 instance (default `t3.medium`: 2 vCPU / 4 GB RAM, 30 GB gp3)
- Elastic IP (keeps the public IP — and therefore the auto-generated URL — stable)
- Security group allowing 22 (SSH, restrictable), 80 and 443
- IAM instance profile for SSM Session Manager (connect without an SSH key)
- User data that installs Docker and clones the repo to `/opt/aegis`

Images are pulled from the public GHCR registry (or built on the instance if
not published yet), so no ECR setup is required.

> Why not ECS/Fargate? The app needs persistent `audit_anchors`/`uploads`
> volumes, Postgres, Redis and a ~1 GB ML container; on Fargate that means
> EFS + RDS + ElastiCache + several task definitions and costs more than one
> EC2 instance.

## Deploy with CloudFormation (console)

1. AWS Console → **CloudFormation** → **Create stack** → **With new resources**.
2. Choose **Upload a template file** → select `deploy/aws/cloudformation.yaml`.
3. Stack name: `aegis`. Parameters:
   - `KeyName`: an existing EC2 key pair (or leave empty and use SSM Session Manager)
   - `SshCidr`: your IP `/32` if using SSH (e.g. `203.0.113.5/32`)
   - Leave the rest as default.
4. Acknowledge IAM capability if prompted, create the stack, and wait for
   `CREATE_COMPLETE` (~2 minutes).
5. Open the **Outputs** tab and copy `PublicIp` / `ConsoleUrl`.

Or from the AWS CLI:

```bash
aws cloudformation deploy \
  --stack-name aegis \
  --template-file deploy/aws/cloudformation.yaml \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides KeyName=my-key SshCidr="$(curl -s https://api.ipify.org)/32"

aws cloudformation describe-stacks --stack-name aegis \
  --query "Stacks[0].Outputs[].OutputValue" --output text
```

## Start AEGIS on the instance

Connect with SSH (`ssh -i my-key.pem ubuntu@<PublicIp>`) or SSM
(**EC2 → Instances → select instance → Connect → Session Manager**), then:

```bash
cd /opt/aegis
bash deploy/bootstrap.sh --password 'PickAStrongPassword123'
```

Bootstrap generates secrets, starts the full stack and prints the URL:

```
https://aegis.<PublicIp>.sslip.io
```

Log in as `admin@aegis.local` with the password you passed.

If bootstrap fails with a Docker permission error, log out and back in (or
run `newgrp docker`) and rerun it.

## Optional: own domain instead of sslip.io

Point an `A` record at the Elastic IP, then edit `/opt/aegis/.env`:

```dotenv
DOMAIN=aegis.example.com
NEXT_PUBLIC_API_URL=https://aegis.example.com
ALLOWED_ORIGINS=https://aegis.example.com
```

and apply:

```bash
cd /opt/aegis
docker compose up -d --build web
docker compose up -d
```

## Optional: auto-deploy from GitHub

Same as the generic deploy (see `deploy/README.md`). Configure the repository:

| Kind | Name | Value |
|---|---|---|
| Variable | `AEGIS_PUBLIC_URL` | `https://aegis.<PublicIp>.sslip.io` |
| Variable | `AEGIS_DEPLOY_ENABLED` | `true` |
| Secret | `DEPLOY_HOST` | `<PublicIp>` |
| Secret | `DEPLOY_USER` | `ubuntu` |
| Secret | `DEPLOY_SSH_KEY` | private key for `KeyName` |

Every push to `main` then builds images to GHCR and runs
`git pull && docker compose pull && docker compose up -d` on the instance.

## Useful commands

```bash
cd /opt/aegis
docker compose ps
docker compose logs -f api
docker compose down          # stop; volumes persist
```

Costs (us-east-1, on-demand): `t3.medium` ≈ $0.042/hr (~$30/mo) + 30 GB gp3
(~$2.40/mo) + Elastic IP (free while attached to a running instance). Stop the
instance from the console when unused; storage still bills a few cents.
