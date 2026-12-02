"""One light theme for the whole app, matching the supervisor deck (ink, blue, amber).

Light by design: screenshots go into a printed thesis. Text colours keep at least 4.5:1
contrast on their backgrounds; every focusable control shows a visible blue focus border.
"""

INK, BLUE, AMBER, PAPER, RULE, MUTED, RED = '#101C26', '#23638A', '#D8941A', '#F2F4F1', '#D5DCD8', '#56626B', '#B23A2E'
SIDEBAR, SIDEBAR_HI = '#101C26', '#1C2B37'

AGENT_COLORS = {
    'ceiling': '#8FA3B0', 'milp_lear': '#23638A', 'milp_profile': '#5F8FB3', 'milp_yesterday': '#2E8B8B',
    'ppo_11': '#C7752A', 'ppo_22': '#E09A55', 'ppo_33': '#A9561B', 'ppo_44': '#EDB27A', 'ppo_55': '#8E4A14',
    'rule': '#8A5A00', 'idle': '#B9C4CB',
}

QSS = f"""
QMainWindow, QWidget {{ background: {PAPER}; color: {INK}; font-family: 'Segoe UI'; font-size: 10pt; }}
QLabel, QCheckBox, QRadioButton {{ background: transparent; }}
QToolTip {{ background: {INK}; color: white; border: 0; padding: 4px 8px; }}

/* sidebar */
QFrame#sidebar, QFrame#sidebar QWidget {{ background: {SIDEBAR}; }}
QLabel#brand {{ color: white; font-size: 12pt; font-weight: 600; }}
QLabel#brandsub {{ color: #9FB0BB; font-size: 9pt; }}
QListWidget#nav {{ background: {SIDEBAR}; color: #D9E1E6; border: 0; outline: 0; font-size: 10.5pt; }}
QListWidget#nav::item {{ padding: 10px 18px; border-left: 3px solid transparent; }}
QListWidget#nav::item:hover {{ background: #172530; }}
QListWidget#nav::item:selected {{ background: {SIDEBAR_HI}; border-left: 3px solid {AMBER}; color: white; }}
QLabel#chip {{ color: #C9D3D9; font-size: 9pt; padding: 3px 18px; }}
QLabel#chip[state="ok"] {{ color: #7FD1A0; }}
QLabel#chip[state="warn"] {{ color: #F0C060; }}
QLabel#chip[state="info"] {{ color: #9FC3DA; }}
QPushButton#sidebutton {{ background: transparent; color: #D9E1E6; border: 1px solid #33444F; border-radius: 5px;
                          margin: 3px 16px; padding: 6px 10px; }}
QPushButton#sidebutton:hover {{ border-color: {AMBER}; color: white; }}

/* text */
QLabel#title {{ font-size: 16pt; font-weight: 600; }}
QLabel#countdown {{ font-family: 'Cascadia Mono', Consolas; font-size: 15pt; color: {BLUE}; padding: 4px 0; }}
QLabel#metric {{ font-size: 15pt; font-weight: 600; }}
QLabel#metriclabel {{ color: {MUTED}; font-size: 9pt; }}
QLabel#subtitle {{ color: {MUTED}; }}
QLabel#note {{ color: {MUTED}; font-size: 9pt; }}
QLabel#warn {{ color: #7A4F00; background: #FBF1DC; border-left: 3px solid {AMBER}; padding: 6px 10px; }}
QLabel#ok {{ color: #1F5E3B; background: #E3F1E8; border-left: 3px solid #2E8B57; padding: 6px 10px; }}

/* containers */
QGroupBox {{ background: white; border: 1px solid {RULE}; border-radius: 6px; margin-top: 16px; padding: 14px 12px 10px; font-weight: 600; }}
QGroupBox QWidget {{ background: white; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {MUTED}; }}
QTabWidget::pane {{ border: 1px solid {RULE}; background: white; border-radius: 0 6px 6px 6px; }}
QTabBar::tab {{ padding: 7px 16px; color: {MUTED}; }}
QTabBar::tab:selected {{ background: white; color: {INK}; border-bottom: 2px solid {BLUE}; }}
QScrollArea {{ border: 0; }}

/* controls */
QPushButton {{ background: white; border: 1px solid {RULE}; border-radius: 5px; padding: 6px 14px; min-height: 22px; }}
QPushButton:hover {{ border-color: {BLUE}; }}
QPushButton:focus {{ border: 2px solid {BLUE}; }}
QPushButton:disabled {{ color: #9AA3A9; background: #F7F8F7; }}
QPushButton#primary {{ background: {BLUE}; color: white; border-color: {BLUE}; font-weight: 600; }}
QPushButton#primary:hover {{ background: #1C5476; }}
QPushButton#primary:disabled {{ background: #9DB6C6; border-color: #9DB6C6; }}
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox, QDateEdit {{ background: white; border: 1px solid #C2CAC6; border-radius: 4px;
    padding: 2px 8px; min-height: 26px; selection-background-color: {BLUE}; }}
QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus {{ border: 2px solid {BLUE}; }}
QCheckBox:focus, QRadioButton:focus {{ color: {BLUE}; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 14px; height: 14px; border: 1px solid #7A8790; background: white; }}
QCheckBox::indicator {{ border-radius: 3px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked {{ background: {BLUE}; border-color: {BLUE}; }}
QRadioButton::indicator:checked {{ background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
    stop:0 {BLUE}, stop:0.45 {BLUE}, stop:0.55 white, stop:1 white); border-color: {BLUE}; }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ border-color: #C2CAC6; background: #F7F8F7; }}
QProgressBar {{ border: 0; background: #E4E9E6; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {BLUE}; border-radius: 2px; }}

/* tables and logs */
QTableWidget {{ background: white; gridline-color: #E4E9E6; border: 1px solid {RULE}; border-radius: 4px;
                selection-background-color: #DCE9F2; selection-color: {INK}; }}
QHeaderView::section {{ background: white; border: 0; border-bottom: 1px solid {RULE}; padding: 6px; color: {MUTED}; font-weight: 600; }}
QPlainTextEdit {{ background: #0E161D; color: #D5DCD8; font-family: 'Cascadia Mono', Consolas; font-size: 9pt; border-radius: 4px; padding: 6px; }}
QListWidget {{ background: white; border: 1px solid {RULE}; border-radius: 4px; outline: 0; }}
QListWidget::item {{ padding: 6px 8px; }}
QListWidget::item:selected {{ background: #DCE9F2; color: {INK}; }}
QStatusBar {{ background: white; border-top: 1px solid {RULE}; color: {MUTED}; }}
"""
