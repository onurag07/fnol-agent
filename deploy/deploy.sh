#!/usr/bin/env bash
# Build the image and push it to ECR.  Usage: AWS_REGION=ap-south-1 ./deploy/deploy.sh
set -euo pipefail
REGION="${AWS_REGION:-ap-south-1}"; REPO="${ECR_REPO:-fnol-agent}"
ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
REGISTRY="${ACCOUNT}.dkr.ecr.${REGION}.amazonaws.com"
aws ecr describe-repositories --repository-names "$REPO" --region "$REGION" >/dev/null 2>&1 || \
  aws ecr create-repository --repository-name "$REPO" --region "$REGION" --image-scanning-configuration scanOnPush=true >/dev/null
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REGISTRY"
docker build --platform linux/amd64 -t "$REPO:latest" .
docker tag "$REPO:latest" "$REGISTRY/$REPO:latest"
docker push "$REGISTRY/$REPO:latest"
echo "Pushed ${REGISTRY}/${REPO}:latest"
