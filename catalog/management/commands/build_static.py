import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.template.loader import get_template

from catalog.models import Category, Product


class Command(BaseCommand):
    help = 'Build a static GitHub Pages version of the menu'

    def handle(self, *args, **options):
        if not Category.objects.exists() or not Product.objects.exists():
            raise CommandError('The catalog is empty. Load the catalog fixture before building.')

        repository = __import__('os').environ.get('GITHUB_REPOSITORY', '')
        if repository and not repository.lower().endswith('.github.io'):
            base_path = f'/{repository.split("/")[-1]}'
        else:
            base_path = ''

        output_dir = Path(settings.BASE_DIR) / 'docs'
        static_dir = Path(settings.BASE_DIR) / 'djangoproject' / 'static'
        output_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(static_dir, output_dir / 'static', dirs_exist_ok=True)
        rendered = get_template('catalog.html').render({
            'categories': Category.objects.all(),
            'products': Product.objects.select_related('category').all(),
            'selected_category': None,
            'base_path': base_path,
        })
        (output_dir / 'index.html').write_text(rendered, encoding='utf-8')
        (output_dir / '.nojekyll').touch()
        self.stdout.write(self.style.SUCCESS(f'Static site built at {output_dir}'))
