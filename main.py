import sys
import time

from PyQt5.QtCore import QDateTime, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from pynput import mouse
import pyautogui


class ClickWorker(QThread):
    clicked_count = pyqtSignal(int)
    click_log = pyqtSignal(str)
    finished_msg = pyqtSignal(str)

    def __init__(
        self, points, click_button, duration_sec, interval_sec, infinite_mode, delay_sec
    ):
        super().__init__()
        self.points = points
        self.click_button = click_button
        self.duration_sec = duration_sec
        self.interval_sec = interval_sec
        self.infinite_mode = infinite_mode
        self.delay_sec = delay_sec
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        count = 0
        if self.delay_sec > 0:
            for remain in range(self.delay_sec, 0, -1):
                if not self._running:
                    self.finished_msg.emit("任务已停止，共点击 0 次。")
                    return
                self.click_log.emit(f"倒计时：{remain} 秒")
                time.sleep(1)
            if not self._running:
                self.finished_msg.emit("任务已停止，共点击 0 次。")
                return
            self.click_log.emit("倒计时结束，开始点击。")

        start_time = time.time()
        last_program_pos = None

        while self._running:
            if not self.infinite_mode and (time.time() - start_time) >= self.duration_sec:
                break

            for x, y in self.points:
                if not self._running:
                    break

                # If cursor no longer stays at the last auto-click position,
                # treat it as manual movement and force stop.
                if last_program_pos is not None:
                    current_pos = pyautogui.position()
                    if (current_pos.x, current_pos.y) != last_program_pos:
                        self._running = False
                        self.finished_msg.emit(
                            f"检测到鼠标移动，已强制停止，共点击 {count} 次。"
                        )
                        return

                pyautogui.click(x, y, button=self.click_button)
                last_program_pos = (x, y)
                count += 1
                self.clicked_count.emit(count)
                click_type_text = "左击" if self.click_button == "left" else "右击"
                self.click_log.emit(f"第 {count} 次：{click_type_text} -> ({x}, {y})")
                time.sleep(self.interval_sec)

        if self.infinite_mode and not self._running:
            self.finished_msg.emit(f"无限点击已停止，共点击 {count} 次。")
        else:
            self.finished_msg.emit(f"连点结束，共点击 {count} 次。")


class MainWindow(QMainWindow):
    point_selected = pyqtSignal(int, int)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("鼠标连点击器")
        self.resize(920, 660)
        self.setMinimumSize(860, 620)

        self.target_x = None
        self.target_y = None
        self.points = []
        self.worker = None
        self.listener = None
        self.suppress_finish_dialog = False

        self.point_selected.connect(self.on_point_selected)
        self._init_ui()
        self._apply_styles()

    def _init_ui(self):
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        title_label = QLabel("鼠标连点击器")
        title_label.setObjectName("titleLabel")
        layout.addWidget(title_label)

        subtitle_label = QLabel("选择坐标后可连续点击，支持无限模式与移动强停。")
        subtitle_label.setObjectName("subTitleLabel")
        layout.addWidget(subtitle_label)

        task_group = QGroupBox("任务")
        task_layout = QVBoxLayout(task_group)
        task_layout.setSpacing(8)
        self.status_label = QLabel("未选中坐标点，请先点击“选择坐标”。")
        self.status_label.setObjectName("statusLabel")
        task_layout.addWidget(self.status_label)
        self.select_btn = QPushButton("选择坐标并新增（点击一次鼠标）")
        self.select_btn.clicked.connect(self.start_pick_point)
        task_layout.addWidget(self.select_btn)

        config_group = QGroupBox("参数设置")
        config_layout = QVBoxLayout(config_group)
        config_layout.setSpacing(8)

        duration_row = QHBoxLayout()
        duration_row.addWidget(QLabel("持续时长（秒）"))
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(1, 36000)
        self.duration_spin.setValue(5)
        duration_row.addWidget(self.duration_spin)
        config_layout.addLayout(duration_row)

        interval_row = QHBoxLayout()
        interval_row.addWidget(QLabel("点击间隔（秒）"))
        self.interval_spin = QDoubleSpinBox()
        self.interval_spin.setRange(0.0, 10.0)
        self.interval_spin.setSingleStep(0.01)
        self.interval_spin.setDecimals(2)
        self.interval_spin.setValue(0.10)
        interval_row.addWidget(self.interval_spin)
        config_layout.addLayout(interval_row)

        delay_row = QHBoxLayout()
        delay_row.addWidget(QLabel("定时模式"))
        self.delay_mode_combo = QComboBox()
        self.delay_mode_combo.addItems(["按秒倒计时", "按日期时间"])
        self.delay_mode_combo.currentTextChanged.connect(self.update_delay_inputs_visibility)
        delay_row.addWidget(self.delay_mode_combo)
        config_layout.addLayout(delay_row)

        self.delay_seconds_widget = QWidget()
        delay_seconds_row = QHBoxLayout(self.delay_seconds_widget)
        delay_seconds_row.setContentsMargins(0, 0, 0, 0)
        delay_seconds_row.addWidget(QLabel("定时开始（秒）"))
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(0, 86400)
        self.delay_spin.setValue(0)
        delay_seconds_row.addWidget(self.delay_spin)
        config_layout.addWidget(self.delay_seconds_widget)

        self.delay_datetime_widget = QWidget()
        delay_datetime_row = QHBoxLayout(self.delay_datetime_widget)
        delay_datetime_row.setContentsMargins(0, 0, 0, 0)
        delay_datetime_row.addWidget(QLabel("定时开始（日期时间）"))
        self.delay_datetime_edit = QDateTimeEdit()
        self.delay_datetime_edit.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.delay_datetime_edit.setCalendarPopup(True)
        self.delay_datetime_edit.setDateTime(QDateTime.currentDateTime().addSecs(60))
        delay_datetime_row.addWidget(self.delay_datetime_edit)
        config_layout.addWidget(self.delay_datetime_widget)

        self.infinite_checkbox = QCheckBox("开启无限点击（忽略持续时长）")
        config_layout.addWidget(self.infinite_checkbox)

        click_type_row = QHBoxLayout()
        click_type_row.addWidget(QLabel("点击类型"))
        self.click_type_combo = QComboBox()
        self.click_type_combo.addItems(["左击", "右击"])
        self.click_type_combo.currentTextChanged.connect(self.refresh_points_display)
        click_type_row.addWidget(self.click_type_combo)
        config_layout.addLayout(click_type_row)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)
        top_row.addWidget(task_group, 1)
        top_row.addWidget(config_group, 2)
        layout.addLayout(top_row)

        points_group = QGroupBox("坐标区")
        points_layout = QVBoxLayout(points_group)
        points_layout.setSpacing(8)
        point_row = QHBoxLayout()
        self.clear_points_btn = QPushButton("清空坐标列表")
        self.clear_points_btn.clicked.connect(self.clear_points)
        point_row.addWidget(self.clear_points_btn)
        point_row.addStretch()
        self.click_count_label = QLabel("当前点击次数：0")
        self.click_count_label.setObjectName("countLabel")
        point_row.addWidget(self.click_count_label)
        points_layout.addLayout(point_row)
        self.points_list = QListWidget()
        self.points_list.setMinimumHeight(150)
        points_layout.addWidget(self.points_list)

        log_group = QGroupBox("日志区")
        log_layout = QVBoxLayout(log_group)
        self.log_list = QListWidget()
        self.log_list.setMinimumHeight(150)
        log_layout.addWidget(self.log_list)

        middle_row = QHBoxLayout()
        middle_row.setSpacing(12)
        middle_row.addWidget(points_group, 1)
        middle_row.addWidget(log_group, 1)
        layout.addLayout(middle_row)

        control_row = QHBoxLayout()
        control_row.setSpacing(10)
        self.start_btn = QPushButton("开始连点")
        self.start_btn.clicked.connect(self.start_clicking)
        control_row.addWidget(self.start_btn)

        self.stop_btn = QPushButton("停止")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_clicking)
        control_row.addWidget(self.stop_btn)

        self.reset_btn = QPushButton("重置")
        self.reset_btn.clicked.connect(self.reset_all)
        control_row.addWidget(self.reset_btn)
        layout.addLayout(control_row)
        self.update_delay_inputs_visibility()

    def update_delay_inputs_visibility(self):
        is_seconds_mode = self.delay_mode_combo.currentText() == "按秒倒计时"
        self.delay_seconds_widget.setVisible(is_seconds_mode)
        self.delay_datetime_widget.setVisible(not is_seconds_mode)

    def _apply_styles(self):
        self.setStyleSheet(
            """
            QWidget#central {
                background-color: #f4f6fb;
            }
            QLabel#titleLabel {
                font-size: 24px;
                font-weight: 700;
                color: #1f2a44;
            }
            QLabel#subTitleLabel {
                font-size: 13px;
                color: #6b7280;
                margin-bottom: 4px;
            }
            QGroupBox {
                background-color: #ffffff;
                border: 1px solid #e5e7eb;
                border-radius: 10px;
                margin-top: 8px;
                padding-top: 8px;
                font-weight: 600;
                color: #25324a;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 4px;
            }
            QLabel {
                color: #2b3445;
                min-height: 20px;
            }
            QLabel#statusLabel {
                color: #394968;
                background-color: #eef3ff;
                border: 1px solid #dbe7ff;
                border-radius: 8px;
                padding: 8px 10px;
            }
            QLabel#countLabel {
                color: #3a4a66;
                font-weight: 600;
            }
            QPushButton {
                background-color: #e8ecf7;
                border: 1px solid #d4dced;
                color: #1f2a44;
                border-radius: 8px;
                padding: 6px 12px;
                min-height: 24px;
            }
            QPushButton:hover {
                background-color: #dde5f8;
            }
            QPushButton:pressed {
                background-color: #d4def7;
            }
            QPushButton:disabled {
                color: #98a1b3;
                background-color: #f0f2f7;
                border-color: #e2e6f0;
            }
            QSpinBox, QDoubleSpinBox, QComboBox, QDateTimeEdit {
                background-color: #ffffff;
                border: 1px solid #cfd7e6;
                border-radius: 8px;
                padding: 4px 8px;
                min-height: 24px;
            }
            QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QDateTimeEdit:focus {
                border: 1px solid #6b8afd;
            }
            QCheckBox {
                color: #2b3445;
                spacing: 6px;
            }
            QListWidget {
                background-color: #fbfcff;
                border: 1px solid #dce3f2;
                border-radius: 8px;
                padding: 4px;
            }
            QListWidget::item {
                padding: 6px 4px;
                border-radius: 6px;
            }
            QListWidget::item:selected {
                background: #dce8ff;
                color: #1f2a44;
            }
            """
        )

    def start_pick_point(self):
        if self.listener is not None:
            self.status_label.setText("正在等待鼠标点击选点，请点击任意位置...")
            return

        self.status_label.setText("正在等待鼠标点击选点，请点击任意位置...")

        def on_click(x, y, button, pressed):
            if pressed:
                self.point_selected.emit(x, y)
                return False
            return True

        self.listener = mouse.Listener(on_click=on_click)
        self.listener.start()

    def on_point_selected(self, x, y):
        self.target_x = x
        self.target_y = y
        self.points.append((self.target_x, self.target_y))
        self.refresh_points_display()
        self.status_label.setText(
            f"已选中并新增坐标点：({x}, {y})，点击类型可随时切换。"
        )
        self.listener = None

    def refresh_points_display(self):
        click_type_text = self.click_type_combo.currentText()
        self.points_list.clear()
        for x, y in self.points:
            self.points_list.addItem(f"({x},{y}){click_type_text}")

    def clear_points(self):
        self.points.clear()
        self.points_list.clear()
        self.status_label.setText("已清空坐标列表。")

    def start_clicking(self):
        if self.target_x is None or self.target_y is None:
            QMessageBox.warning(self, "提示", "请先选择坐标点。")
            return

        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(self, "提示", "连点任务已在运行中。")
            return

        points_to_click = list(self.points)
        if not points_to_click:
            points_to_click = [(self.target_x, self.target_y)]

        click_type_text = self.click_type_combo.currentText()
        click_button = "left" if click_type_text == "左击" else "right"
        delay_mode = self.delay_mode_combo.currentText()
        if delay_mode == "按日期时间":
            now_dt = QDateTime.currentDateTime()
            target_dt = self.delay_datetime_edit.dateTime()
            delay_sec = now_dt.secsTo(target_dt)
            if delay_sec < 0:
                QMessageBox.warning(self, "提示", "定时日期时间不能早于当前时间。")
                return
        else:
            delay_sec = self.delay_spin.value()

        self.click_count_label.setText("当前点击次数：0")
        self.worker = ClickWorker(
            points=points_to_click,
            click_button=click_button,
            duration_sec=self.duration_spin.value(),
            interval_sec=self.interval_spin.value(),
            infinite_mode=self.infinite_checkbox.isChecked(),
            delay_sec=delay_sec,
        )
        self.worker.clicked_count.connect(self.update_click_count)
        self.worker.click_log.connect(self.append_log)
        self.worker.finished_msg.connect(self.on_click_finished)
        self.worker.start()
        self.append_log(
            f"开始任务：点击类型={click_type_text}，点位数={len(points_to_click)}，模式={delay_mode}，定时={delay_sec}秒"
        )

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)

    def stop_clicking(self):
        if self.worker is not None and self.worker.isRunning():
            self.worker.stop()

    def reset_all(self):
        if self.listener is not None:
            self.listener.stop()
            self.listener = None

        if self.worker is not None and self.worker.isRunning():
            self.suppress_finish_dialog = True
            self.worker.stop()

        self.target_x = None
        self.target_y = None
        self.points.clear()
        self.points_list.clear()
        self.log_list.clear()
        self.duration_spin.setValue(5)
        self.interval_spin.setValue(0.10)
        self.delay_mode_combo.setCurrentIndex(0)
        self.delay_spin.setValue(0)
        self.delay_datetime_edit.setDateTime(QDateTime.currentDateTime().addSecs(60))
        self.infinite_checkbox.setChecked(False)
        self.click_type_combo.setCurrentIndex(0)
        self.click_count_label.setText("当前点击次数：0")
        self.status_label.setText("已重置，未选中坐标点，请先点击“选择坐标”。")
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)

    def update_click_count(self, count):
        self.click_count_label.setText(f"当前点击次数：{count}")

    def append_log(self, text):
        self.log_list.addItem(text)
        # Keep recent logs only to avoid UI slowdowns.
        if self.log_list.count() > 300:
            self.log_list.takeItem(0)
        self.log_list.scrollToBottom()

    def on_click_finished(self, msg):
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.append_log(msg)
        if self.suppress_finish_dialog:
            self.suppress_finish_dialog = False
            return
        QMessageBox.information(self, "完成", msg)


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
