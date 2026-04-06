# gchat_notify 🔔

**Universal Google Chat notification library** — add progress updates, error alerts, and completion cards to any Python project in minutes.

---

## Features
- 📊 **Progress cards** with visual progress bars
- 🔴 **Error alerts** with traceback snippets
- ✅ **Completion notifications** with duration
- ⚠️ **Warning cards**
- 🤖 **Two-way bot** — receive and respond to commands from Google Chat
- 🎛️ **Three usage patterns**: direct API, decorators, or context managers

---

## Installation

Install once, use everywhere:

```bash
pip install -e ~/Documents/gchat_notify
```

Or add to any project's `requirements.txt`:
```
-e /Users/YourName/Documents/gchat_notify
```

---

## Step 1: Get a Webhook URL (5 minutes, free)

This is required for **sending** notifications to Google Chat.

1. Open [Google Chat](https://chat.google.com)
2. Click a Space (or create one, e.g. "Dev Alerts")
3. Click the space name at the top → **Manage webhooks**
4. Click **Add webhook** → give it a name (e.g. "Notifications") → **Save**
5. Copy the URL shown

---

## Step 2: Configure

Create a `.env` file in your project directory:

```bash
cp ~/Documents/gchat_notify/.env.example .env
# Edit .env and set GCHAT_WEBHOOK_URL
```

Or export it in your shell:

```bash
export GCHAT_WEBHOOK_URL="https://chat.googleapis.com/v1/spaces/..."
export GCHAT_APP_NAME="PDP Optimizer"
```

---

## Usage

### Pattern 1: Direct API

```python
from gchat_notify import Notifier

n = Notifier()

# Progress update
n.send_progress("ETL Job", step=2, total=5, detail="Transforming records")

# Error alert
n.send_error("ETL Job", exc)

# Completion
n.send_completion("ETL Job", summary="Processed 1,200 rows", duration=42.3)

# Warning
n.send_warning("ETL Job", "Slow API response detected")
```

### Pattern 2: Context Manager ⭐ Recommended

```python
from gchat_notify import TaskTracker

with TaskTracker("PDP Optimization", total_steps=4) as task:
    task.step("Loading product data")
    load_data()

    task.step("Running AI analysis")
    run_ai()

    task.step("Writing to Google Sheets")
    write_sheets()

    task.step("Sending report")
    send_report()
# Auto-sends ✅ completion on success, 🔴 error on exception
```

### Pattern 3: Decorators

```python
from gchat_notify import notify_on_error, notify_on_completion

@notify_on_error("Data Pipeline")      # sends error card if it raises
@notify_on_completion("Data Pipeline") # sends completion card when it returns
def run_pipeline():
    ...
    return "Processed 500 items"       # returned string used as summary
```

---

## Two-Way Bot (Receive Commands)

This lets you type commands in Google Chat and get responses from your app.

### Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → APIs & Services → enable **Google Chat API**
2. Create a Chat App, set the **App URL** to your server's public URL + `/`
3. For local development, use [ngrok](https://ngrok.com):
   ```bash
   ngrok http 8080
   # Copy the HTTPS URL → paste into Google Chat App settings
   ```

### Usage

```python
from gchat_notify import BotServer, Notifier

bot = BotServer()
notifier = Notifier()

@bot.command("status")
def handle_status(event):
    return "✅ All systems running. Last job: 5 minutes ago."

@bot.command("run")
def handle_run(event):
    # Trigger your pipeline
    run_pipeline()
    return "🚀 Pipeline started!"

bot.start()  # Runs in background thread, non-blocking
```

Type `@YourBot status` in Google Chat → bot replies instantly.

---

## Running Tests

```bash
cd ~/Documents/gchat_notify
pip install pytest
pytest tests/ -v
```

---

## Adding to Existing Projects

### Legal Compliance Checker / PDP Optimizer / any app

```python
# At the top of your main script
from gchat_notify import Notifier, TaskTracker

notifier = Notifier(app_name="Legal Compliance Checker")

# Wrap your main workflow
with TaskTracker("Compliance Analysis", total_steps=3, notifier=notifier) as task:
    task.step("Loading document")
    task.step("Running Gemini analysis")
    task.step("Writing results")
```

---

## Environment Variables Reference

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GCHAT_WEBHOOK_URL` | ✅ | — | Incoming Webhook URL |
| `GCHAT_APP_NAME` | ❌ | `App` | Label shown in all cards |
| `GCHAT_BOT_PORT` | ❌ | `8080` | Port for two-way bot server |
