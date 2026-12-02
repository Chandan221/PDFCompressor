"""Fluent / Windows 11 design system for PDF Studio 11.

Single source of truth for colour, type and the application-wide QSS.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# --------------------------------------------------------------------------- #
# Palette
# --------------------------------------------------------------------------- #

LIGHT = {
    "mica": "#F3F3F3",           # window backdrop (Mica)
    "layer": "#FFFFFF",          # content surface / cards
    "layer_alt": "#FBFBFB",      # subtle band
    "card": "#FFFFFF",
    "card_hover": "#FAFAFA",
    "card_active": "#F0F0F0",
    "border": "#E3E3E3",
    "border_strong": "#C9C9C9",
    "stroke": "#000000",         # stroke multiplier via rgba() below
    "stroke_alpha": 14,          # % opacity for hairlines on mica
    "text": "#1A1A1A",
    "text_secondary": "#5E5E5E",
    "text_tertiary": "#8A8A8A",
    "accent": "#005FB8",
    "accent_hover": "#1A6DC4",
    "accent_pressed": "#004E9E",
    "accent_soft": "#EAF3FC",
    "accent_text": "#005FB8",
    "control": "#FDFDFD",         # toggle / combo fill
    "control_hover": "#F0F0F0",
    "control_pressed": "#E5E5E5",
    "subtle": "#E9E9E9",         # secondary button fill
    "subtle_hover": "#DEDEDE",
    "subtle_pressed": "#D4D4D4",
    "danger": "#C42B1C",
    "success": "#0F7B0F",
    "scrim": "#000000",
    "drop_ind": "#005FB8",
    "thumb_bg": "#FFFFFF",
    "shadow": (0, 0, 0, 26),
}

DARK = {
    "mica": "#202020",
    "layer": "#2B2B2B",
    "layer_alt": "#252525",
    "card": "#2B2B2B",
    "card_hover": "#333333",
    "card_active": "#3A3A3A",
    "border": "#3B3B3B",
    "border_strong": "#555555",
    "stroke": "#FFFFFF",
    "stroke_alpha": 8,
    "text": "#FFFFFF",
    "text_secondary": "#C6C6C6",
    "text_tertiary": "#9A9A9A",
    "accent": "#4CC2FF",
    "accent_hover": "#47B1E8",
    "accent_pressed": "#40A0D0",
    "accent_soft": "#1E3A4A",
    "accent_text": "#6CC4FF",
    "control": "#323232",
    "control_hover": "#3A3A3A",
    "control_pressed": "#404040",
    "subtle": "#3A3A3A",
    "subtle_hover": "#444444",
    "subtle_pressed": "#4E4E4E",
    "danger": "#C42B1C",
    "success": "#6CCB5F",
    "scrim": "#000000",
    "drop_ind": "#4CC2FF",
    "thumb_bg": "#FFFFFF",
    "shadow": (0, 0, 0, 40),
}


def palette(dark: bool) -> dict:
    return dict(DARK if dark else LIGHT)


def rgba(hex_color: str, alpha: int) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r}, {g}, {b}, {alpha})"


# --------------------------------------------------------------------------- #
# Typography
# --------------------------------------------------------------------------- #

BODY_FONT = "Segoe UI Variable Text"
DISPLAY_FONT = "Segoe UI Variable Display"
FALLBACK_FONT = "Segoe UI"


def base_font(app: QApplication | None = None, scale: float = 1.0) -> QFont:
    f = QFont()
    for name in (BODY_FONT, FALLBACK_FONT, "Segoe UI", "Arial"):
        f.setFamily(name)
        break
    f.setFamilies([BODY_FONT, FALLBACK_FONT, "Segoe UI", "Arial"])
    f.setPixelSize(int(round(13 * scale)))
    f.setWeight(QFont.Weight.Normal)
    return f


def display_font(size: int = 20, weight: int = QFont.Weight.DemiBold) -> QFont:
    f = QFont()
    f.setFamilies([DISPLAY_FONT, FALLBACK_FONT, "Segoe UI", "Arial"])
    f.setPixelSize(size)
    f.setWeight(weight)
    return f


# --------------------------------------------------------------------------- #
# Style sheet
# --------------------------------------------------------------------------- #

QSS_TEMPLATE = """
* {{
    outline: none;
}}

QMainWindow, QDialog, QWidget#Root {{
    background-color: {mica};
    color: {text};
    font-family: "{body}";
    font-size: 13px;
}}
QWidget#Root {{
    border: 1px solid {border};
    border-radius: 8px;
}}
QWidget#Root[maximized="true"] {{
    border: none;
    border-radius: 0px;
}}

/* ---------------------------- Caption / title bar ------------------------ */
QWidget#CaptionBar {{
    background-color: transparent;
    border: none;
    height: 44px;
}}
QLabel#AppTitle {{
    color: {text};
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}}
QToolButton#CaptionBtn {{
    background: transparent;
    border: none;
    border-radius: 4px;
    width: 44px; height: 36px;
    margin: 0;
}}
QToolButton#CaptionBtn:hover {{ background-color: {caption_hover}; }}
QToolButton#CaptionBtn:pressed {{ background-color: {caption_pressed}; }}
QToolButton#CaptionBtnClose:hover {{ background-color: {danger}; }}
QToolButton#CaptionBtnClose:pressed {{ background-color: {danger_pressed}; }}

/* ------------------------------- Icon rail ------------------------------- */
QWidget#SideRail {{
    background-color: {rail};
    border: none;
}}
QToolButton#RailBtn {{
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 8px;
    margin: 0px 6px;
    min-width: 34px; min-height: 34px;
    max-width: 34px; max-height: 34px;
}}
QToolButton#RailBtn:hover {{ background-color: {control_hover}; }}
QToolButton#RailBtn:pressed {{ background-color: {control_pressed}; }}
QToolButton#RailBtn:checked {{ background-color: {control_pressed}; }}
QToolButton#RailBtn:focus {{ border: 2px solid {focus}; }}

/* -------------------------------- Header --------------------------------- */
QWidget#ContentHeader {{
    background-color: transparent;
    border: none;
}}
QLabel#PageTitle {{
    font-family: "{display}";
    font-size: 21px;
    font-weight: 600;
    color: {text};
    background: transparent;
}}
QLabel#PageSubtitle {{
    font-size: 12px;
    color: {text_secondary};
    background: transparent;
}}
QLabel#SectionLabel {{
    font-size: 12px;
    font-weight: 600;
    color: {text_secondary};
    background: transparent;
}}
QLabel#Muted {{
    color: {text_secondary};
    background: transparent;
    font-size: 12px;
}}
QLabel#StatusModified {{
    color: {warning};
    background: transparent;
}}
QLabel#Value {{
    color: {text};
    background: transparent;
}}

/* ------------------------------ Command bar ------------------------------ */
QWidget#CommandBar {{
    background-color: {layer};
    border: 1px solid {border};
    border-radius: 8px;
}}
QToolButton#CmdBtn, QPushButton#CmdBtn {{
    background: transparent;
    border: none;
    border-radius: 5px;
    padding: 6px 10px;
    color: {text};
    font-size: 12px;
}}
QToolButton#CmdBtn:hover, QPushButton#CmdBtn:hover {{ background-color: {control_hover}; }}
QToolButton#CmdBtn:pressed, QPushButton#CmdBtn:pressed {{ background-color: {control_pressed}; }}
QToolButton#CmdBtn:disabled, QPushButton#CmdBtn:disabled {{ color: {text_tertiary}; }}
QToolButton#CmdBtn:checked {{ background-color: {control_pressed}; }}
QToolButton#CmdBtn:focus, QPushButton#CmdBtn:focus {{ border: 2px solid {focus}; }}

QToolButton#CmdBtnMenu::menu-indicator {{ image: none; width: 0; }}

QFrame#CommandSeparator {{
    background-color: {border};
    max-width: 1px;
    min-width: 1px;
    border: none;
}}

/* -------------------------------- Buttons -------------------------------- */
QPushButton, QToolButton#RoundBtn {{
    font-size: 13px;
    border-radius: 5px;
    padding: 7px 14px;
    min-height: 20px;
}}
QPushButton#Primary {{
    background-color: {accent};
    color: {accent_on_accent};
    border: 1px solid {accent};
    font-weight: 600;
}}
QPushButton#Primary:hover {{ background-color: {accent_hover}; border-color: {accent_hover}; }}
QPushButton#Primary:pressed {{ background-color: {accent_pressed}; border-color: {accent_pressed}; }}
QPushButton#Primary:disabled {{ background-color: {control}; border-color: {border}; color: {text_tertiary}; }}

QPushButton#Secondary {{
    background-color: {subtle};
    color: {text};
    border: 1px solid {border};
}}
QPushButton#Secondary:hover {{ background-color: {subtle_hover}; border-color: {border_strong}; }}
QPushButton#Secondary:pressed {{ background-color: {subtle_pressed}; }}
QPushButton#Secondary:disabled {{ background-color: {control}; color: {text_tertiary}; border-color: {border}; }}

QPushButton#Standard {{
    background-color: {control};
    color: {text};
    border: 1px solid {border_strong};
}}
QPushButton#Standard:hover {{ background-color: {control_hover}; }}
QPushButton#Standard:pressed {{ background-color: {control_pressed}; }}
QPushButton#Standard:disabled {{ background-color: {control}; color: {text_tertiary}; border-color: {border}; }}

QPushButton#Danger {{
    background-color: transparent;
    color: {danger};
    border: 1px solid {border};
}}
QPushButton#Danger:hover {{ background-color: {danger_soft}; }}

QPushButton:focus {{ border: 2px solid {focus}; }}

/* --------------------------------- Cards --------------------------------- */
QFrame#Card, QFrame#PanelCard {{
    background-color: {layer};
    border: 1px solid {border};
    border-radius: 8px;
}}

/* --------------------------------- Slider -------------------------------- */
QSlider::groove:horizontal {{
    height: 4px;
    background-color: {border_strong};
    border-radius: 2px;
    margin: 0;
}}
QSlider::sub-page:horizontal {{
    background-color: {accent};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {slider_handle};
    border: 5px solid {slider_handle};
    width: 14px; height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}}
QSlider::handle:horizontal:hover {{ background: {accent_hover}; border-color: {accent_hover}; }}
QSlider::handle:horizontal:pressed {{ background: {accent_pressed}; border-color: {accent_pressed}; }}
QSlider:focus::groove:horizontal {{ background: {border_strong}; }}

/* -------------------------------- Checkbox ------------------------------- */
QCheckBox {{
    spacing: 8px;
    background: transparent;
}}
QCheckBox::indicator {{
    width: 18px; height: 18px;
    border-radius: 4px;
    border: 1px solid {check_border};
    background-color: {control};
}}
QCheckBox::indicator:hover {{ background-color: {control_hover}; border-color: {accent}; }}
QCheckBox::indicator:checked {{
    background-color: {accent};
    border-color: {accent};
    image: url({check_url});
}}
QCheckBox::indicator:checked:hover {{ background-color: {accent_hover}; }}
QCheckBox:disabled {{ color: {text_tertiary}; }}

/* --------------------------------- Radio --------------------------------- */
QRadioButton::indicator {{
    width: 18px; height: 18px;
    border-radius: 9px;
    border: 1px solid {check_border};
    background-color: {control};
}}
QRadioButton::indicator:checked {{
    border: 5px solid {accent};
    background-color: {control};
}}
QRadioButton::indicator:hover {{ border-color: {accent}; }}
QRadioButton {{ spacing: 8px; }}

/* --------------------------- ComboBox / pickers -------------------------- */
QComboBox {{
    background-color: {control};
    border: 1px solid {border_strong};
    border-radius: 5px;
    padding: 6px 30px 6px 10px;
    min-height: 20px;
    color: {text};
}}
QComboBox:hover {{ background-color: {control_hover}; }}
QComboBox:focus {{ border: 2px solid {focus}; }}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    border: none;
    width: 28px;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url({chevron_url});
    width: 12px; height: 12px;
}}
QComboBox QAbstractItemView {{
    background-color: {layer};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {accent};
    selection-color: {accent_on_accent};
    outline: none;
}}
QComboBox QAbstractItemView::item {{
    min-height: 30px;
    padding: 2px 8px;
    border-radius: 4px;
}}

/* --------------------------------- List ---------------------------------- */
QListWidget, QListView {{
    background-color: {layer};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 4px;
}}
QListWidget::item {{
    padding: 6px 8px;
    border-radius: 5px;
    color: {text};
}}
QListWidget::item:hover {{ background-color: {control_hover}; }}
QListWidget::item:selected {{ background-color: {accent}; color: {accent_on_accent}; }}

/* --------------------------------- Menus --------------------------------- */
QMenu {{
    background-color: {layer};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 5px;
}}
QMenu::item {{
    background: transparent;
    border-radius: 5px;
    padding: 7px 32px 7px 32px;
    margin: 1px 2px;
}}
QMenu::item:selected {{ background-color: {control_pressed}; }}
QMenu::item:disabled {{ color: {text_tertiary}; }}
QMenu::separator {{ height: 1px; background-color: {border}; margin: 5px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; }}

/* ------------------------------- Scroll bar ------------------------------ */
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

QScrollBar:vertical {{
    background: transparent;
    width: 12px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {scroll_handle};
    min-height: 30px;
    border-radius: 5px;
}}
QScrollBar::handle:vertical:hover {{ background: {scroll_handle_hover}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; background: transparent; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{
    background: transparent;
    height: 12px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {scroll_handle};
    min-width: 30px;
    border-radius: 5px;
}}
QScrollBar::handle:horizontal:hover {{ background: {scroll_handle_hover}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; background: transparent; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

/* ------------------------------ Progress bar ----------------------------- */
QProgressBar {{
    background-color: {border};
    border: none;
    border-radius: 4px;
    height: 6px;
    min-height: 6px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{ background-color: {accent}; border-radius: 4px; }}

QToolTip {{
    background-color: {layer};
    color: {text};
    border: 1px solid {border};
    border-radius: 5px;
    padding: 5px 8px;
    font-size: 12px;
}}

QStatusBar {{
    background-color: {mica};
    color: {text_secondary};
    border-top: 1px solid {border};
    font-size: 12px;
}}
QStatusBar::item {{ border: none; }}
QWidget#StatusBar {{
    background-color: transparent;
    border-top: 1px solid {border};
}}
QWidget#StatusBar QLabel {{
    background: transparent;
    color: {text_secondary};
    font-size: 12px;
}}
QWidget#HeaderBand {{
    background: transparent;
    border: none;
}}
"""


def _qss_for(dark: bool, asset_urls: dict | None = None) -> str:
    p = palette(dark)
    return QSS_TEMPLATE.format(
        body=BODY_FONT,
        display=DISPLAY_FONT,
        mica=p["mica"],
        layer=p["layer"],
        text=p["text"],
        text_secondary=p["text_secondary"],
        text_tertiary=p["text_tertiary"],
        border=p["border"],
        border_strong=p["border_strong"],
        accent=p["accent"],
        accent_hover=p["accent_hover"],
        accent_pressed=p["accent_pressed"],
        accent_text=p["accent_text"],
        control=p["control"],
        control_hover=p["control_hover"],
        control_pressed=p["control_pressed"],
        subtle=p["subtle"],
        subtle_hover=p["subtle_hover"],
        subtle_pressed=p["subtle_pressed"],
        danger=p["danger"],
        warning="#8A5A00" if not dark else "#F0C36D",
        danger_pressed="#A32417" if not dark else "#9E2517",
        danger_soft=rgba(p["danger"], 12 if not dark else 24),
        focus=p["accent"],
        rail=p["mica"],
        accent_on_accent="#FFFFFF" if not dark else "#000000",
        caption_hover=rgba("#FFFFFF", 10) if dark else rgba("#000000", 6),
        caption_pressed=rgba("#FFFFFF", 18) if dark else rgba("#000000", 11),
        slider_handle=p["control"] if not dark else "#FFFFFF",
        check_border=p["border_strong"],
        scroll_handle=rgba(p["stroke"], 30),
        scroll_handle_hover=rgba(p["stroke"], 55),
        check_url=(asset_urls or {}).get("check", ""),
        chevron_url=(asset_urls or {}).get("chevron", ""),
    )


def _palette_for(dark: bool) -> QPalette:
    p = palette(dark)
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(p["mica"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(p["text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(p["layer"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(p["layer_alt"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(p["layer"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(p["text"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(p["text"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(p["control"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(p["text"]))
    pal.setColor(QPalette.ColorRole.BrightText, QColor(p["danger"]))
    pal.setColor(QPalette.ColorRole.Link, QColor(p["accent"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(p["accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText,
                QColor("#FFFFFF" if not dark else "#000000"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(p["text_tertiary"]))
    pal.setColor(QPalette.ColorRole.Light, QColor(p["text"]))
    pal.setColor(QPalette.ColorRole.Midlight, QColor(p["border_strong"]))
    pal.setColor(QPalette.ColorRole.Dark, rgba_hex(p, 45))
    pal.setColor(QPalette.ColorRole.Shadow, QColor(0, 0, 0))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(p["accent"]))
    if dark:
        pal.setColor(QPalette.ColorRole.WindowText, QColor(p["text"]))
    return pal


def rgba_hex(p: dict, alpha_pct: int) -> QColor:
    c = QColor(p["stroke"])
    c.setAlpha(alpha_pct * 255 // 100)
    return c


def apply_theme(app: QApplication, dark: bool, asset_urls: dict | None = None) -> dict:
    """Apply the Fluent theme app-wide. Returns the active palette dict."""
    p = palette(dark)
    app.setStyle("Fusion")
    app.setPalette(_palette_for(dark))
    app.setFont(base_font(app))
    app.setStyleSheet(_qss_for(dark, asset_urls))
    return p
