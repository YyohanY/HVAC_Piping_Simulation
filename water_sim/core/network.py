from dataclasses import dataclass, field
from typing import List

from water_sim.core.fluid import Fluid, WATER_20C
from water_sim.core.pipe import Pipe
from water_sim.core.pump import Pump
from water_sim.core.resistance import ResistanceElement
from water_sim.core.valve import Valve
from water_sim.solver.friction import pressure_to_head_m


@dataclass
class SeriesWaterNetwork:
    """
    First MVP series piping system.

    Reservoir -> Pump -> Pipes/Valves -> Outlet
    """
    pump: Pump
    pipes: List[Pipe] = field(default_factory=list)
    valves: List[Valve] = field(default_factory=list)
    resistances: List[ResistanceElement] = field(default_factory=list)
    fluid: Fluid = WATER_20C
    static_head_m: float = 0.0
    has_open_tank: bool = False
    tank_pressure_kpa: float = 0.0
    outlet_pressure_kpa: float = 0.0

    def validate(self) -> None:
        self.pump.validate()
        for pipe in self.pipes:
            pipe.validate()
        for valve in self.valves:
            valve.validate()
        for resistance in self.resistances:
            resistance.validate()

    def has_closed_valve(self) -> bool:
        return any(valve.is_closed() for valve in self.valves)

    def system_head_m(self, flow_m3_s: float) -> float:
        if flow_m3_s < 0:
            raise ValueError("flow_m3_s must be >= 0.")
        if flow_m3_s > 0 and self.has_closed_valve():
            return float("inf")

        pressure_boundary_head = pressure_to_head_m(
            (self.outlet_pressure_kpa - self.tank_pressure_kpa) * 1000,
            self.fluid.density_kg_m3,
        )
        pipe_loss = sum(pipe.head_loss_m(flow_m3_s, self.fluid) for pipe in self.pipes)
        pipe_elevation_head = sum(pipe.elevation_head_m for pipe in self.pipes)
        valve_loss = sum(valve.head_loss_m(flow_m3_s, self.fluid) for valve in self.valves)
        resistance_loss = sum(item.head_loss_m(flow_m3_s, self.fluid) for item in self.resistances)
        return pressure_boundary_head + self.static_head_m + pipe_elevation_head + pipe_loss + valve_loss + resistance_loss
