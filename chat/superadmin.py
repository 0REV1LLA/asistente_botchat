import logging
import os
import re

from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.crypto import constant_time_compare

from .forms import validate_strong_password
from .models import Clientes


logger = logging.getLogger(__name__)


def provision_superadmin_if_missing(cedula, submitted_password):
    configured_cedula = os.environ.get('FARMALUZ_SUPERADMIN_CEDULA', '').strip()
    configured_password = os.environ.get('FARMALUZ_SUPERADMIN_PASSWORD', '')
    if not configured_cedula or not configured_password:
        return None
    if not re.fullmatch(r'[0-9]{7,8}', configured_cedula):
        logger.error('Superadmin bootstrap skipped because its configured ID is invalid.')
        return None
    if not constant_time_compare(cedula, configured_cedula):
        return None
    if not constant_time_compare(submitted_password, configured_password):
        return None

    try:
        validate_strong_password(configured_password)
    except ValidationError:
        logger.error('Superadmin bootstrap skipped because its configured password is invalid.')
        return None

    defaults = {
        'password': make_password(configured_password),
        'role': Clientes.Role.SUPERADMIN,
        'bloqueado': False,
        'nombre': 'Superadministrador',
        'correo': os.environ.get('FARMALUZ_SUPERADMIN_EMAIL', '').strip() or None,
    }
    try:
        with transaction.atomic():
            cliente, created = Clientes.objects.get_or_create(
                cedula=configured_cedula,
                defaults=defaults,
            )
    except IntegrityError:
        logger.warning('Superadmin bootstrap skipped due to a conflicting account field.')
        return None

    return cliente if created else None
