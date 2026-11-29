function bubbleClassFor(message) {
    return message.bubble_class || (message.sender === 'bot' ? 'superadmin' : 'client');
}

function setupConfirmDialog() {
    const overlay = document.getElementById('confirmOverlay');
    if (!overlay) {
        return null;
    }

    const title = overlay.querySelector('#confirmTitle');
    const message = overlay.querySelector('#confirmMessage');
    const cancelButton = overlay.querySelector('[data-confirm-cancel]');
    const acceptButton = overlay.querySelector('[data-confirm-accept]');
    let activeResolver = null;

    const closeDialog = (result) => {
        overlay.hidden = true;
        overlay.setAttribute('aria-hidden', 'true');
        document.body.classList.remove('confirm-open');
        if (activeResolver) {
            activeResolver(result);
            activeResolver = null;
        }
    };

    cancelButton.addEventListener('click', () => closeDialog(false));
    acceptButton.addEventListener('click', () => closeDialog(true));
    overlay.addEventListener('click', (event) => {
        if (event.target === overlay) {
            closeDialog(false);
        }
    });

    document.addEventListener('keydown', (event) => {
        if (!overlay.hidden && event.key === 'Escape') {
            closeDialog(false);
        }
    });

    return ({ titleText, messageText, acceptText }) => {
        title.textContent = titleText;
        message.textContent = messageText;
        acceptButton.textContent = acceptText;
        overlay.hidden = false;
        overlay.setAttribute('aria-hidden', 'false');
        document.body.classList.add('confirm-open');

        return new Promise((resolve) => {
            activeResolver = resolve;
        });
    };
}

function setupManualsDialog() {
    const overlay = document.getElementById('manualsOverlay');
    const openButton = document.querySelector('[data-manuals-open]');
    const closeButton = overlay?.querySelector('[data-manuals-close]');
    const firstManualLink = overlay?.querySelector('a');
    if (!overlay || !openButton || !closeButton) {
        return;
    }

    const closeDialog = () => {
        overlay.hidden = true;
        overlay.setAttribute('aria-hidden', 'true');
        document.body.classList.remove('confirm-open');
        openButton.focus();
    };

    openButton.addEventListener('click', () => {
        overlay.hidden = false;
        overlay.setAttribute('aria-hidden', 'false');
        document.body.classList.add('confirm-open');
        firstManualLink?.focus();
    });
    closeButton.addEventListener('click', closeDialog);
    overlay.addEventListener('click', (event) => {
        if (event.target === overlay) {
            closeDialog();
        }
    });
    document.addEventListener('keydown', (event) => {
        if (!overlay.hidden && event.key === 'Escape') {
            closeDialog();
        }
    });
}

// ============================================
// MODAL DE ÉXITO - RESPONSIVE Y ESTILIZADO
// ============================================
function showSuccessModal(message, callback) {
    const overlay = document.getElementById('successOverlay');
    if (!overlay) {
        alert(message);
        if (callback) callback();
        return;
    }

    const title = overlay.querySelector('#successTitle');
    const messageElement = overlay.querySelector('#successMessage');
    const closeButton = overlay.querySelector('[data-success-close]');

    title.textContent = '¡Éxito!';
    messageElement.textContent = message;

    overlay.hidden = false;
    overlay.setAttribute('aria-hidden', 'false');
    document.body.classList.add('success-open');

    const closeModal = () => {
        overlay.hidden = true;
        overlay.setAttribute('aria-hidden', 'true');
        document.body.classList.remove('success-open');
        if (callback) callback();
    };

    const newCloseButton = closeButton.cloneNode(true);
    closeButton.parentNode.replaceChild(newCloseButton, closeButton);

    newCloseButton.addEventListener('click', closeModal);
    overlay.addEventListener('click', (event) => {
        if (event.target === overlay) {
            closeModal();
        }
    });

    document.addEventListener('keydown', function handler(event) {
        if (!overlay.hidden && event.key === 'Escape') {
            closeModal();
            document.removeEventListener('keydown', handler);
        }
    });
}

// Función para obtener el CSRF token
function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

// ============================================
// MENÚ LATERAL PARA MÓVILES - SUPERADMIN
// ============================================
function initSidebar() {
    const sidebar = document.querySelector('.sidebar');
    const toggleBtn = document.getElementById('sidebarToggleBtn');
    const overlay = document.getElementById('sidebarOverlay');
    const contentPanel = document.querySelector('.content-panel');

    function openSidebar() {
        if (sidebar) {
            sidebar.classList.add('open');
            if (overlay) overlay.classList.add('active');
            document.body.classList.add('sidebar-open');
            if (toggleBtn) {
                const icon = document.createElement('i');
                icon.className = 'fa-solid fa-xmark';
                toggleBtn.replaceChildren(icon);
                toggleBtn.setAttribute('aria-label', 'Cerrar lista de chats');
            }
            if (contentPanel) {
                contentPanel.classList.add('shifted');
            }
        }
    }

    function closeSidebar() {
        if (sidebar) {
            sidebar.classList.remove('open');
            if (overlay) overlay.classList.remove('active');
            document.body.classList.remove('sidebar-open');
            if (toggleBtn) {
                const icon = document.createElement('i');
                icon.className = 'fa-solid fa-bars';
                toggleBtn.replaceChildren(icon);
                toggleBtn.setAttribute('aria-label', 'Abrir lista de chats');
            }
            if (contentPanel) {
                contentPanel.classList.remove('shifted');
            }
        }
    }

    if (toggleBtn) {
        toggleBtn.addEventListener('click', function(e) {
            e.stopPropagation();
            const isOpen = sidebar && sidebar.classList.contains('open');
            if (isOpen) {
                closeSidebar();
            } else {
                openSidebar();
            }
        });
    }

    if (overlay) {
        overlay.addEventListener('click', closeSidebar);
    }

    document.addEventListener('click', function(e) {
        const conversationItem = e.target.closest('.conversation-item');
        if (conversationItem && window.innerWidth <= 480) {
            setTimeout(closeSidebar, 300);
        }
    });

    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape' && sidebar && sidebar.classList.contains('open')) {
            closeSidebar();
        }
    });

    window.addEventListener('resize', function() {
        if (window.innerWidth > 480 && sidebar && sidebar.classList.contains('open')) {
            closeSidebar();
        }
    });
}

document.addEventListener('DOMContentLoaded', () => {
    const conversationsData = document.getElementById('conversations-data');
    const conversations = conversationsData ? JSON.parse(conversationsData.textContent) : [];

    const conversationList = document.getElementById('conversationList');
    const threadMessages = document.getElementById('threadMessages');
    const emptyState = document.getElementById('emptyState');
    const chatThread = document.getElementById('chatThread');
    const title = document.getElementById('activeConversationTitle');
    const threadMeta = document.querySelector('.thread-meta');
    const subtitle = document.getElementById('activeConversationSubtitle');
    const clientName = document.getElementById('threadClientName');
    const clientCedula = document.getElementById('threadClientCedula');
    const scrollButton = document.getElementById('scrollToBottomBtn');
    const confirmDialog = setupConfirmDialog();

    setupManualsDialog();

    // Inicializar menú lateral
    initSidebar();

function scrollThreadToBottom(smooth = true) {
        if (!threadMessages) {
            return;
        }

        threadMessages.scrollTo({
            top: threadMessages.scrollHeight,
            behavior: smooth ? 'smooth' : 'auto',
        });
    }

    function renderMessages(conversation, preserveScrollPosition = false) {
        const previousHeight = threadMessages.scrollHeight;
        const previousTop = threadMessages.scrollTop;
        threadMessages.replaceChildren();

        conversation.messages.forEach((message) => {
            const bubble = document.createElement('article');
            bubble.className = `message ${bubbleClassFor(message)}`;
            if (message.id !== null && message.id !== undefined) {
                bubble.dataset.messageId = String(message.id);
            }

            const labelText = (bubbleClassFor(message) === 'client') ? 'Cliente' : (message.sender_label || '');

            const label = document.createElement('div');
            label.className = 'message-label';
            label.textContent = labelText;
            const text = document.createElement('div');
            text.className = 'message-text';
            text.textContent = message.text;
            const time = document.createElement('span');
            time.className = 'msg-time';
            time.textContent = message.time || '';
            bubble.append(label, text, time);

            threadMessages.appendChild(bubble);
        });

        threadMessages.scrollTop = preserveScrollPosition
            ? previousTop + threadMessages.scrollHeight - previousHeight
            : threadMessages.scrollHeight;
    }

    let activeConversationKey = null;
    let loadingOlderMessages = false;

    async function setActiveConversation(conversationKey) {
        const conversation = conversations.find((item) => item.conversation_key === conversationKey);
        if (!conversation) {
            return;
        }

        activeConversationKey = conversationKey;
        title.dataset.conversationKey = conversationKey;
        document.querySelectorAll('.conversation-item').forEach((item) => {
            item.classList.toggle('active', item.dataset.conversationKey === conversationKey);
        });

        title.textContent = conversation.client_name;
        subtitle.textContent = `Último movimiento a las ${conversation.last_time}.`;
        clientName.textContent = conversation.client_name;
        clientCedula.textContent = conversation.cedula;

        const patologiaElement = document.getElementById('threadClientPatologia');
        if (patologiaElement) {
            const patologiaMap = {
                'hipertension': 'Hipertensión',
                'diabetes': 'Diabetes',
                'oftalmologico': 'Oftalmológico',
                'pediatrico': 'Pediátrico',
                'ginecologico': 'Ginecológico',
                'otro': 'Otros'
            };
            patologiaElement.textContent = patologiaMap[conversation.patologia] || conversation.patologia || '-';
        }

        if (threadMeta) {
            const bloqueoBadge = document.getElementById('block-status-badge');
            if (bloqueoBadge) {
                bloqueoBadge.remove();
            }
            const badge = document.createElement('span');
            badge.id = 'block-status-badge';
            badge.className = conversation.bloqueado ? 'status-badge blocked' : 'status-badge active';
            badge.textContent = conversation.bloqueado ? 'Bloqueado' : 'Activo';
            threadMeta.appendChild(badge);
        }

        emptyState.hidden = true;
        chatThread.hidden = false;
        if (!conversation.messages_loaded) {
            if (conversation.messages_loading) {
                return;
            }
            threadMessages.replaceChildren();
            conversation.messages_loading = true;
            try {
                const historyUrl = threadMessages.dataset.historyUrl;
                const query = new URLSearchParams({ conversation_key: conversationKey });
                const response = await fetch(`${historyUrl}?${query.toString()}`, {
                    credentials: 'same-origin',
                });
                if (!response.ok) {
                    throw new Error('No se pudo cargar el historial de la conversación.');
                }
                const data = await response.json();
                conversation.messages = data.messages;
                conversation.has_more = Boolean(data.has_more);
                conversation.messages_loaded = true;
            } catch (error) {
                console.error('Error al cargar la conversación:', error);
            } finally {
                conversation.messages_loading = false;
            }
            if (activeConversationKey !== conversationKey || !conversation.messages_loaded) {
                return;
            }
        }

        renderMessages(conversation);
        scrollThreadToBottom(false);
        if (conversation.has_more && threadMessages.scrollHeight <= threadMessages.clientHeight) {
            loadOlderThreadMessages();
        }
    }

    async function loadOlderThreadMessages() {
        const conversation = conversations.find((item) => item.conversation_key === activeConversationKey);
        const firstMessage = threadMessages.querySelector('.message[data-message-id]');
        const beforeId = firstMessage?.dataset.messageId;
        const historyUrl = threadMessages.dataset.historyUrl;
        if (!conversation || !conversation.has_more || loadingOlderMessages || !beforeId || !historyUrl) {
            return;
        }

        loadingOlderMessages = true;
        try {
            const query = new URLSearchParams({
                conversation_key: conversation.conversation_key,
                before_id: beforeId,
            });
            const response = await fetch(`${historyUrl}?${query.toString()}`, {
                credentials: 'same-origin',
            });
            if (!response.ok) {
                throw new Error('No se pudo cargar el historial anterior.');
            }
            const data = await response.json();
            if (activeConversationKey !== conversation.conversation_key) {
                return;
            }
            conversation.messages = data.messages.concat(conversation.messages);
            conversation.has_more = Boolean(data.has_more);
            renderMessages(conversation, true);
        } catch (error) {
            console.error('Error al cargar mensajes anteriores:', error);
        } finally {
            loadingOlderMessages = false;
        }
    }

const logoutLink = document.querySelector('.js-logout-link');
if (logoutLink) {
    logoutLink.addEventListener('click', (event) => {
        if (!confirmDialog) {
            return;
        }

        event.preventDefault();
        confirmDialog({
            titleText: 'Cerrar sesión',
            messageText: '¿Seguro que deseas cerrar sesión?',
            acceptText: 'Cerrar sesión',
        }).then((confirmed) => {
            if (confirmed) {
                logoutLink.closest('form')?.submit();
            }
        });
    });
}

const passwordOverlay = document.getElementById('passwordChangeOverlay');
if (passwordOverlay && !passwordOverlay.hidden) {
    document.body.classList.add('confirm-open');
}
document.querySelector('[data-password-open]')?.addEventListener('click', () => {
    passwordOverlay.hidden = false;
    passwordOverlay.setAttribute('aria-hidden', 'false');
    document.body.classList.add('confirm-open');
});
document.querySelectorAll('[data-password-close]').forEach((button) => {
    button.addEventListener('click', () => {
        passwordOverlay.hidden = true;
        passwordOverlay.setAttribute('aria-hidden', 'true');
        document.body.classList.remove('confirm-open');
    });
});

if (!conversations.length) {
    conversationList.replaceChildren();
    emptyState.hidden = false;
    chatThread.hidden = true;
    return;
}

    // ============================================
    // RENDERIZAR CONVERSACIONES CON BOTÓN BORRAR
    // ============================================
    const conversationFragment = document.createDocumentFragment();
    conversations.forEach((conversation, index) => {
        const clientId = conversation.cliente_id || 0;
        const wrapper = document.createElement('div');
        wrapper.className = 'conversation-item-wrap';

        const button = document.createElement('button');
        button.type = 'button';
        button.className = `conversation-item${index === 0 ? ' active' : ''}`;
        button.dataset.conversationKey = conversation.conversation_key;

        const avatar = document.createElement('div');
        avatar.className = 'avatar';
        avatar.textContent = conversation.avatar || conversation.initials || 'CL';
        const details = document.createElement('div');
        const titleLine = document.createElement('div');
        titleLine.className = 'conversation-title';
        const name = document.createElement('h3');
        name.textContent = conversation.client_name || '';
        const time = document.createElement('span');
        time.className = 'conversation-time';
        time.textContent = conversation.last_time || '';
        titleLine.append(name, time);
        const preview = document.createElement('p');
        preview.className = 'conversation-preview';
        preview.textContent = conversation.last_message || '';
        details.append(titleLine, preview);
        button.append(avatar, details);

        const actions = document.createElement('div');
        actions.className = 'conversation-actions';
        const blockLink = document.createElement('button');
        blockLink.type = 'button';
        blockLink.className = `block-toggle ${conversation.bloqueado ? 'blocked' : 'active'} js-block-toggle`;
        blockLink.dataset.blockUrl = `/chat/bloquear/${encodeURIComponent(clientId)}/`;
        blockLink.dataset.clientId = String(clientId);
        blockLink.setAttribute('aria-label', conversation.bloqueado ? 'Desbloquear usuario' : 'Bloquear usuario');
        const blockIcon = document.createElement('i');
        blockIcon.className = `fa-solid ${conversation.bloqueado ? 'fa-unlock' : 'fa-lock'}`;
        blockLink.appendChild(blockIcon);

        const deleteLink = document.createElement('a');
        deleteLink.className = 'block-toggle delete-chat js-delete-chat';
        deleteLink.href = '#';
        deleteLink.dataset.conversationKey = conversation.conversation_key;
        deleteLink.dataset.clientId = String(clientId);
        deleteLink.setAttribute('aria-label', 'Borrar conversación');
        const deleteIcon = document.createElement('i');
        deleteIcon.className = 'fa-solid fa-trash-can';
        deleteLink.appendChild(deleteIcon);
        actions.append(blockLink, deleteLink);
        wrapper.append(button, actions);
        conversationFragment.appendChild(wrapper);
    });
    conversationList.replaceChildren(conversationFragment);

    // ============================================
    // EVENTO PARA BLOQUEAR/DESBLOQUEAR (CON VALIDACIÓN)
    // ============================================
    conversationList.querySelectorAll('.js-block-toggle').forEach((item) => {
        item.addEventListener('click', (event) => {
            // 👇 VALIDAR QUE EL CLIENTE_ID EXISTA
            const clientId = item.dataset.clientId;
            if (!clientId || clientId === '0' || clientId === '') {
                event.preventDefault();
                alert('❌ Error: No se puede bloquear este usuario (ID no válido).');
                return;
            }

            if (!confirmDialog) {
                return;
            }

            event.preventDefault();
            const isBlocked = item.classList.contains('blocked');
            confirmDialog({
                titleText: isBlocked ? 'Desbloquear usuario' : 'Bloquear usuario',
                messageText: isBlocked ? '¿Seguro que deseas desbloquear este usuario?' : '¿Seguro que deseas bloquear este usuario?',
                acceptText: isBlocked ? 'Desbloquear' : 'Bloquear',
            }).then((confirmed) => {
                if (confirmed) {
                    fetch(item.dataset.blockUrl, {
                        method: 'POST',
                        headers: {
                            'X-CSRFToken': getCookie('csrftoken'),
                        },
                        credentials: 'same-origin',
                    })
                    .then(async (response) => {
                        const data = await response.json();
                        if (!response.ok || !data.success) {
                            throw new Error('No fue posible actualizar el usuario.');
                        }
                        window.location.reload();
                    })
                    .catch(() => {
                        alert('No fue posible actualizar el estado del usuario.');
                    });
                }
            });
        });
    });

    // ============================================
    // EVENTO PARA BORRAR CHAT (CON MODAL DE ÉXITO)
    // ============================================
    conversationList.querySelectorAll('.js-delete-chat').forEach((item) => {
        item.addEventListener('click', (event) => {
            if (!confirmDialog) {
                return;
            }

            event.preventDefault();
            const conversationKey = item.dataset.conversationKey;
            const clientId = item.dataset.clientId;

            confirmDialog({
                titleText: 'Borrar conversación',
                messageText: '¿Seguro que deseas borrar esta conversación? El usuario regular seguirá viendo sus mensajes.',
                acceptText: 'Borrar',
            }).then((confirmed) => {
                if (confirmed) {
                    fetch('/chat/borrar-conversacion/', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-CSRFToken': getCookie('csrftoken')
                        },
                        credentials: 'same-origin',
                        body: JSON.stringify({
                            conversation_key: conversationKey,
                            cliente_id: clientId
                        })
                    })
                    .then(response => response.json())
                    .then(data => {
                        if (data.success) {
                            showSuccessModal('Se ha borrado el chat exitosamente', () => {
                                window.location.reload();
                            });
                        } else {
                            alert('❌ Error al borrar el chat: ' + data.error);
                        }
                    })
                    .catch(error => {
                        console.error('Error:', error);
                        alert('❌ Error al borrar el chat');
                    });
                }
            });
        });
    });

    // ============================================
    // SCROLL BOTTOM
    // ============================================
    if (scrollButton) {
        scrollButton.addEventListener('click', () => scrollThreadToBottom());
    }

    if (threadMessages) {
        threadMessages.addEventListener('scroll', () => {
            if (scrollButton) {
                const distanceFromBottom = threadMessages.scrollHeight - threadMessages.scrollTop - threadMessages.clientHeight;
                scrollButton.dataset.atBottom = distanceFromBottom < 120 ? 'true' : 'false';
            }
            if (threadMessages.scrollTop <= 20) {
                loadOlderThreadMessages();
            }
        });
    }

    // ============================================
    // SELECCIONAR CONVERSACIÓN
    // ============================================
    conversationList.querySelectorAll('.conversation-item').forEach((item) => {
        item.addEventListener('click', () => setActiveConversation(item.dataset.conversationKey));
    });

    setActiveConversation(conversations[0].conversation_key);
});