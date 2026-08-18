from django.core.management.base import BaseCommand

from seed_data import main


class Command(BaseCommand):
    help = 'Create the built-in marketplace demo data when the catalog is empty.'

    def handle(self, *args, **options):
        main()
