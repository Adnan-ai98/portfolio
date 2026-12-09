from django.core.management.base import BaseCommand

from apps.portfolio.sample_content import load_sample_content, remove_sample_content


class Command(BaseCommand):
    help = (
        "Load starter content (skills, education, links, and sample projects/experience "
        "flagged as samples). Safe to run more than once. Use --remove to delete samples."
    )

    def add_arguments(self, parser):
        parser.add_argument("--remove", action="store_true", help="Remove all sample-flagged content.")

    def handle(self, *args, remove=False, **options):
        if remove:
            count = remove_sample_content()
            self.stdout.write(self.style.SUCCESS(f"Removed {count} sample item(s)."))
            return
        created = load_sample_content()
        summary = ", ".join(f"{v} {k}" for k, v in created.items())
        self.stdout.write(self.style.SUCCESS(f"Sample content loaded ({summary})."))
