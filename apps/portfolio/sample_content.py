"""
Sample content so the portfolio looks complete before real content is added.

* Facts the owner has provided (name, degree, skills, GitHub/LinkedIn) are
  stored as normal content.
* Project entries are written only from what the owner's public GitHub
  READMEs state. Generic placeholder text and anything not confirmed is
  flagged ``is_sample=True``.
* Flagged items get a "Sample" tag publicly (toggle in Settings), are counted
  on the dashboard overview, lose the flag when edited, and can all be
  removed with one action.
"""

from datetime import date
from io import BytesIO

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from PIL import Image, ImageDraw, ImageFont

from apps.core.media import create_media_asset
from apps.core.models import MediaAsset

from .models import (
    Certification,
    Education,
    Experience,
    Project,
    ProjectImage,
    Skill,
    SkillCategory,
    SocialLink,
    Technology,
)
from .services import delete_orphan_technologies

DATHEON_REPO = "https://github.com/Adnan-ai98/Datheon_Python_Generative_AI_LangChain_Internship"
FLYRANK_REPO = "https://github.com/Adnan-ai98/flyrank-ml-internship"
FLYRANK_PAPER = "https://adnan-ai98.github.io/flyrank-ml-internship/"

SOCIAL_LINKS = [
    ("github", "https://github.com/Adnan-ai98"),
    ("linkedin", "https://www.linkedin.com/in/muhammad-adnan-597924404/"),
]

# (category, description, [(skill, is_sample)])
SKILLS = [
    ("Generative AI", "Building with large language models.", [
        ("Generative AI", False), ("Large Language Models (LLMs)", False),
        ("Retrieval-Augmented Generation (RAG)", False), ("LangChain", False),
        ("Gemini API", True), ("ChromaDB", True),
    ]),
    ("Automation & Integrations", "Connecting AI to real workflows.", [
        ("n8n", False), ("Make (Integromat)", False), ("REST APIs", False),
        ("Workflow Automation", False), ("AI Agents", False),
    ]),
    ("AI & Machine Learning", "", [
        ("Machine Learning", False), ("Deep Learning", False), ("scikit-learn", True), ("pandas", True),
    ]),
    ("Programming & Frameworks", "", [
        ("Python", False), ("Django", False), ("Streamlit", True), ("Pydantic", True),
    ]),
]

EXPERIENCES = [
    {
        "company": "BARAKode Technologies",
        "role": "AI Engineering Intern",
        "description": "AI engineering internship at BARAKode Technologies. Details of responsibilities and tools used will be added here.",
        "technologies": "",
    },
    {
        "company": "FlyRank",
        "role": "Machine Learning Intern",
        "description": (
            "Applied search-intelligence internship working with an anonymized slice of real Google Search data.\n\n"
            "Capstone: **Ranking Content Pages for Refresh Review** — a refresh-opportunity scoring study, "
            f"published as a [research write-up]({FLYRANK_PAPER})."
        ),
        "technologies": "Python, pandas, scikit-learn, DuckDB, Jupyter",
    },
    {
        "company": "Datheon",
        "role": "Python, Generative AI & LangChain Intern",
        "description": (
            "Built four practical projects: a structured LLM JSON extractor, a document-intelligence RAG "
            "assistant, a tool-calling AI agent and a Streamlit conversational AI web app. "
            f"All four are in the [internship repository]({DATHEON_REPO})."
        ),
        "technologies": "Python, LangChain, Gemini API, Pydantic, ChromaDB, Streamlit",
    },
]

PROJECTS = [
    {
        "slug": "document-intelligence-rag",
        "title": "Document Intelligence RAG Assistant",
        "category": "Generative AI",
        "summary": "Chat with your own PDF and text files and get answers grounded strictly in those documents, with file and page citations.",
        "overview": (
            "A retrieval-augmented generation (RAG) app for asking questions about your own PDF and text files. "
            "Answers come only from the documents you select, with the file and page they came from.\n\n"
            "Built as Task 02 of the Datheon Python, Generative AI & LangChain internship."
        ),
        "problem_statement": (
            "A general-purpose language model answers from its training data, not from your files, and can "
            "sound confident even when the answer is not in them. For questions about specific documents, "
            "answers need to be grounded in those documents and traceable to a source."
        ),
        "proposed_solution": (
            "The assistant retrieves the most relevant passages first and answers only from them. "
            "If the answer is not in the selected documents, it says so instead of guessing.\n\n"
            "### How it works\n\n"
            "- PDF and TXT support with page-level metadata and source citations\n"
            "- Hybrid retrieval: vector similarity plus BM25 keyword search, fused with Reciprocal Rank Fusion\n"
            "- Persistent document library in ChromaDB with local Hugging Face embeddings\n"
            "- Follow-up questions understood from chat history; automatic Gemini model fallback\n"
            "- Debug panel showing exactly which chunks were retrieved and their scores"
        ),
        "technologies": "Python, LangChain, Gemini API, Hugging Face, ChromaDB, Streamlit",
        "github_url": DATHEON_REPO,
        "featured": True,
    },
    {
        "slug": "structured-llm-json-extractor",
        "title": "Structured LLM JSON Extractor",
        "category": "Generative AI",
        "summary": "A command-line pipeline that turns messy resumes and invoices into strictly validated JSON using Gemini and Pydantic.",
        "overview": (
            "A command-line pipeline that extracts structured data from unstructured documents such as resumes "
            "and invoices, and returns strictly validated JSON."
        ),
        "problem_statement": (
            "Language-model output can't be trusted blindly: it may not match the expected schema, may miss "
            "fields, and the document itself may contain text that tries to steer the model."
        ),
        "proposed_solution": (
            "Every response is validated against a Pydantic schema, and the pipeline asks the model to correct "
            "invalid or incomplete output.\n\n"
            "- Parameterised prompt templates with schema-valid few-shot examples\n"
            "- Strict validation (`extra=\"forbid\"`) and a self-correcting retry loop\n"
            "- Completeness checks for fields the model likely missed\n"
            "- Prompt-injection resistance: documents are treated as data, not instructions\n"
            "- Exponential back-off, timeouts and model fallback for reliability\n"
            "- Invoice sanity checks on quantities, subtotals and totals"
        ),
        "technologies": "Python, Gemini API, Pydantic",
        "github_url": "https://github.com/Adnan-ai98/structured-llm-extractor",
        "featured": True,
    },
    {
        "slug": "refresh-opportunity-scoring",
        "title": "Refresh Opportunity Scoring",
        "category": "Machine Learning",
        "summary": "FlyRank ML internship capstone: ranking content pages for refresh review using anonymized Google Search data.",
        "overview": (
            "Capstone research from the FlyRank ML internship on applied search intelligence. "
            "The write-up covers the problem statement, data, methodology, results against a baseline, "
            "limitations and ranked recommendations, with a reproducibility section.\n\n"
            "Read the full paper via the link on this page."
        ),
        "technologies": "Python, pandas, scikit-learn, DuckDB, Jupyter",
        "github_url": FLYRANK_REPO,
        "live_url": FLYRANK_PAPER,
        "featured": True,
    },
    {
        "slug": "tool-calling-ai-agent",
        "title": "Tool-Calling AI Agent",
        "category": "AI Agents",
        "summary": "An AI agent that decides when to use external tools — web search, a calculator and a local file reader — to answer questions.",
        "overview": "Built as Task 03 of the Datheon Python, Generative AI & LangChain internship.",
        "technologies": "Python, LangChain, Gemini API, DuckDuckGo",
        "github_url": DATHEON_REPO,
    },
    {
        "slug": "streamlit-conversational-ai",
        "title": "Streamlit Conversational AI App",
        "category": "AI Agents",
        "summary": "A conversational AI web app with streaming responses, chat history, session management and tool calling.",
        "overview": "Built as Task 04 of the Datheon Python, Generative AI & LangChain internship.",
        "technologies": "Python, Streamlit, LangChain, Gemini API",
        "github_url": DATHEON_REPO,
    },
    {
        "slug": "ai-workflow-research-assistant",
        "title": "AI Workflow Research Assistant",
        "category": "Automation",
        "summary": "An AI-powered research assistant workflow. Watch the recorded demo for a walkthrough.",
        "overview": "A recorded walkthrough of this project is available via the demo link.",
        "technologies": "",
        "case_study_url": "https://www.loom.com/share/2cf5a910af8c4e499fe6f53345dfc564",
        "case_study_label": "Watch demo",
    },
]

ACHIEVEMENTS = [
    {
        "title": "Published ML internship capstone paper",
        "kind": Certification.Kind.ACHIEVEMENT,
        "issuer": "FlyRank ML Internship",
        "credential_url": FLYRANK_PAPER,
        "description": "Capstone research on ranking content pages for refresh review.",
    },
    {
        "title": "Taught n8n workflow automation",
        "kind": Certification.Kind.ACHIEVEMENT,
        "issuer": "",
        "description": "Taught n8n to other learners, covering workflow building and integrations.",
    },
]

COVER_ACCENTS = ["#64ffda", "#57cbff", "#c3a6ff", "#ffc56b", "#ff8fab", "#b8f35f"]


# --------------------------------------------------------------------------
# Generated cover art (original, no third-party imagery)
# --------------------------------------------------------------------------
def _font(size: int):
    try:
        font = ImageFont.truetype(str(settings.BASE_DIR / "static/fonts/inter-latin-wght-normal.woff2"), size)
    except OSError:
        return ImageFont.load_default(size=size)
    try:
        font.set_variation_by_axes([640])  # semi-bold on the variable font
    except (OSError, AttributeError):
        pass
    return font


def _mono(size: int):
    try:
        return ImageFont.truetype(str(settings.BASE_DIR / "static/fonts/jetbrains-mono-latin-wght-normal.woff2"), size)
    except OSError:
        return ImageFont.load_default(size=size)


def _wrap(draw, text, font, width):
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def generate_cover(title: str, category: str, accent: str, seed: int) -> SimpleUploadedFile:
    w, h = 1600, 900
    img = Image.new("RGB", (w, h), "#0a192f")
    d = ImageDraw.Draw(img)
    for x in range(0, w, 64):
        d.line([(x, 0), (x, h)], fill="#0e2038")
    for y in range(0, h, 64):
        d.line([(0, y), (w, y)], fill="#0e2038")

    # Editor window motif
    x0, y0, x1, y1 = 860, 150, 1500, 750
    d.rounded_rectangle([x0, y0, x1, y1], radius=18, fill="#112240", outline="#233554", width=3)
    d.rectangle([x0 + 2, y0 + 2, x1 - 2, y0 + 56], fill="#172a45")
    for i, color in enumerate(("#ff8fab", "#ffc56b", accent)):
        d.ellipse([x0 + 26 + i * 30, y0 + 20, x0 + 44 + i * 30, y0 + 38], fill=color)
    widths = [0.62, 0.84, 0.48, 0.74, 0.56, 0.9, 0.4, 0.7, 0.52]
    for i in range(9):
        lw = widths[(i + seed) % len(widths)] * (x1 - x0 - 120)
        y = y0 + 96 + i * 52
        d.rounded_rectangle([x0 + 60, y, x0 + 60 + 34, y + 14], radius=7, fill="#233554")
        d.rounded_rectangle([x0 + 110, y, x0 + 110 + lw, y + 14], radius=7,
                            fill=accent if i % 3 == seed % 3 else "#2c4466")

    d.text((110, 190), category.upper(), font=_mono(34), fill=accent)
    title_font = _font(84)
    y = 260
    for line in _wrap(d, title, title_font, 680)[:4]:
        d.text((110, y), line, font=title_font, fill="#e6f1ff")
        y += 100
    d.rectangle([110, y + 30, 230, y + 36], fill=accent)

    buffer = BytesIO()
    img.save(buffer, "PNG", optimize=True)
    return SimpleUploadedFile("cover.png", buffer.getvalue(), content_type="image/png")


# --------------------------------------------------------------------------
# Load / remove
# --------------------------------------------------------------------------
def _set_technologies(obj, text: str) -> None:
    obj.technologies.set(Technology.from_text(text))


@transaction.atomic
def load_sample_content() -> dict[str, int]:
    created = {"projects": 0, "experience": 0, "skills": 0, "education": 0, "achievements": 0, "social": 0}

    for order, (platform, url) in enumerate(SOCIAL_LINKS):
        _, made = SocialLink.objects.get_or_create(platform=platform, defaults={"url": url, "order": order})
        created["social"] += made

    for c_order, (cat_name, cat_desc, skills) in enumerate(SKILLS):
        category, _ = SkillCategory.objects.get_or_create(
            name=cat_name, defaults={"description": cat_desc, "order": c_order}
        )
        for s_order, (skill, sample) in enumerate(skills):
            _, made = Skill.objects.get_or_create(
                category=category, name=skill, defaults={"order": s_order, "is_sample": sample}
            )
            created["skills"] += made

    if not Education.objects.exists():
        Education.objects.create(
            institution="The Islamia University of Bahawalpur",
            degree="Bachelor of Science (BS)",
            field_of_study="Artificial Intelligence",
            location="Bahawalpur, Pakistan",
            start_date=date(2023, 2, 1),
            end_date=date(2027, 1, 31),
            is_current=True,
            description="Final-year project: a no-code AutoML and deep learning platform.",
        )
        created["education"] += 1

    for order, data in enumerate(EXPERIENCES):
        exp, made = Experience.objects.get_or_create(
            company=data["company"], role=data["role"],
            defaults={
                "employment_type": Experience.EmploymentType.INTERNSHIP,
                "description": data["description"], "order": order, "is_sample": True,
            },
        )
        if made:
            _set_technologies(exp, data["technologies"])
            created["experience"] += 1

    for order, data in enumerate(ACHIEVEMENTS):
        _, made = Certification.objects.get_or_create(
            title=data["title"],
            defaults={**{k: v for k, v in data.items() if k != "title"}, "order": order, "is_sample": True},
        )
        created["achievements"] += made

    for order, data in enumerate(PROJECTS):
        if Project.objects.filter(slug=data["slug"]).exists():
            continue
        cover = create_media_asset(
            generate_cover(data["title"], data["category"], COVER_ACCENTS[order % len(COVER_ACCENTS)], order),
            MediaAsset.Kind.IMAGE, MediaAsset.Folder.PROJECTS,
            title=f"{data['title']} cover", alt_text=f"Cover graphic for {data['title']}", is_sample=True,
        )
        project = Project.objects.create(
            slug=data["slug"], title=data["title"], category=data["category"],
            summary=data["summary"], overview=data.get("overview", ""),
            problem_statement=data.get("problem_statement", ""),
            proposed_solution=data.get("proposed_solution", ""),
            github_url=data.get("github_url", ""), live_url=data.get("live_url", ""),
            case_study_url=data.get("case_study_url", ""),
            case_study_label=data.get("case_study_label", "Case study"),
            cover=cover, is_featured=data.get("featured", False),
            status=Project.Status.PUBLISHED, order=order, is_sample=True,
        )
        _set_technologies(project, data["technologies"])
        created["projects"] += 1

    return created


def sample_counts() -> dict[str, int]:
    return {
        "projects": Project.objects.filter(is_sample=True).count(),
        "experience": Experience.objects.filter(is_sample=True).count(),
        "skills": Skill.objects.filter(is_sample=True).count(),
        "achievements": Certification.objects.filter(is_sample=True).count(),
        "media": MediaAsset.objects.filter(is_sample=True).count(),
    }


@transaction.atomic
def remove_sample_content() -> int:
    removed = 0
    sample_projects = Project.objects.filter(is_sample=True)
    asset_ids = set(sample_projects.exclude(cover=None).values_list("cover_id", flat=True))
    asset_ids |= set(ProjectImage.objects.filter(project__in=sample_projects).values_list("asset_id", flat=True))
    for model in (Project, Experience, Certification, Skill, Education, SocialLink):
        count, _ = model.objects.filter(is_sample=True).delete()
        removed += count
    # Empty sample categories only; categories holding the owner's skills stay.
    count, _ = SkillCategory.objects.filter(is_sample=True, skills__isnull=True).delete()
    removed += count
    for asset in MediaAsset.objects.filter(is_sample=True) | MediaAsset.objects.filter(pk__in=asset_ids):
        if asset.is_sample and not asset.is_in_use:
            asset.delete()
            removed += 1
    delete_orphan_technologies()
    return removed
