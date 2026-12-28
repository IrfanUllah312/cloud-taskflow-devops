#!/usr/bin/env bash
set -euo pipefail
: "${AZURE_RESOURCE_GROUP:?Set AZURE_RESOURCE_GROUP}"
: "${AZURE_WEBAPP_NAME:?Set AZURE_WEBAPP_NAME}"
: "${IMAGE:?Set immutable Docker Hub image reference}"
: "${RELEASE:?Set expected release}"
: "${DEPLOYED_BY:?Set deployment source}"
# Both pipelines call this same script and target the same configured App Service.
# Store ADMIN_PASSWORD and SECRET_KEY in App Service settings before deployment.
az webapp config container set --resource-group "$AZURE_RESOURCE_GROUP" --name "$AZURE_WEBAPP_NAME" \
  --container-image-name "$IMAGE" --container-registry-url https://index.docker.io --output none
az webapp config appsettings set --resource-group "$AZURE_RESOURCE_GROUP" --name "$AZURE_WEBAPP_NAME" \
  --settings "APP_VERSION=$RELEASE" "DEPLOYED_BY=$DEPLOYED_BY" --output none
az webapp restart --resource-group "$AZURE_RESOURCE_GROUP" --name "$AZURE_WEBAPP_NAME" --output none
HOST=$(az webapp show --resource-group "$AZURE_RESOURCE_GROUP" --name "$AZURE_WEBAPP_NAME" --query defaultHostName -o tsv)
python scripts/verify.py "https://$HOST" --version "$RELEASE"
