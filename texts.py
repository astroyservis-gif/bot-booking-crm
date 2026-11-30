WELCOME = "Здравствуйте! Выберите, чем мы можем помочь."
NEW_LEAD = "Оставить заявку"
DEV_DEMO = "Хочу такого бота"
ADMIN_PANEL = "⚙️ Админ-панель"
BACK_MENU = "← В меню"
BACK_ADMIN = "← В админ-панель"
CANCELLED = "Действие отменено."
UNKNOWN_MESSAGE = "Выберите действие в меню."
EXPIRED_BUTTON = "Кнопка устарела. Откройте нужный раздел заново."
ACCESS_DENIED = "Админ-панель недоступна."
DUPLICATE_CLICK = "Кнопка уже нажата."

LEAD_TYPES = {"client": "Клиентская заявка", "dev_demo": DEV_DEMO}
ASK_DETAILS = (
    "<b>Шаг 1 из 2. Описание задачи</b>\n"
    "Опишите задачу без персональных данных. Контакт можно будет указать на следующем шаге."
)
DETAILS_INVALID = "Отправьте описание задачи текстом до {limit} символов."
SHARE_TELEGRAM = "✅ Согласен и отправить мой Telegram"
ENTER_CONTACT = "✅ Согласен и введу контакт вручную"
SEND_CONTACT = "✅ Согласен и отправить контакт"
CHANGE_CONTACT = "Изменить контакт"

# Укажите фактического оператора, порядок отзыва и условия обработки для своего проекта.
OPERATOR_NAME = "Владелец этого бота"
CONSENT_WITHDRAWAL = "Чтобы отозвать согласие, обратитесь к оператору через контакт проекта."
CONSENT = (
    "<b>Согласие на обработку персональных данных (152-ФЗ)</b>\n"
    "Я даю согласие оператору «{operator}» на обработку описания задачи, "
    "Telegram ID, имени пользователя и указанного мной контакта для обработки заявки "
    "и связи со мной. {withdrawal}"
)
ASK_CONSENT = "<b>Шаг 2 из 2. Контакт</b>\n\n{consent}\n\nВыберите способ связи."
ASK_MANUAL = "<b>Шаг 2 из 2. Контакт</b>\n\nОтправьте свой телефон, email или @username."
MANUAL_INVALID = "Отправьте контакт текстом до {limit} символов."
CONTACT_PREVIEW = "{consent}\n\n<b>Контакт</b>\n{contact}"
USE_LEAD_BUTTONS = "Выберите действие на кнопках под формой заявки."
LEAD_SAVED = "Спасибо! Ваша заявка сохранена."
LEAD_NOTIFICATION = (
    "<b>{lead_type} #{lead_id}</b>\n"
    "Telegram ID: <code>{user_id}</code>\n"
    "Пользователь: {username}\n"
    "Задача: {details}\n"
    "Контакт: {contact}\n"
    "Согласие (UTC): {consent_at}"
)

STATS_BUTTON = "📊 Статистика"
RECENT_BUTTON = "📋 Последние 10 заявок"
CSV_BUTTON = "📤 Выгрузить CSV"
BROADCAST_BUTTON = "📢 Рассылка"
STATS = (
    "<b>Статистика</b>\n"
    "Пользователи: {users} всего, {users_24h} за 24 ч\n"
    "Заявки: {leads} всего, {leads_24h} за 24 ч"
)
RECENT_TITLE = "<b>Последние 10 заявок</b>"
NO_LEADS = "Заявок пока нет."
RECENT_LEAD = (
    "<b>#{id} · {lead_type}</b> · {created_at}\n"
    "Telegram: {telegram} · Контакт: {contact}\n"
    "{details}"
)
CSV_FILENAME = "leads.csv"
ASK_BROADCAST = "<b>Рассылка</b>\nОтправьте текст сообщения для предпросмотра."
BROADCAST_INVALID = "Отправьте текст рассылки до {limit} символов."
BROADCAST_PREVIEW = "<b>Предпросмотр рассылки</b>\n\n{body}"
SEND_BROADCAST = "✅ Подтвердить рассылку"
BROADCAST_RUNNING = "Рассылка запущена. После завершения здесь появится отчёт."
BROADCAST_REPORT = (
    "<b>Отчёт о рассылке</b>\n"
    "Получателей: {total}\n"
    "Отправлено: {sent}\n"
    "Не доставлено: {failed}"
)
