"""
MICELION SOUND LAB
Tema visual: 音の森 — El bosque del sonido

Este módulo contiene únicamente estilos.
No modifica audio, patrones ni comportamiento de los editores.
"""
from pathlib import Path
def apply_sound_lab_theme(window):

    wallpaper_path = (
        Path(__file__).resolve().parent.parent
        / "assets"
        / "forest_wallpaper.png"
    ).as_posix()

    stylesheet = """

       /* =========================================
          BASE: BOSQUE DEL SONIDO
       ========================================= */

       QMainWindow {
           border-image: url("__WALLPAPER__") 0 0 0 0 stretch stretch;
       }

        QWidget {
            color: #dce9e2;
            font-family: "Yu Gothic UI";
            font-size: 10pt;
        }

        QWidget#centralwidget {
            background: transparent;
        }


        /* =========================================
           PESTAÑAS
        ========================================= */

        QTabWidget {
            background: transparent;
        }

        QTabWidget::pane {
            background: rgba(18, 35, 29, 235);
            border: 1px solid #29483b;
            border-radius: 8px;
            top: -1px;
        }

        QTabBar::tab {
            background: #172720;
            color: #9bb9a8;
            border: 1px solid #294438;
            border-bottom: none;
            padding: 11px 19px;
            margin-right: 4px;
            border-top-left-radius: 7px;
            border-top-right-radius: 7px;
        }

        QTabBar::tab:selected {
            background: #244536;
            color: #b9f2d1;
            border-color: #4d9471;
        }

        QTabBar::tab:hover:!selected {
            background: #20382d;
            color: #e0f5e8;
        }


        /* =========================================
           CABECERAS Y TÍTULOS
        ========================================= */

        #header {
            font-size: 21pt;
            font-weight: bold;
            color: #8ce0b2;
            padding: 12px;
        }

        #section_title {
            color: #8ce0b2;
            font-weight: bold;
            padding: 6px;
        }


        /* =========================================
           PANELES
        ========================================= */

        #panel {
            background-color: rgba(25, 48, 38, 235);
            border: 1px solid #345c48;
            border-radius: 9px;
            padding: 8px;
        }


        /* =========================================
           BOTONES
        ========================================= */

        QPushButton {
            background-color: #294737;
            color: #e0f3e7;
            border: 1px solid #416b53;
            border-radius: 6px;
            padding: 10px 15px;
        }

        QPushButton:hover {
            background-color: #365d45;
            border-color: #75bd8d;
            color: #ffffff;
        }

        QPushButton:pressed {
            background-color: #1b735e;
            border-color: #8ce0b2;
        }

        QPushButton:disabled {
            background-color: #202d27;
            color: #71847a;
            border-color: #34453b;
        }


        /* =========================================
           LISTAS
        ========================================= */

        QListWidget {
            background-color: rgba(13, 26, 22, 240);
            color: #dce9e2;
            border: 1px solid #294438;
            border-radius: 6px;
            padding: 6px;
            outline: none;
        }

        QListWidget::item {
            padding: 7px;
            border-radius: 4px;
        }

        QListWidget::item:hover {
            background-color: #203c2e;
        }

        QListWidget::item:selected {
            background-color: #28634b;
            color: #ffffff;
        }


        /* =========================================
           SELECTORES
        ========================================= */

        QComboBox {
            background-color: #1b3025;
            color: #dce9e2;
            border: 1px solid #42654e;
            border-radius: 5px;
            padding: 7px 10px;
            min-width: 75px;
        }

        QComboBox:hover {
            border-color: #83c99b;
        }

        QComboBox::drop-down {
            border: none;
            width: 25px;
        }

        QComboBox QAbstractItemView {
            background-color: #172720;
            color: #dce9e2;
            selection-background-color: #28634b;
            border: 1px solid #42654e;
        }


        /* =========================================
           SLIDERS
        ========================================= */

        QSlider::groove:horizontal {
            height: 6px;
            background-color: #30483a;
            border-radius: 3px;
        }

        QSlider::sub-page:horizontal {
            background-color: #55b98a;
            border-radius: 3px;
        }

        QSlider::handle:horizontal {
            background-color: #b3e8c4;
            width: 14px;
            margin: -5px 0;
            border-radius: 7px;
        }

        QSlider::handle:horizontal:hover {
            background-color: #f0b86b;
        }


        /* =========================================
           ÁREAS DE DESPLAZAMIENTO
        ========================================= */

        QScrollArea {
            background-color: #101b19;
            border: 1px solid #345443;
            border-radius: 6px;
        }

        QScrollBar:vertical {
            background-color: #14231c;
            width: 12px;
            margin: 2px;
        }

        QScrollBar::handle:vertical {
            background-color: #426b51;
            min-height: 25px;
            border-radius: 5px;
        }

        QScrollBar::handle:vertical:hover {
            background-color: #68a77d;
        }

        QScrollBar:horizontal {
            background-color: #14231c;
            height: 12px;
            margin: 2px;
        }

        QScrollBar::handle:horizontal {
            background-color: #426b51;
            min-width: 25px;
            border-radius: 5px;
        }


        /* =========================================
           MENSAJES Y AYUDAS
        ========================================= */

        QToolTip {
            background-color: #20382c;
            color: #e5f5e9;
            border: 1px solid #6ba780;
            padding: 5px;
        }

        QMessageBox {
            background-color: #172720;
        }

QTableWidget {
    background-color: #101e19;
    alternate-background-color: #162820;
    color: #dce9e2;
    gridline-color: #29483a;
    border: 1px solid #315644;
    border-radius: 6px;
    selection-background-color: #286b55;
}

QTableWidget::item {
    padding: 5px;
    border: none;
}

QHeaderView::section {
    background-color: #1c3529;
    color: #b8dfc5;
    border: none;
    border-right: 1px solid #315644;
    border-bottom: 1px solid #315644;
    padding: 6px;
    font-weight: bold;
}


    """

    window.setStyleSheet(
        stylesheet.replace("__WALLPAPER__", wallpaper_path)
    )

