import json, uuid

def nid(): return str(uuid.uuid4())
nodes = []
def node(name, typ, ver, pos, params, **extra):
    n = {"parameters": params, "id": nid(), "name": name, "type": typ, "typeVersion": ver, "position": pos}
    n.update(extra); nodes.append(n); return name

def sticky(title, body, pos, w, h, color):
    nodes.append({"parameters": {"content": f"## {title}\n{body}", "height": h, "width": w, "color": color},
                  "id": nid(), "name": f"Note: {title}", "type": "n8n-nodes-base.stickyNote", "typeVersion": 1, "position": pos})

CFG = "$('Business_Config').item.json"

# ---------- Sticky notes ----------
sticky("1 · Inputs (Telegram + Website)",
       "Telegram text/voice and website chat (POST JSON `{session_id, message, name}` to the webhook) are normalised into one format.\n\n🔑 Connect: **Telegram Bot** credential.",
       [-1400, -260], 900, 620, 3)
sticky("2 · Business_Config (clone per client)",
       "Edit ONLY this node to set up a new client: name, type, tone, owner Telegram chat ID, Sheet URLs, Calendar ID, high-value threshold.",
       [-460, -260], 300, 620, 4)
sticky("3 · Voice → Text",
       "Telegram voice notes are downloaded and transcribed with OpenAI Whisper.\n\n🔑 Connect: **Telegram Bot**, **OpenAI API**.",
       [-120, -260], 760, 620, 5)
sticky("4 · AI Concierge Agent",
       "Multilingual agent (AR / DE / EN, same language & tone as the guest). Memory per chat. Tools (🔑 each needs a credential): knowledge_base + log_lead = Google Sheets, check_availability + create_booking = Google Calendar.\n\n🔑 Connect: **OpenAI API**, **Google Sheets OAuth2**, **Google Calendar OAuth2**.",
       [680, -260], 1100, 900, 6)
sticky("5 · Reply + Owner Escalation",
       "Replies on the right channel. If the agent flags `[[ESCALATE: ...]]` (human requested, complaint, high-value booking) the owner gets an instant Telegram summary.",
       [1820, -260], 900, 620, 2)
sticky("0 · ULTRON Labs", "ULTRON AI Concierge Pro v1 – multilingual (AR/DE/EN) booking & support agent.\nDemo: lab-ultron.netlify.app", [-1400, -420], 900, 140, 7)
sticky("6 · Error Alerts",
       "Set Workflow Settings → **Error Workflow** = this workflow, so any failed node triggers this branch.\n\nReplace `YOUR_ADMIN_CHAT_ID`.",
       [-1400, 500], 700, 320, 1)

# ---------- 1. Inputs ----------
node("🔑 Telegram Trigger", "n8n-nodes-base.telegramTrigger", 1.1, [-1340, -100],
     {"updates": ["message"], "additionalFields": {}}, webhookId=nid())
node("Normalize Telegram", "n8n-nodes-base.code", 2, [-1100, -100], {"jsCode":
"""const m = $json.message || {};
return [{ json: {
  channel: 'telegram',
  chat_id: String(m.chat?.id ?? ''),
  user_name: [m.from?.first_name, m.from?.last_name].filter(Boolean).join(' ') || 'Guest',
  text: m.text || m.caption || '',
  voice_file_id: m.voice?.file_id || m.audio?.file_id || ''
}}];"""})
node("Website Chat Webhook", "n8n-nodes-base.webhook", 2, [-1340, 140],
     {"httpMethod": "POST", "path": "ultron-concierge", "responseMode": "responseNode", "options": {}}, webhookId=nid())
node("Normalize Website", "n8n-nodes-base.code", 2, [-1100, 140], {"jsCode":
"""const b = $json.body || {};
return [{ json: {
  channel: 'web',
  chat_id: String(b.session_id || b.chat_id || 'web-anon'),
  user_name: b.name || 'Website guest',
  text: String(b.message || ''),
  voice_file_id: ''
}}];"""})

# ---------- 2. Config ----------
def a(name, value, typ="string"):
    return {"id": nid(), "name": name, "value": value, "type": typ}
node("Business_Config", "n8n-nodes-base.set", 3.4, [-380, 20], {
    "mode": "manual", "includeOtherFields": True,
    "assignments": {"assignments": [
        a("business_name", "Restaurant Al-Sham Stuttgart"),
        a("business_type", "restaurant"),
        a("tone", "warm, friendly, professional, concise"),
        a("owner_chat_id", "YOUR_OWNER_TELEGRAM_CHAT_ID"),
        a("knowledge_sheet_url", "https://docs.google.com/spreadsheets/d/YOUR_KNOWLEDGE_SHEET_ID"),
        a("leads_sheet_url", "https://docs.google.com/spreadsheets/d/YOUR_LEADS_SHEET_ID"),
        a("calendar_id", "primary"),
        a("timezone", "Europe/Berlin"),
        a("booking_duration_minutes", 90, "number"),
        a("high_value_party_size", 8, "number"),
    ]}, "options": {}})

# ---------- 3. Voice ----------
node("Is Voice Note?", "n8n-nodes-base.if", 2.2, [-80, 20], {
    "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                   "conditions": [{"id": nid(), "leftValue": "={{ $json.voice_file_id }}", "rightValue": "",
                                   "operator": {"type": "string", "operation": "notEmpty", "singleValue": True}}],
                   "combinator": "and"}, "options": {}})
node("🔑 Download Voice", "n8n-nodes-base.telegram", 1.2, [160, -100],
     {"resource": "file", "fileId": "={{ $json.voice_file_id }}", "additionalFields": {}})
node("🔑 Whisper Transcribe", "@n8n/n8n-nodes-langchain.openAi", 1.8, [380, -100],
     {"resource": "audio", "operation": "transcribe", "options": {}})
node("Use Transcript", "n8n-nodes-base.set", 3.4, [580, -100], {
    "mode": "manual", "includeOtherFields": False,
    "assignments": {"assignments": [
        a("channel", f"={{{{ {CFG}.channel }}}}"),
        a("chat_id", f"={{{{ {CFG}.chat_id }}}}"),
        a("user_name", f"={{{{ {CFG}.user_name }}}}"),
        a("text", "={{ $json.text }}"),
    ]}, "options": {}})

# ---------- 4. Agent ----------
system = ("=You are the personal concierge of {{ $('Business_Config').item.json.business_name }}, a {{ $('Business_Config').item.json.business_type }}. "
"Your tone: {{ $('Business_Config').item.json.tone }}. Sound like a real, attentive staff member, never like a robot.\n"
"Current date and time: {{ $now.setZone($('Business_Config').item.json.timezone).toFormat('cccc, dd.MM.yyyy HH:mm') }} ({{ $('Business_Config').item.json.timezone }}).\n"
"Guest name: {{ $('Business_Config').item.json.user_name }}. Channel: {{ $('Business_Config').item.json.channel }}.\n\n"
"LANGUAGE\n- Detect the language of the guest's latest message (Arabic, German or English) and always reply in that same language.\n"
"- In Arabic, mirror the guest's style: if they write in a dialect (Levantine, Gulf, Egyptian...), answer in a natural matching dialect; if they write Modern Standard Arabic, answer in MSA.\n"
"- In German, use 'Sie' unless the guest uses 'du'.\n\n"
"FACTS\n- Never invent menu items, prices, services or opening hours. Always look them up with the knowledge_base tool. If something is not in the knowledge base, say you will check with the team.\n\n"
"BOOKINGS\n1. Collect: full name, phone number, date and time, party size (restaurant) or service (clinic/salon).\n"
"2. Check the requested slot with check_availability. Each booking lasts {{ $('Business_Config').item.json.booking_duration_minutes }} minutes.\n"
"3. If free, repeat all details and ask for a short confirmation. Only after the guest confirms, call create_booking.\n"
"4. If busy, offer the two nearest free times.\n\n"
"CRM\n- Call log_lead once for every booking, order, or serious inquiry, with a one-line summary.\n\n"
"ESCALATION\n- If the guest asks for a human, complains, is upset, or confirms a booking with party size >= {{ $('Business_Config').item.json.high_value_party_size }}, "
"add at the very end of your reply one line exactly in this format: [[ESCALATE: <reason> | <short summary for the owner in English>]]\n"
"- Never mention this marker to the guest.\n\n"
"STYLE\n- Short messages (max 4 sentences), no long lists unless asked, emojis only if the guest uses them.")
node("ULTRON Concierge Agent", "@n8n/n8n-nodes-langchain.agent", 1.7, [860, 20], {
    "promptType": "define", "text": "={{ $json.text }}",
    "options": {"systemMessage": system, "maxIterations": 8}})
node("🔑 OpenAI Chat Model", "@n8n/n8n-nodes-langchain.lmChatOpenAi", 1.2, [720, 300],
     {"model": {"__rl": True, "mode": "list", "value": "gpt-4o-mini"}, "options": {"temperature": 0.4}})
node("Memory per Chat", "@n8n/n8n-nodes-langchain.memoryBufferWindow", 1.3, [880, 300],
     {"sessionIdType": "customKey",
      "sessionKey": "={{ $('Business_Config').item.json.channel }}_{{ $('Business_Config').item.json.chat_id }}",
      "contextWindowLength": 20})
node("knowledge_base", "n8n-nodes-base.googleSheetsTool", 4.5, [1040, 300], {
    "descriptionType": "manual",
    "toolDescription": "Read the business knowledge base: menu/services, prices, opening hours, address and FAQs. Use it before answering any factual question.",
    "documentId": {"__rl": True, "mode": "url", "value": "={{ $('Business_Config').item.json.knowledge_sheet_url }}"},
    "sheetName": {"__rl": True, "mode": "name", "value": "Knowledge"},
    "options": {}})
node("check_availability", "n8n-nodes-base.googleCalendarTool", 1.3, [1200, 300], {
    "descriptionType": "manual",
    "toolDescription": "Check which time slots are already booked in the business calendar between two ISO date-times.",
    "resource": "calendar",
    "calendar": {"__rl": True, "mode": "id", "value": "={{ $('Business_Config').item.json.calendar_id }}"},
    "timeMin": "={{ $fromAI('start_time', 'Start of the period to check, ISO 8601 with timezone', 'string') }}",
    "timeMax": "={{ $fromAI('end_time', 'End of the period to check, ISO 8601 with timezone', 'string') }}",
    "options": {"outputFormat": "bookedSlots", "timezone": {"__rl": True, "mode": "list", "value": "Europe/Berlin"}}})
node("create_booking", "n8n-nodes-base.googleCalendarTool", 1.3, [1360, 300], {
    "descriptionType": "manual",
    "toolDescription": "Create a confirmed booking in the calendar. Only call after the guest explicitly confirmed all details.",
    "calendar": {"__rl": True, "mode": "id", "value": "={{ $('Business_Config').item.json.calendar_id }}"},
    "start": "={{ $fromAI('start', 'Booking start, ISO 8601 with timezone', 'string') }}",
    "end": "={{ $fromAI('end', 'Booking end, ISO 8601 with timezone', 'string') }}",
    "additionalFields": {
        "summary": "={{ $fromAI('title', 'e.g. Table for 4 - Name', 'string') }}",
        "description": "={{ $fromAI('details', 'Name, phone, party size or service, notes, channel', 'string') }}"}})
cols = ["timestamp", "channel", "chat_id", "name", "phone", "type", "details", "status"]
node("log_lead", "n8n-nodes-base.googleSheetsTool", 4.5, [1520, 300], {
    "descriptionType": "manual",
    "toolDescription": "Log an inquiry, booking or order into the Leads & Bookings sheet.",
    "operation": "append",
    "documentId": {"__rl": True, "mode": "url", "value": "={{ $('Business_Config').item.json.leads_sheet_url }}"},
    "sheetName": {"__rl": True, "mode": "name", "value": "Leads & Bookings"},
    "columns": {"mappingMode": "defineBelow", "value": {
        "timestamp": "={{ $now.toISO() }}",
        "channel": "={{ $('Business_Config').item.json.channel }}",
        "chat_id": "={{ $('Business_Config').item.json.chat_id }}",
        "name": "={{ $fromAI('name', 'Guest full name', 'string') }}",
        "phone": "={{ $fromAI('phone', 'Guest phone number, empty if unknown', 'string') }}",
        "type": "={{ $fromAI('type', 'inquiry, booking, order or complaint', 'string') }}",
        "details": "={{ $fromAI('details', 'One-line summary', 'string') }}",
        "status": "={{ $fromAI('status', 'new, confirmed or escalated', 'string') }}"},
        "matchingColumns": [],
        "schema": [{"id": c, "displayName": c, "required": False, "defaultMatch": False, "display": True,
                    "type": "string", "canBeUsedToMatch": True} for c in cols]},
    "options": {}})

# ---------- 5. Reply + escalation ----------
node("Parse Reply", "n8n-nodes-base.code", 2, [1880, 20], {"jsCode":
"""const cfg = $('Business_Config').first().json;
let out = String($json.output || '');
const m = out.match(/\\[\\[ESCALATE:\\s*([^|\\]]*)\\|?\\s*([^\\]]*)\\]\\]/i);
const reply = out.replace(/\\[\\[ESCALATE:[^\\]]*\\]\\]/gi, '').trim();
return [{ json: {
  reply,
  channel: cfg.channel,
  chat_id: cfg.chat_id,
  user_name: cfg.user_name,
  guest_message: cfg.text || '(voice note)',
  escalate: !!m,
  escalate_reason: m ? m[1].trim() : '',
  escalate_summary: m ? m[2].trim() : ''
}}];"""})
node("Channel?", "n8n-nodes-base.if", 2.2, [2100, -80], {
    "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                   "conditions": [{"id": nid(), "leftValue": "={{ $json.channel }}", "rightValue": "telegram",
                                   "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"},
    "options": {}})
node("🔑 Reply on Telegram", "n8n-nodes-base.telegram", 1.2, [2340, -160],
     {"chatId": "={{ $json.chat_id }}", "text": "={{ $json.reply }}", "additionalFields": {"appendAttribution": False}})
node("Reply to Website", "n8n-nodes-base.respondToWebhook", 1.1, [2340, 0],
     {"respondWith": "json", "responseBody": "={{ { reply: $json.reply, session_id: $json.chat_id } }}", "options": {}})
node("Escalate?", "n8n-nodes-base.if", 2.2, [2100, 160], {
    "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                   "conditions": [{"id": nid(), "leftValue": "={{ $json.escalate }}", "rightValue": "",
                                   "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
                   "combinator": "and"}, "options": {}})
node("🔑 Owner Alert (Telegram)", "n8n-nodes-base.telegram", 1.2, [2340, 160], {
    "chatId": "={{ $('Business_Config').first().json.owner_chat_id }}",
    "text": "=🚨 {{ $('Business_Config').first().json.business_name }} – action needed\n\nReason: {{ $json.escalate_reason }}\nGuest: {{ $json.user_name }} ({{ $json.channel }}, ID {{ $json.chat_id }})\nSummary: {{ $json.escalate_summary }}\n\nLast message:\n\"{{ $json.guest_message }}\"",
    "additionalFields": {"appendAttribution": False}})

# ---------- 6. Errors ----------
node("Error Trigger", "n8n-nodes-base.errorTrigger", 1, [-1340, 640], {})
node("🔑 Admin Error Alert", "n8n-nodes-base.telegram", 1.2, [-1100, 640], {
    "chatId": "YOUR_ADMIN_CHAT_ID",
    "text": "=⚠️ n8n error in {{ $json.workflow.name }}\nNode: {{ $json.execution.lastNodeExecuted }}\nError: {{ $json.execution.error.message }}\nExecution: {{ $json.execution.url }}",
    "additionalFields": {"appendAttribution": False}})

def c(a, b, typ="main", idx=0):
    return a, b, typ, idx
links = [
    c("🔑 Telegram Trigger", "Normalize Telegram"),
    c("Website Chat Webhook", "Normalize Website"),
    c("Normalize Telegram", "Business_Config"),
    c("Normalize Website", "Business_Config"),
    c("Business_Config", "Is Voice Note?"),
    c("🔑 Download Voice", "🔑 Whisper Transcribe"),
    c("🔑 Whisper Transcribe", "Use Transcript"),
    c("Use Transcript", "ULTRON Concierge Agent"),
    c("ULTRON Concierge Agent", "Parse Reply"),
    c("Parse Reply", "Channel?"),
    c("Parse Reply", "Escalate?"),
    c("Error Trigger", "🔑 Admin Error Alert"),
]
conn = {}
def add(src, dst, typ="main", out=0):
    conn.setdefault(src, {}).setdefault(typ, [])
    while len(conn[src][typ]) <= out: conn[src][typ].append([])
    conn[src][typ][out].append({"node": dst, "type": typ, "index": 0})
for s, d, t, i in links: add(s, d)
add("Is Voice Note?", "🔑 Download Voice", out=0)
add("Is Voice Note?", "ULTRON Concierge Agent", out=1)
add("Channel?", "🔑 Reply on Telegram", out=0)
add("Channel?", "Reply to Website", out=1)
add("Escalate?", "🔑 Owner Alert (Telegram)", out=0)
add("🔑 OpenAI Chat Model", "ULTRON Concierge Agent", "ai_languageModel")
add("Memory per Chat", "ULTRON Concierge Agent", "ai_memory")
for t in ["knowledge_base", "check_availability", "create_booking", "log_lead"]:
    add(t, "ULTRON Concierge Agent", "ai_tool")

wf = {"name": "ULTRON_AI_Concierge_Pro_v1", "nodes": nodes, "connections": conn,
      "settings": {"executionOrder": "v1", "saveManualExecutions": True}, "pinData": {}}
names = {n["name"] for n in nodes}
for s, v in conn.items():
    assert s in names, s
    for typ, outs in v.items():
        for o in outs:
            for l in o: assert l["node"] in names, l["node"]
json.dump(wf, open("out/ULTRON_AI_Concierge_Pro_v1.json", "w"), ensure_ascii=False, indent=2)
print(len(nodes), "nodes")
