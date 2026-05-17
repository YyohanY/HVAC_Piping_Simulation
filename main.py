import sys
import traceback
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QMessageBox

from water_sim.ui.main_window import MainWindow


def apply_fixed_theme(app: QApplication) -> None:
    app.setStyle("Fusion")

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#1f1f1f"))
    palette.setColor(QPalette.WindowText, QColor("#f2f2f2"))
    palette.setColor(QPalette.Base, QColor("#2b2b2b"))
    palette.setColor(QPalette.AlternateBase, QColor("#242424"))
    palette.setColor(QPalette.ToolTipBase, QColor("#f7f7f7"))
    palette.setColor(QPalette.ToolTipText, QColor("#111111"))
    palette.setColor(QPalette.Text, QColor("#f2f2f2"))
    palette.setColor(QPalette.Button, QColor("#2d2d2d"))
    palette.setColor(QPalette.ButtonText, QColor("#f2f2f2"))
    palette.setColor(QPalette.Highlight, QColor("#42b9f5"))
    palette.setColor(QPalette.HighlightedText, QColor("#111111"))
    app.setPalette(palette)

    app.setStyleSheet(
        """
        QWidget {
            background-color: #1f1f1f;
            color: #f2f2f2;
            font-family: Arial;
            font-size: 9pt;
        }
        QGroupBox {
            border: 1px solid #777777;
            border-radius: 4px;
            margin-top: 10px;
            padding-top: 8px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 8px;
            padding: 0 4px;
        }
        QPushButton, QComboBox, QDoubleSpinBox {
            background-color: #2d2d2d;
            border: 1px solid #444444;
            border-radius: 4px;
            padding: 4px 6px;
        }
        QPushButton:checked {
            background-color: #42b9f5;
            color: #111111;
        }
        QPushButton:disabled {
            color: #777777;
        }
        QTextEdit {
            background-color: #2b2b2b;
            border: 1px solid #444444;
        }
        """
    )


def main() -> None:
    app = QApplication(sys.argv)
    apply_fixed_theme(app)

    try:
        window = MainWindow()
        window.resize(1200, 760)
        window.show()
        sys.exit(app.exec())
    except Exception:
        err = traceback.format_exc()
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Critical)
        msg.setWindowTitle("Startup Error")
        msg.setText("An error occurred while starting the program.")
        msg.setDetailedText(err)
        msg.exec()
        print(err)


if __name__ == "__main__":
    main()
