"""Create the singleton settings rows and the default public sections."""

from django.db import migrations

SECTIONS = [
    ("hero", "Home", "Introduction", ""),
    ("about", "About", "About me", ""),
    ("experience", "Experience", "Experience", "Internships and roles where I've built and shipped AI work."),
    ("skills", "Skills", "Skills & technologies", "The tools I use to design, build and automate."),
    ("projects", "Projects", "Selected projects", "A selection of things I've built. Open any project for details, screenshots and demos."),
    ("education", "Education", "Education", ""),
    ("certifications", "Certifications", "Certifications & achievements", ""),
    ("contact", "Contact", "Get in touch", "Have a project in mind or a role to discuss? Send a message and I'll get back to you."),
]


def create_rows(apps, schema_editor):
    for name in ("Profile", "SiteSettings", "AppearanceSettings"):
        apps.get_model("core", name).objects.get_or_create(pk=1)
    Section = apps.get_model("core", "Section")
    for order, (key, nav, heading, intro) in enumerate(SECTIONS):
        Section.objects.get_or_create(
            key=key, defaults={"nav_label": nav, "heading": heading, "intro": intro, "order": order}
        )


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [migrations.RunPython(create_rows, migrations.RunPython.noop)]
