import ipaddress

from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.db import transaction

from .models import BitacoraSuperadmin, ChatsOcultos, ChatMessage, Clientes


INACTIVITY_WARNING_SECONDS = 8 * 60
INACTIVITY_GRACE_SECONDS = 30
LAST_ACTIVITY_SESSION_KEY = 'last_activity'
SESSION_RENEWAL_PATH = '/chat/sesion/renovar/'


class CustomSessionTimeoutMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        session = request.session
        user_type = session.get('user_type')
        if user_type in {'client', 'admin'}:
            cliente = Clientes.objects.filter(cliente_id=session.get('cliente_id')).first()
            expected_role = (
                Clientes.Role.SUPERADMIN if user_type == 'admin'
                else Clientes.Role.CLIENT
            )
            if (
                cliente is None
                or cliente.role != expected_role
                or (user_type == 'admin' and cliente.bloqueado)
            ):
                session.flush()
                return redirect(reverse('chat:login'))
            if user_type == 'client':
                session.pop('cliente_cedula', None)
                session.pop('cliente_summary', None)
                conversation_key = f'cliente-{cliente.cliente_id}'
                if session.get('conversation_key') != conversation_key:
                    with transaction.atomic():
                        old_keys = list(
                            ChatMessage.objects.filter(cliente=cliente)
                            .exclude(conversation_key=conversation_key)
                            .values_list('conversation_key', flat=True)
                            .distinct()
                        )
                        ChatMessage.objects.filter(cliente=cliente).update(
                            conversation_key=conversation_key,
                        )
                        for old_key in old_keys:
                            for hidden_chat in ChatsOcultos.objects.filter(
                                conversation_key=old_key,
                            ):
                                if ChatsOcultos.objects.filter(
                                    superadmin_cedula=hidden_chat.superadmin_cedula,
                                    conversation_key=conversation_key,
                                ).exists():
                                    hidden_chat.delete()
                                else:
                                    hidden_chat.conversation_key = conversation_key
                                    hidden_chat.save(update_fields=['conversation_key'])
                    session['conversation_key'] = conversation_key

            now = timezone.now().timestamp()
            last_activity = session.get(LAST_ACTIVITY_SESSION_KEY, now)
            elapsed = max(0, now - last_activity)

            if elapsed >= INACTIVITY_WARNING_SECONDS + INACTIVITY_GRACE_SECONDS:
                if user_type == 'admin':
                    try:
                        remote_ip = str(ipaddress.ip_address(request.META.get('REMOTE_ADDR', '')))
                    except ValueError:
                        remote_ip = None
                    BitacoraSuperadmin.objects.create(
                        superadmin_cedula=cliente.cedula,
                        action_type=BitacoraSuperadmin.Action.LOGOUT,
                        detail='Cierre de sesión del superadministrador por inactividad.',
                        ip_address=remote_ip,
                    )
                session.flush()
                return redirect(f"{reverse('chat:login')}?expired=1")

            if elapsed < INACTIVITY_WARNING_SECONDS or request.path == SESSION_RENEWAL_PATH:
                session[LAST_ACTIVITY_SESSION_KEY] = now

        return self.get_response(request)
