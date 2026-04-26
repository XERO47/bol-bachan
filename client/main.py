import sys
from PySide6.QtWidgets import QApplication
from tray_app import TrayApp


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)   # stay alive when settings window closes
    app.setApplicationName("DeepfakeCam")

    tray = TrayApp(app)
    tray.setup()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
