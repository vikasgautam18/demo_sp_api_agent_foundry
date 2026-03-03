# Axis Incident Agent

An AI-powered support agent built with [Azure AI Foundry](https://ai.azure.com/) that assists users with Azure Virtual Machine issues. The agent leverages SharePoint-grounded knowledge to answer questions and can log incidents to an Issue Management system via an Azure Function App.

## Features

- **SharePoint-Grounded Answers** — Retrieves validated information from SharePoint documentation to answer Azure VM questions accurately.
- **Issue Logging** — Creates incident tickets in an Issue Management system when users report problems that can't be resolved through documentation.
- **Multi-Turn Conversations** — Maintains conversation context across multiple exchanges for a natural dialogue experience.
- **User Feedback** — Thumbs up/down feedback buttons on every response, with optional comments stored in `feedback.json`.
- **Web UI (Chainlit)** — A polished chat interface via [Chainlit](https://docs.chainlit.io/) with tool execution steps, citation rendering, and feedback collection.
- **Console Mode** — A lightweight CLI version (`main.py`) for development and testing.

## Architecture

```
User ──► Chainlit UI (app.py) ──► Azure AI Foundry Agent
                                        │
                        ┌───────────────┼───────────────┐
                        ▼                               ▼
               SharePoint Grounding              Function Tool
               (knowledge retrieval)             (call_fn_app)
                                                        │
                                                        ▼
                                                Azure Function App
                                                        │
                                                        ▼
                                              Issue Management API
```

## Prerequisites

- **Python 3.10+**
- **Azure Subscription** with the following resources provisioned:
  - [Azure AI Foundry](https://ai.azure.com/) project with a model deployment (e.g., `gpt-4.1-mini`)
  - SharePoint connection configured in the AI Foundry project
  - Azure Function App with an HTTP trigger for issue logging
  - Issue Management backend API
- **Azure CLI** installed and authenticated (`az login`)

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/<your-org>/foundry-sp-demo.git
cd foundry-sp-demo
```

### 2. Create a virtual environment

```bash
python -m venv fenv
source fenv/bin/activate        # Linux / macOS
# fenv\Scripts\activate         # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Copy the sample file and fill in your values:

```bash
cp .env_sample .env
```

Edit `.env` with your Azure resource details. See [`.env_sample`](.env_sample) for descriptions of each variable.

| Variable | Description |
|---|---|
| `FOUNDRY_PROJECT_ENDPOINT` | Azure AI Foundry project endpoint URL |
| `FOUNDRY_MODEL_DEPLOYMENT_NAME` | Name of the deployed model (e.g., `gpt-4.1-mini`) |
| `SHAREPOINT_PROJECT_CONNECTION_NAME` | SharePoint connection name in AI Foundry |
| `FUNCTION_APP_URL` | Azure Function App HTTP trigger URL |
| `FUNCTION_APP_KEY` | Host key for the Azure Function App |
| `ISSUE_MANAGEMENT_URL` | Issue Management backend API endpoint |

### 5. Authenticate with Azure

```bash
az login
```

The application uses `DefaultAzureCredential`, which will try Azure CLI credentials locally and Managed Identity when deployed.

## Running Locally

### Web UI (Chainlit)

```bash
chainlit run app.py --host 0.0.0.0 --port 8000
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

### Console Mode

```bash
python main.py
```

Type messages at the `You:` prompt. Type `exit` to quit.

## Deploying to Azure Web App

### 1. Create an Azure Web App

```bash
az webapp create \
  --resource-group <your-rg> \
  --plan <your-app-service-plan> \
  --name <your-webapp-name> \
  --runtime "PYTHON:3.12"
```

### 2. Configure App Settings

Set all environment variables from `.env` as app settings:

```bash
az webapp config appsettings set \
  --resource-group <your-rg> \
  --name <your-webapp-name> \
  --settings \
    FOUNDRY_PROJECT_ENDPOINT="<value>" \
    FOUNDRY_MODEL_DEPLOYMENT_NAME="<value>" \
    SHAREPOINT_PROJECT_CONNECTION_NAME="<value>" \
    FUNCTION_APP_URL="<value>" \
    FUNCTION_APP_KEY="<value>" \
    ISSUE_MANAGEMENT_URL="<value>" \
    SCM_DO_BUILD_DURING_DEPLOYMENT="true" \
    WEBSITES_PORT="8000"
```

### 3. Configure Startup Command

```bash
az webapp config set \
  --resource-group <your-rg> \
  --name <your-webapp-name> \
  --startup-file "startup.sh"
```

### 4. Enable Managed Identity

Grant the Web App's managed identity access to your Azure AI Foundry resource:

```bash
az webapp identity assign \
  --resource-group <your-rg> \
  --name <your-webapp-name>
```

Then assign the appropriate role (e.g., `Cognitive Services User`) on your AI Foundry resource.

### 5. Deploy

```bash
az webapp deploy \
  --resource-group <your-rg> \
  --name <your-webapp-name> \
  --src-path . \
  --type zip
```

## Project Structure

```
├── app.py              # Chainlit web UI application
├── main.py             # Console-based CLI application
├── demo.py             # Standalone demo script (basic agent usage)
├── test.py             # Simple test/reference script
├── chainlit.md         # Chainlit welcome screen content
├── startup.sh          # Azure Web App startup script
├── requirements.txt    # Python dependencies
├── .env_sample         # Environment variable template with instructions
├── .env                # Local environment variables (not committed)
├── .gitignore          # Git ignore rules
├── feedback.json       # User feedback data (auto-created, not committed)
└── README.md           # This file
```

## Feedback

When running the Chainlit UI, each agent response includes 👍/👎 buttons. Clicking either prompts for an optional comment. Feedback entries are appended to `feedback.json` in the project root with the following structure:

```json
[
  {
    "timestamp": "2026-02-27T18:30:00.000000+00:00",
    "user_input": "How do I resize an Azure VM?",
    "agent_response": "To resize an Azure VM...",
    "rating": "positive",
    "comment": "Very helpful, thanks!"
  }
]
```

## License

See [LICENSE](LICENSE) for details.