import os
import subprocess
from datetime import datetime
from db import DB_CONFIG
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    TypeHandler,
    filters,
)

from db import (
    add_review,
    add_slot,
    ban_user,
    book_slot,
    cancel_booking,
    ensure_user,
    get_schedule,
    get_schedule_by_type,
    get_slot_bookings,
    get_trainer_ratings,
    get_workout_types,
    grant_membership,
    is_admin,
    is_banned,
    mark_attended,
    set_cap,
    unban_user,
    get_admin_ids,
    get_user_profile,
    buy_membership,
    get_tariff_plans,
)

BOT_TOKEN = "9290566740:AAFJ-crkhaYGrsJ6wWveNJrg9qVd4GHUQVc"

MAIN_MENU = ReplyKeyboardMarkup(
    [
        ["📅 Расписание", "🏋️ Направления"],
        ["🎟 Абонементы", "👤 Кабинет"],
        ["⭐ Рейтинг", "ℹ️ Команды"],
        ["✉️ Связь с админом", "ℹ️ Команды"],
        ["💾 Бэкап БД"],
    ],
    resize_keyboard=True,
)

BOOK_SLOT, BOOK_CONFIRM, CANCEL_SLOT, CANCEL_CONFIRM = range(4)


def format_slots(slots: list[dict], title: str = "Расписание тренировок:") -> str:
    if not slots:
        return "Свободных тренировок пока нет."

    lines = [f"{title}\n"]
    for s in slots:
        dt_str = s["start_time"].strftime("%d.%m %H:%M")
        lines.append(
            f"ID {s['slot_id']} | {s['workout_type']} — Зал: {s['hall_name']}\n"
            f"Тренер: {s['trainer_name']} | Время: {dt_str}\n"
            f"Свободно мест: {s['free_spots']}"
        )
    return "\n\n".join(lines)


async def send_help_text(update: Update) -> None:
    await update.message.reply_text(
        "Команды:\n"
        "/schedule — доступные тренировки\n"
        "/directions — выбор направления кнопками\n"
        "/book <slot_id> — записаться на тренировку\n"
        "/book_fsm — пошаговая запись на тренировку\n"
        "/cancel <slot_id> — отменить запись\n"
        "/cancel_fsm — пошаговая отмена записи\n"
        "/review <booking_id> <оценка 1..5> [комментарий] — оставить отзыв\n"
        "/rating [trainer_id] — рейтинг тренеров\n"
        "/bookings <slot_id> — список записанных на слот (админ)\n"
        "/attend <booking_id> — отметить явку (админ)\n"
        "/grant <telegram_id> <тариф> — выдать абонемент (админ)\n"
        "/ban <telegram_id> [причина] — заблокировать пользователя (админ)\n"
        "/unban <telegram_id> — разблокировать пользователя (админ)\n"
        "/add_slot <type_id> <trainer_id> <зал> <ГГГГ-ММ-ДД_ЧЧ:ММ> <лимит> — добавить слот (админ)\n"
        "/set_cap <slot_id> <лимит> — изменить вместимость слота (админ)",
        reply_markup=MAIN_MENU,
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    ensure_user(user.id, user.full_name)
    await update.message.reply_text(
        "Привет! Я бот фитнес-клуба. Выбери пункт меню ниже или воспользуйся командами.",
        reply_markup=MAIN_MENU,
    )
    await send_help_text(update)


async def schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    slots = get_schedule()
    await update.message.reply_text(format_slots(slots), reply_markup=MAIN_MENU)


async def directions_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    types = get_workout_types()
    if not types:
        await update.message.reply_text("Направления тренировок пока не добавлены.", reply_markup=MAIN_MENU)
        return

    keyboard = [
        [InlineKeyboardButton(t["name"], callback_data=f"dir:{t['name']}")]
        for t in types
    ]
    await update.message.reply_text(
        "Выбери направление тренировки:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def direction_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if not query.data or not query.data.startswith("dir:"):
        return

    workout_type = query.data.split(":", 1)[1]
    slots = get_schedule_by_type(workout_type)
    text = format_slots(slots, title=f"Направление «{workout_type}»:")
    await query.edit_message_text(text=text)


async def menu_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.message.text or "").strip()
    if text == "📅 Расписание":
        await schedule(update, context)
    elif text == "🏋️ Направления":
        await directions_cmd(update, context)
    elif text == "⭐ Рейтинг":
        await rating_cmd(update, context)
    elif text == "ℹ️ Команды":
        await send_help_text(update)
    elif text == "👤 Кабинет":
        await profile_cmd(update, context)
    elif text == "✉️ Связь с админом":
        await support_cmd(update, context)
    elif text == "💾 Бэкап БД":
        await backup_cmd(update, context)
    elif text == "🎟 Абонементы":
        await tariffs_cmd(update, context)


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


async def bookings_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: команда только для администратора.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /bookings <slot_id>")
        return

    slot_id = int(context.args[0])
    rows = get_slot_bookings(slot_id)
    if not rows:
        await update.message.reply_text(f"По слоту #{slot_id} записей пока нет.")
        return

    lines = [f"Записи на слот #{slot_id}:\n"]
    for r in rows:
        lines.append(
            f"Booking ID: {r['booking_id']} | {r['full_name']} "
            f"(TG ID: {r['telegram_id']}) — {r['status']}"
        )
    await update.message.reply_text("\n".join(lines))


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


async def book_fsm_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    ensure_user(user.id, user.full_name)

    slots = get_schedule()
    if not slots:
        await update.message.reply_text("Свободных тренировок пока нет.")
        return ConversationHandler.END

    await update.message.reply_text(
        format_slots(slots, "Выбери ID тренировки для записи:")
        + "\n\nВведи ID слота (или /skip для отмены):"
    )
    return BOOK_SLOT


async def book_fsm_pick_slot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip()
    if not text.isdigit():
        await update.message.reply_text("Нужен числовой ID тренировки. Введи число или /skip:")
        return BOOK_SLOT

    slot_id = int(text)
    context.user_data["fsm_slot_id"] = slot_id
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Подтвердить", callback_data="fsm_book:yes"),
            InlineKeyboardButton("❌ Отмена", callback_data="fsm_book:no"),
        ]
    ])
    await update.message.reply_text(f"Записать на тренировку ID {slot_id}?", reply_markup=keyboard)
    return BOOK_CONFIRM


async def book_fsm_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "fsm_book:no":
        await query.edit_message_text("Запись отменена.")
        return ConversationHandler.END

    slot_id = context.user_data.get("fsm_slot_id")
    user = update.effective_user
    result = book_slot(user.id, slot_id)
    await query.edit_message_text(result)
    return ConversationHandler.END


async def cancel_fsm_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    ensure_user(user.id, user.full_name)
    await update.message.reply_text("Введи ID тренировки, запись на которую хочешь отменить (или /skip):")
    return CANCEL_SLOT


async def cancel_fsm_pick_slot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip()
    if not text.isdigit():
        await update.message.reply_text("Введи числовой ID тренировки или /skip:")
        return CANCEL_SLOT

    slot_id = int(text)
    context.user_data["fsm_cancel_slot_id"] = slot_id
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Отменить запись", callback_data="fsm_cancel:yes"),
            InlineKeyboardButton("Назад", callback_data="fsm_cancel:no"),
        ]
    ])
    await update.message.reply_text(f"Отменить запись на тренировку ID {slot_id}?", reply_markup=keyboard)
    return CANCEL_CONFIRM


async def cancel_fsm_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "fsm_cancel:no":
        await query.edit_message_text("Отмена прервана.")
        return ConversationHandler.END

    slot_id = context.user_data.get("fsm_cancel_slot_id")
    user = update.effective_user
    result = cancel_booking(user.id, slot_id)
    await query.edit_message_text(result)
    return ConversationHandler.END


async def fsm_cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Действие отменено.", reply_markup=MAIN_MENU)
    return ConversationHandler.END

async def profile_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    ensure_user(user.id, user.full_name)
    data = get_user_profile(user.id)

    if not data:
        await update.message.reply_text("Профиль не найден.", reply_markup=MAIN_MENU)
        return

    u = data["user"]
    m = data["membership"]
    bookings = data["bookings"]

    lines = [f"👤 Личный кабинет: {u['full_name']} (ID: {user.id})"]

    if u["is_banned"]:
        lines.append(f"🚫 Статус: Заблокирован ({u['ban_reason'] or 'без причины'})")
    else:
        lines.append("✅ Статус: Активен")

    if m:
        lines.append(
            f"\n🎟 Абонемент: {m['tariff_name']}\n"
            f"Остаток занятий: {m['remaining_visits']}\n"
            f"Действует до: {m['valid_until'].strftime('%d.%m.%Y')}"
        )
    else:
        lines.append("\n🎟 Активного абонемента нет.")

    if bookings:
        lines.append("\n📋 Предстоящие записи:")
        for b in bookings:
            dt_str = b["start_time"].strftime("%d.%m %H:%M")
            lines.append(
                f"• Слот #{b['slot_id']} | {b['workout_type']} ({b['hall_name']}) — {dt_str}"
            )
    else:
        lines.append("\n📋 Предстоящих записей нет.")

    lines.append("\nНаписать админу: /support <ваш вопрос>")
    await update.message.reply_text("\n".join(lines), reply_markup=MAIN_MENU)


async def support_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    ensure_user(user.id, user.full_name)

    if not context.args:
        await update.message.reply_text(
            "Напишите сообщение для администратора в формате:\n/support Ваш вопрос или проблема",
            reply_markup=MAIN_MENU,
        )
        return

    text = " ".join(context.args)
    admin_ids = get_admin_ids()
    if not admin_ids:
        await update.message.reply_text("Администраторы сейчас не найдены в системе.")
        return

    msg = f"📩 Обращение от {user.full_name} (TG ID: {user.id}):\n{text}"
    for admin_id in admin_ids:
        try:
            await context.bot.send_message(chat_id=admin_id, text=msg)
        except Exception:
            pass

    await update.message.reply_text("✅ Ваше сообщение отправлено администратору!", reply_markup=MAIN_MENU)


async def backup_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Недостаточно прав: бэкап доступен только администратору.")
        return

    pg_dump_path = r"C:\Program Files\PostgreSQL\18\bin\pg_dump.exe"
    filename = f"backup_{datetime.now().strftime('%Y-%m-%d_%H-%M')}.sql"

    env = os.environ.copy()
    env["PGPASSWORD"] = DB_CONFIG["password"]

    try:
        subprocess.run(
            [
                pg_dump_path,
                "-h", DB_CONFIG["host"],
                "-p", str(DB_CONFIG["port"]),
                "-U", DB_CONFIG["user"],
                "-d", DB_CONFIG["dbname"],
                "--encoding=UTF8",
                "--clean",
                "--if-exists",
                "-f", filename,
            ],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

        with open(filename, "rb") as doc:
            await update.message.reply_document(
                document=doc,
                filename=filename,
                caption="✅ Свежий бэкап базы данных готов!",
            )
    except Exception as e:
        await update.message.reply_text(f"Ошибка при создании бэкапа: {e}")
    finally:
        if os.path.exists(filename):
            os.remove(filename)

async def block_banned_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return

    if update.message and update.message.text and update.message.text.startswith("/unban"):
        return

    banned, reason = is_banned(user.id)
    if banned:
        msg = f"🚫 Вы заблокированы. Причина: {reason or 'не указана'}."
        if update.message:
            await update.message.reply_text(msg)
        elif update.callback_query:
            await update.callback_query.answer(msg, show_alert=True)
        raise ApplicationHandlerStop


async def tariffs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    ensure_user(user.id, user.full_name)

    plans = get_tariff_plans()
    if not plans:
        await update.message.reply_text("Тарифы пока не добавлены.", reply_markup=MAIN_MENU)
        return

    lines = ["🎟 Доступные абонементы:\n"]
    keyboard = []
    for p in plans:
        price_str = f"{p['price']:.0f}" if float(p["price"]).is_integer() else str(p["price"])
        lines.append(
            f"• {p['name']} — {p['visits_count']} занятий, {p['duration_days']} дн., {price_str} тг"
        )
        keyboard.append([
            InlineKeyboardButton(
                f"{p['name']} ({price_str} тг)",
                callback_data=f"buy_tariff:{p['tariff_id']}",
            )
        ])

    await update.message.reply_text(
        "\n".join(lines) + "\n\nВыбери вариант кнопкой ниже:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def buy_tariff_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if not query.data or not query.data.startswith("buy_tariff:"):
        return

    tariff_id = int(query.data.split(":", 1)[1])
    user = query.effective_user
    ensure_user(user.id, user.full_name)
    result = buy_membership(user.id, tariff_id)
    await query.edit_message_text(text=result)

def main() -> None:
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(TypeHandler(Update, block_banned_users), group=-1)

    book_conv = ConversationHandler(
        entry_points=[CommandHandler("book_fsm", book_fsm_start)],
        states={
            BOOK_SLOT: [MessageHandler(filters.TEXT & ~filters.COMMAND, book_fsm_pick_slot)],
            BOOK_CONFIRM: [CallbackQueryHandler(book_fsm_confirm, pattern=r"^fsm_book:")],
        },
        fallbacks=[CommandHandler("skip", fsm_cancel_cmd)],
    )

    cancel_conv = ConversationHandler(
        entry_points=[CommandHandler("cancel_fsm", cancel_fsm_start)],
        states={
            CANCEL_SLOT: [MessageHandler(filters.TEXT & ~filters.COMMAND, cancel_fsm_pick_slot)],
            CANCEL_CONFIRM: [CallbackQueryHandler(cancel_fsm_confirm, pattern=r"^fsm_cancel:")],
        },
        fallbacks=[CommandHandler("skip", fsm_cancel_cmd)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("schedule", schedule))
    app.add_handler(CommandHandler("directions", directions_cmd))
    app.add_handler(CommandHandler("book", book))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("bookings", bookings_cmd))
    app.add_handler(CommandHandler("attend", attend))
    app.add_handler(CommandHandler("grant", grant))
    app.add_handler(CommandHandler("ban", ban))
    app.add_handler(CommandHandler("unban", unban))
    app.add_handler(CommandHandler("add_slot", add_slot_cmd))
    app.add_handler(CommandHandler("set_cap", set_cap_cmd))
    app.add_handler(CommandHandler("review", review_cmd))
    app.add_handler(CommandHandler("rating", rating_cmd))
    app.add_handler(CommandHandler("profile", profile_cmd))
    app.add_handler(CommandHandler("support", support_cmd))
    app.add_handler(CommandHandler("backup", backup_cmd))
    app.add_handler(CallbackQueryHandler(direction_callback, pattern=r"^dir:"))
    app.add_handler(book_conv)
    app.add_handler(cancel_conv)
    app.add_handler(CommandHandler("tariffs", tariffs_cmd))
    app.add_handler(CallbackQueryHandler(buy_tariff_callback, pattern=r"^buy_tariff:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, menu_buttons))
    app.run_polling()


if __name__ == "__main__":
    main()
