#!/bin/bash
# Azure Web App startup script
# Set PORT from Azure (defaults to 8000)
PORT="${PORT:-8000}"
python -m chainlit run app.py --host 0.0.0.0 --port "$PORT"
