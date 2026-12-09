# Muhammad Adnan — AI Engineer & Portfolio CMS

A Django-based personal portfolio with a private, browser-based Content Management System (CMS). The portfolio showcases my work in AI engineering, generative AI, machine learning, and workflow automation.

The built-in dashboard allows me to manage projects, experience, skills, education, website appearance, SEO, contact messages, and media without editing code.

## Tech Stack

- **Backend:** Python, Django 5.2
- **Database:** SQLite
- **Frontend:** Django Templates, HTML, CSS, JavaScript, HTMX
- **Authentication:** Django Authentication, django-axes
- **Static Files:** WhiteNoise
- **Image Processing:** Pillow
- **Content Formatting:** Markdown, nh3
- **Email:** Gmail SMTP

## Features

### Public Portfolio
- Responsive personal portfolio website
- Hero section, About, Experience, Projects, Skills, Education, and Contact
- Individual project detail pages
- GitHub, live demo, and case-study links
- Resume download
- WhatsApp contact integration
- Dark and light themes
- SEO metadata, sitemap, robots.txt, and social sharing settings

### Portfolio CMS
- Private dashboard at `/admin-panel/`
- Manage profile information and homepage sections
- Create, edit, publish, unpublish, and delete projects
- Organize project descriptions into:
  - Overview
  - Problem Statement
  - Proposed Solution
- Manage experience, skills, education, certifications, and social links
- Upload and manage images, videos, and resume files
- Customize colors, typography, layout, and theme settings
- Manage contact form submissions
- Configure email notifications
- Database backup functionality

### Security
- Staff-only dashboard access
- Login throttling with django-axes
- CSRF protection
- Server-side upload validation
- Sanitized Markdown content
- Content Security Policy
- Secure production settings
- Environment-based secret management

## Featured Projects

The portfolio includes six starter project entries:

| Project | Category | Description |
|---|---|---|
| Document Intelligence RAG Assistant | Generative AI & RAG | Document-based question answering with retrieval and source citations. |
| Structured LLM JSON Extractor | Generative AI | Extracts structured information from resumes and invoices using Gemini and Pydantic. |
| Refresh Opportunity Scoring | Machine Learning | FlyRank internship capstone for ranking content pages for refresh review. |
| Tool-Calling AI Agent | AI Agents | Uses web search, a calculator, and a local file reader to answer questions. |
| Streamlit Conversational AI | AI Agents | Interactive AI application with streaming responses and conversation history. |
| AI Workflow Research Assistant | AI Automation | An AI-powered workflow for reviewing research and extracting actionable information. |

These entries are starter content and can be edited or removed through the dashboard.

## Project Structure

```text
adnan-portfolio/
├── apps/
│   ├── core/               # Profile, appearance, SEO, media and site settings
│   ├── portfolio/          # Projects, skills, education and experience
│   ├── dashboard/          # Private portfolio CMS
│   └── contact/            # Contact form and email notifications
├── config/
│   └── settings/           # Base, development and production settings
├── templates/              # Django HTML templates
├── static/                 # CSS, JavaScript, fonts and icons
├── media/                  # User-uploaded files (git-ignored)
├── tests/
├── .env.example
├── manage.py
├── requirements.txt
└── README.md
```

## Getting Started

### Requirements

- Python 3.11 or later
- pip
- Git

### 1. Clone the repository

```bash
git clone https://github.com/Adnan-ai98/portfolio.git
cd portfolio
```

### 2. Create a virtual environment

**Windows PowerShell:**

```powershell
python -m venv .venv
.venv\Scripts\activate
```

**macOS / Linux:**

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

**Windows PowerShell:**

```powershell
copy .env.example .env
```

Open `.env` and configure the required local settings.

Never commit your `.env` file, secret keys, passwords, or API credentials.

### 5. Run database migrations

```bash
python manage.py migrate
```

### 6. Load starter content

```bash
python manage.py load_sample_content
```

This command adds sample projects, skills, education, experience, and other portfolio content.

### 7. Create an administrator account

```bash
python manage.py createsuperuser
```

### 8. Start the development server

```bash
python manage.py runserver
```

Open the following URLs:

- **Portfolio:** http://127.0.0.1:8000/
- **Dashboard:** http://127.0.0.1:8000/admin-panel/

## Email Notifications

The contact form stores submitted messages in the database and can send email notifications through Gmail SMTP.

Configure these variables in your local `.env` file:

```ini
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=youraddress@gmail.com
EMAIL_HOST_PASSWORD=your_app_password
DEFAULT_FROM_EMAIL=Muhammad Adnan Portfolio <youraddress@gmail.com>
```

Use a Google App Password instead of your regular Gmail password.

Set the notification recipient from the dashboard settings.

## Testing

Run the Django test suite:

```bash
python manage.py test
```

Run Django system checks:

```bash
python manage.py check
```

## Deployment

The project is currently maintained and tested locally. PythonAnywhere deployment is planned.

Production deployment requires:

- A secure `DJANGO_SECRET_KEY`
- Correct `DJANGO_ALLOWED_HOSTS`
- HTTPS and secure cookie configuration
- Persistent SQLite database storage
- Persistent media file storage
- Static file collection using `collectstatic`
- Production email configuration

Run:

```bash
python manage.py collectstatic
```

The production configuration uses WhiteNoise for static files. Uploaded media must be served through an appropriate hosting configuration because Django does not serve media files in production.

**Deployment status:** Not publicly deployed yet.

## Backup & Restore

The dashboard includes a database backup feature using SQLite's online backup API.

Remember that uploaded media files are stored separately from the database. Back up the `media/` directory as well.

## Environment Variables

Refer to `.env.example` for the complete configuration.

Important variables include:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Django secret key |
| `DJANGO_ALLOWED_HOSTS` | Allowed hostnames |
| `SQLITE_PATH` | SQLite database location |
| `MEDIA_ROOT` | Uploaded media location |
| `EMAIL_HOST` | SMTP server |
| `EMAIL_HOST_USER` | SMTP account |
| `EMAIL_HOST_PASSWORD` | SMTP credentials |
| `LOGIN_FAILURE_LIMIT` | Login failure threshold |

## License

This project is a personal portfolio and CMS developed by Muhammad Adnan.

Third-party bundled assets retain their respective licenses:

- Inter and JetBrains Mono — SIL Open Font License
- Feather Icons — MIT License
- HTMX — Zero-Clause BSD License

---

**Muhammad Adnan**  
AI Engineer & AI Automation Developer

- GitHub: https://github.com/Adnan-ai98
- LinkedIn: https://www.linkedin.com/in/muhammad-adnan-597924404/
