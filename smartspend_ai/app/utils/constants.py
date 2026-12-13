"""Application-wide constants, theme palettes, default categories, and enums."""

from __future__ import annotations

APP_NAME = "SmartSpend AI"
APP_VERSION = "1.0.0"
APP_SUBTITLE = "Intelligent Personal Expense & Budget Manager"
DEFAULT_CURRENCY_CODE = "INR"
DEFAULT_CURRENCY_SYMBOL = "₹"

SUPPORTED_CURRENCIES: dict[str, str] = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "JPY": "¥",
    "AUD": "A$",
    "CAD": "C$",
    "SGD": "S$",
}

PAYMENT_METHODS: tuple[str, ...] = (
    "UPI",
    "Cash",
    "Debit Card",
    "Credit Card",
    "Net Banking",
    "Wallet",
    "Other",
)

TRANSACTION_SOURCES: tuple[str, ...] = (
    "manual",
    "sms",
    "upi",
    "import",
)

BUDGET_PERIODS: tuple[str, ...] = (
    "daily",
    "weekly",
    "monthly",
    "category_monthly",
)

DEFAULT_NOTIFICATION_THRESHOLDS: tuple[int, ...] = (50, 75, 90, 100)

# Default categories: (name, mdi_icon, hex_color)
DEFAULT_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("Food", "silverware-fork-knife", "#EF6C00"),
    ("Transportation", "car", "#1565C0"),
    ("Shopping", "shopping", "#8E24AA"),
    ("Entertainment", "movie-open", "#D81B60"),
    ("Education", "school", "#00838F"),
    ("Healthcare", "medical-bag", "#C62828"),
    ("Bills and utilities", "lightning-bolt", "#F9A825"),
    ("Groceries", "cart", "#2E7D32"),
    ("Travel", "airplane", "#0277BD"),
    ("Other", "dots-horizontal-circle", "#546E7A"),
)

# Keyword hints for future-ready automatic categorization
CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Food": ("swiggy", "zomato", "restaurant", "cafe", "coffee", "lunch", "dinner", "breakfast", "pizza", "burger", "bakery"),
    "Transportation": ("uber", "ola", "rapido", "metro", "bus", "fuel", "petrol", "diesel", "parking", "toll", "auto"),
    "Shopping": ("amazon", "flipkart", "myntra", "ajio", "mall", "store", "apparel", "electronics", "shoes"),
    "Entertainment": ("netflix", "spotify", "hotstar", "prime", "movie", "cinema", "bookmyshow", "game", "concert"),
    "Education": ("udemy", "coursera", "book", "tuition", "college", "school", "exam", "course", "stationery"),
    "Healthcare": ("pharmacy", "apollo", "medplus", "doctor", "hospital", "clinic", "medicine", "lab", "health"),
    "Bills and utilities": ("electricity", "water", "gas", "broadband", "wifi", "jio", "airtel", "recharge", "rent", "bill"),
    "Groceries": ("bigbasket", "blinkit", "zepto", "instamart", "dmart", "supermarket", "vegetables", "milk", "grocery"),
    "Travel": ("irctc", "flight", "indigo", "hotel", "oyo", "makemytrip", "goibibo", "train", "resort"),
}

# Material Design / Fintech Palette
PALETTE = {
    "primary": "#0F294A",        # Deep Navy Blue
    "primary_light": "#1B4478",
    "secondary": "#00897B",      # Teal
    "secondary_light": "#4EBAAA",
    "success": "#2E7D32",        # Green
    "warning": "#F57C00",        # Amber
    "danger": "#C62828",         # Red
    "info": "#0277BD",
    "light": {
        "bg": "#F4F6F9",
        "surface": "#FFFFFF",
        "surface_alt": "#E9EEF5",
        "text_primary": "#0D1B2A",
        "text_secondary": "#52606D",
        "divider": "#DCE3EC",
    },
    "dark": {
        "bg": "#0B1320",
        "surface": "#131F33",
        "surface_alt": "#1C2C46",
        "text_primary": "#F0F4F8",
        "text_secondary": "#9FB3C8",
        "divider": "#263954",
    },
}

DEFAULT_SETTINGS: dict[str, str] = {
    "currency_code": DEFAULT_CURRENCY_CODE,
    "currency_symbol": DEFAULT_CURRENCY_SYMBOL,
    "theme_mode": "Light",
    "notifications_enabled": "true",
    "notify_daily": "true",
    "notify_weekly": "true",
    "notify_monthly": "true",
    "notify_category": "true",
    "notification_thresholds": "[50, 75, 90, 100]",
    "daily_reminder_enabled": "true",
    "daily_reminder_time": "21:00",
    "week_start_day": "0",
}
