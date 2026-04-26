import os
import threading

import cv2
from PySide6.QtCore import Qt, Signal, QObject
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from config import Config, save_config


class _Signals(QObject):
    conn_result = Signal(bool, str)
    upload_result = Signal(bool, str)


class SettingsWindow(QDialog):
    def __init__(self, cfg: Config, tray_app):
        super().__init__()
        self.cfg = cfg
        self.tray_app = tray_app
        self._sig = _Signals()
        self._sig.conn_result.connect(self._on_conn_result)
        self._sig.upload_result.connect(self._on_upload_result)

        self.setWindowTitle("DeepfakeCam — Settings")
        self.setMinimumWidth(460)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self._build_ui()
        self._load_values()

    # ------------------------------------------------------------------
    # UI build
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QVBoxLayout(self)

        tabs = QTabWidget()
        tabs.addTab(self._tab_connection(), "Connection")
        tabs.addTab(self._tab_video(), "Video")
        tabs.addTab(self._tab_face(), "Face")
        root.addWidget(tabs)

        # Bottom bar
        bar = QHBoxLayout()
        self._status = QLabel("")
        self._status.setStyleSheet("color: #888; font-size: 11px;")
        bar.addWidget(self._status)
        bar.addStretch()

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.hide)
        save = QPushButton("Save")
        save.setDefault(True)
        save.clicked.connect(self._save)

        bar.addWidget(cancel)
        bar.addWidget(save)
        root.addLayout(bar)

    def _tab_connection(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        f.setSpacing(10)

        self._ip = QLineEdit()
        self._ip.setPlaceholderText("e.g. 123.45.67.89")
        f.addRow("Server IP:", self._ip)

        self._port_in = QSpinBox()
        self._port_in.setRange(1000, 65535)
        f.addRow("Send Port (ZMQ):", self._port_in)

        self._port_out = QSpinBox()
        self._port_out.setRange(1000, 65535)
        f.addRow("Recv Port (ZMQ):", self._port_out)

        self._api_port = QSpinBox()
        self._api_port.setRange(1000, 65535)
        f.addRow("API Port:", self._api_port)

        self._token = QLineEdit()
        self._token.setEchoMode(QLineEdit.EchoMode.Password)
        self._token.setPlaceholderText("Shared auth token")
        f.addRow("Auth Token:", self._token)

        row = QHBoxLayout()
        test_btn = QPushButton("Test Connection")
        test_btn.clicked.connect(self._test_connection)
        self._conn_lbl = QLabel("")
        row.addWidget(test_btn)
        row.addWidget(self._conn_lbl)
        row.addStretch()
        f.addRow("", row)

        return w

    def _tab_video(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        f.setSpacing(10)

        self._webcam_combo = QComboBox()
        self._populate_webcams()
        f.addRow("Webcam:", self._webcam_combo)

        self._res_combo = QComboBox()
        self._res_combo.addItems(["360p", "480p", "720p"])
        f.addRow("Process Resolution:", self._res_combo)

        self._fps_combo = QComboBox()
        self._fps_combo.addItems(["15", "20", "25", "30"])
        f.addRow("Target FPS:", self._fps_combo)

        quality_row = QWidget()
        ql = QHBoxLayout(quality_row)
        ql.setContentsMargins(0, 0, 0, 0)
        self._quality = QSlider(Qt.Orientation.Horizontal)
        self._quality.setRange(60, 95)
        self._quality_lbl = QLabel("85")
        self._quality.valueChanged.connect(lambda v: self._quality_lbl.setText(str(v)))
        ql.addWidget(self._quality)
        ql.addWidget(self._quality_lbl)
        f.addRow("JPEG Quality:", quality_row)

        return w

    def _tab_face(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)

        self._face_preview = QLabel("No image selected")
        self._face_preview.setFixedSize(160, 160)
        self._face_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._face_preview.setStyleSheet(
            "border: 1px solid #555; background: #1a1a1a; color: #666;"
        )
        layout.addWidget(self._face_preview, alignment=Qt.AlignmentFlag.AlignHCenter)

        btns = QHBoxLayout()
        sel_btn = QPushButton("Select Image...")
        sel_btn.clicked.connect(self._select_face)
        self._upload_btn = QPushButton("Upload to Server")
        self._upload_btn.clicked.connect(self._upload_face)
        self._upload_btn.setEnabled(False)
        btns.addWidget(sel_btn)
        btns.addWidget(self._upload_btn)
        layout.addLayout(btns)

        self._upload_lbl = QLabel("")
        self._upload_lbl.setStyleSheet("color: #888; font-size: 11px;")
        layout.addWidget(self._upload_lbl)
        layout.addStretch()

        return w

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _populate_webcams(self):
        self._webcam_combo.clear()
        for i in range(6):
            cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
            if cap.isOpened():
                self._webcam_combo.addItem(f"Camera {i}", userData=i)
                cap.release()
        if self._webcam_combo.count() == 0:
            self._webcam_combo.addItem("No cameras found", userData=0)

    def _load_values(self):
        self._ip.setText(self.cfg.server_ip)
        self._port_in.setValue(self.cfg.zmq_port_in)
        self._port_out.setValue(self.cfg.zmq_port_out)
        self._api_port.setValue(self.cfg.api_port)
        self._token.setText(self.cfg.auth_token)
        self._res_combo.setCurrentText(self.cfg.process_resolution)
        self._fps_combo.setCurrentText(str(self.cfg.output_fps))
        self._quality.setValue(self.cfg.jpeg_quality)

        # Webcam index
        for i in range(self._webcam_combo.count()):
            if self._webcam_combo.itemData(i) == self.cfg.webcam_index:
                self._webcam_combo.setCurrentIndex(i)
                break

        # Face image
        if self.cfg.source_face_path and os.path.exists(self.cfg.source_face_path):
            self._set_face_preview(self.cfg.source_face_path)
            self._upload_btn.setEnabled(True)

    def _set_face_preview(self, path: str):
        px = QPixmap(path).scaled(
            160, 160,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._face_preview.setPixmap(px)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _select_face(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Face Image", "", "Images (*.jpg *.jpeg *.png *.webp)"
        )
        if path:
            self.cfg.source_face_path = path
            self._set_face_preview(path)
            self._upload_btn.setEnabled(True)
            self._upload_lbl.setText("Image selected — click Upload to send to server")

    def _upload_face(self):
        if not self.cfg.source_face_path or not self._ip.text().strip():
            self._upload_lbl.setText("Set server IP and select an image first.")
            return

        self._upload_btn.setEnabled(False)
        self._upload_lbl.setText("Uploading...")

        ip = self._ip.text().strip()
        port = self._api_port.value()
        token = self._token.text().strip()
        path = self.cfg.source_face_path

        def _run():
            try:
                import requests
                url = f"http://{ip}:{port}/source-face"
                with open(path, "rb") as fh:
                    r = requests.post(
                        url,
                        files={"file": fh},
                        headers={"X-Token": token},
                        timeout=15,
                    )
                if r.status_code == 200:
                    self._sig.upload_result.emit(True, "Uploaded successfully")
                else:
                    self._sig.upload_result.emit(False, f"Server error {r.status_code}")
            except Exception as e:
                self._sig.upload_result.emit(False, f"Failed: {e}")

        threading.Thread(target=_run, daemon=True).start()

    def _on_upload_result(self, ok: bool, msg: str):
        self._upload_lbl.setText(msg)
        self._upload_lbl.setStyleSheet("color: green;" if ok else "color: red;")
        self._upload_btn.setEnabled(True)

    def _test_connection(self):
        ip = self._ip.text().strip()
        if not ip:
            self._conn_lbl.setText("Enter IP first")
            return

        self._conn_lbl.setText("Testing...")
        self._conn_lbl.setStyleSheet("color: #888;")
        port = self._api_port.value()
        token = self._token.text().strip()

        def _run():
            try:
                import requests
                r = requests.get(
                    f"http://{ip}:{port}/health",
                    headers={"x-token": token},
                    timeout=4,
                )
                ok = r.status_code == 200
                self._sig.conn_result.emit(ok, "Connected" if ok else f"HTTP {r.status_code}")
            except Exception as e:
                self._sig.conn_result.emit(False, "Unreachable")

        threading.Thread(target=_run, daemon=True).start()

    def _on_conn_result(self, ok: bool, msg: str):
        self._conn_lbl.setText(msg)
        self._conn_lbl.setStyleSheet("color: green;" if ok else "color: red;")

    def _save(self):
        self.cfg.server_ip = self._ip.text().strip()
        self.cfg.zmq_port_in = self._port_in.value()
        self.cfg.zmq_port_out = self._port_out.value()
        self.cfg.api_port = self._api_port.value()
        self.cfg.auth_token = self._token.text().strip()
        self.cfg.process_resolution = self._res_combo.currentText()
        self.cfg.output_fps = int(self._fps_combo.currentText())
        self.cfg.jpeg_quality = self._quality.value()

        idx = self._webcam_combo.currentData()
        if idx is not None:
            self.cfg.webcam_index = idx

        save_config(self.cfg)
        self.tray_app.on_config_saved(self.cfg)
        self._status.setText("Saved.")
        self.hide()
