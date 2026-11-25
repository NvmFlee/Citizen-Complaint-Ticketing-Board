# Application build status

The application has been implemented in `D:\Mini project`. The PPT is deferred at the user's request. The server is intended for the user's laptop at http://127.0.0.1:5000.

## Delivered

The rounded dark design applies throughout the public pages and workspaces. Citizen reporting, admin approval and area isolation, Gmail OTP integration, complaint progress, citizen confirmation/reopening, support votes, duplicate handling, priority overrides, escalation, charts, heatmap, area report cards, notifications, activity records, and the AI/fallback service are implemented. English browser voice input and provider-backed photo checking have explicit unavailable states when their external capabilities are absent.

The demo database contains 12 invented complaints and three sample citizen accounts, all labelled. Initial Super Admin and sample citizen passwords are generated locally and kept in `private/initial-logins.md`. No secrets are included in the source ZIP.

## Verification

- Automated regression suite: 58 passed in 100.52 seconds on the final run. Tests use isolated databases and disabled/mocked external services.
- Browser review: 32 page/viewport checks (16 routes at 1440×1000 and 390×844), all HTTP 200, no JavaScript errors, no horizontal overflow.
- Browser form workflow: passed mobile navigation and Escape dismissal, ABES campus-part switching, complaint submission, keyword assessment, admin In progress/Resolved updates, and citizen Confirm fixed, with CSRF enabled. This used an isolated database copy and sent no email or AI request.
- Python compilation and JavaScript syntax checks passed.
- Python dependency check passed.
- Git ignore checks confirm `.env`, the local database, and initial login details are excluded.

## External integration findings

Gmail SMTP authentication succeeded. Email delivery to an inbox was not tested because no authorised build-test recipient was saved. Ordinary user-requested OTP delivery is implemented and still needs confirmation in the inbox during actual use.

Agent Router's configured endpoint returned HTTP 401 with `Invalid API Key!`. An alternate endpoint also rejected the client; testing through the standard Python SDK did not restore access. The key has no apparent placeholder, quote, whitespace, or extra Bearer-prefix formatting problem. Live text-model inference and image-model inference remain unverified until the provider accepts a supported endpoint/key/model combination.

No successful live inference is claimed and no credit purchase was performed. Read-only model-catalogue checks do not count as inference calls. The configured five-call build inference allowance has not been used because model discovery never succeeded.

The app remains usable with deterministic keyword priority and local daily briefs. After updating `.env` and restarting, run `scripts/check_integrations.py --ai-test`, then use an admin's Reassess priority action on an existing open ticket. API attempts and runtime AI requests can consume credits; the saved build diagnostic limit is a request limit, not a monetary cap on normal app usage.

## Use and handoff

Read `README.md` for setup and the demo walkthrough. Run `run.ps1` or `.venv\Scripts\python.exe app.py` to start. Initial login details are private and should be opened locally. The source-only package is at `output/citizen-complaint-board-source.zip`; the user must supply `.env` on a new machine.

Maps use public OpenStreetMap tiles with attribution. Local library/font files are bundled so the basic interface does not depend on CDN access. Public hosting, paid infrastructure, and a domain were not added.
