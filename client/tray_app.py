from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from config import Config, load_config, save_config
from frame_buffer import FrameBuffer
from transport import ZMQTransport
from virtual_cam_output import VirtualCamOutput
from webcam_capture import WebcamCapture

IDLE = "idle"
LIVE = "live"


class TrayApp:
    def __init__(self, app):
        self._app = app
        self.cfg: Config = load_config()

        self._cap_buf = FrameBuffer()
        self._out_buf = FrameBuffer()

        self._webcam = WebcamCapture(self._cap_buf, self.cfg)
        self._transport = ZMQTransport(self._cap_buf, self._out_buf, self.cfg)
        self._vcam = VirtualCamOutput(self._out_buf, self.cfg)

        self._state = IDLE
        self._settings_win = None
        self._stats: tuple[float, int] = (0.0, 0)

    # ------------------------------------------------------------------
    def setup(self):
        self._tray = QSystemTrayIcon()
        self._tray.setIcon(self._icon("idle"))
        self._tray.setToolTip("DeepfakeCam — Idle")
        self._tray.activated.connect(self._on_activated)

        menu = QMenu()

        self._lbl_state = menu.addAction("Idle")
        self._lbl_state.setEnabled(False)

        self._lbl_stats = menu.addAction("—")
        self._lbl_stats.setEnabled(False)

        menu.addSeparator()

        self._act_live = menu.addAction("▶ Start Deepfake")
        self._act_live.triggered.connect(self._toggle_live)

        menu.addSeparator()

        act_settings = menu.addAction("⚙  Settings")
        act_settings.triggered.connect(self.open_settings)

        menu.addSeparator()

        act_quit = menu.addAction("Quit")
        act_quit.triggered.connect(self._quit)

        self._tray.setContextMenu(menu)
        self._tray.show()

        self._timer = QTimer()
        self._timer.timeout.connect(self._refresh_stats)
        self._timer.start(1000)

    # ------------------------------------------------------------------
    def _toggle_live(self):
        if self._state == LIVE:
            self._stop_all()
            self._set_state(IDLE)
            return

        if not self.cfg.server_ip:
            self.open_settings()
            self._tray.showMessage(
                "DeepfakeCam",
                "Set your GPU server IP in Settings first.",
                QSystemTrayIcon.MessageIcon.Warning,
                3000,
            )
            return

        self._stop_all()
        self._rebuild_components()
        self._webcam.start()
        self._transport.on_stats = self._on_stats
        self._transport.start()
        self._vcam.start()
        self._set_state(LIVE)

    # ------------------------------------------------------------------
    def _stop_all(self):
        self._webcam.stop()
        self._transport.stop()
        self._vcam.stop()

    # ------------------------------------------------------------------
    def _rebuild_components(self):
        self._cap_buf = FrameBuffer()
        self._out_buf = FrameBuffer()
        self._webcam = WebcamCapture(self._cap_buf, self.cfg)
        self._transport = ZMQTransport(self._cap_buf, self._out_buf, self.cfg)
        self._vcam = VirtualCamOutput(self._out_buf, self.cfg)

    # ------------------------------------------------------------------
    def _set_state(self, state: str):
        self._state = state
        labels = {
            IDLE: ("Idle", "idle"),
            LIVE: ("Live — Deepfake Running", "running"),
        }
        text, icon_key = labels[state]
        self._lbl_state.setText(text)
        self._tray.setIcon(self._icon(icon_key))
        self._tray.setToolTip(f"DeepfakeCam — {text}")
        self._act_live.setText("⏹ Stop Deepfake" if state == LIVE else "▶ Start Deepfake")
        if state != LIVE:
            self._lbl_stats.setText("—")

    # ------------------------------------------------------------------
    def _on_stats(self, latency: float, fps: int):
        self._stats = (latency, fps)

    def _refresh_stats(self):
        if self._state == LIVE:
            latency, fps = self._stats
            self._lbl_stats.setText(f"{fps} fps  ·  {latency:.0f} ms")

    # ------------------------------------------------------------------
    def open_settings(self):
        if self._settings_win is None:
            from settings_window import SettingsWindow
            self._settings_win = SettingsWindow(self.cfg, self)
        self._settings_win.show()
        self._settings_win.raise_()
        self._settings_win.activateWindow()

    def on_config_saved(self, cfg: Config):
        self.cfg = cfg
        was_live = self._state == LIVE
        self._stop_all()
        self._set_state(IDLE)
        self._rebuild_components()
        if was_live:
            self._toggle_live()

    # ------------------------------------------------------------------
    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.open_settings()

    # ------------------------------------------------------------------
    def _icon(self, state: str) -> QIcon:
        colors = {"idle": "#555555", "running": "#00C853", "warning": "#FF6D00"}
        c = colors.get(state, "#555555")
        px = QPixmap(32, 32)
        px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(c))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(3, 3, 26, 26)
        p.end()
        return QIcon(px)

    # ------------------------------------------------------------------
    def _quit(self):
        self._stop_all()
        self._tray.hide()
        self._app.quit()
