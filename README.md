# ULTRON AI Concierge Pro

**Status:** In Progress  
**Author:** Mohamad Yamen Abdullah (Ultron Labs)

## Overview
Multilingual (**Arabic / German / English**) AI booking and customer support agent built on self-hosted **n8n**. Handles incoming client messages, answers FAQs, and manages appointment scheduling.

## Tech Stack
- **Orchestration:** Self-hosted n8n (`http://localhost:5678`)
- **Workflows:** `workflows/ULTRON_AI_Concierge_Pro_v1.json`
- **Generator Script:** `gen_concierge.py` (Python)
- **Channels:** WhatsApp Cloud API / Telegram

## Installation & Running
1. Start self-hosted n8n:
   ```powershell
   node "C:\ai\core\n8n\node_modules\n8n\bin\n8n" start
   ```
2. Open `http://localhost:5678` and import `workflows/ULTRON_AI_Concierge_Pro_v1.json`.
3. Configure credentials inside n8n UI (see `.env.example` for required keys).

## Environment Variables (Names Only)
- `N8N_BASIC_AUTH_USER`, `N8N_BASIC_AUTH_PASSWORD`, `N8N_ENCRYPTION_KEY`
- `OPENAI_API_KEY`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`
- `TELEGRAM_BOT_TOKEN`, `POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`

## Screenshots
Place screenshots in `./screenshots/`.
