const tg = window.Telegram?.WebApp;

const isTelegram = Boolean(
    tg && tg.initData
);

if (isTelegram) {
    tg.ready();
    tg.expand();
}

function startApp() {
    if (isTelegram) {
        tg.showAlert("ANON подключён. Скоро здесь появится регистрация!");
    } else {
        alert("ANON работает. Открой приложение через Telegram!");
    }
}