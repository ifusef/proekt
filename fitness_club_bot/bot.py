import json
import os
import ssl
from typing import Any, Optional

import httpx
from telegram import Update
from telegram.error import NetworkError, TelegramError, TimedOut
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
from telegram.request import BaseRequest

from db import (
    book_slot,
    create_slot,
    ensure_user,
    get_schedule_by_type,
    get_user_role,
    grant_membership,
    set_user_ban,
    update_slot_capacity,
)

os.environ["CURL_CA_BUNDLE"] = ""
os.environ["SSL_CERT_FILE"] = ""
ssl._create_default_https_context = ssl._create_unverified_context

BOT_TOKEN = os.getenv("BOT_TOKEN", "9290566740:AAFJ-crkhaYGrsJ6wWveNJrg9qVd4GHUQVc")


class CustomHttpxRequest(BaseRequest):
    def __init__(self) -> None:
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def read_timeout(self) -> Optional[float]:
        return 30.0

    @property
    def write_timeout(self) -> Optional[float]:
        return 30.0

    @property
    def connect_timeout(self) -> Optional[float]:
        return 20.0

    @property
    def pool_timeout(self) -> Optional[float]:
        return 20.0

    async def initialize(self) -> None:
        if self._client is None:
            self._client = httpx.AsyncClient(verify=False, timeout=30.0)

    async def shutdown(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @property
    def initialized(self) -> bool:
        return self._client is not None

    async def do_request(
        self,
        url: str,
        method: str = "POST",
        request_data: Any = None,
        read_timeout: Optional[float] = None,
        write_timeout: Optional[float] = None,
        connect_timeout: Optional[float] = None,
        pool_timeout: Optional[float] = None,
    ) -> tuple[int, bytes]:
        if self._client is None:
            await self.initialize()

        payload: dict[str, Any] = {}
        files: dict[str, Any] = {}
        if request_data is not None:
            payload = dict(request_data.parameters)
            for key, val in request_data.multipart_data.items():
                if isinstance(val, tuple):
                    files[key] = val
                else:
                    payload[key] = str(val)

        req_timeout = float(read_timeout) if isinstance(read_timeout, (int, float)) else 30.0

        try:
            if method.upper() == "GET":
                resp = await self._client.get(url, params=payload, timeout=req_timeout)
            else:
                if files:
                    resp = await self._client.post(url, data=payload, files=files, timeout=req_timeout)
                else:
                    resp = await self._client.post(url, json=payload, timeout=req_timeout)
        except httpx.TimeoutException as exc:
            raise TimedOut(f"Timed out: {exc}") from exc
        except httpx.HTTPError as exc:
            raise NetworkError(f"httpx.{exc.__class__.__name__}: {exc}") from exc

        if resp.status_code >= 500:
            raise NetworkError(f"HTTP {resp.status_code}: {resp.text}")

        return resp.status_code, resp.content

    def parse_json_payload(self, payload: bytes) -> dict[str, Any]:
        try:
            return json.loads(payload.decode("utf-8"))
        except Exception as exc:
            raise TelegramError(f"Invalid JSON payload: {exc}") from exc


def is_admin(telegram_id: int) -> bool:
    return get_user_role(telegram_id) == "admin"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    ensure_user(user.id, user.full_name)
    role = get_user_role(user.id) or "member"
    text = (
        f"ривет! Твоя роль: {role}\n\n"
        "оманды клиента:\n"
        "/schedule [направление] — расписание (например: /schedule Силовая)\n"
        "/book <id> — записаться на тренировку\n"
    )
    if role == "admin":
        text += (
            "\nоманды администратора:\n"
            "/add_slot <направление> | <тренер> | <зал> | <-- :> | <лимит>\n"
            "/set_cap <slot_id> <лимит>\n"
            "/grant <telegram_id> <тариф>\n"
            "/ban <telegram_id> [причина]\n"
            "/unban <telegram_id>"
        )
    await update.message.reply_text(text)


async def schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    workout_type = " ".join(context.args).strip() if context.args else None
    slots = get_schedule_by_type(workout_type)
    if not slots:
        await update.message.reply_text("одходящих свободных тренировок пока нет.")
        return

    lines = ["асписание тренировок:\n"]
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

    slot_id = int(context.args[0])
    result = book_slot(update.effective_user.id, slot_id)
    await update.message.reply_text(result)


async def add_slot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("едостаточно прав: команда только для администратора.")
        return

    raw = " ".join(context.args)
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) != 5 or not parts[4].isdigit():
        await update.message.reply_text(
            "Формат:\n/add_slot Силовая | ртём олков | ал 1 | 2026-12-05 18:00 | 15"
        )
        return

    result = create_slot(parts[0], parts[1], parts[2], parts[3], int(parts[4]))
    await update.message.reply_text(result)


async def set_cap(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("едостаточно прав: команда только для администратора.")
        return

    if len(context.args) != 2 or not all(x.isdigit() for x in context.args):
        await update.message.reply_text("Формат: /set_cap <slot_id> <новый_лимит>")
        return

    result = update_slot_capacity(int(context.args[0]), int(context.args[1]))
    await update.message.reply_text(result)


async def grant(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("едостаточно прав: команда только для администратора.")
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
        await update.message.reply_text("едостаточно прав: команда только для администратора.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /ban <telegram_id> [причина]")
        return

    telegram_id = int(context.args[0])
    reason = " ".join(context.args[1:]).strip() if len(context.args) > 1 else None
    result = set_user_ban(telegram_id, True, reason)
    await update.message.reply_text(result)


async def unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("едостаточно прав: команда только для администратора.")
        return

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Формат: /unban <telegram_id>")
        return

    result = set_user_ban(int(context.args[0]), False)
    await update.message.reply_text(result)


def main() -> None:
    app = (
        ApplicationBuilder()
        .token(BOT_TOKEN)
        .request(CustomHttpxRequest())
        .get_updates_request(CustomHttpxRequest())
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("schedule", schedule))
    app.add_handler(CommandHandler("book", book))
    app.add_handler(CommandHandler("add_slot", add_slot))
    app.add_handler(CommandHandler("set_cap", set_cap))
    app.add_handler(CommandHandler("grant", grant))
    app.add_handler(CommandHandler("ban", ban))
    app.add_handler(CommandHandler("unban", unban))

    app.run_polling()


if __name__ == "__main__":
    main()

