# ULTRON AI Concierge Pro

**Status:** Active (n8n workflow `xWzj3KTN5S6xshoY` synced; local Ollama companion ready)  
**Author:** Mohamad Yamen Abdullah (Ultron Labs)

## Overview
Multilingual (**Arabic / German / English**) AI booking and guest concierge agent built on self-hosted **n8n** (`v2.48.5`) and **Google Gemini 2.5 Flash**. Handles Telegram text & voice notes as well as website chat webhooks, answers factual questions from Google Sheets, checks and creates bookings in Google Calendar, logs leads to Google Sheets, and escalates complaints or large-group bookings (`>= 8` guests) to the business owner via Telegram.

## Workflows & Files
- **`workflows/ULTRON_AI_Concierge_Pro_v1.json`** (mirrored identically at **`ULTRON_AI_Concierge_Pro_v1.json`**) — Sanitized production workflow using Google Gemini 2.5 Flash (`models/gemini-2.5-flash`), Telegram Bot, Google Sheets, and Google Calendar.
- **`workflows/ULTRON_AI_Concierge_Local_Ollama_v1.json`** — Offline-capable local demo workflow on `POST /webhook/ultron-concierge-local` using Ollama (`@n8n/n8n-nodes-langchain.lmChatOllama`, `model: qwen2.5:7b`).
- **`gen_concierge.py`** — Reproducible Python workflow generator producing both sanitized `ULTRON_AI_Concierge_Pro_v1.json` copies with graph integrity assertions.
- **`templates/knowledge_base_sample.csv`** — Sample rows for the Google Sheet `Knowledge` tab (`category,item,description,price_eur,currency,notes`).
- **`templates/leads_bookings_sample.csv`** — Header and sample rows matching `log_lead` (`timestamp,channel,chat_id,name,phone,type,details,status`).

## Architecture Flow (`ULTRON_AI_Concierge_Pro_v1`)
1. **Inputs:** `🔑 Telegram Trigger` + `Normalize Telegram` (`text` + `voice_file_id`) and `Website Chat Webhook` (`POST /webhook/ultron-concierge` expecting `{session_id, message, name}`) + `Normalize Website` (per-request unique fallback `session_id` when omitted).
2. **Client Config:** `Business_Config` holds client metadata (`business_name`, `business_type`, `tone`, `owner_chat_id`, `knowledge_sheet_url`, `leads_sheet_url`, `calendar_id`, `timezone`, `booking_duration_minutes`, `high_value_party_size`, `currency`, `service_languages`, `city`, `booking_note`). All downstream expressions reference `$('Business_Config').first().json`.
3. **Voice & Empty-Input Guard:**
   - `Is Voice Note?` TRUE -> `🔑 Download Voice` -> `🔑 Gemini Transcribe` -> `Use Transcript` -> `Has Text?`
   - `Is Voice Note?` FALSE -> `Has Text?`
   - `Has Text?` FALSE -> `Empty Input Fallback` -> `Channel?` (ensures website webhooks and Telegram chats always get a valid reply and never hang).
4. **AI Agent & Tools:** `ULTRON Concierge Agent` with `🔑 Gemini Chat Model`, `Memory per Chat`, `knowledge_base`, `check_availability`, `create_booking`, and `log_lead`.
5. **Reply, Escalation & Error Handling:** `Parse Reply` strips `[[ESCALATE: ...]]` markers (falling back cleanly if empty and preserving voice transcripts for alerts), routes to `🔑 Reply on Telegram` / `Reply to Website`, and notifies `🔑 Owner Alert (Telegram)` when escalated. `Error Trigger` -> `🔑 Admin Error Alert` handles workflow errors safely on localhost.

## Credential Checklist (n8n UI)
Never commit credentials, tokens, or personal Telegram chat IDs to git. Configure credentials inside the n8n UI (`http://127.0.0.1:5678`):

### Pro Workflow (`ULTRON_AI_Concierge_Pro_v1` / `xWzj3KTN5S6xshoY`)
1. **Telegram Bot (`telegramApi`)** — *Already linked in live n8n DB* as `Telegram account` (`lhbB7cRiC6w6Bu7D`) on all 5 Telegram nodes.
2. **Google Gemini (PaLM) API (`googlePalmApi`)** — *Required (missing in local DB)*: create with your `GEMINI_API_KEY` and bind to `🔑 Gemini Transcribe` and `🔑 Gemini Chat Model`.
3. **Google Sheets OAuth2 (`googleSheetsOAuth2Api`)** — *Required (missing in local DB)*: create and bind to `knowledge_base` and `log_lead`.
4. **Google Calendar OAuth2 (`googleCalendarOAuth2Api`)** — *Required (missing in local DB)*: create and bind to `check_availability` and `create_booking`.

### Local Ollama Companion (`ULTRON_AI_Concierge_Local_Ollama_v1`)
1. **Ollama (`ollamaApi`)** — *Required before live webhook execution (missing in local DB)*: create one Ollama credential pointing to Base URL `http://127.0.0.1:11434` and select it on `🔑 Ollama Chat Model` (`qwen2.5:7b`).

## Google Sheets Setup
1. Create a Google Sheet with two tabs (or two spreadsheets):
   - Tab `Knowledge`: import `templates/knowledge_base_sample.csv`.
   - Tab `Leads & Bookings`: import `templates/leads_bookings_sample.csv`.
2. In `Business_Config`, replace `PASTE_KNOWLEDGE_SHEET_ID` and `PASTE_LEADS_SHEET_ID` with your Sheet IDs, and replace `YOUR_OWNER_TELEGRAM_CHAT_ID` / `YOUR_ADMIN_CHAT_ID` with your Telegram chat IDs inside n8n (never commit personal IDs).

## Running, Importing & Testing Locally (Windows PowerShell)
The local n8n instance stores its SQLite database under `N8N_USER_FOLDER=C:\ai\core\n8n\data`.

```powershell
# 1. Regenerate sanitized Pro workflow JSONs
python gen_concierge.py

# 2. Run automated verification suite (JSON parity, n8n node types, JS code nodes, sanitization)
python -m unittest discover -s tests -v

# 3. Export or import workflow using the active n8n user folder
$env:N8N_USER_FOLDER='C:\ai\core\n8n\data'
node "C:\ai\core\n8n\node_modules\n8n\bin\n8n" export:workflow --id=xWzj3KTN5S6xshoY --output=concierge_backup.json
node "C:\ai\core\n8n\node_modules\n8n\bin\n8n" import:workflow --input=workflows\ULTRON_AI_Concierge_Local_Ollama_v1.json
```

Once activated in n8n UI, test the webhook endpoint:
```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:5678/webhook/ultron-concierge" -ContentType "application/json" -Body '{"session_id":"demo-1","name":"Guest","message":"Hallo, haben Sie am Samstag um 19 Uhr einen Tisch für 4 Personen?"}'
```

## Security Rules
- `.env`, `*.sqlite`, `out/`, and `.n8n/` are ignored via `.gitignore`.
- See `.env.example` for environment variable names only.
- Tracked workflow JSONs use `YOUR_OWNER_TELEGRAM_CHAT_ID` and `YOUR_ADMIN_CHAT_ID` placeholders so the repository is safe for public GitHub hosting.
