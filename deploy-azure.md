# Deploying Axis Incident Agent to Azure Web App

This guide walks through deploying the Axis Incident Agent (Chainlit UI) to an Azure Web App using the Azure CLI.

## Prerequisites

- [Azure CLI](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli) installed and authenticated (`az login`)
- An Azure subscription with permissions to create resources
- The project code cloned locally

## Step 1 — Create an App Service Plan

Create a Linux-based App Service Plan. The **B1** SKU (Basic) is sufficient for testing; upgrade to **S1** or higher for production.

```bash
az appservice plan create --name demoplan --resource-group learning --sku B1 --is-linux
```

## Step 2 — Create the Web App

Create a Python 3.12 Web App on the plan created above.

```bash
az webapp create \
     --resource-group learning \
     --plan demoplan \
     --name axis-incident-app \
     --runtime "PYTHON:3.12"
```

## Step 3 — Configure App Settings

Set all required environment variables. These replace the local `.env` file when running in Azure.

| Setting | Purpose |
|---|---|
| `FOUNDRY_PROJECT_ENDPOINT` | Azure AI Foundry project endpoint |
| `FOUNDRY_MODEL_DEPLOYMENT_NAME` | Model deployment name (e.g., `gpt-4.1-mini`) |
| `SHAREPOINT_PROJECT_CONNECTION_NAME` | SharePoint connection in AI Foundry |
| `FUNCTION_APP_URL` | Azure Function App HTTP trigger URL |
| `FUNCTION_APP_KEY` | Host key for the Function App |
| `ISSUE_MANAGEMENT_URL` | Issue Management backend API |
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | Tells Azure to run `pip install -r requirements.txt` during deployment |
| `WEBSITES_PORT` | Port the Chainlit app listens on (8000) |

```bash
az webapp config appsettings set \
     --resource-group learning \
     --name axis-incident-app \
     --settings \
       FOUNDRY_PROJECT_ENDPOINT="https://vgd-demofoundry.services.ai.azure.com/api/projects/vgddemo" \
       FOUNDRY_MODEL_DEPLOYMENT_NAME="gpt-4.1-mini" \
       SHAREPOINT_PROJECT_CONNECTION_NAME="sharepoint_grounding_axis" \
       FUNCTION_APP_URL="https://demo-func-app.azurewebsites.net/api/http_post_trigger/" \
       FUNCTION_APP_KEY="<ADD YOUR KEY>" \
       ISSUE_MANAGEMENT_URL="https://jolly-smoke-114f382044074333b64ff1397e7c4d44.azurewebsites.net/issues" \
       SCM_DO_BUILD_DURING_DEPLOYMENT="true" \
       WEBSITES_PORT="8000"
```

## Step 4 — Set the Startup Command

Configure the Web App to use `startup.sh` which runs `chainlit run app.py --host 0.0.0.0 --port $PORT`.

```bash
az webapp config set \
     --resource-group learning \
     --name axis-incident-app \
     --startup-file "startup.sh"
```

## Step 5 — Enable Managed Identity

Assign a system-assigned managed identity so the Web App can authenticate with Azure AI Foundry without storing credentials.

```bash
az webapp identity assign \
     --resource-group learning \
     --name axis-incident-app
```

Note the `principalId` from the output (e.g., `a63faef6-492c-401e-abe8-ad9e2ffa29b6`), then grant it the **Cognitive Services User** role on the AI Foundry resource:

```bash
az role assignment create \
     --assignee a63faef6-492c-401e-abe8-ad9e2ffa29b6 \
     --role "Cognitive Services User" \
     --scope /subscriptions/5a0a3358-3563-4993-a894-5ec2bca1bf5e/resourceGroups/learning/providers/Microsoft.CognitiveServices/accounts/vgd-demofoundry
```

> **Note:** Replace the `--assignee` value with the `principalId` returned from the identity assignment command above.

## Step 6 — Package and Deploy

Create a zip of the project (excluding local-only files) and deploy it.

```bash
zip -r deploy.zip . \
     -x ".git/*" "fenv/*" "__pycache__/*" ".env" "feedback.json" "*.pyc"

az webapp deploy \
     --resource-group learning \
     --name axis-incident-app \
     --src-path deploy.zip \
     --type zip
```

## Step 7 — Verify

Open the deployed app in your browser:

👉 **https://axis-incident-app.azurewebsites.net**

To stream logs for debugging:

```bash
az webapp log tail --resource-group learning --name axis-incident-app
```

## Troubleshooting

| Issue | Fix |
|---|---|
| "Application Error" page | Check logs with `az webapp log tail` |
| 401/403 from AI Foundry | Verify managed identity role assignment (Step 5) |
| App not responding | Ensure `WEBSITES_PORT=8000` and `startup.sh` are set correctly |
| Dependencies missing | Confirm `SCM_DO_BUILD_DURING_DEPLOYMENT=true` is set |
| Slow cold start | Enable **Always On**: `az webapp config set --resource-group learning --name axis-incident-app --always-on true` |