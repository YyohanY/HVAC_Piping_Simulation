from dataclasses import dataclass

from water_sim.core.fluid import Fluid
from water_sim.solver.friction import pressure_to_head_m


@dataclass
class Valve:
    name: str
    full_open_pressure_drop_kpa: float = 10.0
    reference_flow_m3_s: float = 50.0 / 3600
    opening_percent: float = 100.0

    def validate(self) -> None:
        if self.full_open_pressure_drop_kpa < 0:
            raise ValueError(f"{self.name}: full_open_pressure_drop_kpa must be >= 0.")
        if self.reference_flow_m3_s <= 0:
            raise ValueError(f"{self.name}: reference_flow_m3_s must be > 0.")
        if not (0 <= self.opening_percent <= 100):
            raise ValueError(f"{self.name}: opening_percent must be between 0 and 100.")

    def is_closed(self) -> bool:
        self.validate()
        return self.opening_percent <= 0

    def pressure_drop_kpa(self, flow_m3_s: float) -> float:
        self.validate()

        if flow_m3_s <= 0:
            return 0.0
        if self.is_closed():
            return float("inf")

        opening_fraction = self.opening_percent / 100.0
        flow_ratio = flow_m3_s / self.reference_flow_m3_s
        return self.full_open_pressure_drop_kpa * (flow_ratio**2) / (opening_fraction**2)

    def head_loss_m(self, flow_m3_s: float, fluid: Fluid, gravity_m_s2: float = 9.80665) -> float:
        self.validate()

        pressure_drop = self.pressure_drop_kpa(flow_m3_s)
        if pressure_drop == float("inf"):
            return float("inf")
        return pressure_to_head_m(pressure_drop * 1000, fluid.density_kg_m3, gravity_m_s2)
