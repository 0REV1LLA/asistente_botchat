function formatMessageTime(date = new Date()) {
    const hours = date.getHours();
    const hour12 = hours % 12 || 12;
    const minutes = String(date.getMinutes()).padStart(2, '0');
    return `${String(hour12).padStart(2, '0')}:${minutes} ${hours >= 12 ? 'PM' : 'AM'}`;
}

function createMessageElement(text, sender, time = '', id = null) {
    const div = document.createElement('div');
    div.className = `message ${sender}`;
    if (id !== null) {
        div.dataset.messageId = String(id);
    }
    const textElement = document.createElement('div');
    textElement.className = 'text';
    textElement.textContent = text;
    div.appendChild(textElement);
    if (time) {
        const timeElement = document.createElement('span');
        timeElement.className = 'msg-time';
        timeElement.textContent = time;
        div.appendChild(timeElement);
    }
    return div;
}

function renderMessage(text, sender, time = formatMessageTime(), id = null) {
    const messages = document.getElementById('messages');
    const messageElement = createMessageElement(text, sender, time, id);
    messages.appendChild(messageElement);
    messages.scrollTop = messages.scrollHeight;
    updateScrollButton();
    return messageElement;
}

let hasOlderHistory = false;
let loadingOlderHistory = false;

function loadHistory() {
    const historyElement = document.getElementById('chat-history-data');
    const messages = document.getElementById('messages');
    messages.replaceChildren();

    if (!historyElement) {
        return;
    }

    hasOlderHistory = messages.dataset.hasMore === 'true';
    const history = JSON.parse(historyElement.textContent || '[]');
    history.forEach((message) => {
        renderMessage(message.text, message.sender === 'client' ? 'user' : 'bot', message.time || '', message.id);
    });
    scrollToBottom(false);
    if (hasOlderHistory && messages.scrollHeight <= messages.clientHeight) {
        loadOlderHistory();
    }
}

async function loadOlderHistory() {
    const messages = document.getElementById('messages');
    const firstMessage = messages?.querySelector('.message[data-message-id]');
    const beforeId = firstMessage?.dataset.messageId;
    const historyUrl = messages?.dataset.historyUrl;
    if (!hasOlderHistory || loadingOlderHistory || !beforeId || !historyUrl) {
        return;
    }

    loadingOlderHistory = true;
    try {
        const response = await fetch(`${historyUrl}?before_id=${encodeURIComponent(beforeId)}`, {
            credentials: 'same-origin',
        });
        if (!response.ok) {
            throw new Error('No se pudo cargar el historial anterior.');
        }
        const data = await response.json();
        const previousHeight = messages.scrollHeight;
        const fragment = document.createDocumentFragment();
        data.messages.forEach((message) => {
            fragment.appendChild(createMessageElement(
                message.text,
                message.sender === 'client' ? 'user' : 'bot',
                message.time || '',
                message.id,
            ));
        });
        messages.insertBefore(fragment, messages.firstChild);
        messages.scrollTop += messages.scrollHeight - previousHeight;
        hasOlderHistory = Boolean(data.has_more);
        updateScrollButton();
    } catch (error) {
        console.error('Error al cargar mensajes anteriores:', error);
    } finally {
        loadingOlderHistory = false;
    }
}

function scrollToBottom(smooth = true) {
    const messages = document.getElementById('messages');
    if (!messages) {
        return;
    }

    messages.scrollTo({
        top: messages.scrollHeight,
        behavior: smooth ? 'smooth' : 'auto',
    });
    updateScrollButton();
}

function updateScrollButton() {
    const messages = document.getElementById('messages');
    const button = document.getElementById('scrollToBottomBtn');
    if (!messages || !button) {
        return;
    }

    const distanceFromBottom = messages.scrollHeight - messages.scrollTop - messages.clientHeight;
    button.dataset.atBottom = distanceFromBottom < 120 ? 'true' : 'false';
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

async function sendMessage() {
    const input = document.getElementById('messageInput');
    if (!input || input.disabled) {
        return;
    }
    const message = input.value.trim();
    if (!message) return;

    const clientMessage = renderMessage(message, 'user');
    input.value = '';
    scrollToBottom();

    const typingDiv = document.createElement('div');
    typingDiv.className = 'typing';
    for (let index = 0; index < 3; index += 1) {
        typingDiv.appendChild(document.createElement('span'));
    }
    const messagesDiv = document.getElementById('messages');
    messagesDiv.appendChild(typingDiv);
    messagesDiv.scrollTop = messagesDiv.scrollHeight;
    updateScrollButton();

    try {
        const response = await fetch('/chat/enviar/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken')
            },
            credentials: 'same-origin',
            body: JSON.stringify({ mensaje: message })
        });

        const data = await response.json();
        typingDiv.remove();

        if (data.success) {
            const clientTime = clientMessage.querySelector('.msg-time');
            if (clientTime && data.client_time) {
                clientTime.textContent = data.client_time;
            }
            renderMessage(data.respuesta, 'bot', data.response_time || formatMessageTime());
        } else if (data.blocked) {
            renderMessage('Usuario bloqueado', 'bot');
        } else {
            renderMessage('Error: ' + (data.error || 'Error desconocido'), 'bot');
        }
    } catch (error) {
        typingDiv.remove();
        console.error('Error:', error);
        renderMessage('No fue posible conectar con el servidor. Inténtalo nuevamente.', 'bot');
    }
}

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

function initChat() {
    loadHistory();
    const input = document.getElementById('messageInput');
    const sendButton = document.getElementById('sendMessageBtn');
    const scrollButton = document.getElementById('scrollToBottomBtn');
    const logoutLink = document.querySelector('.js-logout-link');
    const confirmDialog = setupConfirmDialog();

    // ============================================
    // TOGGLE COMANDOS EN MÓVILES (NUEVO)
    // ============================================
    const toggleBtn = document.getElementById('toggleCommandsBtn');
    const commandPanel = document.querySelector('.command-panel');

    if (toggleBtn && commandPanel) {
        toggleBtn.addEventListener('click', function() {
            const isOpen = commandPanel.classList.toggle('open');
            toggleBtn.setAttribute('aria-expanded', isOpen);
            const icon = document.createElement('i');
            icon.className = isOpen ? 'fa-solid fa-xmark' : 'fa-solid fa-bars';
            toggleBtn.replaceChildren(
                icon,
                document.createTextNode(isOpen ? ' Cerrar comandos' : ' Comandos rápidos'),
            );
        });
    }

    if (input) {
        input.addEventListener('keypress', function (e) {
            if (e.key === 'Enter') sendMessage();
        });
    }
    sendButton?.addEventListener('click', sendMessage);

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

    if (scrollButton) {
        scrollButton.addEventListener('click', () => scrollToBottom());
    }

    const messages = document.getElementById('messages');
    if (messages) {
        messages.addEventListener('scroll', () => {
            updateScrollButton();
            if (messages.scrollTop <= 20) {
                loadOlderHistory();
            }
        });
        updateScrollButton();
    }

    window.addEventListener('scroll', updateScrollButton, { passive: true });
    window.addEventListener('resize', updateScrollButton);
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initChat);
} else {
    initChat();
}