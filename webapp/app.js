const tg = window.Telegram?.WebApp;

const isTelegram = Boolean(tg && tg.initData);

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

async function loadProfiles() {
    const card = document.getElementById("profileCard");
    const empty = document.getElementById("emptyProfiles");

    card.style.display = "none";
    empty.style.display = "none";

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

        document.getElementById("cardNickname").textContent =
            `${profile.nickname}, ${profile.age}`;

        document.getElementById("cardCity").textContent =
            profile.city;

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

document.getElementById("profileButton").addEventListener("click", () => {
    tg.showAlert("Редактирование анкеты скоро появится!");
});

document.getElementById("likesButton").addEventListener("click", () => {
    tg.showAlert("Лайки скоро появятся!");
});

document.getElementById("settingsButton").addEventListener("click", () => {
    tg.showAlert("Настройки скоро появятся!");
});