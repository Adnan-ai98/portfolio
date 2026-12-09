# Muhammad Adnan — Portfolio & Portfolio CMS

A Django full-stack personal portfolio with a private, browser-based CMS.
Every piece of public content, the site's appearance, its sections and its
SEO are managed from the dashboard — no code edits needed for routine updates.

| | |
|---|---|
| Backend | Python 3.11+ · Django 5.2 LTS |
| Database | SQLite (`db.sqlite3`, created by migrations) |
| Frontend | Django templates · HTML/CSS · vanilla JS · HTMX (all assets self-hosted, no CDN) |
| Public site | <http://127.0.0.1:8000/> |
| Dashboard | <http://127.0.0.1:8000/admin-panel/> |

---

## Quick start (Windows, PowerShell)

```powershell
# 1. From the project folder, create and activate a virtual environment
cd adnan-portfolio
python -m venv .venv
.venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create your local settings file
copy .env.example .env

# 4. Create the SQLite database (db.sqlite3) via migrations
python manage.py migrate

# 5. (Recommended) Load starter content so every section has something in it
python manage.py load_sample_content

# 6. Create your administrator account (you choose the password)
python manage.py createsuperuser

# 7. Start the development server
python manage.py runserver
```

Open <http://127.0.0.1:8000/> for the site and
<http://127.0.0.1:8000/admin-panel/> for the dashboard.

> If PowerShell blocks `activate`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.
> macOS/Linux: `source .venv/bin/activate` and `cp .env.example .env`.

### Tests and checks

```powershell
python manage.py test      # 192 tests
python manage.py check
```

---

## About the starter content

`load_sample_content` (or **Settings → Load starter content** in the dashboard) adds:

| Content | Source | Flagged as sample? |
|---|---|---|
| Name, title, location, about text, availability | What you provided | No (edit in Profile / About) |
| BS Artificial Intelligence, IUB (2023–2027) | What you provided | No |
| GitHub + LinkedIn links | Your profile URLs | No |
| Skills from the spec (Python, LLMs, RAG, LangChain, n8n, Make…) | Your spec | No |
| Extra skills seen in your repos (Gemini API, ChromaDB, Streamlit…) | Your public repos | **Yes** |
| 6 projects (4 Datheon tasks, Structured LLM Extractor, FlyRank capstone, AI Workflow Research Assistant) | Text taken only from your public READMEs; covers are generated graphics | **Yes** |
| 3 internships (BARAKode, FlyRank, Datheon) — no dates | Spec + repos | **Yes** |
| 2 achievements (FlyRank paper, teaching n8n) | Your repos / what you provided | **Yes** |

Sample items:

* show a small dashed **Sample** tag on the public site (turn off in **Settings**),
* are counted on the dashboard **Overview** launch checklist,
* become “yours” as soon as you edit and save them,
* can all be removed with **Settings → Remove all sample items** (`python manage.py load_sample_content --remove`). Your own content is never touched.

---

## Using the dashboard

| Module | What you can do |
|---|---|
| **Overview** | Live counts (projects, drafts, experience, skills, unread messages), launch checklist, recent messages/projects |
| **Profile** | Name, logo initials, title, hero headline/intro, profile photo, availability label, CTA buttons, email (show/hide), location, **WhatsApp number, pre-filled message, show/hide** |
| **About** | About-me text (simple Markdown) and an optional image |
| **Experience** | Add / edit / delete roles; dates, current role, technologies; show/hide; reorder |
| **Projects** | Add / edit / delete; **Save as draft, Save & publish, Unpublish, Save & preview**; featured; ordering; three description sections (Overview, Problem Statement, Proposed Solution) with a formatting toolbar; cover; multiple screenshots (captions, alt text, reorder, replace, remove); uploaded MP4 with poster or YouTube/Vimeo link; GitHub / live / extra links |
| **Skills** | Categories and skills, optional proficiency (hidden unless enabled in Settings), visibility, ordering |
| **Education**, **Certifications**, **Social links** | Full add / edit / delete, visibility toggles, ordering |
| **Sections** | Show/hide each homepage section, rename headings and nav labels, intros, reorder (hero stays first) |
| **Appearance** | Default mode (dark / light / follow system), visitor toggle on/off, all colours for both themes, accent & background presets, font, content width, navigation bar style, corner radius, animations — with a **live preview** and **reset to defaults** |
| **SEO & sharing** | Site title, meta description, keywords, canonical URL, social sharing image, favicon, X handle |
| **Settings** | Contact form on/off, **notification email recipient, email status panel and “Send a test email”**, success message, projects shown before “Show more”, proficiency bars, sample labels, footer text, sample content tools |
| **Media library** | Upload many images/MP4s at once, search, filter by type/usage, see where each file is used, edit alt text, replace, delete (blocked while in use) |
| **Resume** | Upload / replace / remove a PDF; show or hide the download button |
| **Messages** | Contact form inbox: search, unread filter, read/unread, delete, reply by email; shows whether the email notification was sent or failed |
| **Backup** | Download a consistent SQLite backup |
| **Password** | Change your password |

Text fields marked “Markdown” support paragraphs, `**bold**`, `*italic*`,
`[links](https://…)` and `- lists`. Raw HTML is stripped.

---

## Project detail pages

Each project page shows the title, category, short summary, cover image, technology tags
and GitHub / live demo buttons (when set), followed by up to three description sections:

| Section | Dashboard field | Write about |
|---|---|---|
| 01. Overview | *01. Overview* | What it is, what it does, why it was built |
| 02. Problem Statement | *02. Problem statement* | The problem, why it was needed, what was hard before |
| 03. Proposed Solution | *03. Proposed solution* | How it solves it, the approach, how it works at a high level |

A small menu under the project header links to each section; it stays visible while
scrolling, highlights the section being read, scrolls sideways on small screens, and only
lists sections that have content. All three fields are optional.

**Editing** (Dashboard → Projects → edit): each field has a toolbar for **Heading**,
**Bold**, *Italic*, bullet and numbered lists, links and **Image** (uploads to the media
library and inserts it), plus a **Preview** tab that renders exactly what visitors will see.
Under the hood the text is Markdown, so you can also type it directly
(`### Heading`, `**bold**`, `*italic*`, `- item`, `1. item`, `[text](https://…)`).
Images are limited to your own media library; images used in these sections count as "in use"
in the media library, and replacing such a file updates the text automatically.

Upgrading: each existing project's previous description becomes its **Overview** automatically
when you run `python manage.py migrate`.

---

## Navigation, resume button and contact options

* **Top navigation** — sticky bar with the logo and name on the left and the section links,
  **Download Resume** button and light/dark toggle on the right. Links follow the order and
  labels in **Sections**; hidden or empty sections disappear from the bar automatically.
  The current section is underlined while you scroll. Below 1100 px wide the links move into a
  hamburger menu (background scrolling is locked while it's open; choosing a link closes it).
  Bar style (transparent / solid / divider) is under **Appearance**.
* **Resume** — the Download Resume button appears **only** in the navigation (inside the menu
  on mobile), and only when a resume is uploaded and visible (**Resume** page).
* **Contact section** — email (mailto), WhatsApp, every social link marked *In contact*
  (LinkedIn and GitHub by default), location, and the contact form.

### WhatsApp

Dashboard → **Profile** → *WhatsApp*:

| Field | Notes |
|---|---|
| WhatsApp number | Type it any common way — `+92 300 1234567`, `0092 300 1234567`. It is stored in the `wa.me` format (`923001234567`: country code + number, no `+`, no spaces). Local numbers starting with `0` are rejected because WhatsApp needs the country code. |
| Pre-filled message | Optional text placed in the visitor's chat box. |
| Show WhatsApp button | Switch it off without deleting the number. |

The site links to `https://wa.me/<number>?text=<message>` in a new tab. With no number (or
the switch off) the button is hidden.

---

## Email notifications (Gmail)

Every contact message is **saved to the database first** (Dashboard → Messages). Afterwards
the site tries to email you a copy with the visitor's address as *Reply-To*, so pressing
**Reply** in Gmail answers them directly. If sending fails (wrong password, no internet,
SMTP blocked) the message is still saved, the visitor still sees the success message, and
the message shows **Email failed** with the reason in the dashboard.

Two parts:

1. **Recipient** (dashboard): Settings → *Send new messages to* → your address → Save.
2. **SMTP account** (environment variables only — never stored in the database or shown in
   the dashboard).

### Local setup with Gmail

1. Turn on **2-Step Verification** for the Google account you will send from
   (Google Account → Security).
2. Create an **App Password**: Google Account → Security → *App passwords*
   (or search “App passwords” in your account settings). Name it e.g. “Portfolio” and copy the
   16-character password. Your normal Gmail password will not work.
3. Add to your `.env` file:

   ```ini
   EMAIL_HOST=smtp.gmail.com
   EMAIL_PORT=587
   EMAIL_USE_TLS=True
   EMAIL_HOST_USER=youraddress@gmail.com
   EMAIL_HOST_PASSWORD=abcdefghijklmnop
   DEFAULT_FROM_EMAIL=Muhammad Adnan Portfolio <youraddress@gmail.com>
   ```

   Spaces Google shows inside the App Password are removed automatically. Keep
   `DEFAULT_FROM_EMAIL` on the same Gmail address (Gmail only sends as the signed-in account).
4. Restart `python manage.py runserver`.
5. Dashboard → **Settings** → *Email notification status* should show **SMTP**,
   `smtp.gmail.com:587 (STARTTLS)` and *Password: Set (hidden)*. Click **Send a test email**.
   Any error (e.g. `SMTPAuthenticationError`) is shown there.

Without `EMAIL_HOST`, emails are printed in the terminal running the server — handy for
checking the content locally.

**Troubleshooting:** `535 Username and Password not accepted` → use an App Password and
check 2-Step Verification is on. Timeouts → your network or host may block port 587; try
`EMAIL_PORT=465`, `EMAIL_USE_SSL=True`, `EMAIL_USE_TLS=False`. Check the spam folder for the
first email.

### Production

Set the **same variables in your host's environment settings** (dashboard “Environment
variables”/“Secrets”, or the server's service file) — never commit `.env`. The recipient is
already stored in the database from the dashboard. Some hosts restrict outbound SMTP; check
your host's documentation if the test email times out. Gmail suits personal volumes; for
higher volume use a transactional email provider's SMTP settings in the same variables.

---

## Project layout

```text
adnan-portfolio/
├── config/                 # settings split: base.py, development.py, production.py
├── apps/
│   ├── core/               # profile, site/SEO settings, appearance, sections, media library,
│   │                       # upload validation, embeds, Markdown sanitising, robots/sitemap/resume
│   ├── portfolio/          # projects, experience, skills, education, certifications, social links,
│   │                       # public views, selectors, services, sample content
│   ├── dashboard/          # the CMS at /admin-panel/ (CRUD engine, forms, views, backup)
│   └── contact/            # contact form, spam protection, messages, optional email notification
├── templates/              # base.html, portfolio/, dashboard/, registration/, error pages
├── static/                 # css/, js/ (htmx vendored), fonts/ (Inter, JetBrains Mono), icons/ (Feather)
├── media/                  # uploads (git-ignored): profile/, projects/, videos/, site/, resume/
├── tests/                  # settings tests (app tests live in each app)
├── .env.example
├── requirements.txt
└── manage.py
```

---

## Security

* Dashboard: active **staff** accounts only (anonymous → login page, non-staff → 403). Every dashboard URL is covered by a test.
* Login throttling with `django-axes` (default 5 failures → 15-minute lock). Clear early with `python manage.py axes_reset`.
* CSRF on every form; POST-only logout and state-changing actions; delete actions always go through a confirmation page.
* Uploads are validated server-side by extension, size **and content** (Pillow decoding, MP4 `ftyp` box, PDF header). Images are re-encoded, which strips EXIF/GPS data.
* YouTube/Vimeo: only the video ID is extracted; embed URLs are built on the server (privacy-enhanced `youtube-nocookie.com`, Vimeo `dnt=1`). Pasted iframe HTML is rejected.
* Markdown is sanitised with `nh3`; no user content is marked safe without sanitising.
* Content-Security-Policy (scripts from this site only, no inline scripts/eval), `X-Frame-Options: DENY`, `nosniff`, strict referrer policy.
* Contact form: honeypot field, signed timing token, per-IP hourly limit. Messages are never shown publicly.
* Production settings refuse to start without a real `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`, force `DEBUG=False`, and enable secure cookies, HTTPS redirect and HSTS.
* Django's built-in `/admin/` is off unless `DJANGO_ADMIN_ENABLED=True`.

---

## Backup & restore

**Backup** — Dashboard → **Backup** → *Download database backup*. This uses
SQLite's online backup API on a separate read-only connection, so the live
database is never modified. **Uploaded files are not in the database** — also
copy the `media/` folder.

**Restore**

1. Stop the server.
2. Rename the backup to `db.sqlite3` and put it in the project folder (delete any `db.sqlite3-wal` / `db.sqlite3-shm` files).
3. Replace `media/` with your backed-up copy.
4. `python manage.py migrate`, then start the server.

---

## Configuration

All settings come from environment variables (or `.env`); see `.env.example`
for every variable. Key ones:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Required in production (40+ random characters) |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names (required in production) |
| `SQLITE_PATH`, `MEDIA_ROOT` | Put the database / uploads on persistent storage |
| `MAX_IMAGE_UPLOAD_MB`, `MAX_VIDEO_UPLOAD_MB`, `MAX_RESUME_UPLOAD_MB` | Upload size limits (defaults 10 / 150 / 10) |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`/`EMAIL_USE_SSL`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | SMTP for contact notifications (see *Email notifications*). Recipient is set in the dashboard; `CONTACT_NOTIFY_EMAIL` is an optional fallback |
| `LOGIN_FAILURE_LIMIT`, `LOGIN_COOLOFF_MINUTES` | Login throttling |
| `TRUSTED_PROXY_COUNT` | Set when behind a reverse proxy so throttling sees real IPs |

---

## Deployment (not done yet — local first)

Nothing has been deployed. When you're ready:

* **Persistent storage is required.** A local `db.sqlite3` is not shared with a server, and some hosts wipe the filesystem on every deploy. Choose a host with a persistent disk (a small VPS, or a platform volume) and set `SQLITE_PATH` and `MEDIA_ROOT` to paths on it. The app stays on SQLite.
* **Static files**: run `python manage.py collectstatic`; WhiteNoise serves them.
* **Media files**: with `DEBUG=False` Django does not serve `/media/`. Configure the web server (e.g. nginx `location /media/ { alias /path/to/media/; }`) or your host's static-files mapping. The resume is served by Django at `/resume/`, so it works either way.
* **Upload size**: allow large request bodies on the web server for videos (e.g. nginx `client_max_body_size 200m;`).
* **Run** with a WSGI server (e.g. `gunicorn config.wsgi`) using `config.settings.production` (the default for `wsgi.py`).
* **Before going live**: set the canonical URL in SEO, replace or remove sample content, upload your resume, and set a strong admin password.

---

## Licences of bundled assets

* Inter and JetBrains Mono fonts — SIL Open Font License (`static/fonts/*-LICENSE.txt`)
* Feather icons — MIT (`static/icons/feather-LICENSE.txt`)
* htmx — Zero-Clause BSD (`static/js/vendor/htmx-LICENSE.txt`)
