from dataclasses import dataclass, field
from math import hypot
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget


@dataclass
class PipeSegment:
    start: QPointF
    end: QPointF
    length_m: float = 50.0
    diameter_mm: float = 100.0
    roughness_mm: float = 0.15
    orientation: str = "horizontal"
    vertical_height_m: float = 0.0

    def length_px(self) -> float:
        return hypot(self.end.x() - self.start.x(), self.end.y() - self.start.y())


@dataclass
class ComponentSymbol:
    component_type: str
    position: QPointF
    params: dict[str, Any] = field(default_factory=dict)


class SystemCanvas(QWidget):
    drawing_changed = Signal()
    selection_changed = Signal()
    tool_changed = Signal(str)
    loop_status_changed = Signal(bool)

    TOOL_SELECT = "select"
    TOOL_PIPE = "pipe"
    COMPONENT_TOOLS = {"pump", "valve", "filter", "heat_exchanger", "load", "tank"}
    GRID_STEP = 20
    SNAP_RADIUS = 22

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(420)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        self.active_tool = self.TOOL_SELECT
        self.loop_type = "open"
        self.result_summary = None
        self.pipe_results = []
        self.pipes: list[PipeSegment] = []
        self.components: list[ComponentSymbol] = []

        self._pipe_start: QPointF | None = None
        self._preview_end: QPointF | None = None
        self._selected_kind: str | None = None
        self._selected_index: int | None = None
        self._drag_offset = QPointF(0, 0)
        self._label_offsets: dict[str, QPointF] = {}
        self._label_rects: dict[str, QRectF] = {}
        self._dragging_label_key: str | None = None
        self._label_drag_offset = QPointF(0, 0)
        self._last_closed_loop_complete = False

        self.update()

    def set_tool(self, tool: str) -> None:
        self.active_tool = tool
        self._pipe_start = None
        self._preview_end = None
        self.update()
        self.tool_changed.emit(tool)

    def set_loop_type(self, loop_type: str) -> None:
        self.loop_type = loop_type
        self.update()
        self._emit_loop_status_if_needed()

    def set_result_summary(self, result_summary: dict | None, pipe_results: list | None = None) -> None:
        self.result_summary = result_summary
        self.pipe_results = pipe_results or []
        self.update()

    def clear_drawing(self) -> None:
        self.pipes.clear()
        self.components.clear()
        self.result_summary = None
        self.pipe_results = []
        self._selected_kind = None
        self._selected_index = None
        self.update()
        self.drawing_changed.emit()
        self.selection_changed.emit()
        self._emit_loop_status_if_needed()

    def has_user_model(self) -> bool:
        return bool(self.pipes or self.components)

    def component_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for component in self.components:
            counts[component.component_type] = counts.get(component.component_type, 0) + 1
        return counts

    def model_summary(self) -> str:
        counts = self.component_counts()
        parts = [f"pipes={len(self.pipes)}"]
        for key in ("tank", "pump", "valve", "filter", "heat_exchanger", "load"):
            if counts.get(key):
                parts.append(f"{key}={counts[key]}")
        return ", ".join(parts)

    def mousePressEvent(self, event):
        self.setFocus()
        pos = event.position()

        if event.button() != Qt.LeftButton:
            return

        label_key = self._hit_test_label(pos)
        if label_key is not None:
            self._dragging_label_key = label_key
            current_offset = self._label_offsets.get(label_key, QPointF(0, 0))
            label_center = self._label_rects[label_key].center()
            self._label_drag_offset = QPointF(label_center.x(), label_center.y()) - pos
            self._label_offsets[label_key] = current_offset
            return

        if self.active_tool == self.TOOL_PIPE:
            self._pipe_start = self._snap_free_point(pos)
            self._preview_end = self._pipe_start
            return

        if self.active_tool in self.COMPONENT_TOOLS:
            self.components.append(self._make_component(self.active_tool, self._snap_component_position(pos)))
            self._selected_kind = "component"
            self._selected_index = len(self.components) - 1
            self.set_tool(self.TOOL_SELECT)
            self.update()
            self.drawing_changed.emit()
            self.selection_changed.emit()
            return

        self._selected_kind, self._selected_index = self._hit_test(pos)
        if self._selected_kind == "component" and self._selected_index is not None:
            component = self.components[self._selected_index]
            self._drag_offset = component.position - pos
        self.update()
        self.selection_changed.emit()

    def mouseMoveEvent(self, event):
        pos = event.position()

        if self._dragging_label_key is not None and event.buttons() & Qt.LeftButton:
            base_pos = self._label_base_position(self._dragging_label_key)
            if base_pos is not None:
                target_center = pos + self._label_drag_offset
                self._label_offsets[self._dragging_label_key] = target_center - base_pos
                self.update()
            return

        if self.active_tool == self.TOOL_PIPE and self._pipe_start is not None:
            self._preview_end = self._snap_pipe_end(pos, self._pipe_start)
            self.update()
            return

        if (
            self.active_tool == self.TOOL_SELECT
            and self._selected_kind == "component"
            and self._selected_index is not None
            and event.buttons() & Qt.LeftButton
        ):
            if self._component_is_snapped(self._selected_index):
                return
            self.components[self._selected_index].position = self._snap_component_position(
                pos + self._drag_offset,
                ignore_component_index=self._selected_index,
            )
            self.update()
            self.drawing_changed.emit()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return

        if self._dragging_label_key is not None:
            self._dragging_label_key = None
            return

        if self.active_tool == self.TOOL_PIPE and self._pipe_start is not None:
            end = self._snap_pipe_end(event.position(), self._pipe_start)
            segment = PipeSegment(self._pipe_start, end)
            if segment.length_px() >= 12:
                self.pipes.append(segment)
                self._selected_kind = "pipe"
                self._selected_index = len(self.pipes) - 1
                self.drawing_changed.emit()
                self.selection_changed.emit()
                self.set_tool(self.TOOL_SELECT)
                self._emit_loop_status_if_needed()
            self._pipe_start = None
            self._preview_end = None
            self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selected()
            return
        super().keyPressEvent(event)

    def delete_selected(self) -> None:
        if self._selected_kind == "pipe" and self._selected_index is not None:
            if 0 <= self._selected_index < len(self.pipes):
                del self.pipes[self._selected_index]
        elif self._selected_kind == "component" and self._selected_index is not None:
            if 0 <= self._selected_index < len(self.components):
                del self.components[self._selected_index]
        self._selected_kind = None
        self._selected_index = None
        self.update()
        self.drawing_changed.emit()
        self.selection_changed.emit()
        self._emit_loop_status_if_needed()

    def element_entries(self) -> list[tuple[str, str]]:
        entries = []
        for index in range(len(self.pipes)):
            entries.append((f"pipe:{index}", f"Pipe-{index + 1}"))
        for index, _component in enumerate(self.components):
            entries.append((f"component:{index}", self._component_label(index)))
        return entries

    def selected_key(self) -> str | None:
        if self._selected_kind is None or self._selected_index is None:
            return None
        return f"{self._selected_kind}:{self._selected_index}"

    def selected_label(self) -> str:
        if self._selected_kind == "pipe" and self._selected_index is not None:
            return f"Pipe-{self._selected_index + 1}"
        if self._selected_kind == "component" and self._selected_index is not None:
            return self._component_label(self._selected_index)
        return "None"

    def select_element(self, key: str | None) -> None:
        if not key:
            self._selected_kind = None
            self._selected_index = None
            self.update()
            self.selection_changed.emit()
            return

        kind, raw_index = key.split(":", 1)
        index = int(raw_index)
        if kind == "pipe" and 0 <= index < len(self.pipes):
            self._selected_kind = kind
            self._selected_index = index
        elif kind == "component" and 0 <= index < len(self.components):
            self._selected_kind = kind
            self._selected_index = index
        else:
            self._selected_kind = None
            self._selected_index = None
        self.update()
        self.selection_changed.emit()

    def selected_element_data(self) -> dict[str, Any] | None:
        if self._selected_kind == "pipe" and self._selected_index is not None:
            pipe = self.pipes[self._selected_index]
            return {
                "kind": "pipe",
                "label": self.selected_label(),
                "length_m": pipe.length_m,
                "diameter_mm": pipe.diameter_mm,
                "roughness_mm": pipe.roughness_mm,
                "orientation": pipe.orientation,
                "vertical_height_m": pipe.vertical_height_m,
            }
        if self._selected_kind == "component" and self._selected_index is not None:
            component = self.components[self._selected_index]
            data = {"kind": component.component_type, "label": self.selected_label()}
            data.update(component.params)
            return data
        return None

    def update_selected_properties(self, values: dict[str, float]) -> None:
        if self._selected_kind == "pipe" and self._selected_index is not None:
            pipe = self.pipes[self._selected_index]
            if "length_m" in values:
                pipe.length_m = values["length_m"]
            if "diameter_mm" in values:
                pipe.diameter_mm = values["diameter_mm"]
            if "roughness_mm" in values:
                pipe.roughness_mm = values["roughness_mm"]
            if "orientation" in values:
                pipe.orientation = str(values["orientation"])
                if pipe.orientation != "vertical":
                    pipe.vertical_height_m = 0.0
            if "vertical_height_m" in values and pipe.orientation == "vertical":
                pipe.vertical_height_m = values["vertical_height_m"]
        elif self._selected_kind == "component" and self._selected_index is not None:
            self.components[self._selected_index].params.update(values)
        self.update()
        self.drawing_changed.emit()

    def is_closed_loop_complete(self) -> bool:
        graph, _point_refs = self._build_connectivity_graph()

        if not graph or len(self.pipes) < 3:
            return False

        if any(len(neighbors) != 2 for neighbors in graph.values()):
            return False

        visited = set()
        stack = [next(iter(graph))]
        while stack:
            node = stack.pop()
            if node in visited:
                continue
            visited.add(node)
            stack.extend(graph[node] - visited)

        return len(visited) == len(graph)

    def _emit_loop_status_if_needed(self) -> None:
        complete = self.loop_type == "closed" and self.is_closed_loop_complete()
        if complete != self._last_closed_loop_complete:
            self._last_closed_loop_complete = complete
            self.loop_status_changed.emit(complete)

    def _point_key(self, point: QPointF) -> tuple[float, float]:
        return (round(point.x(), 3), round(point.y(), 3))

    def _build_connectivity_graph(self) -> tuple[dict[tuple[float, float], set[tuple[float, float]]], dict[tuple[float, float], list[str]]]:
        graph: dict[tuple[float, float], set[tuple[float, float]]] = {}
        point_refs: dict[tuple[float, float], list[str]] = {}

        def add_point(point: QPointF, label: str) -> tuple[float, float]:
            key = self._point_key(point)
            graph.setdefault(key, set())
            point_refs.setdefault(key, [])
            if label not in point_refs[key]:
                point_refs[key].append(label)
            return key

        def add_edge(a: QPointF, b: QPointF) -> None:
            a_key = self._point_key(a)
            b_key = self._point_key(b)
            if a_key == b_key:
                return
            graph.setdefault(a_key, set()).add(b_key)
            graph.setdefault(b_key, set()).add(a_key)

        for index, component in enumerate(self.components):
            label = self._component_label(index)
            ports = self._component_ports(component)
            add_point(ports[0], f"{label} left port")
            add_point(ports[1], f"{label} right port")
            add_edge(ports[0], ports[1])

        for index, pipe in enumerate(self.pipes):
            add_point(pipe.start, f"Pipe-{index + 1} start")
            add_point(pipe.end, f"Pipe-{index + 1} end")
            add_edge(pipe.start, pipe.end)

        return graph, point_refs

    def _make_component(self, component_type: str, position: QPointF) -> ComponentSymbol:
        defaults = {
            "pump": {
                "operating_hz": 60.0,
                "pump_30_shutoff_head": 22.5,
                "pump_30_flow": 25.0,
                "pump_30_flow_unit": "m3_h",
                "pump_30_head": 15.0,
                "pump_40_shutoff_head": 33.0,
                "pump_40_flow": 35.0,
                "pump_40_flow_unit": "m3_h",
                "pump_40_head": 22.0,
                "pump_50_shutoff_head": 42.0,
                "pump_50_flow": 45.0,
                "pump_50_flow_unit": "m3_h",
                "pump_50_head": 28.0,
                "pump_60_shutoff_head": 45.0,
                "pump_60_flow": 50.0,
                "pump_60_flow_unit": "m3_h",
                "pump_60_head": 30.0,
            },
            "valve": {
                "full_open_pressure_drop_kpa": 10.0,
                "reference_flow": 50.0,
                "reference_flow_unit": "m3_h",
                "opening_percent": 100.0,
            },
            "filter": {"pressure_drop_kpa": 30.0},
            "heat_exchanger": {"pressure_drop_kpa": 50.0},
            "load": {"pressure_drop_kpa": 40.0},
            "tank": {},
        }
        return ComponentSymbol(component_type, position, defaults.get(component_type, {}).copy())

    def _component_label(self, index: int) -> str:
        component = self.components[index]
        prefixes = {
            "pump": "Pump",
            "valve": "Valve",
            "filter": "Filter",
            "heat_exchanger": "HX",
            "load": "Load",
            "tank": "Tank",
        }
        order = 1
        for previous in self.components[:index]:
            if previous.component_type == component.component_type:
                order += 1
        return f"{prefixes.get(component.component_type, component.component_type)}-{order}"

    def _hit_test(self, pos: QPointF) -> tuple[str | None, int | None]:
        for index in range(len(self.components) - 1, -1, -1):
            if hypot(
                self.components[index].position.x() - pos.x(),
                self.components[index].position.y() - pos.y(),
            ) <= 28:
                return "component", index

        for index, pipe in enumerate(self.pipes):
            if self._distance_to_segment(pos, pipe.start, pipe.end) <= 8:
                return "pipe", index

        return None, None

    def _hit_test_label(self, pos: QPointF) -> str | None:
        for key, rect in reversed(list(self._label_rects.items())):
            if rect.adjusted(-3, -3, 3, 3).contains(pos):
                return key
        return None

    def connection_warnings(self) -> list[str]:
        warnings = []
        for index, component in enumerate(self.components):
            if not self._component_has_connection(index):
                warnings.append(f"{self._component_label(index)} is not connected to a pipe or another element.")

        endpoints = []
        for pipe in self.pipes:
            endpoints.extend([pipe.start, pipe.end])

        for i, point in enumerate(endpoints):
            for other in endpoints[i + 1:]:
                distance = hypot(point.x() - other.x(), point.y() - other.y())
                if 1.0 < distance <= self.SNAP_RADIUS:
                    warnings.append("Two pipe endpoints are close but not snapped together.")
                    return warnings
        return warnings

    def closed_loop_warnings(self) -> list[str]:
        warnings = []

        if len(self.pipes) < 3:
            warnings.append("Closed loop needs at least three pipe segments.")

        graph, point_refs = self._build_connectivity_graph()
        for index, pipe in enumerate(self.pipes):
            if self._point_key(pipe.start) == self._point_key(pipe.end):
                warnings.append(f"Pipe-{index + 1} has the same start and end point.")

        for point, refs in point_refs.items():
            degree = len(graph.get(point, set()))
            if degree == 0:
                warnings.append(f"{', '.join(refs)} is isolated.")
            elif degree == 1:
                warnings.append(f"{', '.join(refs)} is an open pipe end.")
            elif degree > 2:
                warnings.append(f"{', '.join(refs)} is a branch point, not a single closed loop.")

        if graph:
            visited = set()
            stack = [next(iter(graph))]
            while stack:
                node = stack.pop()
                if node in visited:
                    continue
                visited.add(node)
                stack.extend(graph[node] - visited)

            disconnected_refs = []
            for point, refs in point_refs.items():
                if point not in visited:
                    disconnected_refs.extend(refs)
            if disconnected_refs:
                warnings.append("Disconnected pipe group: " + ", ".join(disconnected_refs))

        for index, component in enumerate(self.components):
            disconnected_ports = []
            for side, port in zip(("left", "right"), self._component_ports(component)):
                if not self._port_is_connected(port, owner_index=index):
                    disconnected_ports.append(side)
            if disconnected_ports:
                warnings.append(
                    f"{self._component_label(index)} has unconnected port(s): {', '.join(disconnected_ports)}."
                )

        return warnings

    def _component_has_connection(self, component_index: int) -> bool:
        component = self.components[component_index]
        for port in self._component_ports(component):
            if self._port_is_connected(port, owner_index=component_index):
                return True
        return False

    def _component_is_snapped(self, component_index: int) -> bool:
        component = self.components[component_index]
        for port in self._component_ports(component):
            if self._port_is_connected(port, owner_index=component_index):
                return True
        return False

    def _port_is_connected(self, port: QPointF, owner_index: int | None = None) -> bool:
        port_key = self._point_key(port)
        for pipe in self.pipes:
            if self._point_key(pipe.start) == port_key or self._point_key(pipe.end) == port_key:
                return True
        for other_index, other_component in enumerate(self.components):
            if owner_index is not None and other_index == owner_index:
                continue
            for other_port in self._component_ports(other_component):
                if self._point_key(other_port) == port_key:
                    return True
        return False

    def _snap_component_position(self, pos: QPointF, ignore_component_index: int | None = None) -> QPointF:
        best_center = None
        best_distance = self.SNAP_RADIUS

        for offset in self._component_port_offsets():
            port_position = pos + offset
            connection = self._nearest_connection_point(
                port_position,
                ignore_component_index=ignore_component_index,
            )
            if connection is None:
                continue
            distance = hypot(port_position.x() - connection.x(), port_position.y() - connection.y())
            if distance <= best_distance:
                best_center = connection - offset
                best_distance = distance

        if best_center is not None:
            return best_center
        return self._snap_to_grid(pos)

    def _snap_pipe_end(self, pos: QPointF, anchor: QPointF) -> QPointF:
        connection = self._nearest_connection_point(pos)
        if connection is not None and self._is_allowed_direction(anchor, connection):
            return connection
        return self._constrain_to_orthogonal_or_diagonal(anchor, self._snap_to_grid(pos))

    def _snap_free_point(self, pos: QPointF) -> QPointF:
        connection = self._nearest_connection_point(pos)
        if connection is not None:
            return connection
        return self._snap_to_grid(pos)

    def _nearest_connection_point(
        self,
        pos: QPointF,
        ignore_component_index: int | None = None,
    ) -> QPointF | None:
        nearest = None
        nearest_distance = self.SNAP_RADIUS

        for pipe in self.pipes:
            candidates = [pipe.start, pipe.end]
            for candidate in candidates:
                distance = hypot(pos.x() - candidate.x(), pos.y() - candidate.y())
                if distance <= nearest_distance:
                    nearest = QPointF(candidate)
                    nearest_distance = distance

        for index, component in enumerate(self.components):
            if ignore_component_index is not None and index == ignore_component_index:
                continue
            for candidate in self._component_ports(component):
                distance = hypot(pos.x() - candidate.x(), pos.y() - candidate.y())
                if distance <= nearest_distance:
                    nearest = QPointF(candidate)
                    nearest_distance = distance
        return nearest

    def _component_port_offsets(self) -> list[QPointF]:
        return [QPointF(-30, 0), QPointF(30, 0)]

    def _component_ports(self, component: ComponentSymbol) -> list[QPointF]:
        return [component.position + offset for offset in self._component_port_offsets()]

    def _pipe_endpoint_is_connected(self, pipe_index: int, point: QPointF) -> bool:
        point_key = self._point_key(point)
        for other_index, pipe in enumerate(self.pipes):
            if other_index == pipe_index:
                continue
            if self._point_key(pipe.start) == point_key or self._point_key(pipe.end) == point_key:
                return True

        for component in self.components:
            for port in self._component_ports(component):
                if self._point_key(port) == point_key:
                    return True

        return False

    def _nearest_pipe_point(self, pos: QPointF) -> QPointF | None:
        nearest = None
        nearest_distance = self.SNAP_RADIUS
        for pipe in self.pipes:
            point = self._nearest_point_on_segment(pos, pipe.start, pipe.end)
            distance = hypot(pos.x() - point.x(), pos.y() - point.y())
            if distance <= nearest_distance:
                nearest = point
                nearest_distance = distance
        return nearest

    def _nearest_point_on_segment(self, point: QPointF, start: QPointF, end: QPointF) -> QPointF:
        sx, sy = start.x(), start.y()
        ex, ey = end.x(), end.y()
        px, py = point.x(), point.y()
        dx = ex - sx
        dy = ey - sy

        if dx == 0 and dy == 0:
            return QPointF(start)

        t = max(0.0, min(1.0, ((px - sx) * dx + (py - sy) * dy) / (dx * dx + dy * dy)))
        return QPointF(sx + t * dx, sy + t * dy)

    def _snap_to_grid(self, pos: QPointF) -> QPointF:
        return QPointF(
            round(pos.x() / self.GRID_STEP) * self.GRID_STEP,
            round(pos.y() / self.GRID_STEP) * self.GRID_STEP,
        )

    def _is_allowed_direction(self, start: QPointF, end: QPointF) -> bool:
        dx = abs(end.x() - start.x())
        dy = abs(end.y() - start.y())
        if dx < 1 and dy < 1:
            return True
        return dx < 1 or dy < 1 or abs(dx - dy) < 1

    def _constrain_to_orthogonal_or_diagonal(self, start: QPointF, end: QPointF) -> QPointF:
        dx = end.x() - start.x()
        dy = end.y() - start.y()

        if abs(dx) < 1 and abs(dy) < 1:
            return QPointF(start)

        if abs(dx) > abs(dy) * 2:
            return QPointF(start.x() + dx, start.y())
        if abs(dy) > abs(dx) * 2:
            return QPointF(start.x(), start.y() + dy)

        diagonal = min(abs(dx), abs(dy))
        return QPointF(
            start.x() + diagonal * (1 if dx >= 0 else -1),
            start.y() + diagonal * (1 if dy >= 0 else -1),
        )

    def _distance_to_segment(self, point: QPointF, start: QPointF, end: QPointF) -> float:
        sx, sy = start.x(), start.y()
        ex, ey = end.x(), end.y()
        px, py = point.x(), point.y()
        dx = ex - sx
        dy = ey - sy

        if dx == 0 and dy == 0:
            return hypot(px - sx, py - sy)

        t = max(0.0, min(1.0, ((px - sx) * dx + (py - sy) * dy) / (dx * dx + dy * dy)))
        nearest_x = sx + t * dx
        nearest_y = sy + t * dy
        return hypot(px - nearest_x, py - nearest_y)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self._label_rects.clear()

        painter.fillRect(self.rect(), QColor("#fbfbfb"))
        self._draw_grid(painter)
        self._draw_loop_badge(painter)
        self._draw_pipes(painter)
        self._draw_components(painter)
        self._draw_preview(painter)
        self._draw_result_overlay(painter)

        painter.end()

    def _draw_grid(self, painter: QPainter) -> None:
        painter.setPen(QPen(QColor("#e9edf2"), 1))
        step = 40
        for x in range(0, self.width(), step):
            painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), step):
            painter.drawLine(0, y, self.width(), y)

    def _draw_loop_badge(self, painter: QPainter) -> None:
        label = "Open loop" if self.loop_type == "open" else "Closed loop"
        painter.setPen(QPen(QColor("#2f3b45"), 1))
        painter.setBrush(QBrush(QColor("#eef4f8")))
        painter.drawRoundedRect(QRectF(18, 14, 118, 28), 6, 6)
        painter.drawText(QRectF(18, 14, 118, 28), Qt.AlignCenter, label)

    def _draw_pipes(self, painter: QPainter) -> None:
        closed_complete = self.loop_type == "closed" and self.is_closed_loop_complete()
        pipe_color = "#278a4b" if closed_complete else "#355C7D"
        selected_pipe_color = "#1f9f63" if closed_complete else "#1f6f9f"
        for index, pipe in enumerate(self.pipes):
            selected = self._selected_kind == "pipe" and self._selected_index == index
            painter.setPen(QPen(QColor(selected_pipe_color if selected else pipe_color), 9 if selected else 7))
            painter.drawLine(pipe.start, pipe.end)
            painter.setPen(QPen(QColor("#1f3b57"), 1))
            painter.setBrush(QBrush(QColor("#2fa866" if self._pipe_endpoint_is_connected(index, pipe.start) else "#ffffff")))
            painter.drawEllipse(pipe.start, 4, 4)
            painter.setBrush(QBrush(QColor("#2fa866" if self._pipe_endpoint_is_connected(index, pipe.end) else "#ffffff")))
            painter.drawEllipse(pipe.end, 4, 4)

            if index < len(self.pipe_results):
                result = self.pipe_results[index]
                mid = QPointF((pipe.start.x() + pipe.end.x()) / 2, (pipe.start.y() + pipe.end.y()) / 2)
                pressure_kpa = result.get("display_pressure_kpa", result["total_pressure_kpa"])
                text = f"{pressure_kpa:.1f} kPa, {result['flow_lpm']:.1f} LPM"
                self._draw_info_label(painter, f"pipe-result:{index}", mid + QPointF(0, -28), text)

            mid = QPointF((pipe.start.x() + pipe.end.x()) / 2, (pipe.start.y() + pipe.end.y()) / 2)
            self._draw_tag_label(painter, f"pipe-label:{index}", mid + QPointF(0, 24), f"Pipe-{index + 1}")

    def _draw_components(self, painter: QPainter) -> None:
        for index, component in enumerate(self.components):
            selected = self._selected_kind == "component" and self._selected_index == index
            self._draw_component(painter, component, selected, self._component_label(index))

    def _draw_component(self, painter: QPainter, component: ComponentSymbol, selected: bool, element_label: str) -> None:
        pos = component.position
        color_map = {
            "pump": "#C7F0DB",
            "valve": "#FFE0B2",
            "filter": "#D7E7FF",
            "heat_exchanger": "#FFD7DF",
            "load": "#E6D7FF",
            "tank": "#DDEEFF",
        }
        label_map = {
            "pump": "P",
            "valve": "V",
            "filter": "F",
            "heat_exchanger": "HX",
            "load": "LOAD",
            "tank": "TANK",
        }

        painter.setPen(QPen(QColor("#1f6f9f" if selected else "#333333"), 3 if selected else 2))
        painter.setBrush(QBrush(QColor(color_map.get(component.component_type, "#eeeeee"))))

        if component.component_type == "pump":
            painter.drawEllipse(QRectF(pos.x() - 24, pos.y() - 24, 48, 48))
            painter.drawPolygon(QPolygonF([
                QPointF(pos.x() - 6, pos.y() - 12),
                QPointF(pos.x() + 14, pos.y()),
                QPointF(pos.x() - 6, pos.y() + 12),
            ]))
        elif component.component_type == "valve":
            left_triangle = QPolygonF([
                QPointF(pos.x() - 18, pos.y() - 13),
                QPointF(pos.x(), pos.y()),
                QPointF(pos.x() - 18, pos.y() + 13),
            ])
            right_triangle = QPolygonF([
                QPointF(pos.x() + 18, pos.y() - 13),
                QPointF(pos.x(), pos.y()),
                QPointF(pos.x() + 18, pos.y() + 13),
            ])
            painter.drawPolygon(left_triangle)
            painter.drawPolygon(right_triangle)
        elif component.component_type == "filter":
            painter.drawRect(QRectF(pos.x() - 24, pos.y() - 18, 48, 36))
            for offset in (-12, 0, 12):
                painter.drawLine(QPointF(pos.x() + offset, pos.y() - 14), QPointF(pos.x() + offset + 10, pos.y() + 14))
        elif component.component_type == "heat_exchanger":
            painter.drawRoundedRect(QRectF(pos.x() - 28, pos.y() - 18, 56, 36), 4, 4)
            painter.drawLine(QPointF(pos.x() - 20, pos.y() - 8), QPointF(pos.x() + 20, pos.y() - 8))
            painter.drawLine(QPointF(pos.x() - 20, pos.y() + 8), QPointF(pos.x() + 20, pos.y() + 8))
        elif component.component_type == "load":
            painter.drawRoundedRect(QRectF(pos.x() - 28, pos.y() - 20, 56, 40), 4, 4)
            painter.drawLine(QPointF(pos.x() - 18, pos.y()), QPointF(pos.x() - 8, pos.y() - 10))
            painter.drawLine(QPointF(pos.x() - 8, pos.y() - 10), QPointF(pos.x() + 8, pos.y() + 10))
            painter.drawLine(QPointF(pos.x() + 8, pos.y() + 10), QPointF(pos.x() + 18, pos.y()))
        else:
            painter.drawRect(QRectF(pos.x() - 26, pos.y() - 24, 52, 48))
            painter.drawLine(QPointF(pos.x() - 20, pos.y() - 6), QPointF(pos.x() + 20, pos.y() - 6))
            painter.drawLine(QPointF(pos.x() - 16, pos.y() + 2), QPointF(pos.x() + 16, pos.y() + 2))

        self._draw_component_ports(painter, component)

        painter.setPen(QPen(QColor("#111111"), 1))
        painter.setFont(QFont("Arial", 9))
        painter.drawText(QRectF(pos.x() - 36, pos.y() + 26, 72, 18), Qt.AlignCenter, label_map[component.component_type])
        component_index = self.components.index(component)
        self._draw_tag_label(painter, f"component-label:{component_index}", pos + QPointF(0, -34), element_label)

    def _draw_preview(self, painter: QPainter) -> None:
        if self._pipe_start is None or self._preview_end is None:
            return
        painter.setBrush(QBrush(QColor("#5d9cec")))
        painter.setPen(QPen(QColor("#5d9cec"), 1))
        painter.drawEllipse(self._pipe_start, 4, 4)
        painter.drawEllipse(self._preview_end, 4, 4)
        painter.setPen(QPen(QColor("#5d9cec"), 5, Qt.DashLine))
        painter.drawLine(self._pipe_start, self._preview_end)

    def _draw_component_ports(self, painter: QPainter, component: ComponentSymbol) -> None:
        for port in self._component_ports(component):
            snapped = self._port_is_snapped(port, component)
            painter.setPen(QPen(QColor("#145c38" if snapped else "#1f3b57"), 1))
            painter.setBrush(QBrush(QColor("#2fa866" if snapped else "#ffffff")))
            painter.drawEllipse(port, 5, 5)

    def _port_is_snapped(self, port: QPointF, owner: ComponentSymbol) -> bool:
        owner_index = self.components.index(owner)
        return self._port_is_connected(port, owner_index=owner_index)

    def _draw_result_overlay(self, painter: QPainter) -> None:
        font = QFont("Arial", 10)
        painter.setFont(font)

        if self.result_summary:
            lines = [
                f"Flow: {self.result_summary['flow_m3_h']:.2f} m3/h",
                f"Pump Head: {self.result_summary['pump_head_m']:.2f} m",
                f"Pump Pressure: {self.result_summary['pump_pressure_kpa']:.1f} kPa",
            ]
            if self.result_summary.get("tank_pressure_kpa") is not None:
                lines.append(f"Tank Pressure: {self.result_summary['tank_pressure_kpa']:.1f} kPa(g)")
        else:
            lines = [f"Tool: {self.active_tool}", f"Model: {self.model_summary()}"]
            if self.loop_type == "closed" and self.is_closed_loop_complete():
                lines.append("Closed loop complete")

        metrics = QFontMetrics(font)
        text_width = max(metrics.horizontalAdvance(line) for line in lines)
        line_height = metrics.height()
        rect_width = min(max(text_width + 28, 220), max(self.width() - 36, 220))
        rect_height = len(lines) * line_height + 22
        painter.setPen(QPen(QColor("#111111"), 1))
        painter.setBrush(QBrush(QColor(255, 255, 255, 230)))
        painter.drawRoundedRect(QRectF(18, 52, rect_width, rect_height), 6, 6)

        y = 64 + metrics.ascent()
        for line in lines:
            painter.drawText(QPointF(30, y), line)
            y += line_height

    def _draw_info_label(self, painter: QPainter, key: str, base_pos: QPointF, text: str) -> None:
        pos = base_pos + self._label_offsets.get(key, QPointF(0, 0))
        rect = QRectF(pos.x() - 72, pos.y() - 12, 144, 24)
        painter.setPen(QPen(QColor("#2f3b45"), 1))
        painter.setBrush(QBrush(QColor(255, 255, 255, 235)))
        painter.drawRoundedRect(rect, 5, 5)
        painter.setFont(QFont("Arial", 8))
        painter.drawText(rect, Qt.AlignCenter, text)
        self._label_rects[key] = rect

    def _draw_tag_label(self, painter: QPainter, key: str, base_pos: QPointF, text: str) -> None:
        font = QFont("Arial", 8)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        width = metrics.horizontalAdvance(text) + 12
        height = metrics.height() + 6
        pos = base_pos + self._label_offsets.get(key, QPointF(0, 0))
        rect = QRectF(pos.x() - width / 2, pos.y() - height / 2, width, height)
        painter.setPen(QPen(QColor("#2f3b45"), 1))
        painter.setBrush(QBrush(QColor(255, 255, 255, 235)))
        painter.drawRoundedRect(rect, 4, 4)
        painter.drawText(rect, Qt.AlignCenter, text)
        self._label_rects[key] = rect

    def _label_base_position(self, key: str) -> QPointF | None:
        try:
            kind, raw_index = key.rsplit(":", 1)
            index = int(raw_index)
        except ValueError:
            return None

        if kind in {"pipe-label", "pipe-result"}:
            if not (0 <= index < len(self.pipes)):
                return None
            pipe = self.pipes[index]
            mid = QPointF((pipe.start.x() + pipe.end.x()) / 2, (pipe.start.y() + pipe.end.y()) / 2)
            if kind == "pipe-label":
                return mid + QPointF(0, 24)
            return mid + QPointF(0, -28)

        if kind == "component-label":
            if not (0 <= index < len(self.components)):
                return None
            return self.components[index].position + QPointF(0, -34)

        return None
