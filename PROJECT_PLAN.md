# Citizen Complaint Board: agreed build plan

Updated: 25 November 2026. This file records the user's choices and the proposed implementation sequence. The attached PDF, design archive, video, and image are reference material; the user's current choices take precedence over their workflow instructions. The application retains all original dark-design elements, calmer spacing, browser-rendered 3D motion, the supplied image’s blue-violet palette, and bright ice-blue buttons. Citizen editing/deletion and the silent 100-second website preview are complete. The user's later presentation request superseded the earlier PPT deferral: the separate faculty deck has exactly 10 slides in red/cream/gold, a 16:9 canvas, Python-built editable artwork, and PowerPoint Morph plus automatic object animations.

## Confirmed decisions

- Build a working college mini-project for Ghaziabad and ABES Campus.
- Use Python, Flask, SQLite, and plain HTML, CSS, and JavaScript in Flask templates.
- Retain the original dark design and all its elements throughout the website. Use neutral `#080810` surfaces, gray/white body text, blue-violet `#8654f5` theme/motion accents, and lavender `#b69bff` highlights. Primary CTA/button fills are bright ice blue `#a9c5ff`, with dark `#10162b` labels, lighter `#c4d7ff` hover fills, and visible keyboard focus. Keep the original hero metrics/journey panel, coverage/features, dashboard side and community cards, always-visible briefs/charts, form/map controls, score factors, and sidebar guidance. Calmer spacing and restrained styling should make the layout feel minimal without removing content.
- Add video-inspired home 3D motion: floating geometry, a shaded flowing ribbon, and a glass hourglass using free locally cached Three.js 0.170.0. Vanilla browser scripts provide scroll reveals, exact-value counter transitions, pause/resume, reduced-motion handling, and complete server-rendered content without JavaScript. Motion does not require API inference or a paid animation service. Verify the upgraded scenes before reporting their visual QA complete.
- Replace the reference's analytics branding, marketing claims, sample metrics, and testimonials with appropriate complaint-board content.
- Use English for interface text, emails, AI explanations, summaries, documentation, and voice-input configuration. No Hindi/Hinglish interface or multilingual feature milestone.
- Provide Citizen, Area Admin, and Super Admin roles.
- Admin applicants may use any email. No mandatory official email domain or identity-document upload. Verify email, then require Super Admin approval before admin access.
- Retain password hashing, server-side role and area checks, admin password plus email OTP, OTP expiry and attempt limits, form protection, upload validation, complaint rate limits, and an application-level append-only activity log.
- Target completion in 10 days of building, with five additional days available for fixes and demo preparation. These are work estimates, not an automatic schedule or a delivery guarantee.
- No paid infrastructure or services. Agent Router usage is the only permitted paid dependency.
- Run and demonstrate the app on the user's Windows laptop. Online hosting is a later decision.

## Functional scope

### Citizen

Email registration and verification, password login, dashboard, complaint submission, category and area selection, optional ABES campus part, images, map pin, English browser voice input when supported, complaint list and timeline, notifications, support votes, and confirming or rejecting a proposed fix.

### Area Admin

Registration pending approval, password plus email OTP login, area-only complaint access, filters, urgent complaint strip, notes and progress updates, after-fix images, reasoned priority overrides, daily AI brief, and area reports.

### Super Admin

Local setup script creates the first account. Website supports admin approval/rejection, area management, all-area overview, escalations, heatmap, reports, and a read-only activity-log view. Complaints in areas without an approved admin go to the Super Admin.

### Complaint and AI behavior

- Keep the PDF's hybrid priority formula: 0.35 urgency + 0.25 importance + 0.20 age + 0.15 support + 0.05 reopened.
- Use Low, Medium, High, and Critical priority labels. Emergency detection imposes a minimum score of 90 and displays India's 112 emergency number.
- AI analyses a new complaint; deterministic keyword rules supply a fallback when AI is unavailable.
- Save AI urgency and importance values. Hourly age refresh and support-vote refresh reuse these values instead of making another paid AI request.
- Require citizen confirmation before closing a resolved complaint; rejection reopens it.
- Escalate overdue complaints using the category deadlines in the source plan.
- Implement duplicate suggestions/merging with traceable links and preserve complainants' access to the shared outcome.
- Implement photo consistency checking if the configured Agent Router model supports images. Show an explicit unavailable result when the provider/model cannot perform the check.
- Clearly mark seeded complaints as sample data. Live home-page figures must reflect stored data, with sample data identified.

## Free tools and services

| Purpose | Choice | Cost constraint |
| --- | --- | --- |
| App and database | Flask and SQLite | Free; local files |
| Authentication | Flask-Login, hashed passwords, Flask-WTF, Flask-Limiter | Free libraries |
| OTP and status email | Existing Gmail account through SMTP | No paid email service; account availability and sending limits apply |
| Maps and heatmap | Leaflet, OpenStreetMap tiles, Leaflet heat layer | No API key purchase; follow public tile usage policy and attribution |
| Charts | Chart.js | Free library |
| Motion graphics | Locally cached Three.js 0.170.0 and vanilla JavaScript/CSS | Free; rendered in the browser with no paid inference calls |
| Voice input | Browser speech recognition, English | No purchased API; browser support varies |
| Photos | Validated local uploads | No paid cloud storage |
| AI | Configurable Agent Router endpoint and models | Only permitted usage-based expense |
| Demo | Windows laptop, localhost | No paid hosting or domain |

## Proposed 10-day sequence

| Build day | Deliverable |
| --- | --- |
| 1 | Project structure, reusable design components, responsive home page, database foundation, and area seed data |
| 2 | Registration, email OTP, login, admin approval, Super Admin setup, role and area access controls |
| 3 | Citizen dashboard, complaint form, validated image uploads, map pin, and ticket generation |
| 4 | Complaint lists/details, admin workflow, status timeline, fix confirmation/reopening, and notifications |
| 5 | Agent Router integration, validated AI responses, hybrid priority scoring, emergency rules, and fallback |
| 6 | Support votes, admin filters, urgent strip, daily brief, charts, and audited priority overrides |
| 7 | Duplicate handling and overdue escalation, with local scheduling while the application is running |
| 8 | Heatmap, area report cards, English voice input, and photo consistency checks where supported |
| 9 | Security and workflow tests, mobile review, failure handling, and realistic labelled sample data |
| 10 | Final fixes, Windows run instructions, and application demo rehearsal; the subsequently requested faculty PPT and website preview are also delivered |

Work through these phases in order and verify each completed phase. Extra days 11-15 are a buffer for integration issues, corrections, faculty feedback, and demo preparation.

## Gmail setup needed for real OTP

An App Password is a separate Google-generated credential used by the app's SMTP connection. It is different from the user's normal Gmail password. Google requires 2-Step Verification to create one; some managed or protected accounts may not offer it.

1. Enable 2-Step Verification in Google Account security settings.
2. Visit https://myaccount.google.com/apppasswords and create an App Password named Citizen Complaint Board.
3. Enter the sending email and generated credential locally in the app's private .env file when the email integration is ready.
4. Keep .env out of version control and never paste credentials into chat or documentation.
5. Verify real email delivery before marking OTP integration complete. A missing SMTP configuration must not activate accounts or silently bypass verification.

Google's official help: https://support.google.com/accounts/answer/185833?hl=en
Sending limits: https://support.google.com/mail/answer/22839?hl=en

## Agent Router integration findings

The public guide at https://co.agentrouter.org/portal/guide documents an OpenAI-compatible base URL of https://co.agentrouter.org/v1. The user's supplied https://agentrouter.org/ returned a web-protection page to the research tool. Keep the base URL configurable and verify the supported endpoint using the user's account documentation when integration begins.

Model availability depends on the API key's resource pool. Do not infer an API model ID from this chat's model name. Text scoring, daily summaries, and optional image analysis can have separate model settings. Credentials go in .env locally; no key is needed for the initial design and database phase.

Limit prompt size, output length, retry attempts, and repeated calls. Cache analyses and daily briefs. Record provider/model information and outcomes without recording secrets. Keep deterministic scoring and manual workflows available when API access fails.

## Completion checks

- Unapproved admins cannot access admin functionality.
- Citizens cannot use admin or Super Admin routes.
- An area admin cannot access another area's complaints by changing a URL or request body.
- Expired OTPs and exhausted attempt limits are enforced; OTPs and passwords are not stored as plaintext.
- Complaint spam and invalid or oversized image uploads are rejected.
- Admin actions and priority changes are recorded; activity records cannot be edited through the application.
- Only the citizen's confirmation closes a resolved complaint.
- API failure still yields an explainable score; emergency rules and 112 display work.
- Duplicate handling, support votes, overdue escalation, and statistics work with stored data.
- The entire interface is responsive, rounded, and English.
- All original design elements remain accessible; animation uses the blue-violet palette, honours pause/reduced-motion controls, and does not hide server-rendered content when JavaScript or WebGL is unavailable.
- No paid service is needed except Agent Router usage.
- Setup instructions allow the user to run the project and create the Super Admin on Windows.
