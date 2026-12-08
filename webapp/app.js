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

        tg.showAlert(
            `Авторизация успешна! Telegram ID: ${result.user.id}`
        );

    } catch (error) {
        console.error("Ошибка авторизации:", error);
        tg.showAlert("Не удалось авторизоваться. Попробуй позже.");
    }
}