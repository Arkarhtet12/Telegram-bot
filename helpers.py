import re

MLBB_REGEX = re.compile(r"^\d+\(\d+\)$")

def is_valid_mlbb(mlbb_text: str) -> bool:
    # Validates pattern like: 12345678(1234)
    # You can strengthen rules (lengths etc.) if needed
    text = mlbb_text.strip()
    return bool(MLBB_REGEX.match(text))

def format_order_summary(order) -> str:
    return (
        f"Order ID: {order.id}\n"
        f"User: {order.username or order.user_id}\n"
        f"MLBB ID: {order.mlbb_id}\n"
        f"Package: {order.package}\n"
        f"Price: {order.price}\n"
        f"Status: {order.status}\n"
        f"Created: {order.created_at.isoformat()}"
    )

