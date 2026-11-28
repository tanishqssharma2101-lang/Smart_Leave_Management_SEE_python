from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    """Alias for seed_demo to ensure backwards compatibility with seed_data."""

    help = 'Alias for seed_demo: seed initial manager and employee accounts and requests.'

    def handle(self, *args, **options):
        call_command('seed_demo')
