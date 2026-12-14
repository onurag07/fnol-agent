#!/usr/bin/env bash
# Run ON the EC2 instance (Amazon Linux 2023) after creating the SSM parameters listed in the README.
set -euo pipefail
REGION="${AWS_REGION:-ap-south-1}"; REPO="${ECR_REPO:-fnol-agent}"
ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
IMAGE="${ACCOUNT}.dkr.ecr.${REGION}.amazonaws.com/${REPO}:latest"
ssm() { aws ssm get-parameter --name "/fnol/$1" --with-decryption --query Parameter.Value --output text --region "$REGION"; }

sudo dnf install -y docker && sudo systemctl enable --now docker
aws ecr get-login-password --region "$REGION" | sudo docker login --username AWS --password-stdin "${ACCOUNT}.dkr.ecr.${REGION}.amazonaws.com"
sudo mkdir -p /var/lib/fnol && sudo chown 10001 /var/lib/fnol

sudo tee /etc/fnol.env >/dev/null <<ENV
LLM_BACKEND=bedrock
AWS_REGION=${REGION}
BEDROCK_MODEL_ID=${BEDROCK_MODEL_ID:?export BEDROCK_MODEL_ID first}
API_KEY=$(ssm api_key)
WA_VERIFY_TOKEN=$(ssm wa_verify_token)
WA_APP_SECRET=$(ssm wa_app_secret)
WA_ACCESS_TOKEN=$(ssm wa_access_token)
WA_PHONE_NUMBER_ID=${WA_PHONE_NUMBER_ID:?export WA_PHONE_NUMBER_ID first}
FNOL_DB=/var/lib/fnol/fnol.db
ENV
sudo chmod 600 /etc/fnol.env

sudo docker pull "$IMAGE"
sudo docker rm -f fnol 2>/dev/null || true
sudo docker run -d --name fnol --restart unless-stopped -p 127.0.0.1:8000:8000 --env-file /etc/fnol.env -v /var/lib/fnol:/var/lib/fnol \
  --log-driver=awslogs --log-opt awslogs-region="$REGION" --log-opt awslogs-group=/fnol --log-opt awslogs-create-group=true "$IMAGE"
sleep 5 && curl -s localhost:8000/health
