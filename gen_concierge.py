import json
import uuid
from pathlib import Path

_COUNTER = 0


def nid() -> str:
    global _COUNTER
    _COUNTER += 1
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"kortex-concierge-pro-v1-{_COUNTER}"))


nodes = []


def node(name, typ, ver, pos, params, **extra):
    n = {
        "parameters": params,
        "id": nid(),
        "name": name,
        "type": typ,
        "typeVersion": ver,
        "position": pos,
    }
    n.update(extra)
    nodes.append(n)
    return name


def sticky(title, body, pos, w, h, color):
    nodes.append(
        {
            "parameters": {
                "content": f"## {title}\n{body}",
                "height": h,
                "width": w,
                "color": color,
            },
            "id": nid(),
            "name": f"Note: {title}",
            "type": "n8n-nodes-base.stickyNote",
            "typeVersion": 1,
            "position": pos,
        }
    )


CFG = "$('Business_Config').first().json"

# ---------- Sticky notes ----------
sticky(
    "1 · Inputs (Telegram + Website)",
    "Telegram text/voice and website chat (POST JSON `{session_id, message, name}` to the webhook) are normalised into one format.\n\n🔑 Connect: **Telegram Bot** credential.",
    [-1400, -260],
    900,
    620,
    3,
)
sticky(
    "2 · Business_Config (clone per client)",
    "Edit ONLY this node to set up a new client: name, type, tone, owner Telegram chat ID, Sheet URLs, Calendar ID, high-value threshold.",
    [-460, -260],
    300,
    620,
    4,
)
sticky(
    "3 · Voice → Text",
    "Telegram voice notes are downloaded and transcribed with Google Gemini 2.5 Flash.\n\n🔑 Connect: **Telegram Bot**, **Google Gemini (PaLM) API**.",
    [-120, -260],
    840,
    620,
    5,
)
sticky(
    "4 · AI Concierge Agent",
    "Multilingual agent (AR / DE / EN, same language & tone as the guest). Memory per chat. Tools (🔑 each needs a credential): knowledge_base + log_lead = Google Sheets, check_availability + create_booking = Google Calendar.\n\n🔑 Connect: **Google Gemini (PaLM) API**, **Google Sheets OAuth2**, **Google Calendar OAuth2**.",
    [760, -260],
    1100,
    900,
    6,
)
sticky(
    "5 · Reply + Owner Escalation",
    "Replies on the right channel. If the agent flags `[[ESCALATE: ...]]` (human requested, complaint, high-value booking) the owner gets an instant Telegram summary.",
    [1900, -260],
    900,
    620,
    2,
)
sticky(
    "0 · KORTEX Labs",
    "KORTEX AI Concierge Pro v1 – multilingual (AR/DE/EN) booking & support agent.\nDemo: lab-kortex.netlify.app",
    [-1400, -420],
    900,
    140,
    7,
)
sticky(
    "6 · Error Alerts",
    "Set Workflow Settings → **Error Workflow** = this workflow, so any failed node triggers this branch.\n\nReplace `YOUR_ADMIN_CHAT_ID`.",
    [-1400, 500],
    700,
    320,
    1,
)

# ---------- 1. Inputs ----------
node(
    "🔑 Telegram Trigger",
    "n8n-nodes-base.telegramTrigger",
    1.1,
    [-1340, -100],
    {"updates": ["message"], "additionalFields": {}},
    webhookId=nid(),
)
node(
    "Normalize Telegram",
    "n8n-nodes-base.code",
    2,
    [-1100, -100],
    {
        "jsCode": """const asStr = (v) => (typeof v === 'string' ? v.trim() : '');
const asId = (v) => (typeof v === 'string' ? v.trim() : (typeof v === 'number' && Number.isFinite(v) ? String(v) : ''));
const m = ($json.message && typeof $json.message === 'object' && !Array.isArray($json.message)) ? $json.message : {};
const from = (m.from && typeof m.from === 'object') ? m.from : {};
const chat = (m.chat && typeof m.chat === 'object') ? m.chat : {};
const voice = (m.voice && typeof m.voice === 'object') ? m.voice : {};
const audio = (m.audio && typeof m.audio === 'object') ? m.audio : {};
return [{ json: {
  channel: 'telegram',
  chat_id: asId(chat.id),
  user_name: [asStr(from.first_name), asStr(from.last_name)].filter(Boolean).join(' ') || 'Guest',
  text: asStr(m.text) || asStr(m.caption),
  voice_file_id: asStr(voice.file_id) || asStr(audio.file_id)
}}];"""
    },
)
node(
    "Website Chat Webhook",
    "n8n-nodes-base.webhook",
    2,
    [-1340, 140],
    {
        "httpMethod": "POST",
        "path": "kortex-concierge",
        "responseMode": "responseNode",
        "options": {},
    },
    webhookId=nid(),
)
node(
    "Normalize Website",
    "n8n-nodes-base.code",
    2,
    [-1100, 140],
    {
        "jsCode": """const asStr = (v) => (typeof v === 'string' ? v.trim() : '');
const asId = (v) => (typeof v === 'string' ? v.trim() : (typeof v === 'number' && Number.isFinite(v) ? String(v) : ''));
const b = ($json.body && typeof $json.body === 'object' && !Array.isArray($json.body)) ? $json.body : {};
const execId = (typeof $execution !== 'undefined' && $execution?.id) ? asId($execution.id) : '';
const fallbackSession = 'web-' + (execId || (Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8)));
const rawSession = asId(b.session_id) || asId(b.chat_id);
return [{ json: {
  channel: 'web',
  chat_id: rawSession || fallbackSession,
  user_name: asStr(b.name) || 'Website guest',
  text: asStr(b.message),
  voice_file_id: ''
}}];"""
    },
)


# ---------- 2. Config ----------
def a(name, value, typ="string"):
    return {"id": nid(), "name": name, "value": value, "type": typ}


node(
    "Business_Config",
    "n8n-nodes-base.set",
    3.4,
    [-380, 20],
    {
        "mode": "manual",
        "includeOtherFields": True,
        "assignments": {
            "assignments": [
                a("business_name", "Al-Sham Lounge Stuttgart"),
                a("business_type", "upscale Levantine & Mediterranean restaurant and lounge"),
                a("tone", "warm Levantine hospitality, elegant and attentive, concise; in German always use Sie"),
                a("owner_chat_id", "YOUR_OWNER_TELEGRAM_CHAT_ID"),
                a("knowledge_sheet_url", "https://docs.google.com/spreadsheets/d/PASTE_KNOWLEDGE_SHEET_ID"),
                a("leads_sheet_url", "https://docs.google.com/spreadsheets/d/PASTE_LEADS_SHEET_ID"),
                a("calendar_id", "primary"),
                a("timezone", "Europe/Berlin"),
                a("booking_duration_minutes", 120, "number"),
                a("high_value_party_size", 8, "number"),
                a("currency", "EUR"),
                a("service_languages", "German, Arabic, English"),
                a("city", "Stuttgart"),
                a(
                    "booking_note",
                    "Tables are held for 15 minutes. Groups of 8+ and private lounge bookings are confirmed personally by the manager.",
                ),
            ]
        },
        "options": {},
    },
)

# ---------- 3. Voice & Empty Guard ----------
node(
    "Is Voice Note?",
    "n8n-nodes-base.if",
    2.2,
    [-80, 20],
    {
        "conditions": {
            "options": {
                "caseSensitive": True,
                "leftValue": "",
                "typeValidation": "loose",
                "version": 2,
            },
            "conditions": [
                {
                    "id": nid(),
                    "leftValue": "={{ $json.voice_file_id }}",
                    "rightValue": "",
                    "operator": {
                        "type": "string",
                        "operation": "notEmpty",
                        "singleValue": True,
                    },
                }
            ],
            "combinator": "and",
        },
        "options": {},
    },
)
node(
    "🔑 Download Voice",
    "n8n-nodes-base.telegram",
    1.2,
    [140, -100],
    {
        "resource": "file",
        "fileId": "={{ $json.voice_file_id }}",
        "additionalFields": {},
    },
)
node(
    "🔑 Gemini Transcribe",
    "@n8n/n8n-nodes-langchain.googleGemini",
    1,
    [340, -100],
    {
        "resource": "audio",
        "operation": "transcribe",
        "modelId": {
            "__rl": True,
            "mode": "id",
            "value": "models/gemini-2.5-flash",
        },
        "inputType": "binary",
        "binaryPropertyName": "data",
        "options": {},
    },
)
node(
    "Use Transcript",
    "n8n-nodes-base.set",
    3.4,
    [540, -100],
    {
        "mode": "manual",
        "includeOtherFields": False,
        "assignments": {
            "assignments": [
                a("channel", f"={{{{ {CFG}.channel }}}}"),
                a("chat_id", f"={{{{ {CFG}.chat_id }}}}"),
                a("user_name", f"={{{{ {CFG}.user_name }}}}"),
                a(
                    "text",
                    "={{ [$json.text, $json.content?.parts?.[0]?.text, $json.candidates?.[0]?.content?.parts?.[0]?.text].find((v) => typeof v === 'string' && v.trim())?.trim() || '' }}",
                ),
            ]
        },
        "options": {},
    },
)
node(
    "Has Text?",
    "n8n-nodes-base.if",
    2.2,
    [700, 20],
    {
        "conditions": {
            "options": {
                "caseSensitive": True,
                "leftValue": "",
                "typeValidation": "loose",
                "version": 2,
            },
            "conditions": [
                {
                    "id": nid(),
                    "leftValue": "={{ ($json.text || '').trim() }}",
                    "rightValue": "",
                    "operator": {
                        "type": "string",
                        "operation": "notEmpty",
                        "singleValue": True,
                    },
                }
            ],
            "combinator": "and",
        },
        "options": {},
    },
)
node(
    "Empty Input Fallback",
    "n8n-nodes-base.code",
    2,
    [1360, -160],
    {
        "jsCode": """const cfg = $('Business_Config').first().json;
return [{ json: {
  reply: 'Please send a text or voice message so I can assist you.',
  channel: cfg.channel,
  chat_id: cfg.chat_id,
  user_name: cfg.user_name || 'Guest',
  guest_message: '',
  escalate: false,
  escalate_reason: '',
  escalate_summary: ''
}}];"""
    },
)

# ---------- 4. Agent ----------
system = (
    f"=You are the personal concierge of {{{{ {CFG}.business_name }}}}, a {{{{ {CFG}.business_type }}}}. "
    f"Your tone: {{{{ {CFG}.tone }}}}. Sound like a real, attentive staff member, never like a robot.\n"
    f"Current date and time: {{{{ $now.setZone({CFG}.timezone).toFormat('cccc, dd.MM.yyyy HH:mm') }}}} ({{{{ {CFG}.timezone }}}}).\n"
    f"Guest name: {{{{ {CFG}.user_name }}}}. Channel: {{{{ {CFG}.channel }}}}.\n"
    f"City: {{{{ {CFG}.city }}}}. All prices are in {{{{ {CFG}.currency }}}}. Service languages: {{{{ {CFG}.service_languages }}}}.\n"
    f"House rule for bookings: {{{{ {CFG}.booking_note }}}}\n\n"
    "LANGUAGE\n"
    "- Detect the language of the guest's latest message (Arabic, German or English) and always reply in that same language.\n"
    "- In Arabic, mirror the guest's style: if they write in a dialect (Levantine, Gulf, Egyptian...), answer in a natural matching dialect; if they write Modern Standard Arabic, answer in MSA.\n"
    "- In German, use 'Sie' unless the guest uses 'du'.\n\n"
    "FACTS\n"
    "- Never invent menu items, prices, services or opening hours. Always look them up with the knowledge_base tool. If something is not in the knowledge base, say you will check with the team.\n\n"
    "BOOKINGS\n"
    "1. Collect: full name, phone number, date and time, party size (restaurant) or service (clinic/salon).\n"
    f"2. Check the requested slot with check_availability. Each booking lasts {{{{ {CFG}.booking_duration_minutes }}}} minutes.\n"
    "3. If free, repeat all details and ask for a short confirmation. Only after the guest confirms, call create_booking.\n"
    "4. If busy, offer the two nearest free times.\n\n"
    "CRM\n"
    "- Call log_lead once for every booking, order, or serious inquiry, with a one-line summary.\n\n"
    "ESCALATION\n"
    f"- If the guest asks for a human, complains, is upset, or confirms a booking with party size >= {{{{ {CFG}.high_value_party_size }}}}, "
    "add at the very end of your reply one line exactly in this format: [[ESCALATE: <reason> | <short summary for the owner in English>]]\n"
    "- Never mention this marker to the guest.\n\n"
    "STYLE\n"
    "- Short messages (max 4 sentences), no long lists unless asked, emojis only if the guest uses them."
)

node(
    "KORTEX Concierge Agent",
    "@n8n/n8n-nodes-langchain.agent",
    1.7,
    [940, 20],
    {
        "promptType": "define",
        "text": "={{ $json.text }}",
        "options": {"systemMessage": system, "maxIterations": 8},
    },
)
node(
    "🔑 Gemini Chat Model",
    "@n8n/n8n-nodes-langchain.lmChatGoogleGemini",
    1,
    [800, 300],
    {"modelName": "models/gemini-2.5-flash", "options": {"temperature": 0.4}},
)
node(
    "Memory per Chat",
    "@n8n/n8n-nodes-langchain.memoryBufferWindow",
    1.3,
    [960, 300],
    {
        "sessionIdType": "customKey",
        "sessionKey": f"={{{{ {CFG}.channel }}}}_{{{{ {CFG}.chat_id }}}}",
        "contextWindowLength": 20,
    },
)
node(
    "knowledge_base",
    "n8n-nodes-base.googleSheetsTool",
    4.5,
    [1120, 300],
    {
        "descriptionType": "manual",
        "toolDescription": "Read the business knowledge base: menu/services, prices, opening hours, address and FAQs. Use it before answering any factual question.",
        "documentId": {
            "__rl": True,
            "mode": "url",
            "value": f"={{{{ {CFG}.knowledge_sheet_url }}}}",
        },
        "sheetName": {"__rl": True, "mode": "name", "value": "Knowledge"},
        "options": {},
    },
)
node(
    "check_availability",
    "n8n-nodes-base.googleCalendarTool",
    1.3,
    [1280, 300],
    {
        "descriptionType": "manual",
        "toolDescription": "Check which time slots are already booked in the business calendar between two ISO date-times.",
        "resource": "calendar",
        "calendar": {
            "__rl": True,
            "mode": "id",
            "value": f"={{{{ {CFG}.calendar_id }}}}",
        },
        "timeMin": "={{ $fromAI('start_time', 'Start of the period to check, ISO 8601 with timezone', 'string') }}",
        "timeMax": "={{ $fromAI('end_time', 'End of the period to check, ISO 8601 with timezone', 'string') }}",
        "options": {
            "outputFormat": "bookedSlots",
            "timezone": {
                "__rl": True,
                "mode": "id",
                "value": f"={{{{ {CFG}.timezone }}}}",
            },
        },
    },
)
node(
    "create_booking",
    "n8n-nodes-base.googleCalendarTool",
    1.3,
    [1440, 300],
    {
        "descriptionType": "manual",
        "toolDescription": "Create a confirmed booking in the calendar. Only call after the guest explicitly confirmed all details.",
        "calendar": {
            "__rl": True,
            "mode": "id",
            "value": f"={{{{ {CFG}.calendar_id }}}}",
        },
        "start": "={{ $fromAI('start', 'Booking start, ISO 8601 with timezone', 'string') }}",
        "end": "={{ $fromAI('end', 'Booking end, ISO 8601 with timezone', 'string') }}",
        "additionalFields": {
            "summary": "={{ $fromAI('title', 'e.g. Table for 4 - Name', 'string') }}",
            "description": "={{ $fromAI('details', 'Name, phone, party size or service, notes, channel', 'string') }}",
        },
    },
)

cols = ["timestamp", "channel", "chat_id", "name", "phone", "type", "details", "status"]
node(
    "log_lead",
    "n8n-nodes-base.googleSheetsTool",
    4.5,
    [1600, 300],
    {
        "descriptionType": "manual",
        "toolDescription": "Log an inquiry, booking or order into the Leads & Bookings sheet.",
        "operation": "append",
        "documentId": {
            "__rl": True,
            "mode": "url",
            "value": f"={{{{ {CFG}.leads_sheet_url }}}}",
        },
        "sheetName": {"__rl": True, "mode": "name", "value": "Leads & Bookings"},
        "columns": {
            "mappingMode": "defineBelow",
            "value": {
                "timestamp": "={{ $now.toISO() }}",
                "channel": f"={{{{ {CFG}.channel }}}}",
                "chat_id": f"={{{{ {CFG}.chat_id }}}}",
                "name": "={{ $fromAI('name', 'Guest full name', 'string') }}",
                "phone": "={{ $fromAI('phone', 'Guest phone number, empty if unknown', 'string') }}",
                "type": "={{ $fromAI('type', 'inquiry, booking, order or complaint', 'string') }}",
                "details": "={{ $fromAI('details', 'One-line summary', 'string') }}",
                "status": "={{ $fromAI('status', 'new, confirmed or escalated', 'string') }}",
            },
            "matchingColumns": [],
            "schema": [
                {
                    "id": c,
                    "displayName": c,
                    "required": False,
                    "defaultMatch": False,
                    "display": True,
                    "type": "string",
                    "canBeUsedToMatch": True,
                }
                for c in cols
            ],
        },
        "options": {},
    },
)

# ---------- 5. Reply + escalation ----------
node(
    "Parse Reply",
    "n8n-nodes-base.code",
    2,
    [1960, 20],
    {
        "jsCode": """const asStr = (v) => (typeof v === 'string' ? v.trim() : '');
const cfg = $('Business_Config').first().json;
let transcript = '';
try { transcript = asStr($('Use Transcript').first().json.text); } catch (_) {}
const guest_message = asStr(cfg.text) || transcript || '(voice note)';
const out = typeof $json.output === 'string' ? $json.output : '';
const m = out.match(/\\[\\[ESCALATE:\\s*([^|\\]]*)\\|?\\s*([^\\]]*)\\]\\]/i);
const cleaned = out.replace(/\\[\\[ESCALATE:[^\\]]*\\]\\]/gi, '').trim();
const reply = cleaned || 'Thank you! A team member will follow up with you shortly.';
return [{ json: {
  reply,
  channel: cfg.channel,
  chat_id: cfg.chat_id,
  user_name: cfg.user_name,
  guest_message,
  escalate: !!m,
  escalate_reason: m ? m[1].trim() : '',
  escalate_summary: m ? m[2].trim() : ''
}}];"""
    },
)
node(
    "Channel?",
    "n8n-nodes-base.if",
    2.2,
    [2180, -80],
    {
        "conditions": {
            "options": {
                "caseSensitive": True,
                "leftValue": "",
                "typeValidation": "loose",
                "version": 2,
            },
            "conditions": [
                {
                    "id": nid(),
                    "leftValue": "={{ $json.channel }}",
                    "rightValue": "telegram",
                    "operator": {"type": "string", "operation": "equals"},
                }
            ],
            "combinator": "and",
        },
        "options": {},
    },
)
node(
    "🔑 Reply on Telegram",
    "n8n-nodes-base.telegram",
    1.2,
    [2420, -160],
    {
        "chatId": "={{ $json.chat_id }}",
        "text": "={{ $json.reply }}",
        "additionalFields": {"appendAttribution": False},
    },
)
node(
    "Reply to Website",
    "n8n-nodes-base.respondToWebhook",
    1.1,
    [2420, 0],
    {
        "respondWith": "json",
        "responseBody": "={{ { reply: $json.reply, session_id: $json.chat_id } }}",
        "options": {},
    },
)
node(
    "Escalate?",
    "n8n-nodes-base.if",
    2.2,
    [2180, 160],
    {
        "conditions": {
            "options": {
                "caseSensitive": True,
                "leftValue": "",
                "typeValidation": "loose",
                "version": 2,
            },
            "conditions": [
                {
                    "id": nid(),
                    "leftValue": "={{ $json.escalate }}",
                    "rightValue": "",
                    "operator": {
                        "type": "boolean",
                        "operation": "true",
                        "singleValue": True,
                    },
                }
            ],
            "combinator": "and",
        },
        "options": {},
    },
)
node(
    "🔑 Owner Alert (Telegram)",
    "n8n-nodes-base.telegram",
    1.2,
    [2420, 160],
    {
        "chatId": f"={{{{ {CFG}.owner_chat_id }}}}",
        "text": (
            f"=🚨 {{{{ {CFG}.business_name }}}} – action needed\n\n"
            "Reason: {{ $json.escalate_reason }}\n"
            "Guest: {{ $json.user_name }} ({{ $json.channel }}, ID {{ $json.chat_id }})\n"
            "Summary: {{ $json.escalate_summary }}\n\n"
            "Last message:\n"
            "\"{{ $json.guest_message }}\""
        ),
        "additionalFields": {"appendAttribution": False},
    },
)

# ---------- 6. Errors ----------
node("Error Trigger", "n8n-nodes-base.errorTrigger", 1, [-1340, 640], {})
node(
    "🔑 Admin Error Alert",
    "n8n-nodes-base.telegram",
    1.2,
    [-1100, 640],
    {
        "chatId": "YOUR_ADMIN_CHAT_ID",
        "text": (
            "=⚠️ n8n error in {{ $json.workflow?.name || 'KORTEX_AI_Concierge_Pro_v1' }}\n"
            "Node: {{ $json.execution?.lastNodeExecuted || 'unknown' }}\n"
            "Error: {{ $json.execution?.error?.message || 'Unknown error' }}\n"
            "Execution: {{ $json.execution?.url || ('local execution ' + ($json.execution?.id || 'n/a')) }}"
        ),
        "additionalFields": {"appendAttribution": False},
    },
)

# ---------- Connections ----------
def c(src, dst, typ="main", idx=0):
    return src, dst, typ, idx


links = [
    c("🔑 Telegram Trigger", "Normalize Telegram"),
    c("Website Chat Webhook", "Normalize Website"),
    c("Normalize Telegram", "Business_Config"),
    c("Normalize Website", "Business_Config"),
    c("Business_Config", "Is Voice Note?"),
    c("🔑 Download Voice", "🔑 Gemini Transcribe"),
    c("🔑 Gemini Transcribe", "Use Transcript"),
    c("Use Transcript", "Has Text?"),
    c("Empty Input Fallback", "Channel?"),
    c("KORTEX Concierge Agent", "Parse Reply"),
    c("Parse Reply", "Channel?"),
    c("Parse Reply", "Escalate?"),
    c("Error Trigger", "🔑 Admin Error Alert"),
]

conn = {}


def add(src, dst, typ="main", out=0):
    conn.setdefault(src, {}).setdefault(typ, [])
    while len(conn[src][typ]) <= out:
        conn[src][typ].append([])
    conn[src][typ][out].append({"node": dst, "type": typ, "index": 0})


for s, d, t, i in links:
    add(s, d, t, i)

add("Is Voice Note?", "🔑 Download Voice", out=0)
add("Is Voice Note?", "Has Text?", out=1)
add("Has Text?", "KORTEX Concierge Agent", out=0)
add("Has Text?", "Empty Input Fallback", out=1)
add("Channel?", "🔑 Reply on Telegram", out=0)
add("Channel?", "Reply to Website", out=1)
add("Escalate?", "🔑 Owner Alert (Telegram)", out=0)
add("🔑 Gemini Chat Model", "KORTEX Concierge Agent", "ai_languageModel")
add("Memory per Chat", "KORTEX Concierge Agent", "ai_memory")
for t in ["knowledge_base", "check_availability", "create_booking", "log_lead"]:
    add(t, "KORTEX Concierge Agent", "ai_tool")

wf = {
    "name": "KORTEX_AI_Concierge_Pro_v1",
    "nodes": nodes,
    "connections": conn,
    "settings": {
        "executionOrder": "v1",
        "saveManualExecutions": True,
        "errorWorkflow": "xWzj3KTN5S6xshoY",
    },
    "pinData": {},
}

# ---------- Integrity & Sanitization Assertions ----------
names = [n["name"] for n in nodes]
ids = [n["id"] for n in nodes]
assert len(names) == len(set(names)), "Duplicate node names detected"
assert len(ids) == len(set(ids)), "Duplicate node IDs detected"
name_set = set(names)
for s, v in conn.items():
    assert s in name_set, f"Unknown source node: {s}"
    for typ, outs in v.items():
        for o in outs:
            for link in o:
                assert link["node"] in name_set, f"Unknown target node: {link['node']}"

serialized = json.dumps(wf, ensure_ascii=False, indent=2)
assert ".item.json" not in serialized, "Fragile .item.json expression detected"
assert "YOUR_OWNER_TELEGRAM_CHAT_ID" in serialized, "Missing sanitized owner_chat_id placeholder"
assert "YOUR_ADMIN_CHAT_ID" in serialized, "Missing sanitized admin chatId placeholder"
assert '"credentials"' not in serialized, "Credential bindings must not appear in tracked repo workflow"

base_dir = Path(__file__).resolve().parent
out_paths = [
    base_dir / "workflows" / "KORTEX_AI_Concierge_Pro_v1.json",
    base_dir / "KORTEX_AI_Concierge_Pro_v1.json",
]
for path in out_paths:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(serialized, encoding="utf-8")

print(f"Generated {len(nodes)} nodes -> {[str(p) for p in out_paths]}")
