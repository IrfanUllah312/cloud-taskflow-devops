#!/usr/bin/env bash
# Run once in Azure Cloud Shell (Bash), after reviewing the paid B1 plan.
set -euo pipefail
: "${AZURE_RESOURCE_GROUP:?Set resource group name}"
: "${AZURE_WEBAPP_NAME:?Set globally unique App Service name}"
: "${DOCKERHUB_USERNAME:?Set Docker Hub namespace}"
: "${INITIAL_TAG:?Set an already-published image tag}"
: "${SECRET_KEY:?Export a randomly generated secret; do not commit it}"
: "${ADMIN_PASSWORD:?Export a strong administrator password}"
LOCATION=${LOCATION:-eastus}
az group create --name "$AZURE_RESOURCE_GROUP" --location "$LOCATION" --output none
az appservice plan create --name "${AZURE_WEBAPP_NAME}-plan" --resource-group "$AZURE_RESOURCE_GROUP" \
  --is-linux --sku B1 --number-of-workers 1 --output none
az webapp create --name "$AZURE_WEBAPP_NAME" --resource-group "$AZURE_RESOURCE_GROUP" \
  --plan "${AZURE_WEBAPP_NAME}-plan" --deployment-container-image-name "$DOCKERHUB_USERNAME/taskflow:$INITIAL_TAG" --output none
az webapp update --name "$AZURE_WEBAPP_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --https-only true --output none
az webapp config set --name "$AZURE_WEBAPP_NAME" --resource-group "$AZURE_RESOURCE_GROUP" \
  --always-on true --generic-configurations '{"healthCheckPath":"/health"}' --output none
az webapp config appsettings set --name "$AZURE_WEBAPP_NAME" --resource-group "$AZURE_RESOURCE_GROUP" \
  --settings WEBSITES_PORT=8000 WEBSITES_ENABLE_APP_SERVICE_STORAGE=true \
  DATABASE_PATH=/home/data/taskflow.db COOKIE_SECURE=1 "SECRET_KEY=$SECRET_KEY" \
  "ADMIN_PASSWORD=$ADMIN_PASSWORD" "APP_VERSION=$INITIAL_TAG" DEPLOYED_BY=bootstrap --output none
az webapp log config --name "$AZURE_WEBAPP_NAME" --resource-group "$AZURE_RESOURCE_GROUP" \
  --docker-container-logging filesystem --output none
az webapp show --name "$AZURE_WEBAPP_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --query defaultHostName -o tsv
