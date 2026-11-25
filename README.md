# Citizen Complaint Board

A working Flask web application for Ghaziabad and ABES Campus. Citizens report local issues, area admins manage their area's queue, and a Super Admin approves admins and reviews escalations. The site uses the supplied rounded dark design with cyan actions, violet AI indicators, and green confirmed fixes. The interface is English.

The PPT is deferred at the user's request.

## Start the project on this laptop

In PowerShell:

```powershell
Set-Location -LiteralPath 'D:\Mini project'
.\run.ps1
```

Open http://127.0.0.1:5000 in your browser. If PowerShell blocks the local script, run the executable directly:

```powershell
.\.venv\Scripts\python.exe app.py
```

The server binds to the laptop's loopback address only. Stop it with Ctrl+C. This is a local college project, not a public government service. Keep the laptop awake while using it.

If a server is already running on port 5000, open the website directly instead of starting a second copy. The build leaves one local server running.

## Accounts and credentials

Initial credentials are stored only in `private/initial-logins.md`, which is excluded from Git. The file contains the generated Super Admin password and three labelled sample citizen logins. Do not share that file or `.env`.

- Super Admin login requires the generated password **and a real email OTP**.
- Citizens created through the website must verify a real email before accessing the portal.
- Area Admin applicants can use any email but must verify it and wait for Super Admin approval.
- Each area has at most one active Area Admin. Role and area checks run on the server.
- Sample citizen accounts are created explicitly by the local demo setup; their fake inboxes are never emailed. There is no website OTP bypass or public admin creation route.

## What is implemented

- Home page with database-backed metrics, reporting explanation, and labelled demonstration statistics.
- Citizen and admin registration, hashed passwords, Gmail OTP, expiry, attempt lockout, resend limits, secure session cookies, and CSRF protection.
- Citizen dashboard, complaint form, category selection, Ghaziabad area selection, ABES campus parts, map pin, English voice input when the browser supports it, and validated/re-encoded local photo uploads.
- Complaint tickets, filtering, timelines, priority labels and reasons, community support votes, and in-site notifications.
- Area-specific admin queue, critical-issue strip, progress notes, after-fix photos, citizen confirmation and reopening.
- Admin priority overrides with recorded reasons; emergency complaints remain at least 90/100 and show 112.
- Duplicate suggestions and explicit admin merging, retaining original tickets and access for every linked reporter. The primary reporter confirms the shared outcome.
- Hybrid AI priority service with strict response validation and deterministic keyword fallback.
- Daily brief generated on request and cached for the current Indian calendar day.
- Super Admin approvals, area addition/editing, all-area overview, priority heatmap, public report cards, and read-only activity records protected by database triggers.
- Hourly age refresh and overdue escalation while the application is running. Background email delivery handles real account notifications; sample incidents never generate real email.
- Photo consistency checks through the configured image-capable model, with an explicit unavailable state when the provider cannot process images.
- Responsive desktop/mobile layouts, local fonts/libraries, keyboard focus, labelled form controls, and a print-friendly area report.

## Integration status on the build machine

Gmail SMTP connection and App Password authentication succeeded. No test email was sent because `SMTP_TEST_RECIPIENT` was blank. Real registration/admin OTP delivery must be checked in the user's inbox during use; authentication success alone does not prove inbox delivery.

The saved Agent Router key was rejected with HTTP 401, `Invalid API Key!`, at the configured `https://co.agentrouter.org/v1` endpoint. A read-only check at `https://agentrouter.org/v1` was also rejected with an unauthorised-client response; the standard Python SDK check did not restore access. No successful live AI inference has been claimed. The app uses the fully implemented keyword fallback until a supported endpoint/key/model combination is available.

To restore live AI, enter the endpoint and token that belong to the same Agent Router account, plus an exact supported text model in `.env`. Enter a vision-capable model under `AI_VISION_MODEL` for photo checks. Restart the server after changing `.env`, then run:

```powershell
.\.venv\Scripts\python.exe scripts\check_integrations.py --ai-test
```

The diagnostic script never prints credentials. Model discovery is read only; `--ai-test` performs one inference attempt and counts it against `BUILD_AI_TEST_CALL_LIMIT`. Failed attempts count too. No credit purchases are automated. This is a request-count limit for build diagnostics, not a monetary limit on later app use. New live complaints and user-requested AI briefs/photo checks can use the account's API credits once configured.

For an authorised email-delivery check, fill `SMTP_TEST_RECIPIENT` and run:

```powershell
.\.venv\Scripts\python.exe scripts\check_integrations.py --send-test
```

This sends a setup-test email to that configured recipient only, within the saved test-email limit. Ordinary Gmail sending limits apply.

## Recreate the project environment

Python 3.11 or newer is recommended. This laptop's build was tested with Python 3.14.

```powershell
Set-Location -LiteralPath 'D:\Mini project'
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# On a new copy only: copy .env.example to .env and fill the values locally.
.\.venv\Scripts\python.exe scripts\fetch_assets.py
.\.venv\Scripts\python.exe create_superadmin.py
.\.venv\Scripts\python.exe seed_data.py
.\.venv\Scripts\python.exe app.py
```

The setup/seed scripts are idempotent and do not change existing passwords or duplicate sample records. Maps need internet access for OpenStreetMap tiles; form submission also works without a map pin. Browser speech recognition may need microphone permission and internet access. No paid map, chart, database, storage, hosting, or domain service is required.

## Demonstration walkthrough

1. Open the home page. The statistics include 12 invented complaints and are marked as demonstration data.
2. Sign in as the sample citizen Aarav. View the hostel water-supply ticket and support a different open campus issue.
3. Sign in as Super Admin using password and email OTP. Review the critical exposed-wire sample, all-area heatmap, overdue escalations, and report cards.
4. Open an active ticket, move it to In progress, and add a note. Mark it Resolved when ready for review; the admin cannot close it.
5. Return to the reporting citizen account and confirm the fix or reopen it with a reason. Sample Kabir owns the already-resolved canteen ticket (`CCB-2026-00003`), which is ready for confirmation.
6. Demonstrate an admin priority override, the activity log, and duplicate merging with two open tickets in the same area. Text similarity is a suggestion; merging always requires an admin's explicit decision and explanation.
7. Register an Area Admin with a real accessible inbox, verify email, then approve the application as Super Admin. Verify that the area admin cannot open a ticket from a different area.

Do not describe sample records as real civic incidents or describe keyword results as successful live AI results. The AI integration status above explains what still depends on the provider.

## Tests and verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests use isolated temporary databases and mocked/disabled external services. They do not send email, consume AI credits, or modify the demo database. They cover account approval, role isolation, database area isolation, OTP expiry/lockout/reuse, CSRF, password hashing, image validation, rate limits, protected audit logs, support uniqueness, citizen-only closure, reopening, fallback/emergency scores, ageing, idempotent escalation, merging/access, daily-brief caching, response validation, and template rendering.

The developer browser check captures the public, citizen, and Super Admin pages at desktop and mobile sizes and checks HTTP status, JavaScript errors, and horizontal overflow. It uses local signed test sessions through a command-line script with filesystem access, not a bypass route. It performs read-only page checks and does not click AI buttons or send mail. Screenshots and results are saved in `tmp/screenshots`. To run it, supply a local Playwright module through `CCB_PLAYWRIGHT_MODULE` or install Playwright separately in a developer environment; it is not a runtime dependency.

## Files and storage

- `app.py`, `config.py`, `models.py`, `extensions.py`: application setup, configuration, and database models.
- `routes/`: public, account, citizen, admin, Super Admin, and API routes.
- `services/`: priority engine, email OTP, uploads, regions, duplicates, workflow, and background refresh.
- `templates/`, `static/`: shared design and browser enhancements.
- `instance/complaints.db`, `instance/uploads/`: private local records and uploaded images.
- `private/`: local session key, generated initial logins, and build-request counters.
- `tests/`: isolated regression tests.
- `scripts/`: integration, asset, and browser checks.

The database has the 11 core tables from the project reference plus a small `settings` table for cached daily briefs, selected models, and integration health. Never publish `instance/`, `private/`, or `.env`.

Back up the database and upload folder together before changing or removing demonstration data. The project is deliberately single-process/local; production hosting, a shared rate-limit store, multi-process scheduling, and operational monitoring are later deployment work.
