import copy
import json
import os
import re
import subprocess
import tempfile
import unittest
import urllib.request
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
PRO_ROOT_JSON = REPO_ROOT / "KORTEX_AI_Concierge_Pro_v1.json"
PRO_WORKFLOW_JSON = REPO_ROOT / "workflows" / "KORTEX_AI_Concierge_Pro_v1.json"
LOCAL_OLLAMA_JSON = REPO_ROOT / "workflows" / "KORTEX_AI_Concierge_Local_Ollama_v1.json"
GEN_SCRIPT = REPO_ROOT / "gen_concierge.py"
FIXTURES_PATH = TESTS_DIR / "fixtures" / "sample_payloads.json"

N8N_ROOT = Path(r"C:\ai\core\n8n")
N8N_BIN = N8N_ROOT / "node_modules" / "n8n" / "bin" / "n8n"
N8N_USER_FOLDER = N8N_ROOT / "data"
N8N_BASE_NODES_TYPES = N8N_ROOT / "node_modules" / "n8n-nodes-base" / "dist" / "types" / "nodes.json"
N8N_LC_NODES_TYPES = (
    N8N_ROOT / "node_modules" / "@n8n" / "n8n-nodes-langchain" / "dist" / "types" / "nodes.json"
)

LIVE_WORKFLOW_ID = "xWzj3KTN5S6xshoY"
TELEGRAM_CRED_ID = "lhbB7cRiC6w6Bu7D"
TELEGRAM_CRED_NAME = "Telegram account"
TELEGRAM_NODE_NAMES = {
    "🔑 Telegram Trigger",
    "🔑 Download Voice",
    "🔑 Reply on Telegram",
    "🔑 Owner Alert (Telegram)",
    "🔑 Admin Error Alert",
}

OWNER_PLACEHOLDER = "YOUR_OWNER_TELEGRAM_CHAT_ID"
ADMIN_PLACEHOLDER = "YOUR_ADMIN_CHAT_ID"


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def iter_strings(obj, path=""):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            sub = f"{path}.{k}" if path else str(k)
            yield from iter_strings(v, sub)
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            yield from iter_strings(v, f"{path}[{idx}]")


def find_node(workflow: dict, name: str) -> dict:
    for node in workflow.get("nodes", []):
        if node.get("name") == name:
            return node
    raise AssertionError(f"Node '{name}' not found in workflow '{workflow.get('name')}'")


def run_n8n_js_code(js_code: str, input_json: dict, config_json=None, transcript=None, execution=None):
    """Execute an n8n Code node's jsCode inside a lightweight Node.js n8n shim."""
    harness = r"""
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const { jsCode, inputJson, configJson, transcript, execution } = payload;

const $json = inputJson;
const $input = {
  first: () => ({ json: inputJson }),
  all: () => [{ json: inputJson }],
  item: { json: inputJson },
};
const $execution = execution === null ? undefined : execution;

const $ = (nodeName) => {
  if (nodeName === 'Business_Config') {
    const cfg = configJson || inputJson;
    return {
      first: () => ({ json: cfg }),
      item: { json: cfg },
      all: () => [{ json: cfg }],
    };
  }
  if (nodeName === 'Use Transcript') {
    if (transcript === null || transcript === undefined) {
      throw new Error("Node 'Use Transcript' hasn't been executed");
    }
    return {
      first: () => ({ json: { text: transcript } }),
      item: { json: { text: transcript } },
      all: () => [{ json: { text: transcript } }],
    };
  }
  throw new Error("Unmocked node reference: " + nodeName);
};

const fn = new Function('$json', '$input', '$', '$execution', jsCode);
const result = fn($json, $input, $, $execution);
process.stdout.write(JSON.stringify(result));
"""
    proc = subprocess.run(
        ["node", "-e", harness],
        input=json.dumps(
            {
                "jsCode": js_code,
                "inputJson": input_json,
                "configJson": config_json,
                "transcript": transcript,
                "execution": execution,
            }
        ),
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"Node.js execution failed ({proc.returncode}): {proc.stderr}")
    return json.loads(proc.stdout)


class TestJsonAndParity(unittest.TestCase):
    def test_pro_workflow_files_exist_and_match(self):
        self.assertTrue(PRO_WORKFLOW_JSON.is_file(), f"Missing {PRO_WORKFLOW_JSON}")
        self.assertTrue(PRO_ROOT_JSON.is_file(), f"Missing {PRO_ROOT_JSON}")
        self.assertEqual(
            PRO_WORKFLOW_JSON.read_text(encoding="utf-8"),
            PRO_ROOT_JSON.read_text(encoding="utf-8"),
            "workflows/KORTEX_AI_Concierge_Pro_v1.json and root KORTEX_AI_Concierge_Pro_v1.json differ",
        )

    def test_pro_and_local_graph_integrity(self):
        self.assertTrue(LOCAL_OLLAMA_JSON.is_file(), f"Missing {LOCAL_OLLAMA_JSON}")
        for wf_path in (PRO_WORKFLOW_JSON, LOCAL_OLLAMA_JSON):
            with self.subTest(workflow=wf_path.name):
                wf = load_json(wf_path)
                nodes = wf.get("nodes", [])
                self.assertGreater(len(nodes), 0, "Workflow has no nodes")

                ids = [n.get("id") for n in nodes]
                names = [n.get("name") for n in nodes]
                self.assertTrue(all(isinstance(i, str) and i for i in ids), "Missing node id")
                self.assertTrue(all(isinstance(n, str) and n for n in names), "Missing node name")
                self.assertEqual(len(ids), len(set(ids)), "Duplicate node IDs found")
                self.assertEqual(len(names), len(set(names)), "Duplicate node names found")

                name_set = set(names)
                connections = wf.get("connections", {})
                for src, outputs in connections.items():
                    self.assertIn(src, name_set, f"Connection source '{src}' not in nodes")
                    for conn_type, branches in outputs.items():
                        self.assertIsInstance(branches, list, f"{src}.{conn_type} must be list")
                        for branch in branches:
                            for target in branch:
                                self.assertIn(
                                    target.get("node"),
                                    name_set,
                                    f"Connection target '{target.get('node')}' from '{src}' not in nodes",
                                )

                settings = wf.get("settings", {})
                self.assertEqual(settings.get("executionOrder"), "v1")

        pro_wf = load_json(PRO_WORKFLOW_JSON)
        self.assertTrue(pro_wf.get("settings", {}).get("saveManualExecutions"))


class TestInstalledN8nCompatibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.installed_nodes = {}
        cls.node_properties = {}
        for pkg_name, types_path in (
            ("n8n-nodes-base", N8N_BASE_NODES_TYPES),
            ("@n8n/n8n-nodes-langchain", N8N_LC_NODES_TYPES),
        ):
            entries = load_json(types_path)
            for entry in entries:
                if not isinstance(entry, dict) or "name" not in entry:
                    continue
                full_type = f"{pkg_name}.{entry['name']}"
                cls.installed_nodes.setdefault(full_type, set())
                ver = entry.get("version")
                if isinstance(ver, list):
                    cls.installed_nodes[full_type].update(ver)
                elif ver is not None:
                    cls.installed_nodes[full_type].add(ver)

                props = {p.get("name") for p in entry.get("properties", []) if isinstance(p, dict)}
                cls.node_properties.setdefault(full_type, set()).update(props)

                if entry.get("usableAsTool") is True:
                    tool_type = f"{full_type}Tool"
                    cls.installed_nodes.setdefault(tool_type, set())
                    if isinstance(ver, list):
                        cls.installed_nodes[tool_type].update(ver)
                    elif ver is not None:
                        cls.installed_nodes[tool_type].add(ver)

    def test_all_node_types_exist_in_installed_n8n(self):
        for wf_path in (PRO_WORKFLOW_JSON, LOCAL_OLLAMA_JSON):
            wf = load_json(wf_path)
            for node in wf.get("nodes", []):
                with self.subTest(workflow=wf_path.name, node=node.get("name"), type=node.get("type")):
                    ntype = node.get("type")
                    self.assertIn(
                        ntype,
                        self.installed_nodes,
                        f"Node type '{ntype}' not found in installed n8n node packages",
                    )

    def test_ollama_uses_model_parameter_not_modelName(self):
        local_wf = load_json(LOCAL_OLLAMA_JSON)
        ollama_nodes = [
            n for n in local_wf.get("nodes", [])
            if n.get("type") == "@n8n/n8n-nodes-langchain.lmChatOllama"
        ]
        self.assertEqual(len(ollama_nodes), 1, "Expected exactly one lmChatOllama node in local workflow")
        params = ollama_nodes[0].get("parameters", {})
        self.assertIn("model", params, "lmChatOllama must use 'model' parameter")
        self.assertIsInstance(params["model"], str)
        self.assertTrue(params["model"].strip(), "lmChatOllama 'model' must be non-empty")
        self.assertNotIn("modelName", params, "lmChatOllama must NOT use deprecated 'modelName'")
        self.assertIn(
            "model",
            self.node_properties.get("@n8n/n8n-nodes-langchain.lmChatOllama", set()),
            "Installed LmChatOllama schema should expose 'model'",
        )

    def test_gemini_node_parameters_present(self):
        pro_wf = load_json(PRO_WORKFLOW_JSON)
        chat_model = find_node(pro_wf, "🔑 Gemini Chat Model")
        self.assertEqual(chat_model.get("parameters", {}).get("modelName"), "models/gemini-2.5-flash")

        transcribe = find_node(pro_wf, "🔑 Gemini Transcribe")
        self.assertEqual(transcribe.get("parameters", {}).get("operation"), "transcribe")
        self.assertEqual(transcribe.get("parameters", {}).get("binaryPropertyName"), "data")


class TestExpressionsAndEdgeCaseSafety(unittest.TestCase):
    def test_zero_business_config_item_json_expressions(self):
        for wf_path in (PRO_WORKFLOW_JSON, LOCAL_OLLAMA_JSON):
            wf = load_json(wf_path)
            for json_path, val in iter_strings(wf):
                with self.subTest(workflow=wf_path.name, path=json_path):
                    self.assertNotIn(
                        "Business_Config').item.json",
                        val,
                        f"Fragile .item.json expression found at {json_path}",
                    )
                    self.assertNotIn(
                        'Business_Config").item.json',
                        val,
                        f"Fragile .item.json expression found at {json_path}",
                    )

    def test_check_availability_timezone_dynamic_binding(self):
        pro_wf = load_json(PRO_WORKFLOW_JSON)
        node = find_node(pro_wf, "check_availability")
        tz = node.get("parameters", {}).get("options", {}).get("timezone")
        tz_serialized = json.dumps(tz) if isinstance(tz, dict) else str(tz)
        self.assertIn("$('Business_Config').first().json.timezone", tz_serialized)

    def test_has_text_and_empty_input_fallback_routing_pro(self):
        pro_wf = load_json(PRO_WORKFLOW_JSON)
        conns = pro_wf.get("connections", {})

        is_voice = conns["Is Voice Note?"]["main"]
        self.assertEqual(is_voice[0][0]["node"], "🔑 Download Voice")
        self.assertEqual(is_voice[1][0]["node"], "Has Text?")

        use_transcript = conns["Use Transcript"]["main"]
        self.assertEqual(use_transcript[0][0]["node"], "Has Text?")

        has_text = conns["Has Text?"]["main"]
        self.assertEqual(has_text[0][0]["node"], "KORTEX Concierge Agent")
        self.assertEqual(has_text[1][0]["node"], "Empty Input Fallback")

        fallback = conns["Empty Input Fallback"]["main"]
        self.assertEqual(fallback[0][0]["node"], "Channel?")

    def test_has_text_and_empty_input_fallback_routing_local(self):
        local_wf = load_json(LOCAL_OLLAMA_JSON)
        conns = local_wf.get("connections", {})
        has_text = conns["Has Text?"]["main"]
        self.assertEqual(has_text[0][0]["node"], "KORTEX Concierge Agent")
        self.assertEqual(has_text[1][0]["node"], "Empty Input Fallback")
        fallback_targets = [t["node"] for t in conns["Empty Input Fallback"]["main"][0]]
        self.assertTrue(
            any(t in ("Reply to Website", "Channel?") for t in fallback_targets),
            f"Unexpected Empty Input Fallback targets in local workflow: {fallback_targets}",
        )

    def test_admin_error_alert_safe_execution_url(self):
        pro_wf = load_json(PRO_WORKFLOW_JSON)
        alert = find_node(pro_wf, "🔑 Admin Error Alert")
        text = alert.get("parameters", {}).get("text", "")
        self.assertIn("execution?.url", text)
        self.assertIn("||", text)


class TestGeneratorReproducibilityAndSanitization(unittest.TestCase):
    def test_gen_concierge_reproducible_and_sanitized(self):
        self.assertTrue(GEN_SCRIPT.is_file(), f"Missing {GEN_SCRIPT}")
        pre_wf = PRO_WORKFLOW_JSON.read_text(encoding="utf-8")
        pre_root = PRO_ROOT_JSON.read_text(encoding="utf-8")

        proc = subprocess.run(
            ["python", str(GEN_SCRIPT)],
            cwd=str(REPO_ROOT),
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"gen_concierge.py exited with {proc.returncode}:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}",
        )

        post_wf = PRO_WORKFLOW_JSON.read_text(encoding="utf-8")
        post_root = PRO_ROOT_JSON.read_text(encoding="utf-8")
        self.assertEqual(post_wf, post_root, "Generated workflow copies differ")
        self.assertEqual(pre_wf, post_wf, "gen_concierge.py did not reproduce identical JSON")
        self.assertEqual(pre_root, post_root, "gen_concierge.py altered root JSON")

        wf = json.loads(post_wf)
        biz = find_node(wf, "Business_Config")
        assignments = {
            a["name"]: a["value"]
            for a in biz.get("parameters", {}).get("assignments", {}).get("assignments", [])
        }
        self.assertEqual(assignments.get("owner_chat_id"), OWNER_PLACEHOLDER)

        alert = find_node(wf, "🔑 Admin Error Alert")
        self.assertEqual(alert.get("parameters", {}).get("chatId"), ADMIN_PLACEHOLDER)

        for wf_path in (PRO_WORKFLOW_JSON, PRO_ROOT_JSON, LOCAL_OLLAMA_JSON):
            data = load_json(wf_path)
            for node in data.get("nodes", []):
                self.assertNotIn(
                    "credentials",
                    node,
                    f"Credential IDs must not be committed in tracked {wf_path.name} ({node.get('name')})",
                )


class TestCodeNodesViaNodeJs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pro_wf = load_json(PRO_WORKFLOW_JSON)
        cls.local_wf = load_json(LOCAL_OLLAMA_JSON)
        cls.fixtures = load_json(FIXTURES_PATH)

    def test_normalize_telegram(self):
        js_code = find_node(self.pro_wf, "Normalize Telegram")["parameters"]["jsCode"]
        tg = self.fixtures["telegram"]

        res_ar = run_n8n_js_code(js_code, tg["arabic_levantine"])[0]["json"]
        self.assertEqual(res_ar["channel"], "telegram")
        self.assertEqual(res_ar["chat_id"], "100100100")
        self.assertEqual(res_ar["user_name"], "Omar Al-Khatib")
        self.assertEqual(res_ar["text"], "مرحبا، بدي احجز طاولة لـ 4 أشخاص بكرا الساعة 8 المسا")
        self.assertEqual(res_ar["voice_file_id"], "")

        res_en = run_n8n_js_code(js_code, tg["english"])[0]["json"]
        self.assertEqual(res_en["channel"], "telegram")
        self.assertEqual(res_en["user_name"], "Sarah")
        self.assertEqual(res_en["text"], tg["english"]["message"]["text"])

        res_voice = run_n8n_js_code(js_code, tg["voice_note"])[0]["json"]
        self.assertEqual(res_voice["voice_file_id"], "AwACAgIAAxkBAAIBVoiceFileId001")
        self.assertEqual(res_voice["text"], "")

        res_audio = run_n8n_js_code(js_code, tg["audio_note"])[0]["json"]
        self.assertEqual(res_audio["voice_file_id"], "CQACAgIAAxkBAAICAudioFileId002")

        res_sticker = run_n8n_js_code(js_code, tg["empty_sticker"])[0]["json"]
        self.assertEqual(res_sticker["text"], "")
        self.assertEqual(res_sticker["voice_file_id"], "")

        for bad_key in ("malformed_empty", "malformed_null_message", "malformed_array_message"):
            res_bad = run_n8n_js_code(js_code, tg[bad_key])[0]["json"]
            self.assertEqual(res_bad["channel"], "telegram")
            self.assertEqual(res_bad["text"], "")
            self.assertEqual(res_bad["voice_file_id"], "")

        res_obj = run_n8n_js_code(js_code, tg["malformed_object_text"])[0]["json"]
        self.assertEqual(res_obj["channel"], "telegram")
        self.assertEqual(res_obj["chat_id"], "123")
        self.assertEqual(res_obj["text"], "")
        self.assertNotIn("[object Object]", res_obj["text"])
        self.assertEqual(res_obj["user_name"], "Guest")

        # Non-finite number (Infinity / NaN) in chat.id must not coerce to "Infinity"/"NaN"
        inf_harness = (
            "const $json = { message: { chat: { id: Infinity }, text: 'hi' } };"
            "const $input = { first: () => ({ json: $json }), all: () => [{ json: $json }], item: { json: $json } };"
            "const fn = new Function('$json', '$input', " + json.dumps(js_code) + ");"
            "process.stdout.write(JSON.stringify(fn($json, $input)));"
        )
        inf_proc = subprocess.run(
            ["node", "-e", inf_harness], text=True, encoding="utf-8", capture_output=True, timeout=10, check=True
        )
        res_inf = json.loads(inf_proc.stdout)[0]["json"]
        self.assertEqual(res_inf["chat_id"], "")
        self.assertEqual(res_inf["text"], "hi")

    def test_normalize_website(self):
        web = self.fixtures["website"]
        for wf_label, wf in (("pro", self.pro_wf), ("local", self.local_wf)):
            with self.subTest(workflow=wf_label):
                js_code = find_node(wf, "Normalize Website")["parameters"]["jsCode"]

                res_de = run_n8n_js_code(js_code, web["german_sie"], execution={"id": "exec-1"})[0]["json"]
                self.assertEqual(res_de["channel"], "web")
                self.assertEqual(res_de["chat_id"], "web-sess-de-01")
                self.assertEqual(res_de["user_name"], "Dr. Müller")
                self.assertEqual(
                    res_de["text"],
                    "Guten Tag, wir möchten am Samstag um 19 Uhr einen Tisch für 6 Personen reservieren.",
                )

                res_empty = run_n8n_js_code(js_code, web["empty_whitespace"], execution={"id": "exec-2"})[0]["json"]
                self.assertEqual(res_empty["text"], "")

                anon_1 = run_n8n_js_code(js_code, web["anonymous_call_1"], execution=None)[0]["json"]
                anon_2 = run_n8n_js_code(js_code, web["anonymous_call_2"], execution=None)[0]["json"]
                self.assertNotEqual(anon_1["chat_id"], "web-anon")
                self.assertNotEqual(anon_2["chat_id"], "web-anon")
                self.assertTrue(anon_1["chat_id"].startswith("web-"))
                self.assertTrue(anon_2["chat_id"].startswith("web-"))
                self.assertNotEqual(
                    anon_1["chat_id"],
                    anon_2["chat_id"],
                    "Two anonymous web calls must not share the same session_id",
                )

                for bad_key in ("malformed_empty", "malformed_null_body", "malformed_array_body"):
                    res_bad = run_n8n_js_code(js_code, web[bad_key], execution={"id": "exec-bad"})[0]["json"]
                    self.assertEqual(res_bad["channel"], "web")
                    self.assertEqual(res_bad["text"], "")
                    self.assertTrue(res_bad["chat_id"].startswith("web-"))

                res_obj_msg = run_n8n_js_code(
                    js_code, web["malformed_object_message"], execution=None
                )[0]["json"]
                self.assertEqual(res_obj_msg["text"], "")
                self.assertNotIn("[object Object]", res_obj_msg["text"])
                self.assertTrue(res_obj_msg["chat_id"].startswith("web-"))

                res_obj_sess = run_n8n_js_code(
                    js_code, web["malformed_object_session_id"], execution=None
                )[0]["json"]
                self.assertTrue(res_obj_sess["chat_id"].startswith("web-"))
                self.assertNotIn("[object Object]", res_obj_sess["chat_id"])
                self.assertEqual(res_obj_sess["text"], "hi")

                res_arr = run_n8n_js_code(
                    js_code, web["malformed_array_message_and_session"], execution=None
                )[0]["json"]
                self.assertTrue(res_arr["chat_id"].startswith("web-"))
                self.assertEqual(res_arr["user_name"], "Website guest")
                self.assertEqual(res_arr["text"], "")

                # Non-finite number (Infinity / NaN) must fall back cleanly
                inf_harness = (
                    "const $json = { body: { session_id: Infinity, message: Infinity } };"
                    "const $input = { first: () => ({ json: $json }), all: () => [{ json: $json }], item: { json: $json } };"
                    "const $execution = undefined;"
                    "const fn = new Function('$json', '$input', '$execution', " + json.dumps(js_code) + ");"
                    "process.stdout.write(JSON.stringify(fn($json, $input, $execution)));"
                )
                inf_proc = subprocess.run(
                    ["node", "-e", inf_harness], text=True, encoding="utf-8", capture_output=True, timeout=10, check=True
                )
                res_inf = json.loads(inf_proc.stdout)[0]["json"]
                self.assertTrue(res_inf["chat_id"].startswith("web-"))
                self.assertNotEqual(res_inf["chat_id"], "Infinity")
                self.assertEqual(res_inf["text"], "")

    def test_empty_input_fallback(self):
        node = find_node(self.pro_wf, "Empty Input Fallback")
        fb_fixtures = self.fixtures["empty_input_fallback"]
        if node.get("type") == "n8n-nodes-base.code":
            js_code = node["parameters"]["jsCode"]
            for key in ("telegram_config", "website_config"):
                cfg = fb_fixtures[key]
                res = run_n8n_js_code(js_code, cfg, config_json=cfg)[0]["json"]
                self.assertEqual(res["channel"], cfg["channel"])
                self.assertEqual(res["chat_id"], cfg["chat_id"])
                self.assertFalse(res.get("escalate"))
                self.assertTrue(isinstance(res.get("reply"), str) and res["reply"].strip())
        else:
            assignments = {
                a["name"]: a["value"]
                for a in node.get("parameters", {}).get("assignments", {}).get("assignments", [])
            }
            self.assertTrue(str(assignments.get("reply", "")).strip())
            self.assertIn("channel", assignments)
            self.assertIn("chat_id", assignments)

    def test_parse_reply(self):
        js_code = find_node(self.pro_wf, "Parse Reply")["parameters"]["jsCode"]
        cases = self.fixtures["parse_reply"]

        for name in ("arabic_normal", "german_normal", "english_normal"):
            case = cases[name]
            res = run_n8n_js_code(
                js_code,
                case["agent_output"],
                config_json=case["config"],
                transcript=case["transcript"],
            )[0]["json"]
            self.assertEqual(res["escalate"], False, f"{name}: unexpected escalate")
            self.assertEqual(res["reply"], case["agent_output"]["output"])
            self.assertEqual(res["guest_message"], case["config"]["text"])
            self.assertEqual(res["channel"], case["config"]["channel"])
            self.assertEqual(res["chat_id"], case["config"]["chat_id"])

        vt = cases["voice_note_with_transcript"]
        res_vt = run_n8n_js_code(
            js_code,
            vt["agent_output"],
            config_json=vt["config"],
            transcript=vt["transcript"],
        )[0]["json"]
        self.assertTrue(res_vt["escalate"])
        self.assertEqual(res_vt["escalate_reason"], vt["expected_reason"])
        self.assertEqual(res_vt["escalate_summary"], vt["expected_summary"])
        self.assertNotIn("[[ESCALATE", res_vt["reply"])
        self.assertEqual(res_vt["guest_message"], vt["expected_guest_message"])

        vnt = cases["voice_note_without_transcript"]
        res_vnt = run_n8n_js_code(
            js_code,
            vnt["agent_output"],
            config_json=vnt["config"],
            transcript=vnt["transcript"],
        )[0]["json"]
        self.assertTrue(res_vnt["escalate"])
        self.assertNotIn("[[ESCALATE", res_vnt["reply"])
        self.assertEqual(res_vnt["guest_message"], vnt["expected_guest_message"])

        esc_only = cases["escalate_only_empty_after_strip"]
        res_esc_only = run_n8n_js_code(
            js_code,
            esc_only["agent_output"],
            config_json=esc_only["config"],
            transcript=esc_only["transcript"],
        )[0]["json"]
        self.assertTrue(res_esc_only["escalate"])
        self.assertEqual(res_esc_only["escalate_reason"], esc_only["expected_reason"])
        self.assertNotIn("[[ESCALATE", res_esc_only["reply"])
        self.assertTrue(len(res_esc_only["reply"].strip()) > 0, "Empty reply after ESCALATE strip must fallback")

        empty_out = cases["empty_agent_output"]
        res_empty = run_n8n_js_code(
            js_code,
            empty_out["agent_output"],
            config_json=empty_out["config"],
            transcript=empty_out["transcript"],
        )[0]["json"]
        self.assertFalse(res_empty["escalate"])
        self.assertTrue(len(res_empty["reply"].strip()) > 0, "Empty agent output must produce non-empty fallback")

        local_parse_js = find_node(self.local_wf, "Parse Reply")["parameters"]["jsCode"]
        for wf_label, parse_code in (("pro", js_code), ("local", local_parse_js)):
            for key in ("non_string_object_output", "non_string_array_output"):
                with self.subTest(workflow=wf_label, case=key):
                    case = cases[key]
                    res_ns = run_n8n_js_code(
                        parse_code,
                        case["agent_output"],
                        config_json=case["config"],
                        transcript=case["transcript"],
                    )[0]["json"]
                    self.assertFalse(res_ns["escalate"])
                    self.assertTrue(len(res_ns["reply"].strip()) > 0)
                    self.assertNotIn("[object Object]", res_ns["reply"])
                    self.assertNotIn("[object Object]", res_ns["guest_message"])


@unittest.skipUnless(
    os.environ.get("KORTEX_LIVE_N8N_TEST") == "1",
    "Optional sync check against my local n8n instance; set KORTEX_LIVE_N8N_TEST=1 to run it.",
)
class TestLiveN8nSync(unittest.TestCase):
    @staticmethod
    def _normalize_workflow(wf: dict) -> dict:
        norm_nodes = {}
        for node in wf.get("nodes", []):
            n = copy.deepcopy(node)
            n.pop("credentials", None)
            if n.get("name") == "Business_Config":
                for item in n.get("parameters", {}).get("assignments", {}).get("assignments", []):
                    if item.get("name") == "owner_chat_id":
                        item["value"] = OWNER_PLACEHOLDER
            if n.get("name") == "🔑 Admin Error Alert":
                n.setdefault("parameters", {})["chatId"] = ADMIN_PLACEHOLDER
            norm_nodes[n["name"]] = {
                "id": n.get("id"),
                "name": n.get("name"),
                "type": n.get("type"),
                "typeVersion": n.get("typeVersion"),
                "position": n.get("position"),
                "parameters": n.get("parameters"),
            }
        return {
            "name": wf.get("name"),
            "nodes": norm_nodes,
            "connections": wf.get("connections", {}),
        }

    def test_live_n8n_export_matches_repo_pro_workflow(self):
        self.assertTrue(N8N_BIN.is_file(), f"n8n binary not found at {N8N_BIN}")
        repo_wf = load_json(PRO_WORKFLOW_JSON)

        with tempfile.TemporaryDirectory(prefix="n8n_export_check_") as tmpdir:
            out_file = Path(tmpdir) / f"{LIVE_WORKFLOW_ID}.json"
            env = os.environ.copy()
            env["N8N_USER_FOLDER"] = str(N8N_USER_FOLDER)
            proc = subprocess.run(
                [
                    "node",
                    str(N8N_BIN),
                    "export:workflow",
                    f"--id={LIVE_WORKFLOW_ID}",
                    f"--output={out_file}",
                ],
                env=env,
                text=True,
                encoding="utf-8",
                capture_output=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"n8n export:workflow failed ({proc.returncode}):\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}",
            )
            exported_raw = load_json(out_file)
            live_wf = exported_raw[0] if isinstance(exported_raw, list) else exported_raw

        self.assertEqual(live_wf.get("id"), LIVE_WORKFLOW_ID)
        settings = live_wf.get("settings", {})
        self.assertEqual(settings.get("executionOrder"), "v1")
        self.assertEqual(settings.get("errorWorkflow"), LIVE_WORKFLOW_ID)

        for tg_name in TELEGRAM_NODE_NAMES:
            tg_node = find_node(live_wf, tg_name)
            tg_cred = tg_node.get("credentials", {}).get("telegramApi", {})
            self.assertEqual(
                tg_cred.get("id"),
                TELEGRAM_CRED_ID,
                f"{tg_name} missing Telegram credential ID {TELEGRAM_CRED_ID}",
            )
            self.assertEqual(
                tg_cred.get("name"),
                TELEGRAM_CRED_NAME,
                f"{tg_name} missing Telegram credential name '{TELEGRAM_CRED_NAME}'",
            )

        self.assertEqual(
            self._normalize_workflow(live_wf),
            self._normalize_workflow(repo_wf),
            "Live n8n workflow xWzj3KTN5S6xshoY differs from repo KORTEX_AI_Concierge_Pro_v1.json",
        )


class TestLocalRuntimeAndSecrets(unittest.TestCase):
    def test_local_n8n_and_ollama_health(self):
        with urllib.request.urlopen("http://127.0.0.1:5678/healthz", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(body.get("status"), "ok")

        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read().decode("utf-8"))
            self.assertIsInstance(body.get("models"), list)
            self.assertGreater(len(body["models"]), 0)

    def test_repo_has_no_leaked_secrets_or_untracked_env_db_files(self):
        secret_patterns = [
            re.compile(r"AIza[0-9A-Za-z_-]{35}"),
            re.compile(r"sk-[A-Za-z0-9]{20,}"),
            re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{30,}\b"),
            re.compile(r"ghp_[A-Za-z0-9]{30,}"),
            re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
            re.compile(r'"owner_chat_id"[^}]*"value"\s*:\s*"\d{7,}"'),
            re.compile(r'"chatId"\s*:\s*"\d{7,}"'),
        ]
        skip_dirs = {".git", "__pycache__", "out"}
        for path in REPO_ROOT.rglob("*"):
            if any(part in skip_dirs for part in path.parts):
                continue
            if path.is_file():
                self.assertNotEqual(path.name, ".env", f"Real .env file must not exist in {path}")
                self.assertNotIn(
                    path.suffix.lower(),
                    {".sqlite", ".sqlite3", ".db"},
                    f"Database file must not exist in {path}",
                )
                if path.resolve() == FIXTURES_PATH.resolve():
                    continue
                if path.suffix.lower() in {".py", ".json", ".md", ".csv", ".example", ".txt"}:
                    content = path.read_text(encoding="utf-8", errors="ignore")
                    for pat in secret_patterns:
                        m = pat.search(content)
                        self.assertIsNone(
                            m,
                            f"Potential secret or personal chat ID leaked in {path}: {pat.pattern}",
                        )


if __name__ == "__main__":
    unittest.main()
