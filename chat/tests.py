import os
import json
import re
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from captcha.models import CaptchaStore
from django.contrib import admin
from django.contrib.auth.hashers import check_password, make_password
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    Almacen,
    BitacoraSuperadmin,
    Categorias,
    ChatMessage,
    Clientes,
    PasswordResetToken,
    Productos,
)
from .forms import latest_eligible_birth_date


def captcha_response():
    key = CaptchaStore.generate_key()
    challenge = CaptchaStore.objects.get(hashkey=key)
    return {'captcha_0': key, 'captcha_1': challenge.response}


class SuperadminLoginTests(TestCase):
    def test_superadmin_login_requires_password_and_captcha(self):
        Clientes.objects.create(
            cedula='99999998',
            password=make_password('Old-SuperAdmin-Password-1'),
            role=Clientes.Role.SUPERADMIN,
        )

        response = self.client.post(reverse('chat:login'), {
            'cedula': '99999998',
            'password': 'Old-SuperAdmin-Password-1',
            **captcha_response(),
        })

        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('chat:admin_dashboard'))
        self.assertTrue(BitacoraSuperadmin.objects.filter(
            action_type=BitacoraSuperadmin.Action.LOGIN,
            superadmin_cedula='99999998',
        ).exists())
        self.assertNotIn('cliente_cedula', self.client.session)
        self.assertNotIn('cliente_summary', self.client.session)

    def test_createsuperadmin_uses_environment_credentials(self):
        output = StringIO()
        env = {
            'FARMALUZ_SUPERADMIN_CEDULA': '99999998',
            'FARMALUZ_SUPERADMIN_PASSWORD': 'StrongAdminPassword123!',
            'FARMALUZ_SUPERADMIN_EMAIL': 'admin@farmaluz.example',
        }
        with patch.dict(os.environ, env):
            call_command('createsuperadmin', stdout=output)

        admin = Clientes.objects.get(cedula='99999998')
        self.assertEqual(admin.role, Clientes.Role.SUPERADMIN)
        self.assertTrue(check_password('StrongAdminPassword123!', admin.password))
        self.assertNotIn('StrongAdminPassword123!', output.getvalue())

    def test_createsuperadmin_create_only_leaves_existing_account_unchanged(self):
        existing_password = make_password('ExistingClientPassword123!')
        cliente = Clientes.objects.create(
            cedula='99999998',
            password=existing_password,
            role=Clientes.Role.CLIENT,
            bloqueado=True,
        )
        env = {
            'FARMALUZ_SUPERADMIN_CEDULA': '99999998',
            'FARMALUZ_SUPERADMIN_PASSWORD': 'StrongAdminPassword123!',
        }
        output = StringIO()

        with patch.dict(os.environ, env):
            call_command('createsuperadmin', '--create-only', stdout=output)

        cliente.refresh_from_db()
        self.assertEqual(cliente.role, Clientes.Role.CLIENT)
        self.assertTrue(cliente.bloqueado)
        self.assertEqual(cliente.password, existing_password)
        self.assertIn('unchanged', output.getvalue())

    def test_first_login_provisions_matching_superadmin_from_environment(self):
        env = {
            'FARMALUZ_SUPERADMIN_CEDULA': '99999998',
            'FARMALUZ_SUPERADMIN_PASSWORD': 'StrongAdminPassword123!',
            'FARMALUZ_SUPERADMIN_EMAIL': 'admin@farmaluz.example',
        }
        with patch.dict(os.environ, env):
            response = self.client.post(reverse('chat:login'), {
                'cedula': '99999998',
                'password': 'StrongAdminPassword123!',
                **captcha_response(),
            })

        admin = Clientes.objects.get(cedula='99999998')
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('chat:admin_dashboard'))
        self.assertEqual(admin.role, Clientes.Role.SUPERADMIN)
        self.assertFalse(admin.bloqueado)
        self.assertTrue(check_password('StrongAdminPassword123!', admin.password))
        self.assertNotEqual(admin.password, 'StrongAdminPassword123!')

    def test_first_login_does_not_provision_when_environment_password_is_wrong(self):
        env = {
            'FARMALUZ_SUPERADMIN_CEDULA': '99999998',
            'FARMALUZ_SUPERADMIN_PASSWORD': 'StrongAdminPassword123!',
        }
        with patch.dict(os.environ, env):
            response = self.client.post(reverse('chat:login'), {
                'cedula': '99999998',
                'password': 'WrongPassword123!',
                **captcha_response(),
            })

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Clientes.objects.filter(cedula='99999998').exists())

    def test_existing_client_matching_environment_id_is_never_promoted(self):
        password = 'StrongAdminPassword123!'
        cliente = Clientes.objects.create(
            cedula='99999998',
            password=make_password(password),
            role=Clientes.Role.CLIENT,
        )
        env = {
            'FARMALUZ_SUPERADMIN_CEDULA': '99999998',
            'FARMALUZ_SUPERADMIN_PASSWORD': password,
        }
        with patch.dict(os.environ, env):
            response = self.client.post(reverse('chat:login'), {
                'cedula': '99999998',
                'password': password,
                **captcha_response(),
            })

        cliente.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('chat:bot_chat'))
        self.assertEqual(cliente.role, Clientes.Role.CLIENT)
        self.assertFalse(cliente.bloqueado)
        self.assertTrue(check_password(password, cliente.password))

    def test_first_login_does_not_reset_an_existing_admin_panel_password(self):
        panel_password = 'PanelChangedPassword123!'
        admin = Clientes.objects.create(
            cedula='99999998',
            password=make_password(panel_password),
            role=Clientes.Role.SUPERADMIN,
        )
        original_hash = admin.password
        env = {
            'FARMALUZ_SUPERADMIN_CEDULA': '99999998',
            'FARMALUZ_SUPERADMIN_PASSWORD': 'StrongAdminPassword123!',
        }
        with patch.dict(os.environ, env):
            response = self.client.post(reverse('chat:login'), {
                'cedula': '99999998',
                'password': panel_password,
                **captcha_response(),
            })

        admin.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('chat:admin_dashboard'))
        self.assertEqual(admin.password, original_hash)
        self.assertTrue(check_password(panel_password, admin.password))

    def test_login_does_not_create_an_unconfigured_superadmin(self):
        response = self.client.post(reverse('chat:login'), {
            'cedula': '99999997',
            'password': 'Does-Not-Matter-1!',
            **captcha_response(),
        })

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Clientes.objects.filter(cedula='99999997').exists())

    def test_superadmin_role_is_verified_from_database(self):
        cliente = Clientes.objects.create(
            cedula='99999998',
            password=make_password('Old-SuperAdmin-Password-1'),
        )
        session = self.client.session
        session['user_type'] = 'admin'
        session['cliente_id'] = cliente.cliente_id
        session.save()

        response = self.client.get(reverse('chat:admin_dashboard'))

        self.assertEqual(response.status_code, 302)


class ClienteRegistrationTests(TestCase):
    def test_registration_handles_duplicate_cedula_without_server_error(self):
        Clientes.objects.create(cedula='12345678', correo='existing@correo.com')

        response = self.client.post(reverse('chat:registro'), {
            'nombre': 'Ana',
            'apellido': 'Pérez',
            'cedula': '12345678',
            'correo': 'ana@correo.com',
            'patologia': 'diabetes',
            'genero': 'mujer',
            'direccion': 'Calle 1',
            'n_telefono': '04121234567',
            'fecha_nacimiento': '2000-01-15',
            'password': 'StrongRegistrationPassword123!',
            'confirm_password': 'StrongRegistrationPassword123!',
            'accept_terms': 'on',
            **captcha_response(),
        })

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Clientes.objects.filter(cedula='12345678').count(), 1)

    def test_registration_saves_birth_date_and_phone(self):
        response = self.client.post(reverse('chat:registro'), {
            'nombre': 'Ana',
            'apellido': 'Pérez',
            'cedula': '12345678',
            'correo': 'ana@correo.com',
            'patologia': 'diabetes',
            'genero': 'mujer',
            'direccion': 'Calle 1',
            'n_telefono': '04121234567',
            'fecha_nacimiento': '2000-01-15',
            'password': 'StrongRegistrationPassword123!',
            'confirm_password': 'StrongRegistrationPassword123!',
            'accept_terms': 'on',
            **captcha_response(),
        })

        self.assertEqual(response.status_code, 302)
        cliente = Clientes.objects.get(cedula='12345678')
        self.assertEqual(cliente.fecha_nacimiento, date(2000, 1, 15))
        self.assertEqual(cliente.n_telefono, '04121234567')
        self.assertEqual(cliente.correo, 'ana@correo.com')
        self.assertTrue(check_password('StrongRegistrationPassword123!', cliente.password))

    def test_registration_rejects_non_numeric_phone(self):
        response = self.client.post(reverse('chat:registro'), {
            'nombre': 'Ana',
            'apellido': 'Pérez',
            'cedula': '12345678',
            'correo': 'ana@correo.com',
            'patologia': 'diabetes',
            'genero': 'mujer',
            'direccion': 'Calle 1',
            'n_telefono': '0412-1234567',
            'fecha_nacimiento': '2000-01-15',
            'password': 'StrongRegistrationPassword123!',
            'confirm_password': 'StrongRegistrationPassword123!',
            'accept_terms': 'on',
            **captcha_response(),
        })

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Clientes.objects.filter(cedula='12345678').exists())

    def test_registration_rejects_birth_dates_under_18(self):
        too_recent = latest_eligible_birth_date() + timedelta(days=1)
        response = self.client.post(reverse('chat:registro'), {
            'nombre': 'Ana',
            'apellido': 'Pérez',
            'cedula': '12345678',
            'correo': 'ana@correo.com',
            'patologia': 'diabetes',
            'genero': 'mujer',
            'direccion': 'Calle 1',
            'n_telefono': '04121234567',
            'fecha_nacimiento': too_recent.isoformat(),
            'password': 'StrongRegistrationPassword123!',
            'confirm_password': 'StrongRegistrationPassword123!',
            'accept_terms': 'on',
            **captcha_response(),
        })

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'Debes tener al menos 18 años para registrarte.', status_code=400)
        self.assertFalse(Clientes.objects.filter(cedula='12345678').exists())

    def test_registration_date_input_has_dynamic_age_limit(self):
        response = self.client.get(reverse('chat:registro'))
        self.assertContains(
            response,
            f'max="{latest_eligible_birth_date().isoformat()}"',
        )


class SuperadminPasswordChangeTests(TestCase):
    def setUp(self):
        self.cliente = Clientes.objects.create(
            cedula='99999998',
            password=make_password('Old-SuperAdmin-Password-1'),
            role=Clientes.Role.SUPERADMIN,
        )
        session = self.client.session
        session['user_type'] = 'admin'
        session['cliente_id'] = self.cliente.cliente_id
        session['last_activity'] = timezone.now().timestamp()
        session.save()

    def test_password_change_checks_current_password_and_saves_hash(self):
        response = self.client.post(reverse('chat:superadmin_password_change'), {
            'current_password': 'Old-SuperAdmin-Password-1',
            'new_password': 'New-SuperAdmin-Password-2!',
            'confirm_password': 'New-SuperAdmin-Password-2!',
        })

        self.assertRedirects(response, reverse('chat:admin_dashboard'))
        self.cliente.refresh_from_db()
        self.assertTrue(check_password('New-SuperAdmin-Password-2!', self.cliente.password))
        audit_entry = BitacoraSuperadmin.objects.get(
            action_type=BitacoraSuperadmin.Action.PASSWORD_CHANGE,
        )
        self.assertEqual(audit_entry.superadmin_cedula, self.cliente.cedula)
        self.assertEqual(
            audit_entry.detail,
            'El superadministrador actualizó su contraseña.',
        )
        self.assertIsNotNone(audit_entry.created_at)
        for password in (
            'Old-SuperAdmin-Password-1',
            'New-SuperAdmin-Password-2!',
        ):
            self.assertNotIn(password, audit_entry.detail)

    def test_failed_password_change_does_not_create_audit_entry_or_change_password(self):
        response = self.client.post(reverse('chat:superadmin_password_change'), {
            'current_password': 'Wrong-SuperAdmin-Password-1',
            'new_password': 'New-SuperAdmin-Password-2!',
            'confirm_password': 'New-SuperAdmin-Password-2!',
        })

        self.assertEqual(response.status_code, 400)
        self.assertFalse(BitacoraSuperadmin.objects.filter(
            action_type=BitacoraSuperadmin.Action.PASSWORD_CHANGE,
        ).exists())
        self.cliente.refresh_from_db()
        self.assertTrue(check_password('Old-SuperAdmin-Password-1', self.cliente.password))

    def test_password_change_modal_has_toggle_controls_and_live_requirements(self):
        response = self.client.get(reverse('chat:admin_dashboard'))
        content = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(content.count('data-password-toggle='), 3)
        for requirement_id in (
            'adminReqLength',
            'adminReqUppercase',
            'adminReqLowercase',
            'adminReqNumber',
            'adminReqSpecial',
            'adminReqMatch',
        ):
            self.assertIn(requirement_id, content)
        self.assertIn('Las contraseñas coinciden', content)
        self.assertIn('chat/js/admin_password_change.js', content)
        self.assertNotRegex(content, r'\sstyle\s*=')


class ManualPagesTests(TestCase):
    def setUp(self):
        admin = Clientes.objects.create(
            cedula='99999998',
            role=Clientes.Role.SUPERADMIN,
        )
        session = self.client.session
        session['user_type'] = 'admin'
        session['cliente_id'] = admin.cliente_id
        session['last_activity'] = timezone.now().timestamp()
        session.save()

    def test_superadmin_panel_has_manuals_button_and_selection_modal(self):
        response = self.client.get(reverse('chat:admin_dashboard'))
        content = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-manuals-open')
        self.assertContains(response, 'id="manualsOverlay"')
        self.assertContains(response, 'data-manuals-close')
        self.assertContains(response, 'Manual del sistema')
        self.assertContains(response, 'Manual de usuario')
        self.assertContains(response, reverse('chat:manual_sistema'))
        self.assertContains(response, reverse('chat:manual_usuario'))
        self.assertContains(response, 'chat/css/admin_dashboard.css?v=3')
        self.assertContains(response, 'chat/js/admin_dashboard.js?v=3')
        self.assertNotRegex(content, r'\sstyle\s*=')
        self.assertNotRegex(
            content,
            r'<script(?![^>]*\bsrc=)(?![^>]*type="application/json")[^>]*>',
        )

        script_path = (
            Path(__file__).resolve().parent
            / 'static'
            / 'chat'
            / 'js'
            / 'admin_dashboard.js'
        )
        script = script_path.read_text(encoding='utf-8')
        self.assertIn("event.key === 'Escape'", script)
        self.assertIn("event.target === overlay", script)
        self.assertIn("closeButton.addEventListener('click', closeDialog)", script)

    def test_manual_pages_show_documentation_and_respect_csp(self):
        manual_pages = (
            (
                'manual_sistema',
                ('Django', 'Supabase', 'WhiteNoise', 'Vercel', 'BitacoraSuperadmin'),
            ),
            (
                'manual_usuario',
                ('Acciones del usuario normal', 'AM/PM', 'productos', 'buscar', 'Vista de monitoreo'),
            ),
        )
        for route_name, required_content in manual_pages:
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(f'chat:{route_name}'))
                content = response.content.decode()

                self.assertEqual(response.status_code, 200)
                for phrase in required_content:
                    self.assertContains(response, phrase)
                self.assertIn("script-src 'self'", response.headers['Content-Security-Policy'])
                self.assertNotRegex(content, r'\sstyle\s*=')
                self.assertNotRegex(content, r'<script(?![^>]*\bsrc=)[^>]*>')

    def test_manual_pages_require_the_expected_session_role(self):
        self.client.logout()
        self.assertEqual(
            self.client.get(reverse('chat:manual_sistema')).status_code,
            302,
        )
        self.assertEqual(
            self.client.get(reverse('chat:manual_usuario')).status_code,
            302,
        )

        client = Clientes.objects.create(cedula='12345678')
        session = self.client.session
        session['user_type'] = 'client'
        session['cliente_id'] = client.cliente_id
        session.save()

        self.assertEqual(
            self.client.get(reverse('chat:manual_usuario')).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse('chat:manual_sistema')).status_code,
            302,
        )


class SuperadminAuditTests(TestCase):
    def setUp(self):
        self.admin = Clientes.objects.create(
            cedula='99999998',
            password=make_password('Admin-Password-1!'),
            role=Clientes.Role.SUPERADMIN,
        )
        self.cliente = Clientes.objects.create(
            cedula='12345678',
            nombre='Ana',
            apellido='Pérez',
            password=make_password('Client-Password-1!'),
        )
        session = self.client.session
        session['user_type'] = 'admin'
        session['cliente_id'] = self.admin.cliente_id
        session['last_activity'] = timezone.now().timestamp()
        session.save()

    def test_blocking_chat_hide_and_logout_are_audited(self):
        monitor_response = self.client.get(reverse('chat:admin_dashboard'))
        self.client.post(reverse('chat:toggle_bloqueo_cliente', args=[self.cliente.cliente_id]))
        self.client.post(reverse('chat:toggle_bloqueo_cliente', args=[self.cliente.cliente_id]))
        hide_response = self.client.post(
            reverse('chat:borrar_conversacion'),
            data=json.dumps({'conversation_key': self.cliente.cedula}),
            content_type='application/json',
        )
        logout_response = self.client.post(reverse('chat:logout'))

        self.assertEqual(monitor_response.status_code, 200)
        self.assertEqual(hide_response.status_code, 200)
        self.assertEqual(logout_response.status_code, 302)
        self.assertEqual(
            BitacoraSuperadmin.objects.filter(action_type=BitacoraSuperadmin.Action.BLOCK).count(),
            1,
        )
        self.assertEqual(
            BitacoraSuperadmin.objects.filter(action_type=BitacoraSuperadmin.Action.UNBLOCK).count(),
            1,
        )
        self.assertTrue(BitacoraSuperadmin.objects.filter(
            action_type=BitacoraSuperadmin.Action.BLOCK,
            detail__contains=self.cliente.cedula,
        ).exists())
        chat_audit = BitacoraSuperadmin.objects.get(
            action_type=BitacoraSuperadmin.Action.HIDE_CHAT,
        )
        self.assertIn('referencia', chat_audit.detail)
        self.assertIsNotNone(chat_audit.created_at)
        self.assertTrue(
            BitacoraSuperadmin.objects.filter(
                action_type=BitacoraSuperadmin.Action.LOGOUT,
            ).exists()
        )
        monitoring_audit = BitacoraSuperadmin.objects.get(
            action_type=BitacoraSuperadmin.Action.VIEW_MONITORING,
        )
        self.assertEqual(monitoring_audit.ip_address, '127.0.0.1')


class ChatHistoryPaginationTests(TestCase):
    def setUp(self):
        self.cliente = Clientes.objects.create(
            cedula='12345678',
            nombre='Ana',
            password=make_password('Client-Password-1!'),
        )
        self.conversation_key = self.cliente.cedula
        self.message_ids = []
        for index in range(55):
            message = ChatMessage.objects.create(
                conversation_key=self.conversation_key,
                cliente=self.cliente,
                sender=ChatMessage.Sender.CLIENT,
                message=f'Mensaje {index}',
            )
            self.message_ids.append(message.pk)

    def _set_client_session(self):
        session = self.client.session
        session['user_type'] = 'client'
        session['cliente_id'] = self.cliente.cliente_id
        session['conversation_key'] = self.conversation_key
        session.save()

    def test_chat_initial_history_is_limited_and_older_messages_are_fetchable(self):
        self._set_client_session()
        response = self.client.get(reverse('chat:bot_chat'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['chat_history']), 50)
        self.assertTrue(response.context['history_has_more'])
        self.assertIn(
            ('productos', 'Ver y filtrar productos por categoría, compuesto u otros atributos'),
            response.context['quick_commands'],
        )
        self.assertContains(response, 'chat/js/chat.js?v=4')

        oldest_initial_id = response.context['chat_history'][0]['id']
        older_response = self.client.get(
            reverse('chat:chat_history'),
            {'before_id': oldest_initial_id},
        )

        self.assertEqual(older_response.status_code, 200)
        older_messages = older_response.json()['messages']
        self.assertEqual(len(older_messages), 5)
        self.assertEqual(
            [message['id'] for message in older_messages],
            self.message_ids[:5],
        )
        self.assertFalse(older_response.json()['has_more'])

    def test_new_messages_return_am_pm_times_for_client_and_bot(self):
        self._set_client_session()
        response = self.client.post(
            reverse('chat:enviar_mensaje'),
            data=json.dumps({'mensaje': 'hola'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertRegex(payload['client_time'], r'^\d{2}:\d{2} (AM|PM)$')
        self.assertRegex(payload['response_time'], r'^\d{2}:\d{2} (AM|PM)$')

    def test_chat_history_endpoint_requires_client_session(self):
        response = self.client.get(reverse('chat:chat_history'))
        self.assertEqual(response.status_code, 403)

    def test_admin_dashboard_loads_only_the_latest_history_page(self):
        admin = Clientes.objects.create(
            cedula='99999998',
            password=make_password('Admin-Password-1!'),
            role=Clientes.Role.SUPERADMIN,
        )
        session = self.client.session
        session['user_type'] = 'admin'
        session['cliente_id'] = admin.cliente_id
        session.save()

        response = self.client.get(reverse('chat:admin_dashboard'))

        self.assertEqual(response.status_code, 200)
        conversation = response.context['conversations'][0]
        self.assertEqual(len(conversation['messages']), 50)
        self.assertTrue(conversation['has_more'])
        self.assertTrue(conversation['messages_loaded'])

        older_response = self.client.get(
            reverse('chat:admin_conversation_history'),
            {
                'conversation_key': self.conversation_key,
                'before_id': conversation['messages'][0]['id'],
            },
        )

        self.assertEqual(older_response.status_code, 200)
        older_messages = older_response.json()['messages']
        self.assertEqual(len(older_messages), 5)
        self.assertFalse(older_response.json()['has_more'])


class MessageTimeFormatTests(TestCase):
    def test_serialized_message_time_uses_twelve_hour_am_pm_format(self):
        from .views import _serialize_message

        cliente = Clientes.objects.create(cedula='12345678')
        message = ChatMessage.objects.create(
            conversation_key=cliente.cedula,
            cliente=cliente,
            sender=ChatMessage.Sender.CLIENT,
            message='Consulta',
        )

        self.assertRegex(_serialize_message(message)['time'], r'^\d{2}:\d{2} (AM|PM)$')

    def test_collected_chat_script_matches_the_source_asset(self):
        project_root = Path(__file__).resolve().parent.parent
        source_script = project_root / 'chat' / 'static' / 'chat' / 'js' / 'chat.js'
        collected_script = project_root / 'static' / 'chat' / 'js' / 'chat.js'

        self.assertEqual(source_script.read_bytes(), collected_script.read_bytes())


class ProductStockQueryTests(TestCase):
    def test_product_admin_form_exposes_new_product_attributes(self):
        self.assertIn(Productos, admin.site._registry)
        admin_form = admin.site._registry[Productos].get_form(None)
        self.assertIn('compuesto', admin_form.base_fields)
        self.assertIn('requiere_recipe', admin_form.base_fields)

    def test_stock_command_prefetches_inventory_for_all_limited_products(self):
        for index, quantity in enumerate((12, 4, 0)):
            product = Productos.objects.create(
                nombre_producto=f'Analgesico {index}',
                descripcion='',
                contenido='',
                marca='',
                tiene_iva=False,
            )
            Almacen.objects.create(id_producto=product, cantidad=quantity)

        from .views import ChatBotFarmaluz

        with self.assertNumQueries(2):
            response = ChatBotFarmaluz().procesar_mensaje('disponible analgesico')

        self.assertIn("📊 **DISPONIBILIDAD DE 'analgesico':**", response)
        self.assertIn('Disponible (12 unidades)', response)
        self.assertIn('Cantidad baja (4 unidades)', response)
        self.assertIn('Agotado', response)

    def test_product_prescription_and_compound_are_in_details_and_availability(self):
        product = Productos.objects.create(
            nombre_producto='Ibuprofeno',
            descripcion='Analgésico',
            contenido='Tabletas 400 mg',
            marca='FarmaLuz',
            tiene_iva=False,
            requiere_recipe=True,
            compuesto='Ibuprofeno',
        )
        Almacen.objects.create(id_producto=product, cantidad=12)

        from .views import ChatBotFarmaluz
        chatbot = ChatBotFarmaluz()

        detail = chatbot.procesar_mensaje('buscar ibuprofeno')
        availability = chatbot.procesar_mensaje('disponibilidad de ibuprofeno')

        self.assertIn('Compuesto: Ibuprofeno', detail)
        self.assertIn('Requiere récipe/prescripción: Sí', detail)
        self.assertIn('Requiere récipe/prescripción médica; tenlo a la mano.', availability)
        self.assertNotIn('alternativas similares', detail.lower())
        self.assertNotIn('alternativas similares', availability.lower())

    def test_availability_suggests_only_when_matching_products_are_out_of_stock(self):
        out_of_stock = Productos.objects.create(
            nombre_producto='Ibuprofeno',
            descripcion='',
            contenido='Tabletas',
            marca='',
            tiene_iva=False,
        )
        alternative = Productos.objects.create(
            nombre_producto='Ibuprofena',
            descripcion='',
            contenido='Tabletas',
            marca='',
            tiene_iva=False,
        )
        Almacen.objects.create(id_producto=out_of_stock, cantidad=0)
        Almacen.objects.create(id_producto=alternative, cantidad=8)

        from .views import ChatBotFarmaluz
        chatbot = ChatBotFarmaluz()

        detail = chatbot.procesar_mensaje('buscar ibuprofeno')
        availability = chatbot.procesar_mensaje('disponible ibuprofeno')

        self.assertNotIn('alternativas similares', detail.lower())
        self.assertIn('Agotado', availability)
        self.assertIn('Alternativas similares disponibles:', availability)
        self.assertIn('Ibuprofena', availability)

    def test_product_list_filters_by_category_and_limits_unfiltered_results(self):
        category = Categorias.objects.create(nombre_categoria='Analgésicos')
        Productos.objects.create(
            nombre_producto='Ibuprofeno',
            descripcion='',
            contenido='Tabletas',
            marca='FarmaLuz',
            tiene_iva=False,
            categoria=category,
            compuesto='Ibuprofeno',
        )
        ibuprofeno = Productos.objects.get(nombre_producto='Ibuprofeno')
        Almacen.objects.create(id_producto=ibuprofeno, cantidad=12)
        for index in range(16):
            Productos.objects.create(
                nombre_producto=f'Producto {index:02d}',
                descripcion='',
                contenido='',
                marca='',
                tiene_iva=False,
            )

        from .views import ChatBotFarmaluz
        chatbot = ChatBotFarmaluz()
        filtered = chatbot.procesar_mensaje('productos categoria analgesicos')
        unfiltered = chatbot.procesar_mensaje('productos')
        singular = chatbot.procesar_mensaje('producto')
        natural_available = chatbot.procesar_mensaje('ensename productos disponibles')
        stock_filtered = chatbot.procesar_mensaje('productos stock')
        out_of_stock = chatbot.procesar_mensaje('productos sin stock')

        self.assertIn('Ibuprofeno', filtered)
        self.assertNotIn('Producto 00', filtered)
        self.assertIn('Mostrando 15 de 17 resultados', unfiltered)
        self.assertIn('Refina con nombre, categoría, compuesto', unfiltered)
        self.assertIn('LISTA DE PRODUCTOS', singular)
        self.assertIn('Ibuprofeno', natural_available)
        self.assertNotIn('Producto 00', natural_available)
        self.assertIn('Ibuprofeno', stock_filtered)
        self.assertNotIn('Producto 00', stock_filtered)
        self.assertNotIn('Ibuprofeno', out_of_stock)

    def test_product_list_filters_by_compound_and_prescription(self):
        Productos.objects.create(
            nombre_producto='Antibiotico A',
            descripcion='',
            contenido='Capsulas',
            marca='',
            tiene_iva=False,
            requiere_recipe=True,
            compuesto='Amoxicilina',
        )
        Productos.objects.create(
            nombre_producto='Antibiotico B',
            descripcion='',
            contenido='Jarabe',
            marca='',
            tiene_iva=False,
            requiere_recipe=False,
            compuesto='Amoxicilina',
        )

        from .views import ChatBotFarmaluz
        response = ChatBotFarmaluz().procesar_mensaje(
            'productos compuesto amoxicilina con receta',
        )

        self.assertIn('Antibiotico A', response)
        self.assertNotIn('Antibiotico B', response)

    def test_product_list_is_compact_and_only_shows_optional_attributes_when_relevant(self):
        paracetamol = Productos.objects.create(
            nombre_producto='Paracetamol',
            descripcion='Analgésico',
            contenido='Tabletas 500 mg',
            marca='',
            tiene_iva=False,
            precio_venta='2.50',
        )
        antibiotic = Productos.objects.create(
            nombre_producto='Amoxicilina',
            descripcion='Antibiótico',
            contenido='Cápsulas',
            marca='',
            tiene_iva=False,
            precio_venta='3.00',
            compuesto='Amoxicilina',
            requiere_recipe=True,
        )
        Almacen.objects.create(id_producto=paracetamol, cantidad=12)
        Almacen.objects.create(id_producto=antibiotic, cantidad=8)

        from .views import ChatBotFarmaluz
        chatbot = ChatBotFarmaluz()

        normal_product = chatbot.procesar_mensaje('productos paracetamol')
        prescription_product = chatbot.procesar_mensaje('productos amoxicilina')
        similar_product = chatbot.procesar_mensaje('productos paracetamola')

        self.assertIn('• Paracetamol — $2.50', normal_product)
        self.assertNotIn('Compuesto no especificado', normal_product)
        self.assertNotIn('Requiere récipe', normal_product)
        self.assertIn('• Amoxicilina — $3.00', prescription_product)
        self.assertIn('Compuesto: Amoxicilina', prescription_product)
        self.assertIn('Requiere récipe médico', prescription_product)
        self.assertIn('Productos similares disponibles:', similar_product)
        self.assertIn('• Paracetamol — $2.50', similar_product)
        for response in (normal_product, prescription_product, similar_product):
            self.assertNotIn('**', response)
            self.assertNotIn(';', response)

    def test_bot_accepts_natural_price_queries_and_suggests_available_matches(self):
        product = Productos.objects.create(
            nombre_producto='Ibuprofeno',
            descripcion='',
            contenido='Tabletas',
            marca='',
            tiene_iva=False,
            compuesto='Ibuprofeno',
            precio_venta='5.00',
        )
        Almacen.objects.create(id_producto=product, cantidad=8)
        from .views import ChatBotFarmaluz
        chatbot = ChatBotFarmaluz()

        natural_query = chatbot.procesar_mensaje('dame el precio del ibuprofeno')
        conversational_query = chatbot.procesar_mensaje('me puedes decir si hay ibuprofeno')
        miss_query = chatbot.procesar_mensaje('buscar ibuprofena')

        self.assertIn('Ibuprofeno: $5.00', natural_query)
        self.assertIn("📊 **DISPONIBILIDAD DE 'ibuprofeno':**", conversational_query)
        self.assertIn('Cantidad baja (8 unidades)', conversational_query)
        self.assertIn('alternativas similares sí están disponibles', miss_query)
        self.assertIn('Ibuprofeno', miss_query)


class PasswordMatchRequirementTests(TestCase):
    def test_registration_renders_password_match_requirement(self):
        response = self.client.get(reverse('chat:registro'))
        content = response.content.decode()

        self.assertContains(response, 'id="reqMatch"')
        self.assertIn('Las contraseñas coinciden', content)

    def test_password_match_validation_listens_to_input_and_change(self):
        for script in (
            'chat/static/chat/js/registro.js',
            'chat/static/chat/js/password_reset_confirm.js',
            'chat/static/chat/js/admin_password_change.js',
        ):
            with self.subTest(script=script):
                content = (Path(__file__).resolve().parent.parent / script).read_text(encoding='utf-8')
                self.assertIn("addEventListener('input', updateConfirmation)", content)
                self.assertIn("addEventListener('change', updateConfirmation)", content)


class PasswordResetConfirmationTests(TestCase):
    def test_password_reset_redirects_to_login_with_success_message(self):
        cliente = Clientes.objects.create(
            cedula='12345678',
            correo='ana@correo.com',
            password=make_password('Old-Registration-Password-1!'),
        )
        from .views import _hash_reset_token

        plain_token = 'one-time-reset-token'
        reset_token = PasswordResetToken.objects.create(
            cliente=cliente,
            token_hash=_hash_reset_token(plain_token),
        )
        confirm_url = reverse('chat:password_reset_confirm')
        confirm_page = self.client.get(confirm_url)
        self.assertEqual(confirm_page.status_code, 200)
        self.assertEqual(
            confirm_page.content.decode().count('class="input-wrap password-input-wrap"'),
            2,
        )
        self.assertContains(confirm_page, 'id="reqMatch"')
        self.assertNotRegex(confirm_page.content.decode(), r'\sstyle\s*=')

        response = self.client.post(
            confirm_url,
            {
                'reset_token': plain_token,
                'new_password1': 'Reset-Registration-Password-2!',
                'new_password2': 'Reset-Registration-Password-2!',
            },
        )

        self.assertRedirects(
            response,
            reverse('chat:login'),
            fetch_redirect_response=False,
        )
        login_response = self.client.get(response.url)
        self.assertContains(login_response, 'Tu contraseña se actualizó correctamente.')
        cliente.refresh_from_db()
        self.assertTrue(check_password('Reset-Registration-Password-2!', cliente.password))
        reset_token.refresh_from_db()
        self.assertIsNotNone(reset_token.used_at)

        second_attempt = self.client.post(confirm_url, {
            'reset_token': plain_token,
            'new_password1': 'Another-Password-Changed-3!',
            'new_password2': 'Another-Password-Changed-3!',
        })
        self.assertEqual(second_attempt.status_code, 400)
        cliente.refresh_from_db()
        self.assertTrue(check_password('Reset-Registration-Password-2!', cliente.password))

    def test_password_reset_token_expires_after_fifteen_minutes(self):
        from .views import _hash_reset_token

        cliente = Clientes.objects.create(cedula='12345678')
        plain_token = 'expired-reset-token'
        PasswordResetToken.objects.create(
            cliente=cliente,
            token_hash=_hash_reset_token(plain_token),
        )
        PasswordResetToken.objects.filter(
            token_hash=_hash_reset_token(plain_token),
        ).update(created_at=timezone.now() - timedelta(minutes=16))

        response = self.client.post(reverse('chat:password_reset_confirm'), {
            'reset_token': plain_token,
            'new_password1': 'Reset-Registration-Password-2!',
            'new_password2': 'Reset-Registration-Password-2!',
        })

        self.assertEqual(response.status_code, 400)
        self.assertFalse(check_password(
            'Reset-Registration-Password-2!',
            Clientes.objects.get(pk=cliente.pk).password,
        ))


class SessionTimeoutTests(TestCase):
    def test_user_can_explicitly_renew_session_during_warning_grace_period(self):
        cliente = Clientes.objects.create(cedula='12345678')
        session = self.client.session
        session['user_type'] = 'client'
        session['cliente_id'] = cliente.cliente_id
        session['last_activity'] = timezone.now().timestamp() - 481
        session.save()

        response = self.client.post(reverse('chat:renew_session'))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])
        self.assertGreater(self.client.session['last_activity'], timezone.now().timestamp() - 5)

    def test_expired_session_is_flushed_and_redirects_with_message_marker(self):
        cliente = Clientes.objects.create(cedula='12345678')
        session = self.client.session
        session['user_type'] = 'client'
        session['cliente_id'] = cliente.cliente_id
        session['last_activity'] = timezone.now().timestamp() - 520
        session.save()

        response = self.client.get(reverse('chat:bot_chat'))

        self.assertRedirects(response, f"{reverse('chat:login')}?expired=1")
        self.assertNotIn('user_type', self.client.session)

    def test_expired_superadmin_session_is_audited(self):
        admin = Clientes.objects.create(
            cedula='99999998',
            password=make_password('Admin-Password-1!'),
            role=Clientes.Role.SUPERADMIN,
        )
        session = self.client.session
        session['user_type'] = 'admin'
        session['cliente_id'] = admin.cliente_id
        session['last_activity'] = timezone.now().timestamp() - 520
        session.save()

        response = self.client.get(reverse('chat:admin_dashboard'))

        self.assertRedirects(response, f"{reverse('chat:login')}?expired=1")
        self.assertTrue(BitacoraSuperadmin.objects.filter(
            action_type=BitacoraSuperadmin.Action.LOGOUT,
            detail__contains='inactividad',
        ).exists())


class AuthTemplateSecurityTests(TestCase):
    def test_csrf_trusted_origins_include_production_fallback_and_trim_env_values(self):
        from asistente_virtual.settings import _build_csrf_trusted_origins

        origins = _build_csrf_trusted_origins(
            ['.preview.farmaluz.example', 'localhost'],
            ' https://custom.farmaluz.example/ , https://*.vercel.app , ',
            debug=False,
        )

        self.assertIn('https://asistente-botchat.vercel.app', origins)
        self.assertIn('https://*.preview.farmaluz.example', origins)
        self.assertIn('https://custom.farmaluz.example', origins)
        self.assertIn('https://*.vercel.app', origins)
        self.assertNotIn('http://custom.farmaluz.example', origins)
        self.assertIn(
            'https://asistente-botchat.vercel.app',
            settings.CSRF_TRUSTED_ORIGINS,
        )
        with self.assertRaises(ImproperlyConfigured):
            _build_csrf_trusted_origins(
                [],
                'https://custom.farmaluz.example/path',
                debug=False,
            )

    @override_settings(
        ALLOWED_HOSTS=['preview.farmaluz.example'],
        CSRF_TRUSTED_ORIGINS=['https://asistente-botchat.vercel.app'],
        SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO', 'https'),
        SECURE_SSL_REDIRECT=False,
        CSRF_COOKIE_SECURE=True,
        SESSION_COOKIE_SECURE=True,
        SECURE_REFERRER_POLICY='same-origin',
    )
    def test_https_post_from_trusted_vercel_origin_passes_csrf_validation(self):
        client = Client(enforce_csrf_checks=True)
        login_url = reverse('chat:login')
        response = client.get(
            login_url,
            secure=True,
            HTTP_HOST='preview.farmaluz.example',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Referrer-Policy'], 'same-origin')
        self.assertTrue(client.cookies['csrftoken']['secure'])
        token = client.cookies['csrftoken'].value
        response = client.post(
            login_url,
            {'csrfmiddlewaretoken': token},
            secure=True,
            HTTP_HOST='preview.farmaluz.example',
            HTTP_ORIGIN='https://asistente-botchat.vercel.app',
        )

        self.assertEqual(response.status_code, 400)
        self.assertNotEqual(response.status_code, 403)

    @override_settings(
        ALLOWED_HOSTS=['preview.farmaluz.example'],
        CSRF_TRUSTED_ORIGINS=['https://asistente-botchat.vercel.app'],
        SECURE_SSL_REDIRECT=False,
        CSRF_COOKIE_SECURE=True,
        SESSION_COOKIE_SECURE=True,
        SECURE_REFERRER_POLICY='same-origin',
    )
    def test_https_post_without_origin_uses_same_origin_referer(self):
        client = Client(enforce_csrf_checks=True)
        login_url = reverse('chat:login')
        origin = 'https://preview.farmaluz.example'
        client.get(login_url, secure=True, HTTP_HOST='preview.farmaluz.example')
        token = client.cookies['csrftoken'].value

        response = client.post(
            login_url,
            {'csrfmiddlewaretoken': token},
            secure=True,
            HTTP_HOST='preview.farmaluz.example',
            HTTP_REFERER=f'{origin}{login_url}',
        )

        self.assertEqual(response.status_code, 400)
        self.assertNotEqual(response.status_code, 403)

    @override_settings(
        ALLOWED_HOSTS=['preview.farmaluz.example'],
        CSRF_TRUSTED_ORIGINS=['https://asistente-botchat.vercel.app'],
        SECURE_SSL_REDIRECT=False,
        CSRF_COOKIE_SECURE=True,
        SESSION_COOKIE_SECURE=True,
        SECURE_REFERRER_POLICY='same-origin',
    )
    def test_null_origin_remains_rejected_even_with_a_valid_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        login_url = reverse('chat:login')
        client.get(login_url, secure=True, HTTP_HOST='preview.farmaluz.example')
        token = client.cookies['csrftoken'].value

        response = client.post(
            login_url,
            {'csrfmiddlewaretoken': token},
            secure=True,
            HTTP_HOST='preview.farmaluz.example',
            HTTP_ORIGIN='null',
        )

        self.assertEqual(response.status_code, 403)

    def test_login_script_keeps_form_submission_native(self):
        script_path = Path(__file__).resolve().parent / 'static' / 'chat' / 'js' / 'login.js'

        self.assertNotIn(
            'HTMLFormElement.prototype.submit.call(form)',
            script_path.read_text(encoding='utf-8'),
        )

    def test_auth_forms_render_captcha_under_csp(self):
        for url in (
            reverse('chat:login'),
            reverse('chat:registro'),
            reverse('chat:password_reset'),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'captcha')
                policy = response.headers['Content-Security-Policy']
                self.assertIn("script-src 'self'", policy)
                self.assertIn('https://fonts.googleapis.com', policy)
                self.assertIn('https://cdnjs.cloudflare.com', policy)
                self.assertNotRegex(response.content.decode(), r'\sstyle\s*=')
                self.assertNotRegex(response.content.decode(), r'<script(?![^>]*\bsrc=)[^>]*>')

    def test_registration_links_terms_in_a_new_tab(self):
        response = self.client.get(reverse('chat:registro'))
        content = response.content.decode()
        checkbox_position = content.index('name="accept_terms"')
        submit_position = content.index('Guardar registro')

        self.assertIn('target="_blank"', content[checkbox_position:submit_position])
        self.assertLess(checkbox_position, submit_position)
        self.assertEqual(self.client.get(reverse('chat:terminos')).status_code, 200)

    def test_registration_errors_are_rendered_without_raw_field_names(self):
        response = self.client.post(reverse('chat:registro'), {})
        content = response.content.decode()

        self.assertEqual(response.status_code, 400)
        summary = re.search(
            r'<div class="error-box form-error-summary" role="alert">(.*?)</div>',
            content,
            re.DOTALL,
        )
        self.assertIsNotNone(summary)
        self.assertNotIn('<ul', summary.group(1))
        self.assertNotIn('<li>', summary.group(1))
        self.assertNotIn('correo', summary.group(1))

    def test_password_reset_rejects_submission_without_captcha(self):
        response = self.client.post(reverse('chat:password_reset'), {
            'correo': 'ana@correo.com',
        })

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'captcha', status_code=400)


class ChatBlockTests(TestCase):
    def test_chat_rate_limit_is_enforced_per_client_and_window(self):
        cliente = Clientes.objects.create(cedula='99999999')
        session = self.client.session
        session['user_type'] = 'client'
        session['cliente_id'] = cliente.cliente_id
        session.save()

        with patch('chat.views.CHAT_RATE_LIMIT_COUNT', 1):
            first_response = self.client.post(
                reverse('chat:enviar_mensaje'),
                data=json.dumps({'mensaje': 'hola'}),
                content_type='application/json',
            )
            limited_response = self.client.post(
                reverse('chat:enviar_mensaje'),
                data=json.dumps({'mensaje': 'hola'}),
                content_type='application/json',
            )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(limited_response.status_code, 429)

    def test_chat_message_limit_is_2000_characters(self):
        cliente = Clientes.objects.create(cedula='99999999')
        session = self.client.session
        session['user_type'] = 'client'
        session['cliente_id'] = cliente.cliente_id
        session.save()

        response = self.client.post(
            reverse('chat:enviar_mensaje'),
            data=json.dumps({'mensaje': 'a' * 2001}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(ChatMessage.objects.count(), 0)

    def test_chat_endpoints_reject_posts_without_csrf(self):
        client = Client(enforce_csrf_checks=True)
        cliente = Clientes.objects.create(cedula='99999999')
        session = client.session
        session['user_type'] = 'client'
        session['cliente_id'] = cliente.cliente_id
        session.save()
        send_response = client.post(
            reverse('chat:enviar_mensaje'),
            data=json.dumps({'mensaje': 'hola'}),
            content_type='application/json',
        )
        self.assertEqual(send_response.status_code, 403)
        toggle_response = client.post(
            reverse('chat:toggle_bloqueo_cliente', args=[cliente.cliente_id]),
        )
        self.assertEqual(toggle_response.status_code, 403)

        client = Client(enforce_csrf_checks=True)
        admin = Clientes.objects.create(
            cedula='99999998',
            role=Clientes.Role.SUPERADMIN,
        )
        session = client.session
        session['user_type'] = 'admin'
        session['cliente_id'] = admin.cliente_id
        session.save()
        hide_response = client.post(
            reverse('chat:borrar_conversacion'),
            data=json.dumps({'conversation_key': 'conversation-1'}),
            content_type='application/json',
        )
        self.assertEqual(hide_response.status_code, 403)

    def test_public_chatbot_api_requires_authenticated_client(self):
        response = self.client.post(
            reverse('chatbot_api'),
            data=json.dumps({'message': 'hola'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 401)

    def test_blocked_client_cannot_send_messages(self):
        cliente = Clientes.objects.create(
            cedula='99999999',
            nombre='Luis',
            apellido='Márquez',
            fecha_nacimiento=date(1990, 1, 1),
            n_telefono='04121234567',
            bloqueado=True,
        )

        session = self.client.session
        session['user_type'] = 'client'
        session['cliente_id'] = cliente.cliente_id
        session.save()

        response = self.client.post(
            reverse('chat:enviar_mensaje'),
            data=json.dumps({'mensaje': 'hola'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(json.loads(response.content)['blocked'])
