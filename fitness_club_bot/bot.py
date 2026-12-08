from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

from db import (
    add_slot,
    ban_user,
    book_slot,
    cancel_booking,
    ensure_user,
    get_schedule,
    grant_membership,
    is_admin,
    mark_attended,
    set_cap,
    unban_user,
)

BOT_TOKEN = "9290566740:AAFJ-crkhaYGrsJ6wWveNJrg9qVd4GHUQVc"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    ensure_user(user.id, user.full_name)
    await update.message.reply_text(
        "Привет! Я бот фитнес-клуба.\n\n"
        "Команды:\n"
        "/schedule — доступные тренировки\n"
        "/book <slot_id> — записаться на тренировку\n"
        "/cancel <slot_id> — отменить запись\n"
        "/attend <booking_id> — отметить явку (админ)\n"
        "/grant <telegram_id> <тариф> — выдать абонемент (админ)\n"
        "/ban <telegram_id> [причина] — заблокировать пользователя (админ)\n"
        "/unban <telegram_id> — разблокировать пользователя (админ)\n"
        "/add_slot <type_id> <trainer_id> <зал> <ГГГГ-ММ-ДД_ЧЧ:ММ> <лимит> — добавить слот (админ)\n"
        "/set_cap <slot_id> <лимит> — изменить вместимость слота (админ)"
    )


async def schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    slots = get_schedule()
    if not slots:
        await update.message.reply_text("Свободных тренировок пока нет.")
        return

    lines = ["Расписание тренировок:\n"]
    for s in slots:
        dt_str = s["start_time"].strftime("%d.%m %H:%M")
        lines.append(
            f"ID {s['slot_id']} | {s['workout_type']} ({s['hall_name']})\n"
            f"Тренер: {s['trainer_name']} | {dt_str}\n"
            f"Свободно мест: {s['free_spots']}"
        )
    await update.message.reply_text("\n\n".join(lines))


async def book(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Укажи ID тренировки: /book 1")
        return

    user = update.effective_user
    ensure_user(user.id, user.full_name)
    slot_id = int(context.args[0])
    result = book_slot(user.id, slot_id)
    await update.message.reply_text(result)


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Укажи ID тренировки: /cancel 1")
        return

    user = update.effective_user
    ensure_user(user.id, user.full_name)
    slot_id = int(context.args[0])
    result = cancel_booking(user.id, slot_id)
    await update.message.reply_text(result)


async def attend(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /attend <booking_id>")
        return

    booking_id = int(context.args[0])
    result = mark_attended(booking_id)
    await update.message.reply_text(result)


async def grant(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /grant <telegram_id> <название_тарифа>")
        return

    telegram_id = int(context.args[0])
    tariff_name = " ".join(context.args[1:])
    result = grant_membership(telegram_id, tariff_name)
    await update.message.reply_text(result)


async def ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /ban <telegram_id> [причина]")
        return

    telegram_id = int(context.args[0])
    reason = " ".join(context.args[1:]) if len(context.args) > 1 else None
    result = ban_user(telegram_id, reason)
    await update.message.reply_text(result)


async def unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /unban <telegram_id>")
        return

    telegram_id = int(context.args[0])
    result = unban_user(telegram_id)
    await update.message.reply_text(result)


async def add_slot_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if len(context.args) < 5:
        await update.message.reply_text(
            "Формат: /add_slot <type_id> <trainer_id> <зал> <ГГГГ-ММ-ДД_ЧЧ:ММ> <лимит>"
        )
        return

    try:
        type_id = int(context.args[0])
        trainer_id = int(context.args[1])
        hall_name = context.args[2]
        start_time_str = context.args[3].replace("_", " ")
        max_participants = int(context.args[4])
    except ValueError:
        await update.message.reply_text("Проверь числовые параметры: type_id, trainer_id, лимит.")
        return

    result = add_slot(type_id, trainer_id, hall_name, start_time_str, max_participants)
    await update.message.reply_text(result)


async def set_cap_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if len(context.args) < 2 or not context.args[0].isdigit() or not context.args[1].isdigit():
        await update.message.reply_text("Формат: /set_cap <slot_id> <лимит>")
        return

    slot_id = int(context.args[0])
    max_participants = int(context.args[1])
    result = set_cap(slot_id, max_participants)
    await update.message.reply_text(result)


def main() -> None:
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("schedule", schedule))
    app.add_handler(CommandHandler("book", book))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("attend", attend))
    app.add_handler(CommandHandler("grant", grant))
    app.add_handler(CommandHandler("ban", ban))
    app.add_handler(CommandHandler("unban", unban))
    app.add_handler(CommandHandler("add_slot", add_slot_cmd))
    app.add_handler(CommandHandler("set_cap", set_cap_cmd))
    app.run_polling()


if __name__ == "__main__":
    main()from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

from db import (
    add_slot,
    ban_user,
    book_slot,
    cancel_booking,
    ensure_user,
    get_schedule,
    grant_membership,
    is_admin,
    mark_attended,
    set_cap,
    unban_user,
)

BOT_TOKEN = "9290566740:AAFJ-crkhaYGrsJ6wWveNJrg9qVd4GHUQVc"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    ensure_user(user.id, user.full_name)
    await update.message.reply_text(
        "Привет! Я бот фитнес-клуба.\n\n"
        "Команды:\n"
        "/schedule — доступные тренировки\n"
        "/book <slot_id> — записаться на тренировку\n"
        "/cancel <slot_id> — отменить запись\n"
        "/attend <booking_id> — отметить явку (админ)\n"
        "/grant <telegram_id> <тариф> — выдать абонемент (админ)\n"
        "/ban <telegram_id> [причина] — заблокировать пользователя (админ)\n"
        "/unban <telegram_id> — разблокировать пользователя (админ)\n"
        "/add_slot <type_id> <trainer_id> <зал> <ГГГГ-ММ-ДД_ЧЧ:ММ> <лимит> — добавить слот (админ)\n"
        "/set_cap <slot_id> <лимит> — изменить вместимость слота (админ)"
    )


async def schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    slots = get_schedule()
    if not slots:
        await update.message.reply_text("Свободных тренировок пока нет.")
        return

    lines = ["Расписание тренировок:\n"]
    for s in slots:
        dt_str = s["start_time"].strftime("%d.%m %H:%M")
        lines.append(
            f"ID {s['slot_id']} | {s['workout_type']} ({s['hall_name']})\n"
            f"Тренер: {s['trainer_name']} | {dt_str}\n"
            f"Свободно мест: {s['free_spots']}"
        )
    await update.message.reply_text("\n\n".join(lines))


async def book(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Укажи ID тренировки: /book 1")
        return

    user = update.effective_user
    ensure_user(user.id, user.full_name)
    slot_id = int(context.args[0])
    result = book_slot(user.id, slot_id)
    await update.message.reply_text(result)


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Укажи ID тренировки: /cancel 1")
        return

    user = update.effective_user
    ensure_user(user.id, user.full_name)
    slot_id = int(context.args[0])
    result = cancel_booking(user.id, slot_id)
    await update.message.reply_text(result)


async def attend(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /attend <booking_id>")
        return

    booking_id = int(context.args[0])
    result = mark_attended(booking_id)
    await update.message.reply_text(result)


async def grant(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /grant <telegram_id> <название_тарифа>")
        return

    telegram_id = int(context.args[0])
    tariff_name = " ".join(context.args[1:])
    result = grant_membership(telegram_id, tariff_name)
    await update.message.reply_text(result)


async def ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /ban <telegram_id> [причина]")
        return

    telegram_id = int(context.args[0])
    reason = " ".join(context.args[1:]) if len(context.args) > 1 else None
    result = ban_user(telegram_id, reason)
    await update.message.reply_text(result)


async def unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /unban <telegram_id>")
        return

    telegram_id = int(context.args[0])
    result = unban_user(telegram_id)
    await update.message.reply_text(result)


async def review_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /review <booking_id> <оценка 1..5> [комментарий]")
        return

    try:
        rating = int(context.args[1])
    except ValueError:
        await update.message.reply_text("Оценка должна быть целым числом от 1 до 5.")
        return

    user = update.effective_user
    ensure_user(user.id, user.full_name)
    booking_id = int(context.args[0])
    comment = " ".join(context.args[2:]) if len(context.args) > 2 else None
    result = add_review(user.id, booking_id, rating, comment)
    await update.message.reply_text(result)


async def rating_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    trainer_id = int(context.args[0]) if context.args and context.args[0].isdigit() else None
    rows = get_trainer_ratings(trainer_id)
    if not rows:
        await update.message.reply_text("Данные о рейтинге тренеров не найдены.")
        return

    lines = ["Рейтинг тренеров:\n"]
    for r in rows:
        avg_text = f"{r['avg_rating']} / 5" if r["avg_rating"] is not None else "нет оценок"
        lines.append(
            f"ID {r['trainer_id']} | {r['trainer_name']} — {avg_text} (отзывов: {r['reviews_count']})"
        )
    await update.message.reply_text("\n".join(lines))


async def add_slot_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if len(context.args) < 5:
        await update.message.reply_text(
            "Формат: /add_slot <type_id> <trainer_id> <зал> <ГГГГ-ММ-ДД_ЧЧ:ММ> <лимит>"
        )
        return

    try:
        type_id = int(context.args[0])
        trainer_id = int(context.args[1])
        hall_name = context.args[2]
        start_time_str = context.args[3].replace("_", " ")
        max_participants = int(context.args[4])
    except ValueError:
        await update.message.reply_text("Проверь числовые параметры: type_id, trainer_id, лимит.")
        return

    result = add_slot(type_id, trainer_id, hall_name, start_time_str, max_participants)
    await update.message.reply_text(result)


async def set_cap_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if len(context.args) < 2 or not context.args[0].isdigit() or not context.args[1].isdigit():
        await update.message.reply_text("Формат: /set_cap <slot_id> <лимит>")
        return

    slot_id = int(context.args[0])
    max_participants = int(context.args[1])
    result = set_cap(slot_id, max_participants)
    await update.message.reply_text(result)


def main() -> None:
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("schedule", schedule))
    app.add_handler(CommandHandler("book", book))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("attend", attend))
    app.add_handler(CommandHandler("grant", grant))
    app.add_handler(CommandHandler("ban", ban))
    app.add_handler(CommandHandler("unban", unban))
    app.add_handler(CommandHandler("add_slot", add_slot_cmd))
    app.add_handler(CommandHandler("set_cap", set_cap_cmd))
    app.add_handler(CommandHandler("review", review_cmd))
    app.add_handler(CommandHandler("rating", rating_cmd))
    app.run_polling()


if __name__ == "__main__":
    main()
