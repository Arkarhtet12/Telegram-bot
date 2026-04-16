import os
import asyncio
from dotenv import load_dotenv
from typing import Dict
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
)
from telegram.ext import (
    ApplicationBuilder,
    ContextTypes,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)
from models import Order
import db
import helpers

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]
MAX_PENDING_PER_USER = int(os.getenv("MAX_PENDING_PER_USER", "2"))

# Predefined packages (name -> price)
PACKAGES = [
    ("86 Diamonds", 5500),
    ("172 Diamonds", 11000),
    ("257 Diamonds", 16000),
    ("343 Diamonds", 21500),
    ("429 Diamonds", 27000),
    ("514 Diamonds", 32000),
]

USER_STATE: Dict[int, dict] = {}  # simple in-memory state per user (MVP)

# --- HELPERS FOR KEYBOARDS ---
def main_menu_keyboard():
    kb = [
        [InlineKeyboardButton("Buy Diamonds", callback_data="buy")],
        [InlineKeyboardButton("My Orders", callback_data="my_orders")],
        [InlineKeyboardButton("Contact Support", callback_data="contact")],
    ]
    return InlineKeyboardMarkup(kb)

def packages_keyboard():
    kb = []
    for i, (name, price) in enumerate(PACKAGES):
        kb.append([InlineKeyboardButton(f"{name}  {price}", callback_data=f"pkg_{i}")])
    kb.append([InlineKeyboardButton("Cancel", callback_data="cancel")])
    return InlineKeyboardMarkup(kb)

def confirm_cancel_keyboard():
    kb = [
        [
            InlineKeyboardButton("Confirm", callback_data="confirm_order"),
            InlineKeyboardButton("Cancel", callback_data="cancel"),
        ]
    ]
    return InlineKeyboardMarkup(kb)

def admin_order_buttons(order_id: int):
    kb = [
        [
            InlineKeyboardButton("Confirm ", callback_data=f"admin_confirm:{order_id}"),
            InlineKeyboardButton("Reject ", callback_data=f"admin_reject:{order_id}"),
        ],
        [InlineKeyboardButton("Mark Completed", callback_data=f"admin_done:{order_id}")],
    ]
    return InlineKeyboardMarkup(kb)

# --- COMMANDS & HANDLERS ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Welcome to MLBB Diamond Shop Bot. Choose an option:",
        reply_markup=main_menu_keyboard(),
    )

async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id = query.from_user.id

    # Buy flow
    if data == "buy":
        USER_STATE[user_id] = {"stage": "choosing_package"}
        await query.message.reply_text("Choose a package:", reply_markup=packages_keyboard())
        return

    if data.startswith("pkg_"):
        idx = int(data.split("_", 1)[1])
        pkg_name, price = PACKAGES[idx]
        USER_STATE[user_id] = {"stage": "awaiting_mlbb", "package_idx": idx}
        await query.message.reply_text(f"You selected {pkg_name}  {price}\nPlease enter your MLBB ID in format: 12345678(1234)")
        return

    if data == "cancel":
        USER_STATE.pop(user_id, None)
        await query.message.reply_text("Operation cancelled.", reply_markup=main_menu_keyboard())
        return

    if data == "my_orders":
        # list user's orders
        def fetch():
            return db.list_user_pending(user_id)  # simple: pending only for MVP

        pending = await asyncio.to_thread(fetch)
        if not pending:
            await query.message.reply_text("You have no pending orders.", reply_markup=main_menu_keyboard())
        else:
            texts = [helpers.format_order_summary(o) for o in pending]
            for t in texts:
                await query.message.reply_text(t)
        return

    if data == "contact":
        await query.message.reply_text("Contact support: @ar_kar_htet_ben", reply_markup=main_menu_keyboard())
        return

    # Confirm order created by user (not admin)
    if data == "confirm_order":
        state = USER_STATE.get(user_id)
        if not state or state.get("stage") != "confirming":
            await query.message.reply_text("No order to confirm.", reply_markup=main_menu_keyboard())
            return
        # Ensure pending limit
        def pending_count():
            return len(db.list_user_pending(user_id))
        count = await asyncio.to_thread(pending_count)
        if count >= MAX_PENDING_PER_USER:
            await query.message.reply_text("You have too many pending orders. Please wait for existing orders to be processed.")
            USER_STATE.pop(user_id, None)
            return

        # Create order
        idx = state["package_idx"]
        pkg_name, price = PACKAGES[idx]
        order_data = {
            "user_id": user_id,
            "username": query.from_user.username,
            "mlbb_id": state["mlbb_id"],
            "package": pkg_name,
            "price": price,
            "screenshot_file_id": state.get("screenshot_file_id"),
        }
        def create():
            return db.create_order(order_data)
        order = await asyncio.to_thread(create)

        # Notify admins
        text = f"New Order Submitted:\n{helpers.format_order_summary(order)}"
        for admin in ADMIN_IDS:
            try:
                if order.screenshot_file_id:
                    await context.bot.send_photo(chat_id=admin, photo=order.screenshot_file_id, caption=text, reply_markup=admin_order_buttons(order.id))
                else:
                    await context.bot.send_message(chat_id=admin, text=text, reply_markup=admin_order_buttons(order.id))
            except Exception:
                # ignore notify errors for now
                pass

        await query.message.reply_text("Order submitted. Waiting for confirmation.")
        USER_STATE.pop(user_id, None)
        return

    # Admin actions callbacks
    if data.startswith("admin_confirm:") or data.startswith("admin_reject:") or data.startswith("admin_done:"):
        parts = data.split(":")
        action = parts[0].split("_")[1] if "_" in parts[0] else parts[0].split("admin_")[1]
        order_id = int(parts[1])
        from_id = query.from_user.id
        if from_id not in ADMIN_IDS:
            await query.message.reply_text("You are not authorized to perform this action.")
            return

        if data.startswith("admin_confirm:"):
            def do(): return db.update_order_status(order_id, "PAID", admin_id=from_id)
            order = await asyncio.to_thread(do)
            if not order:
                await query.message.reply_text("Order not found.")
                return
            await query.message.reply_text(f"Order {order.id} marked PAID. User will be notified.")
            # notify user
            try:
                await context.bot.send_message(chat_id=order.user_id, text=f"Payment confirmed for Order {order.id}. Processing your order.")
            except Exception:
                pass
            return

        if data.startswith("admin_reject:"):
            def do(): return db.update_order_status(order_id, "REJECTED", admin_id=from_id)
            order = await asyncio.to_thread(do)
            if not order:
                await query.message.reply_text("Order not found.")
                return
            await query.message.reply_text(f"Order {order.id} marked REJECTED.")
            try:
                await context.bot.send_message(chat_id=order.user_id, text=f"Payment invalid for Order {order.id}. Please contact support.")
            except Exception:
                pass
            return

        if data.startswith("admin_done:"):
            def do(): return db.update_order_status(order_id, "COMPLETED", admin_id=from_id)
            order = await asyncio.to_thread(do)
            if not order:
                await query.message.reply_text("Order not found.")
                return
            await query.message.reply_text(f"Order {order.id} marked COMPLETED.")
            try:
                await context.bot.send_message(chat_id=order.user_id, text=f"Top-up completed. Order {order.id} is now completed.")
            except Exception:
                pass
            return

async def text_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    text = update.message.text.strip()
    state = USER_STATE.get(user_id)
    if not state:
        # not in flow
        await update.message.reply_text("Please use the menu.", reply_markup=main_menu_keyboard())
        return

    if state.get("stage") == "awaiting_mlbb":
        if not helpers.is_valid_mlbb(text):
            await update.message.reply_text("Invalid MLBB ID format. Please use 12345678(1234) and try again.")
            return
        state["mlbb_id"] = text
        state["stage"] = "awaiting_photo"
        USER_STATE[user_id] = state
        await update.message.reply_text("Please upload payment screenshot (photo). If you don't have one yet, you may cancel.")
        return

    # fallback
    await update.message.reply_text("I didn't understand. Use the menu.", reply_markup=main_menu_keyboard())

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    state = USER_STATE.get(user_id)
    if not state or state.get("stage") != "awaiting_photo":
        await update.message.reply_text("No order is awaiting a screenshot. Use the menu.", reply_markup=main_menu_keyboard())
        return

    # Get file_id of the largest photo
    photo = update.message.photo[-1]
    file_id = photo.file_id
    state["screenshot_file_id"] = file_id
    state["stage"] = "confirming"
    USER_STATE[user_id] = state

    # Show order summary and ask confirm
    idx = state["package_idx"]
    pkg_name, price = PACKAGES[idx]
    summary = (
        f"Please confirm your order:\nPackage: {pkg_name}\nPrice: {price}\nMLBB ID: {state['mlbb_id']}"
    )
    await update.message.reply_photo(photo=file_id, caption=summary, reply_markup=confirm_cancel_keyboard())

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    # simple error logging
    print("Exception while handling an update:", context.error)

def build_app():
    app = ApplicationBuilder().token(BOT_TOKEN).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(callback_router))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message_handler))
    app.add_error_handler(error_handler)
    return app

if __name__ == "__main__":
    db.init_db()
    app = build_app()
    print("Bot started...")
    app.run_polling()

