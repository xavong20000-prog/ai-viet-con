"""The Vietnamese interface has no leftover English labels (AI Viet Con, owner brief priority 3).

    python tests/run.py vietnamese_ui      (no network)

The office using AI Viet Con is not technical, so every label must read in Vietnamese. Contract:
1. No vi.json value is identical to its en.json value, except names and field labels copied from other apps
   (ALLOWED below: "App ID", "Bot token" as Telegram/Slack print them, brand names, numbers with units).
2. The static labels of index.html that stayed English (vault title, the three counters, key labels) now go through
   the dictionary.
3. The settings status grid and the Account page heading are no longer hard-coded English.
4. The product name in the Tasks page is AI Viet Con, never "Javis".
"""
from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import re

_fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        _fails.append(name)


DASH = os.path.join(ROOT, "dashboard")
vi = json.load(open(os.path.join(DASH, "i18n", "vi.json"), encoding="utf-8"))
en = json.load(open(os.path.join(DASH, "i18n", "en.json"), encoding="utf-8"))

# Names, IDs and field labels exactly as the other app prints them, brand names, and pure formats.
ALLOWED = {
    "ach.discord_bot_token", "ach.lark_app_id", "ach.lark_app_secret", "ach.slack_allow_ph", "ach.slack_app_token",
    "ach.slack_bot_token", "ach.telegram_token", "ach.whatsapp_app_secret", "ach.zalo_token", "ajobs.link_option",
    "auth.reset2", "call.engine_api", "cs.pl_tag_pack", "hp.src_webhook", "ht.bot", "ib.fc_bot", "ib.kn_count",
    "ib.kn_unit_nick", "models.cc_sdk_ver", "models.cc_upd_ver", "models.tok_saved", "msc.bots", "msc.f_app_id",
    "msc.f_app_secret", "nv.g.src", "ol.ram", "ol.ram_ph", "page.conversations.label", "page.conversations.title",
    "page.logins.label", "page.packs.label", "pulse.change_line", "pulse.followup_line", "ra.mode_tailscale",
    "react.agent_chip", "sess.bot_badge", "settings.link_channels_sub", "teams.react.haha", "teams.react.wow",
    "th.f_app_id", "th.f_app_secret", "th.n", "top.menu", "menuhide.title",
}
same = sorted(k for k in vi if k in en and vi[k] == en[k] and re.search(r"[A-Za-z]{3,}", vi[k]) and k not in ALLOWED)
check("no Vietnamese label is still the English one" + (f" ({same[:15]})" if same else ""), not same)
for k in ("page.terminal.label", "page.models.label", "eff.head", "eff.off", "page.teams.label", "nv.javis"):
    check(f"{k} is translated", vi.get(k) and vi[k] != en.get(k))
check("the Tasks page names the product AI Việt Côn", vi.get("nv.javis") == "AI Việt Côn")
check("the brain is 'bộ não' in labels", "brain" not in vi["page.files.sub"] and "bộ não" in vi["page.files.sub"])

html = open(os.path.join(DASH, "index.html"), encoding="utf-8").read()
for word in (">VAULT<", ">AGENTS<", ">SKILLS<", ">WORKFLOWS<", "<b>Models</b>", ">ElevenLabs API key<",
             "Sound effects are on"):
    check(f"index.html no longer shows {word}", word not in html)
for key in ("ui.vault_title", "ui.stat_agents", "ui.stat_skills", "ui.stat_workflows", "setm.or_key_lbl",
            "setm.tg_token_lbl"):
    check(f"index.html uses {key} from both dictionaries", f'data-i18n="{key}"' in html and vi.get(key) and en.get(key))

cjs = open(os.path.join(DASH, "console.js"), encoding="utf-8").read()
check("settings status grid labels go through t()",
      't("settings.st_engine")' in cjs and "<span>Engine</span>" not in cjs and "<span>Workspace</span>" not in cjs)
check("Account page heading goes through t()", "<h3>Workspace</h3>" not in cjs and 't("cs.ac_ws_head")' in cjs)

if _fails:
    raise SystemExit(f"{len(_fails)} check(s) failed")
print("all ok")
