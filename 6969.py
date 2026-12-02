#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=====================================================================
 LOFI BOT  -  Instagram DM bot
 Multi-bot | Owner & sudo access | Auto-react | Scam alerts
=====================================================================

FEATURES
  - Login menu: 1) session ID  or  2) username + password (supports 2FA / verification codes).
    The session is saved after the first login, so you are not asked again
  - OWNER: the first person to DM the bot ".crown" becomes the permanent owner
  - SUDO : the owner can grant other people access to the general commands
  - FLEET: ".deploy" connects more bot accounts to this one script
  - VIBE : ".vibe" makes the bot react with an emoji to the owner's messages
  - ALERT: ".flag" marks a scammer; every bot replies to every message they send
           with ALL the texts you set using ".alerts" (add as many as you like)
  - TEAM : every command is answered, reacted to and acted on by ALL connected bots at once
  - SLIDE: ".slide" slide-replies a warning to a scammer's message a few times

RUN
  python ig.py                  start the bot (dependencies install automatically)
  python ig.py --reset-owner    clear the saved owner
  python ig.py --new-login      ignore the saved session and ask for a new one

HOW TO LOG IN
  Option 1 - Session ID, or Option 2 - Username and password (the password is typed hidden
  and is never saved). If Instagram wants a verification code, the bot checks what the
  account has: with both an email and a phone number it asks where to send the code, with
  only one it uses that one automatically. Then you type the code into the terminal.

HOW TO GET A SESSION ID (for option 1)
  Log in at instagram.com -> press F12 -> Application/Storage -> Cookies
  -> copy the value of "sessionid". Treat it like a password.

NOTES
  - Instagram has no official API for group DMs, so this uses `instagrapi`
    (Instagram's private mobile API). Accounts can get restricted - use a test account.
  - No browser/Chromium is needed. A browser is only used to copy the session ID.
  - bots.json and main_session.json contain session IDs: never share or commit them.
    Your password is never saved to disk.
    (add them to .gitignore).
"""

# ---------------------------------------------------------------------
# 1) AUTOMATIC DEPENDENCY INSTALLER
# ---------------------------------------------------------------------
import importlib
import subprocess
import sys

REQUIRED = [("instagrapi", "instagrapi")]   # (import name, pip package)


def ensure_dependencies():
    missing = []
    for module, package in REQUIRED:
        try:
            importlib.import_module(module)
        except ImportError:
            missing.append(package)
    if not missing:
        return
    print(f"[setup] Missing packages: {', '.join(missing)}")
    print("[setup] Installing, this may take a moment...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", *missing])
    except subprocess.CalledProcessError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade",
                               "--break-system-packages", *missing])
    importlib.invalidate_caches()
    print("[setup] Done. Dependencies are ready.\n")
    # A freshly created ~/.local site folder is not on sys.path yet, so restart once
    # so Python can find the packages that were just installed.
    import os
    if os.environ.get("LOFI_RESTARTED") == "1":
        sys.exit("[setup] Packages were installed but still cannot be imported. "
                 "Run the script again, or use a virtual environment (python3 -m venv).")
    os.environ["LOFI_RESTARTED"] = "1"
    os.execv(sys.executable, [sys.executable] + sys.argv)


ensure_dependencies()

# ---------------------------------------------------------------------
# 2) IMPORTS
# ---------------------------------------------------------------------
import getpass
import json
import logging
import os
import random
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from types import SimpleNamespace

from instagrapi import Client
from instagrapi import exceptions as _igx
from instagrapi.exceptions import LoginRequired

# Raised when the account has two-factor authentication on (name may differ by version)
TwoFactorRequired = getattr(_igx, "TwoFactorRequired", type("TwoFactorRequired", (Exception,), {}))

# ---------------------------------------------------------------------
# 3) CONFIG
# ---------------------------------------------------------------------
BRAND = "LOFI BOT"
OWNER_NAME = "lofi"                  # owner name shown in menus and messages

SESSION_ID = os.getenv("IG_SESSIONID", "").strip()


SETTINGS_FILE = "settings.json"      # main bot device settings
OWNER_FILE = "owner.json"
SUDO_FILE = "sudo.json"
SCAM_FILE = "scam.json"
CONFIG_FILE = "config.json"          # stores the vibe (auto-react) on/off state
BOTS_FILE = "bots.json"              # extra bots added with .deploy (PRIVATE)
MAIN_SESSION_FILE = "main_session.json"   # saved main bot session (PRIVATE)

PREFIX = "."
POLL_SECONDS = 0                     # 0 = poll continuously (fastest). Raise it to reduce load
THREADS_TO_CHECK = 6                 # how many recent chats to check per poll (smaller = faster)
MSGS_PER_THREAD = 8                  # how many latest messages to fetch per chat
MAX_REPLIES_PER_MIN = 0              # 0 = no limit on replies
MAX_REACTS_PER_MIN = 0               # 0 = no limit on reactions
SLIDE_MAX = 5                        # max slide-replies per .slide command
SLIDE_INTERVAL = 0.5                 # seconds between slide-replies (.halt can stop it)
SEND_WORKERS = 8                     # replies are sent in parallel by this many workers
ERROR_WAIT_SECONDS = 1               # wait after an error before retrying
MAX_BOTS = 5                         # main bot + extra bots
DEPLOY_TIMEOUT_SECONDS = 120         # time allowed to send a session ID after .deploy
CLAIM_CODE = ""                      # "" = first ".crown" wins; or e.g. "1234" -> ".crown 1234"
REACT_EMOJI = "🤣"
SCAM_MAX_PER_MIN = 0                 # 0 = reply to EVERY message from a flagged user (no limit)
MAX_ALERTS = 20                      # max warning texts you can add with .alerts
ALERT_MAX_LEN = 200                  # max length of one warning text
DEFAULT_ALERTS = [                   # used when you have not added your own texts
    "This guy is a scammer.",
    "Stay aware of this person.",
    "Don't talk to this guy.",
]

START_TIME = time.time()

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("lofibot")
for _name in ("instagrapi", "private_request", "public_request", "urllib3", "httpx"):
    logging.getLogger(_name).setLevel(logging.WARNING)      # hide noisy request logs

# ---------------------------------------------------------------------
# 4) SHARED STATE (one owner / sudo / flag list for all bots)
# ---------------------------------------------------------------------
LOCK = threading.RLock()
BOTS = []                    # live Bot objects (the first one is the main bot)
DECISIONS = OrderedDict()    # message ID -> {"fns", "done"}: decided ONCE, then every bot responds
PENDING_DEPLOY = {}          # (thread_id, user_id) -> expiry time
SCAM_HITS = {}               # (flagged_user_id, thread_id) -> recent alert times
SLIDE_TASKS = {}             # (thread_id, user_id, bot_id) -> stop Event of a running .slide


def read_json(path, default):
    """Read a JSON file. If it is missing, broken, or in a different format than expected
    (for example a file with the same name made by another program), use the default."""
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if default is None or isinstance(data, type(default)):
                return data
            log.warning("%s has an unexpected format (expected %s) - ignoring it.",
                        path, type(default).__name__)
        except Exception as e:
            log.warning("Could not load %s: %s", path, e)
    return default


def write_json(path, data, private=False):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    if private:
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass


OWNER = read_json(OWNER_FILE, None)                               # {"id", "username"}
if not (isinstance(OWNER, dict) and OWNER.get("id")):
    OWNER = None
SUDO = {str(k): v for k, v in read_json(SUDO_FILE, {}).items()}   # {id: username}
SCAM = {str(k): (v if isinstance(v, dict) else {"username": str(v)})
        for k, v in read_json(SCAM_FILE, {}).items()}                 # {id: {"username"}}
CONFIG = {"react": False, "alerts": []}
CONFIG.update(read_json(CONFIG_FILE, {}))
CONFIG.pop("alert_mode", None)                                  # old option, no longer used
CONFIG["alerts"] = [t for t in (x.replace("{user}", "").replace("  ", " ").strip()
                                for x in CONFIG.get("alerts", [])) if t]


def save_owner():
    write_json(OWNER_FILE, OWNER)


def save_sudo():
    write_json(SUDO_FILE, SUDO)


def save_scam():
    write_json(SCAM_FILE, SCAM)


def save_config():
    write_json(CONFIG_FILE, CONFIG)


def save_bots():
    extras = [{"session_id": b.session_id, "settings": b.cl.get_settings()}
              for b in BOTS if b.extra]
    write_json(BOTS_FILE, extras, private=True)


# ---------------------------------------------------------------------
# 5) BOT CLASS (each bot has its own login, polling and sender pool)
# ---------------------------------------------------------------------
def _ask_verification_code(username, choice):
    """Instagram sent a verification code (e-mail / SMS) - ask the user to type it."""
    name = str(getattr(choice, "name", choice)).lower()
    where = "phone (SMS)" if "sms" in name or name == "0" else "email"
    print(f"\nInstagram sent a verification code to your {where}.")
    return input("Enter the code here: ").strip()


def _clean(value):
    value = str(value).strip() if value is not None else ""
    return "" if value.lower() in ("", "none", "null", "false") else value


def _install_challenge_chooser(cl):
    """When Instagram asks 'where should we send the code?', look at what the account has:
       - email AND phone  -> ask the user to choose
       - only one of them -> use it automatically
    The library normally always prefers email; this lets you pick SMS instead."""
    def wrap(original):
        def resolve(challenge_url, *args, **kwargs):
            try:
                last = getattr(cl, "last_json", None) or {}
                if last.get("step_name") == "select_verify_method":
                    data = last.get("step_data") or {}
                    email, phone = _clean(data.get("email")), _clean(data.get("phone_number"))
                    if email and phone:
                        print("\nInstagram can send your verification code to:")
                        print(f"  1) Email: {email}")
                        print(f"  2) Phone (SMS): {phone}")
                        pick = ""
                        for _ in range(5):
                            pick = prompt("Where should it be sent? Enter 1 or 2: ")
                            if pick in ("1", "2"):
                                break
                            print("❌ Please enter 1 or 2.")
                        if pick == "2":
                            data.pop("email", None)            # library then falls back to SMS
                            print(f"Sending the code by SMS to {phone} ...")
                        else:
                            data.pop("phone_number", None)     # library uses the email
                            print(f"Sending the code to {email} ...")
                    elif email:
                        print(f"\nSending the verification code to your email: {email} ...")
                    elif phone:
                        print(f"\nSending the verification code by SMS to: {phone} ...")
            except SystemExit:
                raise
            except Exception as e:
                log.warning("Could not offer the code destination choice: %s", e)
            return original(challenge_url, *args, **kwargs)
        return resolve

    for name in ("challenge_resolve_simple", "challenge_resolve_contact_form"):
        original = getattr(cl, name, None)
        if callable(original):
            setattr(cl, name, wrap(original))


class Bot:
    def __init__(self, session_id=None, settings=None, settings_file=None, extra=False,
                 username=None, password=None):
        self.session_id = session_id or ""
        self.extra = extra
        self.cl = Client()
        self.cl.delay_range = [0, 0]         # no artificial delay between requests
        try:
            self.cl.request_timeout = 0
        except Exception:
            pass
        if settings:
            try:
                self.cl.set_settings(settings)
            except Exception as e:
                log.warning("Could not apply saved settings: %s", e)
        elif settings_file and not username and os.path.exists(settings_file):
            try:
                self.cl.load_settings(settings_file)
            except Exception as e:
                log.warning("Could not load settings file: %s", e)
        if username:
            self._password_login(username, password)
            self.session_id = getattr(self.cl, "sessionid", "") or ""
        else:
            self.cl.login_by_sessionid(session_id)
        if settings_file:
            self.cl.dump_settings(settings_file)
        self.id = str(self.cl.user_id)
        try:
            self.username = self.cl.username_from_user_id(int(self.id))
        except Exception:
            self.username = self.id
        self.last_seen = {}
        self.reply_times = []
        self.react_times = []
        self.react_warned = False
        self.quote_fail_count = 0
        self.tml_ok = True
        self.pool = ThreadPoolExecutor(max_workers=SEND_WORKERS)   # parallel sending
        self.futures = []
        self.alive = True
        self.stop_event = threading.Event()
        self.thread = None

    def _password_login(self, username, password):
        """Username + password login. Handles two-factor codes and verification challenges."""
        self.cl.challenge_code_handler = _ask_verification_code
        _install_challenge_chooser(self.cl)
        try:
            self.cl.login(username, password)
        except TwoFactorRequired:
            code = input("Two-factor code (authenticator app or SMS): ").strip()
            self.cl.login(username, password, verification_code=code)

    # ---- sending ----
    def rate_ok(self):
        if not MAX_REPLIES_PER_MIN:           # 0 = unlimited
            return True
        now = time.time()
        self.reply_times[:] = [t for t in self.reply_times if now - t < 60]
        return len(self.reply_times) < MAX_REPLIES_PER_MIN

    def submit(self, actions):
        """Send replies/reactions in parallel worker threads."""
        for act in actions:
            self.futures.append(self.pool.submit(self._run_action, act))
        self.futures = [f for f in self.futures if not f.done()]

    @staticmethod
    def _run_action(act):
        try:
            act()
        except Exception as e:
            log.error("Send error: %s", e)

    def drain(self):
        """Wait until all pending replies are sent."""
        for f in list(self.futures):
            f.result()
        self.futures = []

    def send(self, thread_id, text, reply_to=None):
        """Send a message. If reply_to is given, it is sent as a quote (swipe) reply."""
        sent = False
        if reply_to is not None:
            sent = self._send_quoted(thread_id, text, reply_to)
        if not sent:
            self.cl.direct_answer(thread_id, text)
        self.reply_times.append(time.time())

    def _send_quoted(self, thread_id, text, reply_to):
        """Quote-reply, tried two ways: (1) instagrapi's direct_send, (2) a direct
        Instagram request (works on older instagrapi versions). If both fail the
        caller falls back to a normal message and the real reason is logged."""
        errors = []
        try:
            self.cl.direct_send(text, thread_ids=[int(thread_id)], reply_to_message=reply_to)
            log.info("Quote reply sent (library) -> message %s", getattr(reply_to, "id", "?"))
            return True
        except Exception as e:
            errors.append(f"library: {type(e).__name__}: {e}")
        try:
            token = str(uuid.uuid4().int & ((1 << 63) - 1))
            data = {
                "action": "send_item", "is_shh_mode": "0", "send_attribution": "direct_thread",
                "client_context": token, "mutation_token": token, "offline_threading_id": token,
                "text": text, "thread_ids": json.dumps([int(thread_id)]),
                "is_x_transport_forward": "false", "replied_to_action_source": "swipe",
                "replied_to_item_id": str(reply_to.id),
                "_uuid": getattr(self.cl, "uuid", ""),
                "device_id": getattr(self.cl, "android_device_id", ""),
            }
            ctx = getattr(reply_to, "client_context", None)
            if ctx:
                data["replied_to_client_context"] = str(ctx)
            else:
                log.warning("Message has no client_context - the quote may not show")
            self.cl.private_request("direct_v2/threads/broadcast/text/", data=data, with_signature=False)
            log.info("Quote reply sent (raw) -> message %s", getattr(reply_to, "id", "?"))
            return True
        except Exception as e:
            errors.append(f"raw: {type(e).__name__}: {e}")
        self.quote_fail_count += 1
        if self.quote_fail_count <= 5:
            log.warning("QUOTE REPLY FAILED, sent a normal message instead | %s", " | ".join(errors))
        return False

    def react(self, thread_id, item_id, emoji=REACT_EMOJI):
        now = time.time()
        self.react_times[:] = [t for t in self.react_times if now - t < 60]
        if MAX_REACTS_PER_MIN and len(self.react_times) >= MAX_REACTS_PER_MIN:
            return
        ctx = str(uuid.uuid4().int & ((1 << 63) - 1))
        data = {
            "item_type": "reaction", "reaction_type": "like", "reaction_status": "created",
            "node_type": "item", "thread_id": str(thread_id), "item_id": str(item_id),
            "client_context": ctx, "mutation_token": ctx, "emoji": emoji,
            "_uuid": getattr(self.cl, "uuid", ""),
            "device_id": getattr(self.cl, "android_device_id", ""),
        }
        try:
            self.cl.private_request("direct_v2/threads/broadcast/reaction/",
                                    data=data, with_signature=False)
            self.react_times.append(now)
        except Exception as e:
            if not self.react_warned:       # avoid log spam
                log.warning("Reaction failed (@%s): %s", self.username, e)
                self.react_warned = True

    # ---- polling ----
    def fetch_threads(self):
        if self.tml_ok:
            try:
                return self.cl.direct_threads(amount=THREADS_TO_CHECK,
                                              thread_message_limit=MSGS_PER_THREAD)
            except TypeError:        # older instagrapi without this option
                self.tml_ok = False
        return self.cl.direct_threads(amount=THREADS_TO_CHECK)

    def poll_once(self):
        for thread in self.fetch_threads():
            msgs = sorted(thread.messages, key=lambda m: m.timestamp)
            if thread.id not in self.last_seen:      # first poll: ignore old messages
                self.last_seen[thread.id] = msgs[-1].timestamp if msgs else None
                continue
            for m in msgs:
                prev = self.last_seen[thread.id]
                if prev is None or m.timestamp > prev:
                    self.last_seen[thread.id] = m.timestamp
                    try:
                        self.submit(handle_message(self, thread, m, run=False))
                    except Exception as e:
                        log.error("Handler error: %s", e)

    def run(self):
        log.info("Bot @%s is running.", self.username)
        while not self.stop_event.is_set():
            try:
                self.poll_once()
                if POLL_SECONDS:
                    self.stop_event.wait(POLL_SECONDS)
            except LoginRequired:
                log.error("Session expired for @%s. Add it again with a fresh session ID.", self.username)
                break
            except Exception as e:
                log.error("@%s error: %s (retrying in %ss)", self.username, e, ERROR_WAIT_SECONDS)
                self.stop_event.wait(ERROR_WAIT_SECONDS)
        self.alive = False

    def start(self):
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.alive = False


# ---------------------------------------------------------------------
# 6) GENERAL COMMANDS   (each: func(ctx) -> reply text)
#    RULE: a reply must never start with PREFIX, or the bot would trigger itself.
# ---------------------------------------------------------------------
JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "I told my Wi-Fi we needed to talk. It said it had lost the connection.",
    "My phone battery and my motivation have one thing in common: both die at 1%.",
    "I would tell you a UDP joke, but you might not get it.",
]
QUOTES = [
    "Small steps every day lead to big results.",
    "What is difficult today becomes your strength tomorrow.",
    "Discipline beats motivation. Show up anyway.",
    "Progress, not perfection.",
]
LINE = "━━━━━━━━━━━━━━━━━━━━"


def cmd_panel(ctx):
    P = PREFIX
    return (
        f"🎧 {BRAND}  |  COMMAND PANEL\n"
        f"{LINE}\n"
        "GENERAL\n"
        f"{P}pulse      latency check\n"
        f"{P}clock      current time\n"
        f"{P}today      today's date\n"
        f"{P}laugh      random joke\n"
        f"{P}spark      motivational quote\n"
        f"{P}roll       roll a dice (1-6)\n"
        f"{P}toss       heads or tails\n"
        f"{P}math 2+2   calculator\n"
        f"{P}runtime    bot uptime\n"
        f"{P}info       about this bot\n"
        f"{P}panel      this menu\n"
        f"{LINE}\n"
        f"OWNER ONLY  (👑 {OWNER_NAME})\n"
        f"{P}grant <user>    give sudo access\n"
        f"{P}revoke <user>   remove sudo access\n"
        f"{P}elite           list sudo users\n"
        f"{P}boss            show the owner\n"
        f"{P}deploy          connect another bot\n"
        f"{P}abort           cancel a deploy\n"
        f"{P}fleet           list connected bots\n"
        f"{P}retire <user>   disconnect a bot\n"
        f"{P}vibe [on/off]   auto-react {REACT_EMOJI} to my messages\n"
        f"{P}flag <user>     flag a scammer (or reply to their message)\n"
        f"{P}unflag <user>   remove a flag\n"
        f"{P}watchlist       list flagged users\n"
        f"{P}alerts          set the warning texts (each one is sent as a reply)\n"
        f"{P}slide <user> <1-{SLIDE_MAX}>   slide-reply a warning (or reply + {P}slide <n>)\n"
        f"{P}halt            stop slide-replies\n"
        f"{LINE}\n"
        f"Powered by {OWNER_NAME}"
    )


def cmd_pulse(ctx):
    try:
        latency = max(0, int((time.time() - ctx.msg.timestamp.timestamp()) * 1000))
    except Exception:
        latency = 0
    return f"🏓 Pong!  Latency: {latency} ms"


def cmd_clock(ctx):
    return datetime.now().strftime("🕒 %d %b %Y, %I:%M:%S %p")


def cmd_today(ctx):
    return datetime.now().strftime("📅 %A, %d %B %Y")


def cmd_laugh(ctx):
    return "😂 " + random.choice(JOKES)


def cmd_spark(ctx):
    return "💬 " + random.choice(QUOTES)


def cmd_roll(ctx):
    return f"🎲 You rolled a {random.randint(1, 6)}"


def cmd_toss(ctx):
    return "🪙 " + random.choice(["Heads", "Tails"])


def cmd_runtime(ctx):
    s = int(time.time() - START_TIME)
    return f"⏱ Uptime: {s // 3600}h {(s % 3600) // 60}m {s % 60}s"


def cmd_info(ctx):
    return (f"🎧 {BRAND}\n{LINE}\n"
            f"Owner : {OWNER_NAME}\n"
            f"Bots online : {sum(1 for b in BOTS if b.alive)}\n"
            f"Send {PREFIX}panel to see all commands.")


def cmd_math(ctx):
    expr = "".join(ctx.args)
    if not expr:
        return f"Usage: {PREFIX}math 12*(3+4)"
    if len(expr) > 60 or "**" in expr:
        return "❌ Expression too long, or powers (**) are not allowed."
    if not all(c in "0123456789+-*/(). %" for c in expr):
        return "❌ Only numbers and + - * / ( ) are allowed."
    try:
        return f"🧮 {expr} = {eval(expr, {'__builtins__': {}}, {})}"
    except Exception:
        return "❌ Invalid expression."


COMMANDS = {
    "pulse": cmd_pulse, "clock": cmd_clock, "today": cmd_today, "laugh": cmd_laugh,
    "spark": cmd_spark, "roll": cmd_roll, "toss": cmd_toss, "math": cmd_math,
    "runtime": cmd_runtime, "info": cmd_info, "panel": cmd_panel,
}

# ---------------------------------------------------------------------
# 7) OWNER COMMANDS
# ---------------------------------------------------------------------
def resolve_target(bot, args, msg):
    """Find a user from a replied-to message, a numeric ID or a username.
    Returns (id, username) or (None, error_text)."""
    replied = getattr(msg, "reply", None) or getattr(msg, "replied_to_message", None)
    if replied is not None and getattr(replied, "user_id", None) and not args:
        uid = str(replied.user_id)
        try:
            return uid, bot.cl.username_from_user_id(int(uid))
        except Exception:
            return uid, uid
    if not args:
        return None, "Usage: <command> <username/id>, or reply to the person's message with the command."
    target = args[0].lstrip("@")
    try:
        if target.isdigit():
            return target, bot.cl.username_from_user_id(int(target))
        return str(bot.cl.user_id_from_username(target)), target
    except Exception:
        return None, f"❌ User not found: {target}"


def is_protected(uid):
    return (OWNER and uid == OWNER["id"]) or uid in {b.id for b in BOTS}


# ---- sudo ----
def cmd_grant(ctx):
    uid, info = resolve_target(ctx.bot, ctx.args, ctx.msg)
    if uid is None:
        return info
    if OWNER and uid == OWNER["id"]:
        return "👑 That user is already the owner."
    if uid in {b.id for b in BOTS}:
        return "❌ A bot cannot be given sudo access."
    if uid in SUDO:
        return f"ℹ️ @{info} already has sudo access."
    SUDO[uid] = info
    save_sudo()
    return f"✅ Sudo access granted to @{info}."


def cmd_revoke(ctx):
    uid, info = resolve_target(ctx.bot, ctx.args, ctx.msg)
    if uid is None:
        return info
    if uid not in SUDO:
        return f"ℹ️ @{info} is not in the sudo list."
    SUDO.pop(uid)
    save_sudo()
    return f"🗑 Sudo access removed from @{info}."


def cmd_elite(ctx):
    if not SUDO:
        return "📋 There are no sudo users yet."
    return "📋 Sudo users\n" + LINE + "\n" + "\n".join(
        f"{i}. @{n}" for i, n in enumerate(SUDO.values(), 1))


def cmd_boss(ctx):
    return f"👑 Owner: {OWNER_NAME} (@{OWNER.get('username', OWNER['id'])})"


# ---- fleet (multi-bot) ----
def cmd_deploy(ctx):
    if len(BOTS) >= MAX_BOTS:
        return f"❌ The limit is {MAX_BOTS} bots. Remove one with {PREFIX}retire first."
    PENDING_DEPLOY[(ctx.thread.id, str(ctx.msg.user_id))] = time.time() + DEPLOY_TIMEOUT_SECONDS
    return (f"🔑 Send the new bot account's sessionid in this chat "
            f"(within {DEPLOY_TIMEOUT_SECONDS} seconds).\nSend {PREFIX}abort to cancel.")


def cmd_abort(ctx):
    if PENDING_DEPLOY.pop((ctx.thread.id, str(ctx.msg.user_id)), None):
        return "❎ Deploy cancelled."
    return "ℹ️ There is no pending deploy."


def finish_deploy(session_id):
    """The owner sent a session ID: log the new bot in and start it. Returns the reply text."""
    session_id = session_id.strip().strip("\"'")
    if len(session_id) < 20 or " " in session_id:
        return f"❌ That does not look like a valid sessionid. Send {PREFIX}deploy to try again."
    if len(BOTS) >= MAX_BOTS:
        return f"❌ The limit is {MAX_BOTS} bots."
    try:
        nb = Bot(session_id, extra=True)
    except Exception as e:
        return f"❌ Login failed: {str(e)[:150]}"
    if nb.id in {b.id for b in BOTS}:
        return f"ℹ️ @{nb.username} is already connected."
    BOTS.append(nb)
    save_bots()
    nb.start()
    log.info("New bot deployed: @%s", nb.username)
    return (f"✅ New bot connected: @{nb.username}\nTotal bots: {len(BOTS)}\n"
            "⚠️ Please unsend your sessionid message now.")


def cmd_fleet(ctx):
    lines = [f"{i}. @{b.username} {'(main)' if not b.extra else ''} - {'🟢 online' if b.alive else '🔴 offline'}"
             for i, b in enumerate(BOTS, 1)]
    return "🤖 Connected bots\n" + LINE + "\n" + "\n".join(lines)


def cmd_retire(ctx):
    if not ctx.args:
        return f"Usage: {PREFIX}retire <username>"
    name = ctx.args[0].lstrip("@").lower()
    for b in BOTS:
        if b.username.lower() == name:
            if not b.extra:
                return "❌ The main bot cannot be retired from chat."
            b.stop()
            BOTS.remove(b)
            save_bots()
            return f"🗑 @{b.username} has been disconnected."
    return f"❌ No bot named @{name} was found."


# ---- vibe (auto-react) ----
def cmd_vibe(ctx):
    if ctx.args and ctx.args[0].lower() in ("on", "off"):
        CONFIG["react"] = ctx.args[0].lower() == "on"
    else:
        CONFIG["react"] = not CONFIG["react"]
    save_config()
    return f"{REACT_EMOJI} Vibe mode is now {'ON ✅' if CONFIG['react'] else 'OFF ❌'}"


# ---- scam alerts ----
def alert_messages(uname):
    """The warning replies for ONE message from a flagged user: "@user <text>" for every text."""
    pool = list(CONFIG.get("alerts") or DEFAULT_ALERTS)
    return [f"@{uname} {t}" for t in pool]


def cmd_flag(ctx):
    uid, info = resolve_target(ctx.bot, ctx.args, ctx.msg)
    if uid is None:
        return info
    if is_protected(uid) or uid in SUDO:
        return "❌ The owner, sudo users and bots cannot be flagged."
    if uid in SCAM:
        return f"ℹ️ @{info} is already flagged."
    SCAM[uid] = {"username": info}
    save_scam()
    return (f"🚨 @{info} has been flagged. Every time they send a message, each bot will reply to it "
            f"with all the warning texts.\nSet your own texts with {PREFIX}alerts.")


def cmd_unflag(ctx):
    uid, info = resolve_target(ctx.bot, ctx.args, ctx.msg)
    if uid is None:
        return info
    if uid not in SCAM:
        return f"ℹ️ @{info} is not flagged."
    SCAM.pop(uid)
    save_scam()
    return f"✅ @{info} has been removed from the watchlist."


def cmd_watchlist(ctx):
    if not SCAM:
        return "📋 The watchlist is empty."
    return "🚨 Flagged users\n" + LINE + "\n" + "\n".join(
        f"{i}. @{v.get('username', k)}" for i, (k, v) in enumerate(SCAM.items(), 1))


def cmd_alerts(ctx):
    """.alerts | .alerts add <text> | .alerts del <number> | .alerts clear"""
    sub, _, rest = ctx.raw.partition(" ")
    sub, rest = sub.lower(), rest.strip()
    texts = CONFIG.get("alerts") or []

    if sub in ("", "list"):
        shown = texts or DEFAULT_ALERTS
        body = "\n".join(f"{i}. @user {t}" for i, t in enumerate(shown, 1))
        head = "default texts" if not texts else f"{len(texts)} text{'s' if len(texts) != 1 else ''}"
        return (f"📝 Warning texts ({head})\n{LINE}\n{body}\n{LINE}\n"
                "A flagged user gets ALL of these as replies every time they send a message.\n"
                f"{PREFIX}alerts add <text>\n{PREFIX}alerts del <number>\n{PREFIX}alerts clear")
    if sub == "add":
        if not rest:
            return f"Usage: {PREFIX}alerts add <text>\nExample: {PREFIX}alerts add Do not trust this guy"
        if len(rest) > ALERT_MAX_LEN:
            return f"❌ That text is too long (max {ALERT_MAX_LEN} characters)."
        if len(texts) >= MAX_ALERTS:
            return f"❌ You already have {MAX_ALERTS} texts. Remove one with {PREFIX}alerts del <number>."
        texts.append(rest)
        CONFIG["alerts"] = texts
        save_config()
        return f"✅ Text #{len(texts)} saved: @user {rest}"
    if sub in ("del", "remove", "rm"):
        if not texts:
            return "ℹ️ There are no custom texts to remove."
        if not rest.isdigit() or not (1 <= int(rest) <= len(texts)):
            return f"❌ Usage: {PREFIX}alerts del <number from 1 to {len(texts)}>"
        removed = texts.pop(int(rest) - 1)
        CONFIG["alerts"] = texts
        save_config()
        return f"🗑 Removed: {removed}"
    if sub == "clear":
        CONFIG["alerts"] = []
        save_config()
        return "🗑 All custom texts removed. The 3 default texts are active again."
    return f"Usage: {PREFIX}alerts  |  add <text>  |  del <number>  |  clear"


# ---- slide (slide-reply a warning a few times) ----
def _run_slide(bot, thread_id, target_msg, uname, count, key, stop):
    try:
        for i in range(count):
            if stop.is_set():
                break
            pool = alert_messages(uname)
            bot.send(thread_id, pool[i % len(pool)], reply_to=target_msg)
            if i < count - 1:
                stop.wait(SLIDE_INTERVAL)
    except Exception as e:
        log.error("Slide error: %s", e)
    finally:
        with LOCK:
            if SLIDE_TASKS.get(key) is stop:
                SLIDE_TASKS.pop(key, None)


def cmd_slide(ctx):
    """.slide <user> <count>   or reply to a scammer's message with   .slide <count>"""
    args = list(ctx.args)
    replied = getattr(ctx.msg, "reply", None) or getattr(ctx.msg, "replied_to_message", None)
    target_msg = None

    if replied is not None and getattr(replied, "user_id", None):
        uid = str(replied.user_id)
        target_msg = replied
        count_arg = args[0] if args else None
        try:
            uname = ctx.bot.cl.username_from_user_id(int(uid))
        except Exception:
            uname = uid
    else:
        if not args:
            return (f"Usage: {PREFIX}slide <user> <count>\n"
                    f"or reply to a scammer's message with {PREFIX}slide <count>")
        uid, uname = resolve_target(ctx.bot, args[:1], ctx.msg)
        if uid is None:
            return uname
        count_arg = args[1] if len(args) > 1 else None

    try:
        count = int(count_arg) if count_arg is not None else 3
    except ValueError:
        return f"❌ The count must be a number, for example: {PREFIX}slide @user 5"
    if count <= 0:
        return (f"❌ Unlimited slide-replies are not supported because they flood the chat. "
                f"Use a count from 1 to {SLIDE_MAX}. For automatic warnings on every message, use {PREFIX}flag.")
    count = min(count, SLIDE_MAX)

    if is_protected(uid) or uid in SUDO:
        return f"❌ {PREFIX}slide cannot target the owner, sudo users or bots."

    if target_msg is None:       # find this user's latest message in the chat
        mine = [m for m in getattr(ctx.thread, "messages", []) if str(m.user_id) == uid]
        if not mine:
            return (f"❌ No recent message from @{uname} was found in this chat. "
                    f"Reply to their message with {PREFIX}slide instead.")
        target_msg = max(mine, key=lambda m: m.timestamp)

    tid = ctx.thread.id
    if any(k[0] == tid and k[1] == uid for k in SLIDE_TASKS):
        return f"ℹ️ A slide-reply on @{uname} is already running. Send {PREFIX}halt to stop it."

    def start(b):           # every bot in the chat slides at the same time
        key = (tid, uid, b.id)
        if key in SLIDE_TASKS:
            return None
        stop = threading.Event()
        SLIDE_TASKS[key] = stop
        threading.Thread(target=_run_slide, args=(b, tid, target_msg, uname, count, key, stop),
                         daemon=True).start()
        return None
    ctx.per_bot.append(start)
    return f"🎯 Sending {count} slide-repl{'y' if count == 1 else 'ies'} to @{uname}. Send {PREFIX}halt to stop."


def cmd_halt(ctx):
    tid = ctx.thread.id
    targets = [k for k in SLIDE_TASKS if k[0] == tid]
    if ctx.args:
        uid, uname = resolve_target(ctx.bot, ctx.args[:1], ctx.msg)
        if uid is None:
            return uname
        targets = [k for k in targets if k[1] == uid]
    if not targets:
        return "ℹ️ No slide-reply is running in this chat."
    for k in targets:
        SLIDE_TASKS[k].set()
    return f"🛑 Stopped {len(targets)} slide-reply task{'s' if len(targets) != 1 else ''}."


OWNER_COMMANDS = {
    "boss": cmd_boss, "grant": cmd_grant, "revoke": cmd_revoke, "elite": cmd_elite,
    "deploy": cmd_deploy, "abort": cmd_abort, "fleet": cmd_fleet, "retire": cmd_retire,
    "vibe": cmd_vibe, "flag": cmd_flag, "unflag": cmd_unflag, "watchlist": cmd_watchlist,
    "alerts": cmd_alerts,
    "slide": cmd_slide, "halt": cmd_halt,
}

# ---------------------------------------------------------------------
# 8) MESSAGE HANDLER
#    Every message is DECIDED once (so state changes like .vibe or .flag happen only
#    one time), but EVERY connected bot in that chat then responds / reacts at once.
# ---------------------------------------------------------------------
def thread_member_ids(thread):
    ids = set()
    for u in getattr(thread, "users", None) or []:
        pk = getattr(u, "pk", None) or getattr(u, "id", None)
        if pk:
            ids.add(str(pk))
    return ids


def handle_message(bot, thread, msg, run=True):
    """Decide once, then let all bots that are in this chat respond at the same time.
    run=False returns this bot's actions (the poller sends them through its worker pool);
    run=True sends them right away."""
    per_bot = {}
    with LOCK:
        mid = str(msg.id)
        entry = DECISIONS.get(mid)
        if entry is None:
            entry = {"fns": _decide(bot, thread, msg), "done": set()}
            DECISIONS[mid] = entry
            while len(DECISIONS) > 3000:
                DECISIONS.popitem(last=False)
            targets = [bot]
            members = thread_member_ids(thread)
            for b in list(BOTS):                       # other bots in the same chat respond instantly
                if b is not bot and b.alive and b.id in members:
                    targets.append(b)
        else:
            targets = [bot] if bot.id not in entry["done"] else []
        for b in targets:
            entry["done"].add(b.id)
            for fn in entry["fns"]:
                try:
                    act = fn(b)
                except Exception as e:
                    log.error("Handler error: %s", e)
                    continue
                if act:
                    per_bot.setdefault(b, []).append(act)

    mine = per_bot.pop(bot, [])
    for other, acts in per_bot.items():
        if run:
            for a in acts:
                Bot._run_action(a)
        else:
            other.submit(acts)
    if run:
        for a in mine:
            a()
    return mine


def _decide(bot, thread, msg):
    """Runs once per message. Returns a list of factories f(bot) -> action | None."""
    global OWNER
    fns = []
    sender = str(msg.user_id)

    # 0) Ignore messages sent by any of our own bots (prevents loops)
    if sender in {b.id for b in BOTS}:
        return fns

    tid = thread.id
    text = (msg.text or "").strip()
    is_owner = OWNER is not None and sender == OWNER["id"]
    is_group = bool(getattr(thread, "is_group", False))

    def say(txt):
        def f(b):
            if not b.rate_ok():
                return None
            return lambda: b.send(tid, txt)
        fns.append(f)

    # 1) The owner sent a session ID after .deploy
    if is_owner and text and not text.startswith(PREFIX):
        expiry = PENDING_DEPLOY.pop((tid, sender), None)
        if expiry:
            say(finish_deploy(text) if time.time() <= expiry
                else f"⌛ Timed out. Send {PREFIX}deploy to start again.")
            return fns

    # 2) No owner yet: the first DM of ".crown" claims ownership
    if OWNER is None:
        if not text.startswith(PREFIX):
            return fns
        parts = text[len(PREFIX):].split()
        if not parts or parts[0].lower() != "crown" or is_group:
            return fns
        if CLAIM_CODE and (len(parts) < 2 or parts[1] != CLAIM_CODE):
            return fns
        try:
            uname = bot.cl.username_from_user_id(int(sender))
        except Exception:
            uname = sender
        OWNER = {"id": sender, "username": uname}
        save_owner()
        say(f"👑 Welcome, {OWNER_NAME}! You are now the permanent owner of {BRAND}.\n"
            f"Send {PREFIX}panel to see all commands.")
        log.info("New owner set: @%s (%s)", uname, sender)
        return fns

    # 3) Every bot reacts to the owner's messages while vibe mode is ON
    if is_owner and CONFIG.get("react"):
        fns.append(lambda b: (lambda: b.react(tid, msg.id)))

    # 4) A flagged user wrote in a group -> every bot quote-replies to EVERY message
    if sender in SCAM:
        if is_group:
            uname = SCAM[sender].get("username", sender)

            def alert(b):
                if SCAM_MAX_PER_MIN:
                    now = time.time()
                    hits = SCAM_HITS.setdefault((sender, tid, b.id), [])
                    hits[:] = [t for t in hits if now - t < 60]
                    if len(hits) >= SCAM_MAX_PER_MIN:
                        return None
                    hits.append(now)
                if not b.rate_ok():
                    return None
                texts = alert_messages(uname)

                def go():
                    for t in texts:
                        b.send(tid, t, reply_to=msg)
                return go
            fns.append(alert)
        return fns

    # 5) Only the owner and sudo users can run commands
    if not (is_owner or sender in SUDO):
        return fns
    if len(text) < 2 or not text.startswith(PREFIX):
        return fns
    parts = text[len(PREFIX):].split()
    if not parts:
        return fns
    name, args = parts[0].lower(), parts[1:]
    raw = text[len(PREFIX) + len(parts[0]):].strip()

    if name in OWNER_COMMANDS:
        if not is_owner:
            return fns
        func = OWNER_COMMANDS[name]
    elif name in COMMANDS:
        func = COMMANDS[name]
    else:
        return fns

    ctx = SimpleNamespace(bot=bot, thread=thread, msg=msg, args=args, name=name, raw=raw, per_bot=fns)
    reply = func(ctx)
    if reply:
        say(reply)
    log.info("Command '%s%s' by %s (thread %s)", PREFIX, name, "owner" if is_owner else "sudo", tid)
    return fns


# ---------------------------------------------------------------------
# 9) MAIN
# ---------------------------------------------------------------------
LOGIN_HELP = (
    "   Instagram rejected this login. Common reasons:\n"
    "   - Wrong username/password, or an expired / logged-out session ID.\n"
    "   - Instagram is blocking this server's IP (VPS / datacenter). Try again later, or run the\n"
    "     bot from your phone / home PC.\n"
    "   - The account needs verification: open the Instagram app, approve \"It was me\" and try again.\n"
    "   - Very new accounts get blocked quickly: use the account normally for a few days first.")


def prompt(text):
    try:
        return input(text).strip()
    except EOFError:
        sys.exit("\n❌ No input available. Run the script in an interactive terminal.")


def prompt_secret(text):
    """Read a password without showing it (falls back to normal input if not supported)."""
    try:
        return getpass.getpass(text).strip()
    except Exception:
        return prompt(text)


def login_main_bot():
    """Log the main bot in. A saved/environment session is tried first, and the menu is shown
    only when there is none or it has expired. Use --new-login to always show the menu."""
    global SESSION_ID
    saved = (read_json(MAIN_SESSION_FILE, {}) or {}).get("session_id", "")
    tries = []
    if "--new-login" not in sys.argv:
        if SESSION_ID:
            tries.append(("environment", SESSION_ID))
        if saved and saved != SESSION_ID:
            tries.append(("saved", saved))

    for source, sid in tries:
        try:
            bot = Bot(sid, settings_file=SETTINGS_FILE)
            log.info("Logged in with the %s session (no need to log in again).", source)
            if sid != saved:
                write_json(MAIN_SESSION_FILE, {"session_id": sid}, private=True)
            return bot
        except Exception as e:
            log.warning("Could not log in with the %s session (expired?): %s", source, e)

    for attempt in range(3):
        print("\nChoose how to log in:\n  1) Session ID\n  2) Username and password")
        choice = prompt("Enter 1 or 2: ")
        try:
            if choice == "1":
                sid = prompt("Paste the Instagram sessionid: ")
                if not sid:
                    print("❌ No session ID entered.")
                    continue
                bot = Bot(sid, settings_file=SETTINGS_FILE)
            elif choice == "2":
                username = prompt("Instagram username: ").lstrip("@")
                password = prompt_secret("Password (typing is hidden): ")
                if not username or not password:
                    print("❌ Username and password are both required.")
                    continue
                bot = Bot(username=username, password=password, settings_file=SETTINGS_FILE)
            else:
                print("❌ Please enter 1 or 2.")
                continue
        except Exception as e:
            print(f"❌ Login failed: {str(e)[:200]}\n{LOGIN_HELP}")
            continue
        if bot.session_id:
            write_json(MAIN_SESSION_FILE, {"session_id": bot.session_id}, private=True)
            log.info("Session saved to %s. You will not be asked again.", MAIN_SESSION_FILE)
        return bot
    sys.exit("❌ Login failed 3 times. Exiting.")


def main():
    global OWNER, SESSION_ID

    if "--reset-owner" in sys.argv:
        if os.path.exists(OWNER_FILE):
            os.remove(OWNER_FILE)
        OWNER = None
        log.info("Owner has been reset.")

    main_bot = login_main_bot()
    BOTS.append(main_bot)
    log.info("%s | main bot: @%s (%s)", BRAND, main_bot.username, main_bot.id)

    # restart the extra bots that were added earlier with .deploy
    for entry in read_json(BOTS_FILE, []):
        if len(BOTS) >= MAX_BOTS:
            break
        try:
            b = Bot(entry["session_id"], settings=entry.get("settings"), extra=True)
            if b.id not in {x.id for x in BOTS}:
                BOTS.append(b)
                log.info("Extra bot online: @%s", b.username)
        except Exception as e:
            log.warning("A saved bot could not log in and was removed: %s", e)
    save_bots()

    if OWNER:
        log.info("Owner: %s (@%s)", OWNER_NAME, OWNER.get("username", "?"))
    else:
        log.info("No owner yet. DM the bot '%s' to become the owner.",
                 PREFIX + "crown" + (" " + CLAIM_CODE if CLAIM_CODE else ""))

    for b in list(BOTS):
        b.start()

    try:
        for b in list(BOTS):
            b.thread.join()
        log.error("All bots have stopped.")
    except KeyboardInterrupt:
        log.info("Shutting down the bots...")
        for b in list(BOTS):
            b.stop()


if __name__ == "__main__":
    main()
