#!/bin/bash

python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
if [ -n "${FARMALUZ_SUPERADMIN_CEDULA:-}" ] && [ -n "${FARMALUZ_SUPERADMIN_PASSWORD:-}" ]; then
    python manage.py createsuperadmin --create-only
fi
python manage.py collectstatic --noinput