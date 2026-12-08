const tg = window.Telegram?.WebApp;

const isTelegram = Boolean(tg && tg.initData);

if (isTelegram) {
    tg.ready();
    tg.expand();

    console.log("Telegram ID:", tg.initDataUnsafe?.user?.id);
}

function startApp() {
    if (!isTelegram) {
        alert("Открой ANON через Telegram!");
        return;
    }

    tg.showAlert("Telegram подключён. Переходим к регистрации!");
}