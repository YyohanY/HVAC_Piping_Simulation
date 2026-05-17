from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


@dataclass
class InputValues:
    loop_type: str
    operating_hz: float
    pump_30_shutoff_head: float
    pump_30_flow: float
    pump_30_flow_unit: str
    pump_30_head: float
    pump_40_shutoff_head: float
    pump_40_flow: float
    pump_40_flow_unit: str
    pump_40_head: float
    pump_50_shutoff_head: float
    pump_50_flow: float
    pump_50_flow_unit: str
    pump_50_head: float
    pump_60_shutoff_head: float
    pump_60_flow: float
    pump_60_flow_unit: str
    pump_60_head: float
    pipe1_length_m: float
    pipe1_diameter_mm: float
    pipe2_length_m: float
    pipe2_diameter_mm: float
    roughness_mm: float
    valve_full_open_pressure_drop_kpa: float
    valve_reference_flow: float
    valve_reference_flow_unit: str
    valve_opening_percent: float
    filter_pressure_drop_kpa: float
    heat_exchanger_pressure_drop_kpa: float
    load_pressure_drop_kpa: float
    static_head_m: float


class PropertyPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(460)

        self.calculate_button = QPushButton("Run Calculation")

        outer_layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)

        layout.addWidget(self._make_drawing_group())
        layout.addWidget(self._make_element_editor_group())
        self.pump_group = self._make_pump_group()
        self.pipe_group = self._make_pipe_group()
        self.valve_group = self._make_valve_group()
        self.resistance_group = self._make_resistance_group()
        self.system_group = self._make_system_group()
        self.pump_group.hide()
        self.pipe_group.hide()
        self.valve_group.hide()
        self.resistance_group.hide()
        layout.addWidget(self.pipe_group)
        layout.addWidget(self.system_group)
        layout.addWidget(self.calculate_button)
        layout.addStretch(1)
        scroll.setWidget(content)
        outer_layout.addWidget(scroll)

    def _spin(self, value, min_v, max_v, suffix="", decimals=3, step=1.0):
        spin_box = QDoubleSpinBox()
        spin_box.setRange(min_v, max_v)
        spin_box.setValue(value)
        spin_box.setSuffix(suffix)
        spin_box.setDecimals(decimals)
        spin_box.setSingleStep(step)
        return spin_box

    def _unit_combo(self):
        combo = QComboBox()
        combo.addItem("m3/h", "m3_h")
        combo.addItem("LPM", "lpm")
        return combo

    def _flow_input_widget(self, spin_box, unit_combo):
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(spin_box, stretch=1)
        layout.addWidget(unit_combo)
        return widget

    def _make_drawing_group(self):
        group = QGroupBox("Drawing")
        layout = QVBoxLayout(group)

        self.loop_type = QComboBox()
        self.loop_type.addItem("Open loop", "open")
        self.loop_type.addItem("Closed loop", "closed")
        layout.addWidget(self.loop_type)

        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)

        grid = QGridLayout()
        tools = [
            ("Select", "select"),
            ("Pipe", "pipe"),
            ("Pump", "pump"),
            ("Valve", "valve"),
            ("Tank", "tank"),
            ("Load", "load"),
            ("Filter", "filter"),
            ("HX", "heat_exchanger"),
        ]
        self.tool_buttons = {}
        for index, (label, tool) in enumerate(tools):
            button = QPushButton(label)
            button.setCheckable(True)
            self.tool_group.addButton(button)
            self.tool_buttons[tool] = button
            grid.addWidget(button, index // 2, index % 2)
        self.tool_buttons["select"].setChecked(True)
        layout.addLayout(grid)

        self.clear_drawing_button = QPushButton("Clear Drawing")
        layout.addWidget(self.clear_drawing_button)

        return group

    def _make_element_editor_group(self):
        group = QGroupBox("Selected Element")
        form = QFormLayout(group)

        self.element_selector = QComboBox()
        self.selected_label = QLabel("None")
        self.delete_selected_button = QPushButton("Delete Selected")

        self.edit_pipe_length = self._spin(50.0, 0.01, 100000, " m", 2, 1)
        self.edit_diameter = self._spin(100.0, 1, 5000, " mm", 1, 5)
        self.edit_roughness = self._spin(0.15, 0, 100, " mm", 4, 0.01)
        self.edit_pipe_orientation = QComboBox()
        self.edit_pipe_orientation.addItem("Horizontal", "horizontal")
        self.edit_pipe_orientation.addItem("Vertical", "vertical")
        self.edit_vertical_height = self._spin(0.0, -10000, 10000, " m", 2, 1)
        self.edit_operating_hz = self._spin(60.0, 30.0, 60.0, " Hz", 1, 1)
        self.edit_pump_shutoff_inputs = {
            30: self._spin(22.5, 0.1, 10000, " m", 2, 1),
            40: self._spin(33.0, 0.1, 10000, " m", 2, 1),
            50: self._spin(42.0, 0.1, 10000, " m", 2, 1),
            60: self._spin(45.0, 0.1, 10000, " m", 2, 1),
        }
        self.edit_pump_flow_inputs = {
            30: self._spin(25.0, 0.1, 100000, "", 2, 1),
            40: self._spin(35.0, 0.1, 100000, "", 2, 1),
            50: self._spin(45.0, 0.1, 100000, "", 2, 1),
            60: self._spin(50.0, 0.1, 100000, "", 2, 1),
        }
        self.edit_pump_flow_unit_inputs = {hz: self._unit_combo() for hz in (30, 40, 50, 60)}
        self.edit_pump_flow_widgets = {
            hz: self._flow_input_widget(self.edit_pump_flow_inputs[hz], self.edit_pump_flow_unit_inputs[hz])
            for hz in (30, 40, 50, 60)
        }
        self.edit_pump_head_inputs = {
            30: self._spin(15.0, 0.1, 10000, " m", 2, 1),
            40: self._spin(22.0, 0.1, 10000, " m", 2, 1),
            50: self._spin(28.0, 0.1, 10000, " m", 2, 1),
            60: self._spin(30.0, 0.1, 10000, " m", 2, 1),
        }
        self.edit_valve_pressure_drop = self._spin(10.0, 0, 100000, " kPa", 2, 1)
        self.edit_valve_reference_flow = self._spin(50.0, 0.1, 100000, "", 2, 1)
        self.edit_valve_reference_flow_unit = self._unit_combo()
        self.edit_valve_reference_flow_widget = self._flow_input_widget(
            self.edit_valve_reference_flow,
            self.edit_valve_reference_flow_unit,
        )
        self.edit_opening = self._spin(100.0, 0, 100, " %", 1, 5)
        self.edit_pressure_drop = self._spin(30.0, 0, 100000, " kPa", 2, 1)
        self.pump_note_label = QLabel(
            "체절양정: 유량 0일 때 최대 양정\n"
            "정격 유량/양정: 제조사 성능점\n"
            "운전 Hz 사잇값은 선형보간합니다."
        )
        self.pump_note_label.setWordWrap(True)

        form.addRow("Element", self.element_selector)
        form.addRow("Selected", self.selected_label)
        form.addRow("", self.delete_selected_button)
        self.editor_rows = []
        for label, widget in [
            ("Length", self.edit_pipe_length),
            ("Diameter", self.edit_diameter),
            ("Roughness", self.edit_roughness),
            ("Pipe direction", self.edit_pipe_orientation),
            ("Vertical height", self.edit_vertical_height),
            ("Operating Hz", self.edit_operating_hz),
            ("30 Hz shutoff head", self.edit_pump_shutoff_inputs[30]),
            ("30 Hz rated flow", self.edit_pump_flow_widgets[30]),
            ("30 Hz rated head", self.edit_pump_head_inputs[30]),
            ("40 Hz shutoff head", self.edit_pump_shutoff_inputs[40]),
            ("40 Hz rated flow", self.edit_pump_flow_widgets[40]),
            ("40 Hz rated head", self.edit_pump_head_inputs[40]),
            ("50 Hz shutoff head", self.edit_pump_shutoff_inputs[50]),
            ("50 Hz rated flow", self.edit_pump_flow_widgets[50]),
            ("50 Hz rated head", self.edit_pump_head_inputs[50]),
            ("60 Hz shutoff head", self.edit_pump_shutoff_inputs[60]),
            ("60 Hz rated flow", self.edit_pump_flow_widgets[60]),
            ("60 Hz rated head", self.edit_pump_head_inputs[60]),
            ("Note", self.pump_note_label),
            ("100% open pressure drop", self.edit_valve_pressure_drop),
            ("Reference flow", self.edit_valve_reference_flow_widget),
            ("Opening", self.edit_opening),
            ("Pressure drop", self.edit_pressure_drop),
        ]:
            label_widget = QLabel(label)
            form.addRow(label_widget, widget)
            self.editor_rows.append((label_widget, widget))

        self.set_selected_element_data(None)
        return group

    def set_element_entries(self, entries: list[tuple[str, str]], selected_key: str | None) -> None:
        self.element_selector.blockSignals(True)
        self.element_selector.clear()
        self.element_selector.addItem("None", "")
        for key, label in entries:
            self.element_selector.addItem(label, key)

        if selected_key:
            index = self.element_selector.findData(selected_key)
            if index >= 0:
                self.element_selector.setCurrentIndex(index)
        else:
            self.element_selector.setCurrentIndex(0)
        self.element_selector.blockSignals(False)

    def set_selected_element_data(self, data: dict | None) -> None:
        fields = [
            self.edit_pipe_length,
            self.edit_diameter,
            self.edit_roughness,
            self.edit_pipe_orientation,
            self.edit_vertical_height,
            self.edit_operating_hz,
            *self.edit_pump_shutoff_inputs.values(),
            *self.edit_pump_flow_inputs.values(),
            *self.edit_pump_flow_unit_inputs.values(),
            *self.edit_pump_flow_widgets.values(),
            *self.edit_pump_head_inputs.values(),
            self.edit_valve_pressure_drop,
            self.edit_valve_reference_flow,
            self.edit_valve_reference_flow_unit,
            self.edit_valve_reference_flow_widget,
            self.edit_opening,
            self.edit_pressure_drop,
        ]
        for field in fields:
            field.blockSignals(True)
            field.setEnabled(False)
        for label, field in self.editor_rows:
            label.hide()
            field.hide()

        if data is None:
            self.selected_label.setText("None")
            self.delete_selected_button.setEnabled(False)
            for field in fields:
                field.blockSignals(False)
            return

        kind = data["kind"]
        self.selected_label.setText(data["label"])
        self.delete_selected_button.setEnabled(True)

        def set_value(widget, key):
            if key in data:
                widget.setValue(float(data[key]))
            widget.setEnabled(True)
            self._show_editor_widget(widget)

        def set_combo_value(widget, key, default):
            value = data.get(key, default)
            index = widget.findData(value)
            widget.setCurrentIndex(max(index, 0))
            widget.setEnabled(True)

        if kind == "pipe":
            set_value(self.edit_pipe_length, "length_m")
            set_value(self.edit_diameter, "diameter_mm")
            set_value(self.edit_roughness, "roughness_mm")
            orientation_index = self.edit_pipe_orientation.findData(data.get("orientation", "horizontal"))
            self.edit_pipe_orientation.setCurrentIndex(max(orientation_index, 0))
            self.edit_pipe_orientation.setEnabled(True)
            self._show_editor_widget(self.edit_pipe_orientation)
            if data.get("orientation", "horizontal") == "vertical":
                set_value(self.edit_vertical_height, "vertical_height_m")
        elif kind == "pump":
            set_value(self.edit_operating_hz, "operating_hz")
            for hz in (30, 40, 50, 60):
                set_value(self.edit_pump_shutoff_inputs[hz], f"pump_{hz}_shutoff_head")
                set_value(self.edit_pump_flow_inputs[hz], f"pump_{hz}_flow")
                set_combo_value(self.edit_pump_flow_unit_inputs[hz], f"pump_{hz}_flow_unit", "m3_h")
                self.edit_pump_flow_widgets[hz].setEnabled(True)
                self._show_editor_widget(self.edit_pump_flow_widgets[hz])
                set_value(self.edit_pump_head_inputs[hz], f"pump_{hz}_head")
            for label, field in self.editor_rows:
                if field is self.pump_note_label:
                    label.show()
                    field.show()
        elif kind == "valve":
            set_value(self.edit_valve_pressure_drop, "full_open_pressure_drop_kpa")
            set_value(self.edit_valve_reference_flow, "reference_flow")
            set_combo_value(self.edit_valve_reference_flow_unit, "reference_flow_unit", "m3_h")
            self.edit_valve_reference_flow_widget.setEnabled(True)
            self._show_editor_widget(self.edit_valve_reference_flow_widget)
            set_value(self.edit_opening, "opening_percent")
        elif kind in {"filter", "heat_exchanger", "load"}:
            set_value(self.edit_pressure_drop, "pressure_drop_kpa")

        for field in fields:
            field.blockSignals(False)

    def _show_editor_widget(self, widget) -> None:
        for label, field in self.editor_rows:
            if field is widget:
                label.show()
                field.show()
                return

    def selected_editor_values(self) -> dict[str, object]:
        return {
            "length_m": self.edit_pipe_length.value(),
            "diameter_mm": self.edit_diameter.value(),
            "roughness_mm": self.edit_roughness.value(),
            "orientation": self.edit_pipe_orientation.currentData(),
            "vertical_height_m": self.edit_vertical_height.value(),
            "operating_hz": self.edit_operating_hz.value(),
            "pump_30_shutoff_head": self.edit_pump_shutoff_inputs[30].value(),
            "pump_30_flow": self.edit_pump_flow_inputs[30].value(),
            "pump_30_flow_unit": self.edit_pump_flow_unit_inputs[30].currentData(),
            "pump_30_head": self.edit_pump_head_inputs[30].value(),
            "pump_40_shutoff_head": self.edit_pump_shutoff_inputs[40].value(),
            "pump_40_flow": self.edit_pump_flow_inputs[40].value(),
            "pump_40_flow_unit": self.edit_pump_flow_unit_inputs[40].currentData(),
            "pump_40_head": self.edit_pump_head_inputs[40].value(),
            "pump_50_shutoff_head": self.edit_pump_shutoff_inputs[50].value(),
            "pump_50_flow": self.edit_pump_flow_inputs[50].value(),
            "pump_50_flow_unit": self.edit_pump_flow_unit_inputs[50].currentData(),
            "pump_50_head": self.edit_pump_head_inputs[50].value(),
            "pump_60_shutoff_head": self.edit_pump_shutoff_inputs[60].value(),
            "pump_60_flow": self.edit_pump_flow_inputs[60].value(),
            "pump_60_flow_unit": self.edit_pump_flow_unit_inputs[60].currentData(),
            "pump_60_head": self.edit_pump_head_inputs[60].value(),
            "full_open_pressure_drop_kpa": self.edit_valve_pressure_drop.value(),
            "reference_flow": self.edit_valve_reference_flow.value(),
            "reference_flow_unit": self.edit_valve_reference_flow_unit.currentData(),
            "opening_percent": self.edit_opening.value(),
            "pressure_drop_kpa": self.edit_pressure_drop.value(),
        }

    def _make_pump_group(self):
        group = QGroupBox("Pump")
        form = QFormLayout(group)
        self.operating_hz = self._spin(60.0, 30.0, 60.0, " Hz", 1, 1)
        self.pump_shutoff_inputs = {
            30: self._spin(22.5, 0.1, 10000, " m", 2, 1),
            40: self._spin(33.0, 0.1, 10000, " m", 2, 1),
            50: self._spin(42.0, 0.1, 10000, " m", 2, 1),
            60: self._spin(45.0, 0.1, 10000, " m", 2, 1),
        }
        self.pump_flow_inputs = {
            30: self._spin(25.0, 0.1, 100000, "", 2, 1),
            40: self._spin(35.0, 0.1, 100000, "", 2, 1),
            50: self._spin(45.0, 0.1, 100000, "", 2, 1),
            60: self._spin(50.0, 0.1, 100000, "", 2, 1),
        }
        self.pump_flow_unit_inputs = {hz: self._unit_combo() for hz in (30, 40, 50, 60)}
        self.pump_flow_widgets = {
            hz: self._flow_input_widget(self.pump_flow_inputs[hz], self.pump_flow_unit_inputs[hz])
            for hz in (30, 40, 50, 60)
        }
        self.pump_head_inputs = {
            30: self._spin(15.0, 0.1, 10000, " m", 2, 1),
            40: self._spin(22.0, 0.1, 10000, " m", 2, 1),
            50: self._spin(28.0, 0.1, 10000, " m", 2, 1),
            60: self._spin(30.0, 0.1, 10000, " m", 2, 1),
        }

        form.addRow("Operating Hz", self.operating_hz)
        for hz in (30, 40, 50, 60):
            form.addRow(f"{hz} Hz shutoff head", self.pump_shutoff_inputs[hz])
            form.addRow(f"{hz} Hz flow", self.pump_flow_widgets[hz])
            form.addRow(f"{hz} Hz head", self.pump_head_inputs[hz])
        return group

    def _make_pipe_group(self):
        group = QGroupBox("Pipe")
        form = QFormLayout(group)
        self.pipe1_length = self._spin(50.0, 0, 100000, " m", 2, 1)
        self.pipe1_diameter = self._spin(100.0, 1, 5000, " mm", 1, 5)
        self.pipe2_length = self._spin(50.0, 0, 100000, " m", 2, 1)
        self.pipe2_diameter = self._spin(100.0, 1, 5000, " mm", 1, 5)
        self.roughness = self._spin(0.15, 0, 100, " mm", 4, 0.01)

        form.addRow("Fallback Pipe 1 length", self.pipe1_length)
        form.addRow("Pipe 1 diameter", self.pipe1_diameter)
        form.addRow("Fallback Pipe 2 length", self.pipe2_length)
        form.addRow("Pipe 2 diameter", self.pipe2_diameter)
        form.addRow("Roughness", self.roughness)
        return group

    def _make_valve_group(self):
        group = QGroupBox("Valve")
        form = QFormLayout(group)
        self.valve_full_open_pressure_drop = self._spin(10.0, 0, 100000, " kPa", 2, 1)
        self.valve_reference_flow = self._spin(50.0, 0.1, 100000, "", 2, 1)
        self.valve_reference_flow_unit = self._unit_combo()
        self.valve_reference_flow_widget = self._flow_input_widget(
            self.valve_reference_flow,
            self.valve_reference_flow_unit,
        )
        self.valve_opening = self._spin(100.0, 0, 100, " %", 1, 5)

        form.addRow("100% open pressure drop", self.valve_full_open_pressure_drop)
        form.addRow("Reference flow", self.valve_reference_flow_widget)
        form.addRow("Opening", self.valve_opening)
        return group

    def _make_resistance_group(self):
        group = QGroupBox("Resistive Elements")
        form = QFormLayout(group)
        self.filter_pressure_drop = self._spin(30.0, 0, 100000, " kPa", 2, 1)
        self.heat_exchanger_pressure_drop = self._spin(50.0, 0, 100000, " kPa", 2, 1)
        self.load_pressure_drop = self._spin(40.0, 0, 100000, " kPa", 2, 1)
        form.addRow("Filter pressure drop", self.filter_pressure_drop)
        form.addRow("Heat exchanger pressure drop", self.heat_exchanger_pressure_drop)
        form.addRow("Load pressure drop", self.load_pressure_drop)
        return group

    def _make_system_group(self):
        group = QGroupBox("System")
        form = QFormLayout(group)
        self.static_head = self._spin(0.0, -1000, 1000, " m", 2, 1)
        form.addRow("Open-loop static head", self.static_head)
        return group

    def selected_tool(self) -> str:
        for tool, button in self.tool_buttons.items():
            if button.isChecked():
                return tool
        return "select"

    def get_values(self) -> InputValues:
        return InputValues(
            loop_type=self.loop_type.currentData(),
            operating_hz=self.operating_hz.value(),
            pump_30_shutoff_head=self.pump_shutoff_inputs[30].value(),
            pump_30_flow=self.pump_flow_inputs[30].value(),
            pump_30_flow_unit=self.pump_flow_unit_inputs[30].currentData(),
            pump_30_head=self.pump_head_inputs[30].value(),
            pump_40_shutoff_head=self.pump_shutoff_inputs[40].value(),
            pump_40_flow=self.pump_flow_inputs[40].value(),
            pump_40_flow_unit=self.pump_flow_unit_inputs[40].currentData(),
            pump_40_head=self.pump_head_inputs[40].value(),
            pump_50_shutoff_head=self.pump_shutoff_inputs[50].value(),
            pump_50_flow=self.pump_flow_inputs[50].value(),
            pump_50_flow_unit=self.pump_flow_unit_inputs[50].currentData(),
            pump_50_head=self.pump_head_inputs[50].value(),
            pump_60_shutoff_head=self.pump_shutoff_inputs[60].value(),
            pump_60_flow=self.pump_flow_inputs[60].value(),
            pump_60_flow_unit=self.pump_flow_unit_inputs[60].currentData(),
            pump_60_head=self.pump_head_inputs[60].value(),
            pipe1_length_m=self.pipe1_length.value(),
            pipe1_diameter_mm=self.pipe1_diameter.value(),
            pipe2_length_m=self.pipe2_length.value(),
            pipe2_diameter_mm=self.pipe2_diameter.value(),
            roughness_mm=self.roughness.value(),
            valve_full_open_pressure_drop_kpa=self.valve_full_open_pressure_drop.value(),
            valve_reference_flow=self.valve_reference_flow.value(),
            valve_reference_flow_unit=self.valve_reference_flow_unit.currentData(),
            valve_opening_percent=self.valve_opening.value(),
            filter_pressure_drop_kpa=self.filter_pressure_drop.value(),
            heat_exchanger_pressure_drop_kpa=self.heat_exchanger_pressure_drop.value(),
            load_pressure_drop_kpa=self.load_pressure_drop.value(),
            static_head_m=self.static_head.value(),
        )
