import os
import re

from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from chat.forms import validate_strong_password
from chat.models import Clientes


class Command(BaseCommand):
    help = 'Create or update the FarmaLuz superadministrator from environment credentials.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--create-only',
            action='store_true',
            help='Leave an existing account unchanged.',
        )

    def handle(self, *args, **options):
        cedula = os.environ.get('FARMALUZ_SUPERADMIN_CEDULA', '').strip()
        password = os.environ.get('FARMALUZ_SUPERADMIN_PASSWORD', '')
        correo = os.environ.get('FARMALUZ_SUPERADMIN_EMAIL', '').strip()
        if not cedula or not password:
            raise CommandError(
                'Set FARMALUZ_SUPERADMIN_CEDULA and FARMALUZ_SUPERADMIN_PASSWORD.'
            )
        if not re.fullmatch(r'[0-9]{7,8}', cedula):
            raise CommandError('FARMALUZ_SUPERADMIN_CEDULA must contain 7 or 8 digits.')
        try:
            validate_strong_password(password)
        except ValidationError as error:
            raise CommandError('FARMALUZ_SUPERADMIN_PASSWORD does not meet password requirements.') from error

        with transaction.atomic():
            admin, created = Clientes.objects.get_or_create(
                cedula=cedula,
                defaults={
                    'correo': correo or None,
                    'nombre': 'Superadministrador',
                    'password': make_password(password),
                    'role': Clientes.Role.SUPERADMIN,
                    'bloqueado': False,
                },
            )
            if created:
                status = 'created'
            elif options['create_only']:
                status = 'unchanged'
            else:
                admin.role = Clientes.Role.SUPERADMIN
                admin.password = make_password(password)
                admin.bloqueado = False
                if correo:
                    admin.correo = correo
                admin.save(update_fields=['role', 'password', 'bloqueado', 'correo'])
                status = 'updated'

        self.stdout.write(self.style.SUCCESS(f'Superadministrator {status}.'))
