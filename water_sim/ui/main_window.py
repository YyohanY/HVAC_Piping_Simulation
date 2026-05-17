import traceback

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from water_sim.core.fluid import WATER_20C
from water_sim.core.network import SeriesWaterNetwork
from water_sim.core.pipe import Pipe
from water_sim.core.pump import Pump, PumpCurvePoint
from water_sim.core.resistance import ResistanceElement
from water_sim.core.valve import Valve
from water_sim.solver.single_loop_solver import solve_operating_point
from water_sim.ui.canvas import SystemCanvas
from water_sim.ui.property_panel import PropertyPanel


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Water Network Simulator MVP")

        self.canvas = SystemCanvas()
        self.property_panel = PropertyPanel()
        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)

        self._connect_ui()

        left_layout = QVBoxLayout()
        left_layout.addWidget(QLabel("System View"))
        left_layout.addWidget(self.canvas, stretch=3)
        left_layout.addWidget(QLabel("Calculation Result"))
        left_layout.addWidget(self.result_text, stretch=2)

        left = QWidget()
        left.setLayout(left_layout)

        main_layout = QHBoxLayout()
        main_layout.addWidget(left, stretch=3)
        main_layout.addWidget(self.property_panel, stretch=1)

        central = QWidget()
        central.setLayout(main_layout)
        self.setCentralWidget(central)

        self.canvas.set_loop_type(self.property_panel.get_values().loop_type)
        self._sync_selected_element_editor()
        self._write_status(
            "Ready. Select Pipe and drag on the canvas, or select a component tool and click to place it."
        )

    def _connect_ui(self) -> None:
        self.property_panel.calculate_button.clicked.connect(self.run_calculation)
        self.property_panel.loop_type.currentIndexChanged.connect(self._on_loop_type_changed)
        self.property_panel.clear_drawing_button.clicked.connect(self._clear_drawing)
        self.property_panel.delete_selected_button.clicked.connect(self.canvas.delete_selected)
        self.property_panel.element_selector.currentIndexChanged.connect(self._on_element_selector_changed)

        for widget in (
            self.property_panel.edit_pipe_length,
            self.property_panel.edit_diameter,
            self.property_panel.edit_roughness,
            self.property_panel.edit_vertical_height,
            self.property_panel.edit_operating_hz,
            *self.property_panel.edit_pump_shutoff_inputs.values(),
            *self.property_panel.edit_pump_flow_inputs.values(),
            *self.property_panel.edit_pump_head_inputs.values(),
            self.property_panel.edit_valve_pressure_drop,
            self.property_panel.edit_valve_reference_flow,
            self.property_panel.edit_opening,
            self.property_panel.edit_pressure_drop,
        ):
            widget.valueChanged.connect(self._apply_selected_editor_values)

        self.property_panel.edit_pipe_orientation.currentIndexChanged.connect(self._apply_selected_editor_values)
        for unit_combo in self.property_panel.edit_pump_flow_unit_inputs.values():
            unit_combo.currentIndexChanged.connect(self._apply_selected_editor_values)
        self.property_panel.edit_valve_reference_flow_unit.currentIndexChanged.connect(self._apply_selected_editor_values)

        for tool, button in self.property_panel.tool_buttons.items():
            button.clicked.connect(lambda checked=False, selected_tool=tool: self.canvas.set_tool(selected_tool))

        self.canvas.drawing_changed.connect(self._sync_element_list)
        self.canvas.selection_changed.connect(self._sync_selected_element_editor)
        self.canvas.tool_changed.connect(self._sync_tool_buttons)
        self.canvas.loop_status_changed.connect(self._on_loop_status_changed)

    def _sync_tool_buttons(self, tool: str) -> None:
        button = self.property_panel.tool_buttons.get(tool)
        if button is None:
            return
        for tool_button in self.property_panel.tool_buttons.values():
            tool_button.blockSignals(True)
        button.setChecked(True)
        for tool_button in self.property_panel.tool_buttons.values():
            tool_button.blockSignals(False)

    def _on_loop_type_changed(self, *_args) -> None:
        values = self.property_panel.get_values()
        self.canvas.set_loop_type(values.loop_type)
        if values.loop_type == "closed":
            self._write_status(
                "Closed loop selected. Add a Load icon to represent the terminal heat-transfer load."
            )
        else:
            self._write_status("Open loop selected. Add a Tank icon and set static head if needed.")

    def _on_loop_status_changed(self, is_complete: bool) -> None:
        if is_complete:
            message = "Closed loop is complete. Pipe color changed to green."
            self._write_status(message)
            QMessageBox.information(self, "Closed Loop Complete", message)

    def _clear_drawing(self) -> None:
        self.canvas.clear_drawing()
        self._write_status("Drawing cleared. The calculator will use fallback Pipe 1/Pipe 2 inputs until you draw again.")

    def _sync_element_list(self) -> None:
        self.property_panel.set_element_entries(self.canvas.element_entries(), self.canvas.selected_key())

    def _sync_selected_element_editor(self) -> None:
        self._sync_element_list()
        self.property_panel.set_selected_element_data(self.canvas.selected_element_data())

    def _on_element_selector_changed(self, *_args) -> None:
        key = self.property_panel.element_selector.currentData()
        self.canvas.select_element(key or None)

    def _apply_selected_editor_values(self, *_args) -> None:
        if self.canvas.selected_key() is None:
            return
        self.canvas.update_selected_properties(self.property_panel.selected_editor_values())
        self.property_panel.set_selected_element_data(self.canvas.selected_element_data())

    def _write_status(self, message: str) -> None:
        self.result_text.setPlainText(message)

    def build_network_from_ui(self) -> SeriesWaterNetwork:
        values = self.property_panel.get_values()

        if self.canvas.has_user_model():
            return self._build_network_from_drawing(values)

        pump = self._make_pump_from_values("Pump-1", values)
        return self._build_fallback_network(values, pump)

    def _build_network_from_drawing(self, values) -> SeriesWaterNetwork:
        counts = self.canvas.component_counts()
        pump_count = counts.get("pump", 0)
        tank_count = counts.get("tank", 0)
        load_count = counts.get("load", 0)

        if pump_count == 0:
            raise ValueError("Add one pump icon before calculating the drawn system.")
        if pump_count > 1:
            raise ValueError("This MVP currently supports one pump in a drawn series system.")
        if values.loop_type == "open" and tank_count == 0:
            raise ValueError("Open-loop systems must include at least one open tank icon.")
        if values.loop_type == "closed" and load_count == 0:
            raise ValueError("Closed-loop systems must include at least one Load icon for terminal resistance.")
        if not self.canvas.pipes:
            raise ValueError("Draw at least one pipe segment before calculating.")

        connection_warnings = self.canvas.connection_warnings()
        if values.loop_type == "closed" and not self.canvas.is_closed_loop_complete():
            connection_warnings.extend(self.canvas.closed_loop_warnings())
        if connection_warnings:
            raise ValueError("Fix drawing connections before calculating:\n- " + "\n- ".join(connection_warnings))

        pump_component = next(component for component in self.canvas.components if component.component_type == "pump")
        pump = self._make_pump_from_component("Pump-1", pump_component.params, values)

        pipes = []
        for index, segment in enumerate(self.canvas.pipes, start=1):
            pipes.append(
                Pipe(
                    name=f"Drawn Pipe-{index}",
                    length_m=segment.length_m,
                    diameter_m=segment.diameter_mm / 1000,
                    roughness_m=segment.roughness_mm / 1000,
                    elevation_head_m=segment.vertical_height_m if segment.orientation == "vertical" else 0.0,
                )
            )

        valves = []
        resistances = []
        for component in self.canvas.components:
            if component.component_type == "valve":
                valves.append(
                    Valve(
                        name=f"Valve-{len(valves) + 1}",
                        full_open_pressure_drop_kpa=component.params.get(
                            "full_open_pressure_drop_kpa",
                            values.valve_full_open_pressure_drop_kpa,
                        ),
                        reference_flow_m3_s=self._flow_to_m3_s(
                            component.params.get("reference_flow", values.valve_reference_flow),
                            component.params.get("reference_flow_unit", values.valve_reference_flow_unit),
                        ),
                        opening_percent=component.params.get("opening_percent", values.valve_opening_percent),
                    )
                )
            elif component.component_type in {"filter", "heat_exchanger", "load"}:
                default_pressure_drop = {
                    "filter": values.filter_pressure_drop_kpa,
                    "heat_exchanger": values.heat_exchanger_pressure_drop_kpa,
                    "load": values.load_pressure_drop_kpa,
                }[component.component_type]
                element_type = "closed_loop_load" if component.component_type == "load" else component.component_type
                resistances.append(
                    ResistanceElement(
                        name=f"{self._component_name_prefix(component.component_type)}-{len(resistances) + 1}",
                        element_type=element_type,
                        pressure_drop_kpa=component.params.get("pressure_drop_kpa", default_pressure_drop),
                    )
                )

        static_head = 0.0 if values.loop_type == "closed" else values.static_head_m
        has_open_tank = values.loop_type == "open"
        return SeriesWaterNetwork(
            pump=pump,
            pipes=pipes,
            valves=valves,
            resistances=resistances,
            fluid=WATER_20C,
            static_head_m=static_head,
            has_open_tank=has_open_tank,
            tank_pressure_kpa=0.0,
            outlet_pressure_kpa=0.0,
        )

    def _component_name_prefix(self, component_type: str) -> str:
        return {
            "filter": "Filter",
            "heat_exchanger": "Heat Exchanger",
            "load": "Load",
        }.get(component_type, component_type.title())

    def _flow_to_m3_s(self, flow_value: float, flow_unit: str) -> float:
        if flow_unit == "lpm":
            return flow_value / 60000
        return flow_value / 3600

    def _make_pump_from_values(self, name: str, values) -> Pump:
        return Pump(
            name=name,
            operating_hz=values.operating_hz,
            curve_points=[
                PumpCurvePoint(30, values.pump_30_shutoff_head, self._flow_to_m3_s(values.pump_30_flow, values.pump_30_flow_unit), values.pump_30_head),
                PumpCurvePoint(40, values.pump_40_shutoff_head, self._flow_to_m3_s(values.pump_40_flow, values.pump_40_flow_unit), values.pump_40_head),
                PumpCurvePoint(50, values.pump_50_shutoff_head, self._flow_to_m3_s(values.pump_50_flow, values.pump_50_flow_unit), values.pump_50_head),
                PumpCurvePoint(60, values.pump_60_shutoff_head, self._flow_to_m3_s(values.pump_60_flow, values.pump_60_flow_unit), values.pump_60_head),
            ],
        )

    def _make_pump_from_component(self, name: str, params: dict, values) -> Pump:
        return Pump(
            name=name,
            operating_hz=params.get("operating_hz", values.operating_hz),
            curve_points=[
                PumpCurvePoint(30, params.get("pump_30_shutoff_head", values.pump_30_shutoff_head), self._flow_to_m3_s(params.get("pump_30_flow", values.pump_30_flow), params.get("pump_30_flow_unit", values.pump_30_flow_unit)), params.get("pump_30_head", values.pump_30_head)),
                PumpCurvePoint(40, params.get("pump_40_shutoff_head", values.pump_40_shutoff_head), self._flow_to_m3_s(params.get("pump_40_flow", values.pump_40_flow), params.get("pump_40_flow_unit", values.pump_40_flow_unit)), params.get("pump_40_head", values.pump_40_head)),
                PumpCurvePoint(50, params.get("pump_50_shutoff_head", values.pump_50_shutoff_head), self._flow_to_m3_s(params.get("pump_50_flow", values.pump_50_flow), params.get("pump_50_flow_unit", values.pump_50_flow_unit)), params.get("pump_50_head", values.pump_50_head)),
                PumpCurvePoint(60, params.get("pump_60_shutoff_head", values.pump_60_shutoff_head), self._flow_to_m3_s(params.get("pump_60_flow", values.pump_60_flow), params.get("pump_60_flow_unit", values.pump_60_flow_unit)), params.get("pump_60_head", values.pump_60_head)),
            ],
        )

    def _build_fallback_network(self, values, pump: Pump) -> SeriesWaterNetwork:
        pipes = [
            Pipe(
                name="Pipe-1",
                length_m=values.pipe1_length_m,
                diameter_m=values.pipe1_diameter_mm / 1000,
                roughness_m=values.roughness_mm / 1000,
            ),
            Pipe(
                name="Pipe-2",
                length_m=values.pipe2_length_m,
                diameter_m=values.pipe2_diameter_mm / 1000,
                roughness_m=values.roughness_mm / 1000,
            ),
        ]

        valves = [
            Valve(
                name="Valve-1",
                full_open_pressure_drop_kpa=values.valve_full_open_pressure_drop_kpa,
                reference_flow_m3_s=self._flow_to_m3_s(
                    values.valve_reference_flow,
                    values.valve_reference_flow_unit,
                ),
                opening_percent=values.valve_opening_percent,
            )
        ]

        static_head = 0.0 if values.loop_type == "closed" else values.static_head_m
        has_open_tank = values.loop_type == "open"
        return SeriesWaterNetwork(
            pump=pump,
            pipes=pipes,
            valves=valves,
            fluid=WATER_20C,
            static_head_m=static_head,
            has_open_tank=has_open_tank,
            tank_pressure_kpa=0.0,
            outlet_pressure_kpa=0.0,
        )

    def _component_result_maps(self, result) -> tuple[dict[int, dict], dict[int, dict]]:
        valve_results: dict[int, dict] = {}
        resistance_results: dict[int, dict] = {}
        valve_cursor = 0
        resistance_cursor = 0

        for index, component in enumerate(self.canvas.components):
            if component.component_type == "valve":
                if valve_cursor < len(result.valve_results):
                    valve_results[index] = result.valve_results[valve_cursor]
                valve_cursor += 1
            elif component.component_type in {"filter", "heat_exchanger", "load"}:
                if resistance_cursor < len(result.resistance_results):
                    resistance_results[index] = result.resistance_results[resistance_cursor]
                resistance_cursor += 1

        return valve_results, resistance_results

    def _apply_drawing_pressure_distribution(self, result) -> None:
        if not self.canvas.has_user_model() or not self.canvas.pipes:
            return

        pump_index = next(
            (index for index, component in enumerate(self.canvas.components) if component.component_type == "pump"),
            None,
        )
        if pump_index is None:
            return

        adjacency: dict[tuple[float, float], list[tuple[tuple[float, float], str, int]]] = {}

        def add_edge(a, b, kind: str, index: int) -> None:
            a_key = self.canvas._point_key(a)
            b_key = self.canvas._point_key(b)
            adjacency.setdefault(a_key, []).append((b_key, kind, index))
            adjacency.setdefault(b_key, []).append((a_key, kind, index))

        for index, pipe in enumerate(self.canvas.pipes):
            add_edge(pipe.start, pipe.end, "pipe", index)

        component_port_keys: dict[int, tuple[tuple[float, float], tuple[float, float]]] = {}
        for index, component in enumerate(self.canvas.components):
            left_port, right_port = self.canvas._component_ports(component)
            component_port_keys[index] = (self.canvas._point_key(left_port), self.canvas._point_key(right_port))
            add_edge(left_port, right_port, "component", index)

        pump_left, pump_right = component_port_keys[pump_index]
        current = pump_right
        previous = pump_left
        pressure_kpa = result.pump_pressure_kpa
        valve_results, resistance_results = self._component_result_maps(result)
        visited_edges: set[tuple[str, int]] = {("component", pump_index)}

        max_steps = len(self.canvas.pipes) + len(self.canvas.components) + 4
        for _ in range(max_steps):
            if current == pump_left:
                break

            candidates = [
                edge for edge in adjacency.get(current, [])
                if edge[0] != previous and (edge[1], edge[2]) not in visited_edges
            ]
            if not candidates:
                candidates = [
                    edge for edge in adjacency.get(current, [])
                    if (edge[1], edge[2]) not in visited_edges
                ]
            if not candidates:
                break

            next_node, kind, index = candidates[0]
            visited_edges.add((kind, index))

            if kind == "pipe":
                pipe_result = result.pipe_results[index]
                pressure_drop = pipe_result.get("total_pressure_kpa", pipe_result.get("pressure_loss_kpa", 0.0))
                pipe_result["pressure_in_kpa"] = pressure_kpa
                pipe_result["pressure_out_kpa"] = pressure_kpa - pressure_drop
                pipe_result["display_pressure_kpa"] = pressure_kpa - pressure_drop / 2
                pressure_kpa -= pressure_drop
            else:
                component = self.canvas.components[index]
                if component.component_type == "pump":
                    left_port, right_port = component_port_keys[index]
                    pressure_kpa += result.pump_pressure_kpa if current == left_port and next_node == right_port else -result.pump_pressure_kpa
                elif component.component_type == "valve":
                    valve_result = valve_results.get(index, {})
                    pressure_kpa -= valve_result.get("pressure_drop_kpa") or 0.0
                elif component.component_type in {"filter", "heat_exchanger", "load"}:
                    resistance_result = resistance_results.get(index, {})
                    pressure_kpa -= resistance_result.get("pressure_drop_kpa", 0.0)
                elif component.component_type == "tank":
                    pressure_kpa = 0.0

            previous, current = current, next_node

    def run_calculation(self):
        try:
            network = self.build_network_from_ui()
            result = solve_operating_point(network)
            self._apply_drawing_pressure_distribution(result)

            summary = {
                "flow_m3_h": result.flow_m3_h,
                "pump_head_m": result.pump_head_m,
                "pump_pressure_kpa": result.pump_pressure_kpa,
                "tank_pressure_kpa": result.tank_pressure_kpa,
            }
            self.canvas.set_result_summary(summary, result.pipe_results)

            lines = []
            lines.append("[Operating Point]")
            lines.append(f"Loop Type     : {self.property_panel.get_values().loop_type}")
            lines.append(f"Model         : {self.canvas.model_summary()}")
            lines.append(f"Flow          : {result.flow_m3_h:.3f} m3/h")
            lines.append(f"Pump Head     : {result.pump_head_m:.3f} m")
            lines.append(f"System Head   : {result.system_head_m:.3f} m")
            lines.append(f"Pump Pressure : {result.pump_pressure_kpa:.3f} kPa")
            if result.tank_pressure_kpa is not None:
                lines.append(f"Tank Pressure : {result.tank_pressure_kpa:.3f} kPa(g)")
            lines.append("")

            lines.append("[Pipe Results]")
            for pipe in result.pipe_results:
                pressure_kpa = pipe.get("display_pressure_kpa", pipe["total_pressure_kpa"])
                lines.append(
                    f"{pipe['name']}: "
                    f"L={pipe['length_m']:.2f} m, "
                    f"D={pipe['diameter_m'] * 1000:.1f} mm, "
                    f"Flow={pipe['flow_lpm']:.1f} LPM, "
                    f"Pressure={pressure_kpa:.2f} kPa "
                    f"(in={pipe.get('pressure_in_kpa', pressure_kpa):.2f}, "
                    f"out={pipe.get('pressure_out_kpa', pressure_kpa):.2f}, "
                    f"loss={pipe['pressure_loss_kpa']:.2f} kPa, elev={pipe['elevation_head_m']:.2f} m)"
                )

            lines.append("")
            lines.append("[Valve Results]")
            if result.valve_results:
                for valve in result.valve_results:
                    if valve.get("is_closed"):
                        lines.append(
                            f"{valve['name']}: Opening=0.0 %, CLOSED, Flow=0 LPM"
                        )
                    else:
                        lines.append(
                            f"{valve['name']}: "
                            f"Opening={valve['opening_percent']:.1f} %, "
                            f"FullOpenDrop={valve['full_open_pressure_drop_kpa']:.2f} kPa, "
                            f"RefFlow={valve['reference_flow_lpm']:.1f} LPM, "
                            f"PressureDrop={valve['pressure_drop_kpa']:.2f} kPa, "
                            f"HeadLoss={valve['head_loss_m']:.3f} m"
                        )
            else:
                lines.append("No valves in the calculated model.")

            lines.append("")
            lines.append("[Resistance Element Results]")
            if result.resistance_results:
                for item in result.resistance_results:
                    lines.append(
                        f"{item['name']}: "
                        f"Type={item['element_type']}, "
                        f"PressureDrop={item['pressure_drop_kpa']:.2f} kPa, "
                        f"HeadLoss={item['head_loss_m']:.3f} m"
                    )
            else:
                lines.append("No filter, heat exchanger, or load losses in the calculated model.")

            self.result_text.setPlainText("\n".join(lines))

        except ValueError as exc:
            self.canvas.set_result_summary(None)
            self.result_text.setPlainText(f"[Input Error]\n{exc}")
            QMessageBox.warning(self, "Input Error", str(exc))
        except Exception:
            err = traceback.format_exc()
            self.canvas.set_result_summary(None)
            self.result_text.setPlainText(err)

            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Critical)
            msg.setWindowTitle("Calculation Error")
            msg.setText("An unexpected error occurred during calculation.")
            msg.setDetailedText(err)
            msg.exec()
