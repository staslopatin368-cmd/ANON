const tg = window.Telegram?.WebApp;

const isTelegram = Boolean(tg && tg.initData);

let selectedIncomingProfileId = null;
let selectedIncomingProfileMutual = false;

if (isTelegram) {
    tg.ready();
    tg.expand();

    console.log("Telegram ID:", tg.initDataUnsafe?.user?.id);
}

async function startApp() {
    if (!isTelegram) {
        alert("Открой ANON через Telegram!");
        return;
    }

    try {
        const response = await fetch("/api/auth", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Ошибка авторизации");
        }

        if (result.has_profile) {
            showMainMenu();
        } else {
            document.getElementById("welcome").style.display = "none";
            document.getElementById("registration").style.display = "block";
        }



    } catch (error) {
        console.error("Ошибка авторизации:", error);
        tg.showAlert("Не удалось авторизоваться. Попробуй позже.");
    }
}

function showWelcome() {
    document.getElementById("registration").style.display = "none";
    document.getElementById("welcome").style.display = "block";
}

function showMainMenu() {
    document.getElementById("welcome").style.display = "none";
    document.getElementById("registration").style.display = "none";
    document.getElementById("mainMenu").style.display = "block";
}

document.getElementById("registrationForm").addEventListener("submit", async function(event) {
    event.preventDefault();

    const button = document.querySelector(".register-button");
    button.disabled = true;
    button.textContent = "Создаём анкету...";

    const profile = {
        initData: tg.initData,
        nickname: document.getElementById("nickname").value.trim(),
        age: Number(document.getElementById("age").value),
        gender: document.getElementById("gender").value,
        city: document.getElementById("city").value.trim(),
        interests: document.getElementById("interests").value.trim(),
        bio: document.getElementById("bio").value.trim()
    };

    try {
        const response = await fetch("/api/register", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(profile)
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Ошибка регистрации");
        }

        tg.showAlert("Анкета успешно создана!");
        showMainMenu();

    } catch (error) {
        console.error("Ошибка регистрации:", error);
        tg.showAlert(error.message || "Не удалось создать анкету");
    } finally {
        button.disabled = false;
        button.textContent = "Создать анкету";
    }
});


let availableProfiles = [];


let currentProfileId = null;



async function sendProfileAction(endpoint) {
    if (!currentProfileId) {
        tg.showAlert("Анкета не выбрана");
        return;
    }

    const likeButton = document.getElementById("likeButton");
    const skipButton = document.getElementById("skipButton");

    likeButton.disabled = true;
    skipButton.disabled = true;

    try {
        const response = await fetch(endpoint, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData,
                profile_id: currentProfileId
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Не удалось выполнить действие");
        }

        if (result.mutual) {
            tg.showAlert("💜 У вас взаимная симпатия!");
        }

        await loadProfiles();

    } catch (error) {
        console.error("Ошибка действия:", error);
        tg.showAlert(error.message || "Произошла ошибка");
    } finally {
        likeButton.disabled = false;
        skipButton.disabled = false;
    }
}

async function sendIncomingProfileAction(endpoint) {
    if (!selectedIncomingProfileId) {
        tg.showAlert("Анкета не выбрана");
        return;
    }

    const likeButton = document.getElementById("replyIncomingLikeButton");
    const skipButton = document.getElementById("skipIncomingLikeButton");

    likeButton.disabled = true;
    skipButton.disabled = true;

    try {
        const response = await fetch(endpoint, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData,
                profile_id: selectedIncomingProfileId
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Не удалось выполнить действие");
        }

        if (endpoint === "/api/like") {
            tg.showAlert(
                result.mutual
                    ? "💜 У вас взаимная симпатия!"
                    : "Лайк отправлен!"
            );
        } else {
            tg.showAlert("Анкета пропущена");
        }

        selectedIncomingProfileId = null;

        document.getElementById("incomingProfileScreen").style.display = "none";
        document.getElementById("likesScreen").style.display = "block";

        await loadIncomingLikes();

    } catch (error) {
        console.error("Ошибка действия с входящим лайком:", error);
        tg.showAlert(error.message || "Произошла ошибка");
    } finally {
        likeButton.disabled = false;
        skipButton.disabled = false;
    }
}

async function loadProfiles() {
    const card = document.getElementById("profileCard");
    const empty = document.getElementById("emptyProfiles");

    card.style.display = "none";
    empty.style.display = "none";
    currentProfileId = null;

    try {
        const response = await fetch("/api/browse", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Ошибка загрузки анкет");
        }

        availableProfiles = result.profiles;

        if (availableProfiles.length === 0) {
            empty.style.display = "block";
            return;
        }

        const profile = availableProfiles[0];

        currentProfileId = profile.id;

        document.getElementById("cardNickname").textContent =
            `${profile.nickname}, ${profile.age}`;

        document.getElementById("cardCity").textContent =
            profile.city || "Город не указан";

        document.getElementById("cardInterests").textContent =
            profile.interests || "Не указаны";

        document.getElementById("cardBio").textContent =
            profile.bio || "Пока ничего не рассказал";

        card.style.display = "block";

    } catch (error) {
        console.error("Ошибка загрузки анкет:", error);
        tg.showAlert(error.message || "Не удалось загрузить анкеты");
    }
}

document.getElementById("browseButton").addEventListener("click", async () => {
    document.getElementById("mainMenu").style.display = "none";
    document.getElementById("browseScreen").style.display = "block";

    await loadProfiles();
});

document.getElementById("backToMenu").addEventListener("click", () => {
    document.getElementById("browseScreen").style.display = "none";
    document.getElementById("mainMenu").style.display = "block";
});

document.getElementById("likeButton").addEventListener("click", async () => {
    await sendProfileAction("/api/like");
});

document.getElementById("skipButton").addEventListener("click", async () => {
    await sendProfileAction("/api/skip");
});

async function loadMyProfile() {
    try {
        const response = await fetch("/api/my-profile", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Ошибка загрузки анкеты");
        }

        const profile = result.profile;
        document.getElementById("editNickname").value = profile.nickname || "";
        document.getElementById("editAge").value = profile.age || "";
        document.getElementById("editGender").value = profile.gender || "male";
        document.getElementById("editCity").value = profile.city || "";
        document.getElementById("editInterests").value = profile.interests || "";
        document.getElementById("editBio").value = profile.bio || "";

        document.getElementById("myNickname").textContent =
            profile.nickname;

        document.getElementById("myAge").textContent =
            `Возраст: ${profile.age}`;

        document.getElementById("myGender").textContent =
            `Пол: ${profile.gender === "male" ? "Мужской" : "Женский"}`;

        document.getElementById("myCity").textContent =
            `Город: ${profile.city || "Не указан"}`;

        document.getElementById("myInterests").textContent =
            `Интересы: ${profile.interests || "Не указаны"}`;

        document.getElementById("myBio").textContent =
            `О себе: ${profile.bio || "Не указано"}`;

    } catch (error) {
        console.error("Ошибка загрузки анкеты:", error);
        tg.showAlert(error.message || "Не удалось загрузить анкету");
    }
}

async function loadIncomingLikes() {
    const list = document.getElementById("incomingLikesList");
    const empty = document.getElementById("emptyLikes");

    list.textContent = "Загрузка лайков...";
    empty.style.display = "none";

    try {
        const response = await fetch("/api/incoming-likes", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Ошибка загрузки лайков");
        }

        list.replaceChildren();

        if (!result.likes || result.likes.length === 0) {
            empty.style.display = "block";
            return;
        }

        result.likes.forEach(profile => {
            const card = document.createElement("div");
            card.className = "profile-card";

            const nickname = document.createElement("h3");
            nickname.textContent = `${profile.nickname}, ${profile.age}`;

            const city = document.createElement("p");
            city.textContent = `Город: ${profile.city || "Не указан"}`;

            const viewButton = document.createElement("button");
            viewButton.textContent = "Посмотреть анкету";

            viewButton.addEventListener("click", () => {
                selectedIncomingProfileId = profile.id;
                selectedIncomingProfileMutual = Boolean(profile.mutual);
                const replyButton = document.getElementById("replyIncomingLikeButton");

                replyButton.textContent = selectedIncomingProfileMutual
                ? "Пригласить в чат"
                : "Ответить лайком";

                document.getElementById("incomingProfileNickname").textContent =
                    `${profile.nickname}, ${profile.age}`;

                document.getElementById("incomingProfileCity").textContent =
                    `Город: ${profile.city || "Не указан"}`;

                document.getElementById("incomingProfileInterests").textContent =
                    `Интересы: ${profile.interests || "Не указаны"}`;

                document.getElementById("incomingProfileBio").textContent =
                    `О себе: ${profile.bio || "Не указано"}`;

                document.getElementById("likesScreen").style.display = "none";
                document.getElementById("incomingProfileScreen").style.display = "block";
            });

            card.append(nickname, city, viewButton);
            list.appendChild(card);
        });

    } catch (error) {
        console.error("Ошибка загрузки лайков:", error);
        list.textContent = "Не удалось загрузить лайки.";
        tg.showAlert(error.message || "Ошибка загрузки лайков");
    }
}

document.getElementById("profileButton").addEventListener("click", async () => {
    document.getElementById("mainMenu").style.display = "none";
    document.getElementById("myProfileScreen").style.display = "block";

    await loadMyProfile();
});

document.getElementById("backFromProfile").addEventListener("click", () => {
    document.getElementById("myProfileScreen").style.display = "none";
    document.getElementById("mainMenu").style.display = "block";
});


document.getElementById("likesButton").addEventListener("click", () => {
    document.getElementById("mainMenu").style.display = "none";
    document.getElementById("likesScreen").style.display = "block";

    loadIncomingLikes();
});

document.getElementById("backFromLikes").addEventListener("click", () => {
    document.getElementById("likesScreen").style.display = "none";
    document.getElementById("mainMenu").style.display = "block";
});

document.getElementById("chatsButton").addEventListener("click", () => {
    document.getElementById("mainMenu").style.display = "none";
    document.getElementById("chatsScreen").style.display = "block";
});

document.getElementById("backFromChats").addEventListener("click", () => {
    document.getElementById("chatsScreen").style.display = "none";
    document.getElementById("mainMenu").style.display = "block";
});

document.getElementById("incomingChatRequestsButton").addEventListener("click", async () => {
    document.getElementById("chatsScreen").style.display = "none";
    document.getElementById("incomingChatRequestsScreen").style.display = "block";

    await loadIncomingChatRequests();
});

document.getElementById("backFromChatRequests").addEventListener("click", () => {
    document.getElementById("incomingChatRequestsScreen").style.display = "none";
    document.getElementById("chatsScreen").style.display = "block";
});

document.getElementById("backFromIncomingProfile").addEventListener("click", () => {
    document.getElementById("incomingProfileScreen").style.display = "none";
    document.getElementById("likesScreen").style.display = "block";
});

document.getElementById("replyIncomingLikeButton").addEventListener("click", async () => {
    if (selectedIncomingProfileMutual) {
        await sendChatRequest();
    } else {
        await sendIncomingProfileAction("/api/like");
    }
});

document.getElementById("skipIncomingLikeButton").addEventListener("click", async () => {
    await sendIncomingProfileAction("/api/skip");
});

async function sendChatRequest() {
    if (!selectedIncomingProfileId) {
        tg.showAlert("Анкета не выбрана");
        return;
    }

    const button = document.getElementById("replyIncomingLikeButton");
    button.disabled = true;
    button.textContent = "Отправляем...";

    try {
        const response = await fetch("/api/chat-request", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData,
                recipient_id: selectedIncomingProfileId
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Не удалось отправить приглашение");
        }

        tg.showAlert("Приглашение в чат отправлено!");

        selectedIncomingProfileId = null;
        selectedIncomingProfileMutual = false;

        document.getElementById("incomingProfileScreen").style.display = "none";
        document.getElementById("likesScreen").style.display = "block";

    } catch (error) {
        console.error("Ошибка отправки приглашения:", error);
        tg.showAlert(error.message || "Ошибка отправки приглашения");
    } finally {
        button.disabled = false;
        button.textContent = "Пригласить в чат";
    }
}

document.getElementById("editMyProfileButton").addEventListener("click", () => {
    document.getElementById("myProfileScreen").style.display = "none";
    document.getElementById("editProfileScreen").style.display = "block";
});

document.getElementById("cancelEditProfile").addEventListener("click", () => {
    document.getElementById("editProfileScreen").style.display = "none";
    document.getElementById("myProfileScreen").style.display = "block";
});

document.getElementById("editProfileForm").addEventListener("submit", async (event) => {
    event.preventDefault();

    const button = document.getElementById("saveProfileButton");
    button.disabled = true;
    button.textContent = "Сохраняем...";

    const profile = {
        initData: tg.initData,
        nickname: document.getElementById("editNickname").value.trim(),
        age: Number(document.getElementById("editAge").value),
        gender: document.getElementById("editGender").value,
        city: document.getElementById("editCity").value.trim(),
        interests: document.getElementById("editInterests").value.trim(),
        bio: document.getElementById("editBio").value.trim()
    };

    try {
        const response = await fetch("/api/update-profile", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(profile)
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Ошибка сохранения");
        }

        await loadMyProfile();

        document.getElementById("editProfileScreen").style.display = "none";
        document.getElementById("myProfileScreen").style.display = "block";

        tg.showAlert("Анкета успешно обновлена!");

    } catch (error) {
        console.error("Ошибка обновления:", error);
        tg.showAlert(error.message || "Не удалось сохранить изменения");
    } finally {
        button.disabled = false;
        button.textContent = "Сохранить изменения";
    }
});


async function loadSettings() {
    const button = document.getElementById("toggleNotificationsButton");

    button.disabled = true;
    button.textContent = "Загрузка...";

    try {
        const response = await fetch("/api/settings", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Ошибка загрузки настроек");
        }

        button.dataset.enabled = String(result.notifications);
        button.textContent = result.notifications
            ? "🔔 Уведомления включены"
            : "🔕 Уведомления выключены";

    } catch (error) {
        console.error("Ошибка настроек:", error);
        tg.showAlert(error.message || "Не удалось загрузить настройки");
    } finally {
        button.disabled = false;
    }
}

document.getElementById("settingsButton").addEventListener("click", async () => {
    document.getElementById("mainMenu").style.display = "none";
    document.getElementById("settingsScreen").style.display = "block";

    await loadSettings();
});

document.getElementById("backFromSettings").addEventListener("click", () => {
    document.getElementById("settingsScreen").style.display = "none";
    document.getElementById("mainMenu").style.display = "block";
});

document.getElementById("toggleNotificationsButton").addEventListener("click", async () => {
    const button = document.getElementById("toggleNotificationsButton");
    const currentStatus = button.dataset.enabled === "true";

    button.disabled = true;

    try {
        const response = await fetch("/api/toggle-notifications", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData,
                enabled: !currentStatus
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Ошибка изменения настроек");
        }

        button.dataset.enabled = String(result.notifications);
        button.textContent = result.notifications
            ? "🔔 Уведомления включены"
            : "🔕 Уведомления выключены";

    } catch (error) {
        console.error("Ошибка уведомлений:", error);
        tg.showAlert(error.message || "Не удалось изменить настройки");
    } finally {
        button.disabled = false;
    }
});


const deleteButton = document.getElementById("deleteProfileButton");
const deleteConfirmation = document.getElementById("deleteConfirmation");

deleteButton.addEventListener("click", () => {
    deleteConfirmation.style.display = "block";
    deleteButton.style.display = "none";
});

document.getElementById("cancelDeleteButton").addEventListener("click", () => {
    deleteConfirmation.style.display = "none";
    deleteButton.style.display = "";
});

document.getElementById("confirmDeleteButton").addEventListener("click", async () => {
    const button = document.getElementById("confirmDeleteButton");
    button.disabled = true;
    button.textContent = "Удаляем...";

    try {
        const response = await fetch("/api/delete-profile", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Ошибка удаления");
        }

        document.getElementById("settingsScreen").style.display = "none";
        document.getElementById("myProfileScreen").style.display = "none";
        document.getElementById("editProfileScreen").style.display = "none";
        document.getElementById("mainMenu").style.display = "none";
        document.getElementById("deleteConfirmation").style.display = "none";
        document.getElementById("welcome").style.display = "block";
        document.getElementById("registrationForm").reset();

        tg.showAlert("Анкета успешно удалена!");

    } catch (error) {
        console.error("Ошибка удаления:", error);
        tg.showAlert(error.message || "Не удалось удалить анкету");
    } finally {
        button.disabled = false;
        button.textContent = "Да, удалить";
    }
});

// ==============================
// ЧАТЫ ANON
// ==============================

let activeChatId = null;
let activeChatPartnerId = null;
let chatPollingInterval = null;
let isLoadingMessages = false;

const currentUserId = tg?.initDataUnsafe?.user?.id;

async function loadChats() {
    const list = document.getElementById("chatsList");
    const empty = document.getElementById("emptyChats");

    list.textContent = "Загрузка чатов...";
    empty.style.display = "none";

    try {
        const response = await fetch("/api/chats", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData
            })
        });

        const result = await response.json();

        if (!response.ok || !result.ok) {
            throw new Error(result.error || "Не удалось загрузить чаты");
        }

        list.replaceChildren();

        if (!result.chats || result.chats.length === 0) {
            empty.style.display = "block";
            return;
        }

        result.chats.forEach(chat => {
            const item = document.createElement("div");
            item.className = "chat-item";

            const nickname = document.createElement("h3");
            nickname.textContent = chat.partner_nickname || "Пользователь";

            const lastMessage = document.createElement("p");
            lastMessage.textContent = chat.last_message || "Начните общение";

            item.append(nickname, lastMessage);

            item.addEventListener("click", () => {
                openChat(chat);
            });

            list.appendChild(item);
        });

    } catch (error) {
        console.error("Ошибка загрузки чатов:", error);
        list.textContent = "Не удалось загрузить чаты. Попробуй позже.";
    }
}

async function loadIncomingChatRequests() {
    const list = document.getElementById("incomingChatRequestsList");
    const empty = document.getElementById("emptyChatRequests");

    list.textContent = "Загрузка приглашений...";
    empty.style.display = "none";

    try {
        const response = await fetch("/api/incoming-chat-requests", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData
            })
        });

        const result = await response.json();

        if (!response.ok || !result.ok) {
            throw new Error(result.error || "Не удалось загрузить приглашения");
        }

        list.replaceChildren();

        if (!result.requests || result.requests.length === 0) {
            empty.style.display = "block";
            return;
        }

        result.requests.forEach(request => {
            const item = document.createElement("div");
            item.className = "chat-request-card";

            const nickname = document.createElement("h3");
            nickname.textContent =
                `${request.nickname}, ${request.age}`;

            const city = document.createElement("p");
            city.textContent = request.city || "Город не указан";

            const acceptButton = document.createElement("button");
            acceptButton.textContent = "Начать чат";

            acceptButton.addEventListener("click", async () => {
                await respondToChatRequest(request, true);
            });

            const declineButton = document.createElement("button");
            declineButton.textContent = "Отклонить";

            declineButton.addEventListener("click", async () => {
                await respondToChatRequest(request, false);
            });

            item.append(
                nickname,
                city,
                acceptButton,
                declineButton
            );

            list.appendChild(item);
        });

    } catch (error) {
        console.error("Ошибка загрузки приглашений:", error);
        list.textContent = "Не удалось загрузить приглашения.";
        tg.showAlert(error.message || "Ошибка загрузки приглашений");
    }
}

async function respondToChatRequest(request, accept) {
    const buttons = document.querySelectorAll(
        "#incomingChatRequestsList button"
    );

    buttons.forEach(button => button.disabled = true);

    try {
        const response = await fetch("/api/respond-chat-request", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData,
                request_id: request.id,
                accept: accept
            })
        });

        const result = await response.json();

        if (!response.ok || !result.ok) {
            throw new Error(result.error || "Не удалось обработать приглашение");
        }

        if (accept) {
            if (!result.chat_id) {
                throw new Error("Сервер не вернул ID чата");
            }

            stopChatPolling();

            document.getElementById("incomingChatRequestsScreen").style.display = "none";

            await openChat({
                chat_id: result.chat_id,
                partner_id: request.requester_id,
                partner_nickname: request.nickname
            });

        } else {
            tg.showAlert("Приглашение отклонено.");
            await loadIncomingChatRequests();
        }

    } catch (error) {
        console.error("Ошибка обработки приглашения:", error);
        tg.showAlert(error.message || "Произошла ошибка");
        buttons.forEach(button => button.disabled = false);
    }
}

async function openChat(chat) {
    activeChatId = chat.chat_id;
    activeChatPartnerId = chat.partner_id;

    document.getElementById("chatsScreen").style.display = "none";
    document.getElementById("chatConversationScreen").style.display = "block";
    document.getElementById("chatPartnerName").textContent =
        chat.partner_nickname || "Переписка";

    await loadChatMessages();

    stopChatPolling();

    chatPollingInterval = setInterval(() => {
        if (document.visibilityState === "visible" && activeChatId !== null) {
            loadChatMessages();
        }
    }, 4000);
}

async function loadChatMessages() {
    if (activeChatId === null || isLoadingMessages) {
        return;
    }

    isLoadingMessages = true;

    const container = document.getElementById("chatMessages");
    const wasNearBottom =
        container.scrollHeight - container.scrollTop - container.clientHeight < 80;

    try {
        const response = await fetch("/api/chat-messages", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData,
                chat_id: activeChatId
            })
        });

        const result = await response.json();

        if (!response.ok || !result.ok) {
            throw new Error(result.error || "Не удалось загрузить сообщения");
        }

        container.replaceChildren();

        if (!result.messages || result.messages.length === 0) {
            const emptyMessage = document.createElement("p");
            emptyMessage.textContent = "Пока нет сообщений. Напиши первым!";
            container.appendChild(emptyMessage);
            return;
        }

        result.messages.forEach(message => {
            const bubble = document.createElement("div");

            bubble.className =
                String(message.sender_id) === String(currentUserId)
                    ? "chat-message own"
                    : "chat-message partner";

            const content = document.createElement("div");
            content.textContent = message.content || "";

            const time = document.createElement("time");

            if (message.created_at) {
                const date = new Date(message.created_at);

                time.textContent = Number.isNaN(date.getTime())
                    ? ""
                    : date.toLocaleTimeString("ru-RU", {
                        hour: "2-digit",
                        minute: "2-digit"
                    });
            }

            bubble.append(content, time);
            container.appendChild(bubble);
        });

        if (wasNearBottom) {
            container.scrollTop = container.scrollHeight;
        }

    } catch (error) {
        console.error("Ошибка загрузки сообщений:", error);
        container.textContent = "Не удалось загрузить сообщения.";
    } finally {
        isLoadingMessages = false;
    }
}

function stopChatPolling() {
    if (chatPollingInterval !== null) {
        clearInterval(chatPollingInterval);
        chatPollingInterval = null;
    }
}

document.getElementById("chatsButton").addEventListener("click", async () => {
    await loadChats();
});

document.getElementById("backToChats").addEventListener("click", async () => {
    stopChatPolling();

    activeChatId = null;
    activeChatPartnerId = null;

    document.getElementById("chatConversationScreen").style.display = "none";
    document.getElementById("chatsScreen").style.display = "block";

    await loadChats();
});

document.getElementById("chatMessageForm").addEventListener("submit", async event => {
    event.preventDefault();

    if (activeChatId === null) {
        return;
    }

    const input = document.getElementById("chatMessageInput");
    const button = document.getElementById("sendMessageButton");
    const content = input.value.trim();

    if (!content) {
        return;
    }

    button.disabled = true;

    try {
        const response = await fetch("/api/send-message", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                initData: tg.initData,
                chat_id: activeChatId,
                content: content
            })
        });

        const result = await response.json();

        if (!response.ok || !result.ok) {
            throw new Error(result.error || "Не удалось отправить сообщение");
        }

        input.value = "";

        await loadChatMessages();
        await loadChats();

    } catch (error) {
        console.error("Ошибка отправки сообщения:", error);
        tg.showAlert(error.message || "Не удалось отправить сообщение");
    } finally {
        button.disabled = false;
        input.focus();
    }
});
