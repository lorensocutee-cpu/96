PROJECT: COMPLETE INSTAGRAM BOT MIGRATION — INSTAGRAPI TO PLAYWRIGHT

You are an expert Python engineer specializing in Playwright, browser automation, asynchronous programming, Linux compatibility, and reliable application architecture.

I have an existing Python project named "6969.py". It is an Instagram DM and group-chat monitoring bot currently built using "instagrapi".

Your task is to convert the COMPLETE project into a Playwright-based implementation.

This is a full backend migration, NOT a partial rewrite or a simplified replacement.

1. MOST IMPORTANT RULE — PRESERVE EXISTING BEHAVIOUR

Before modifying anything:

1. Read the entire "6969.py" file from beginning to end.
2. Understand every class, function, command, handler, configuration variable, JSON file, and background task.
3. Build an internal feature and dependency map.
4. Identify every place where "instagrapi" is used.
5. Plan the Playwright replacement before editing.

Preserve the existing:

- Command names and command syntax.
- Command responses and menu formatting.
- Owner and sudo permission system.
- Configuration structure wherever compatible.
- JSON filenames and existing saved settings.
- Bot management and monitoring workflow.
- Logging and error-handling behaviour.
- Existing feature limits and validation.
- User-facing experience.

Do not remove features simply because they are difficult to migrate.

Do not arbitrarily rename commands, variables, files, or configuration options.

Do not produce a completely different bot.

2. COMPLETE PLAYWRIGHT MIGRATION

Remove "instagrapi" as the Instagram automation backend.

Use:

- Python Playwright.
- Chromium browser.
- Async Playwright APIs.
- Asyncio for browser operations and background monitoring.
- A clean browser/session management architecture.

All Instagram browser interactions must go through Playwright.

Do not leave hidden "instagrapi" dependencies or silently fall back to the old backend.

Do not implement Instagram's private mobile API endpoints as a substitute for browser automation.

3. CROSS-PLATFORM COMPATIBILITY

The application must support both:

A. Linux server / VPS

- Debian and Ubuntu compatibility.
- Headless Chromium operation.
- No physical display required.
- Proper browser launch and shutdown.
- Persistent browser session storage.

B. Linux RDP desktop

- Headed Chromium operation.
- Browser visible on the remote desktop.
- Normal mouse and keyboard interaction.
- Support for systems with an available graphical display.

Provide a configurable launch mode:

BROWSER_MODE = "headless" or "headed"

The user must be able to change the mode from configuration.

Do not assume that a visible physical mouse cursor exists. Use Playwright's locator-based interaction wherever possible. Mouse movement and click operations should only be used when genuinely needed.

Handle missing DISPLAY environments cleanly. Do not silently switch modes without logging the reason.

4. LOGIN AND SESSION MANAGEMENT

Replace the existing instagrapi login process with browser-based authentication.

Requirements:

- Open Instagram login through Chromium.
- Allow the user to enter credentials manually in the browser.
- Support manual handling of legitimate verification and two-factor authentication challenges.
- Do not save account passwords in plain text.
- Save and reuse authenticated browser state securely.
- Support multiple independently authenticated bot accounts if the browser workflow permits it.
- Keep each account's session isolated.
- Detect expired sessions and ask for manual reauthentication.
- Do not repeatedly attempt failed logins.

Use Playwright's supported persistent browser context or storage-state mechanism.

Never print cookies, session tokens, passwords, or authentication data in logs.

Do not implement CAPTCHA bypass, stealth fingerprinting, proxy rotation, or security-check evasion.

5. EXISTING FEATURES TO PRESERVE

Inspect the original file and preserve these features wherever supported by Instagram Web:

General commands

- ".pulse"
- ".clock"
- ".today"
- ".laugh"
- ".spark"
- ".roll"
- ".toss"
- ".math"
- ".runtime"
- ".info"
- ".panel"

Owner and sudo system

- ".crown"
- ".grant"
- ".revoke"
- ".elite"
- ".boss"

Preserve the original owner identification and permission checks.

Multi-account management

- ".deploy"
- ".abort"
- ".fleet"
- ".retire"

Keep account isolation, account status tracking, and safe session management.

Reactions

- ".vibe"
- Preserve the ability to enable or disable the configured reaction feature where supported by Instagram Web.

Scam monitoring

- ".flag"
- ".unflag"
- ".watchlist"
- ".alerts"

Preserve the watchlist, saved alert texts, user lookup, and group monitoring logic.

For safety and platform reliability, send a single rate-limited scam warning or owner notification per relevant event rather than automatically flooding a chat with repeated targeted messages.

Slide and halt

- ".slide"
- ".halt"

Preserve the command interface and cancellation workflow, but do not implement repeated targeted message flooding. Use a single contextual warning or a confirmation/preview workflow instead.

Do not silently pretend an unsupported feature works. Clearly report unsupported Instagram Web operations.

6. INSTAGRAM GROUP CHAT MONITORING

This is one of the most important parts of the application.

The bot must be able to:

- Identify accessible DM conversations.
- Identify group conversations.
- Read newly available messages.
- Identify message sender and message ID.
- Identify the conversation/thread ID.
- Detect new messages without repeatedly processing old messages.
- Maintain message-processing state.
- Avoid processing its own messages.
- Detect messages from watchlisted accounts.
- Apply owner and sudo permission checks.
- Handle deleted, unavailable, or incomplete message elements gracefully.

Use reliable DOM locators and observable browser state.

Instagram's web interface can change. Keep selectors isolated in a dedicated module so they can be updated without rewriting the entire bot.

Do not assume that every mobile Instagram feature exists on Instagram Web.

7. MESSAGE REPLY AND MESSAGE OBJECTS

The original code relies on instagrapi message objects.

Create compatible internal data models for:

- Message
- User
- Thread
- Reply reference
- Bot account
- Monitoring event

For example, a normalized message object should expose the information required by the original command handlers:

- id
- user_id
- text
- timestamp
- reply / replied-to reference

Do not make the rest of the application depend directly on Playwright locator objects.

Separate browser extraction from business logic.

If a feature such as quoted replies is unsupported or unreliable in the web interface, report that limitation instead of claiming success.

8. ARCHITECTURE

Organize the implementation into clean modules.

Suggested structure:

project/
main.py
browser_manager.py
instagram_client.py
session_manager.py
message_parser.py
message_monitor.py
command_handler.py
permissions.py
config.py
models.py
storage.py
logger.py
requirements.txt
setup.sh
README.md

You may adjust this structure if the original project requires it, but keep the architecture understandable and maintainable.

Responsibilities:

- "browser_manager.py": Playwright initialization, browser contexts, lifecycle.
- "instagram_client.py": browser-based Instagram operations.
- "session_manager.py": secure persistent authentication state.
- "message_parser.py": extract and normalize messages.
- "message_monitor.py": monitor accessible conversations.
- "command_handler.py": preserve existing command behaviour.
- "permissions.py": owner, sudo, and access checks.
- "models.py": normalized internal data structures.
- "storage.py": safe JSON read/write operations.
- "logger.py": consistent logging.

Use a single asyncio event loop for browser operations.

Do not call Playwright objects from arbitrary worker threads.

9. PERFORMANCE AND STABILITY

The original project has multiple bot accounts and background monitoring tasks.

Implement a stable asynchronous design.

Requirements:

- Avoid blocking the browser event loop.
- Avoid uncontrolled parallel browser operations.
- Prevent duplicate message processing.
- Use proper task cancellation.
- Recover gracefully from browser disconnections.
- Use bounded retries with backoff.
- Avoid infinite retry loops.
- Close browser contexts cleanly on shutdown.
- Prevent duplicate login sessions.
- Avoid excessive DOM polling.
- Make monitoring intervals configurable.

Use locks where shared state needs protection.

10. CONFIGURATION AND EXISTING JSON FILES

Preserve compatible existing files:

- "settings.json"
- "owner.json"
- "sudo.json"
- "scam.json"
- "config.json"
- "bots.json"
- "main_session.json"

Do not delete or overwrite existing user data.

If the old session format is incompatible with Playwright, create a safe migration or first-run setup process.

Keep sensitive browser state separate from ordinary configuration.

Add appropriate file permissions and document which files must never be committed to GitHub.

11. DEPENDENCY INSTALLATION

Create a reliable setup process for Debian/Ubuntu Linux.

Requirements:

- Python dependency installation.
- Playwright installation.
- Chromium installation using Playwright's supported installation command.
- Clear error messages if system libraries are missing.
- A setup script that can be run again safely.
- A requirements.txt file.

Do not install dependencies every time the bot starts if they are already installed.

Do not use unsafe automatic system-wide package modifications.

Support running inside a Python virtual environment.

12. SECURITY

- Never expose passwords, cookies, or storage-state contents.
- Never print session information.
- Never commit authentication files.
- Add an appropriate ".gitignore".
- Keep owner-only commands protected.
- Validate all incoming command arguments.
- Avoid unsafe "eval()" usage.
- Handle malformed JSON without destroying the original file.
- Do not bypass Instagram security checks or account restrictions.

13. TESTING

Before considering the migration complete:

1. Verify Python syntax for every module.
2. Verify imports and dependencies.
3. Test configuration loading.
4. Test existing JSON compatibility.
5. Test owner and sudo permission logic.
6. Test command parsing.
7. Test message normalization.
8. Test duplicate-message prevention.
9. Test monitoring task cancellation.
10. Test graceful shutdown.
11. Test headless browser startup.
12. Test headed browser startup when a graphical display is available.
13. Test session persistence without exposing credentials.

Where live Instagram access is required, create a clearly documented manual test procedure.

Do not claim live Instagram functionality has been verified if it has only been tested with mocked data.

14. IMPORTANT DEVELOPMENT RULES

- Do not rewrite everything in one rushed operation.
- Do not omit functions from the original source.
- Do not replace real functionality with placeholder functions.
- Do not leave TODO comments in place of required functionality.
- Do not create fake successful responses.
- Do not silently swallow exceptions.
- Do not change the user's command interface unnecessarily.
- Keep the project readable and maintainable.
- Explain any unavoidable platform limitation.

First inspect the complete original file and produce a feature migration checklist.

Then implement the migration module by module.

Finally run the available tests, fix all detected errors, and provide:

1. Complete updated project files.
2. Final folder structure.
3. requirements.txt.
4. setup.sh.
5. ".gitignore".
6. Linux VPS installation instructions.
7. Linux RDP installation instructions.
8. Commands to start and stop the bot.
9. A list of features that are fully supported and features limited by Instagram Web.

FINAL GOAL:

A complete, maintainable Playwright-based replacement for the original "6969.py", retaining its command interface and legitimate group-chat scam-monitoring workflow, compatible with both headless Linux servers and headed Linux RDP desktops.
