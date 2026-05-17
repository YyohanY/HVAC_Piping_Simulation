from dataclasses import dataclass

from water_sim.core.fluid import Fluid
from water_sim.solver.friction import pressure_to_head_m


@dataclass
class ResistanceElement:
    name: str
    element_type: str
    pressure_drop_kpa: float

    def validate(self) -> None:
        if self.pressure_drop_kpa < 0:
            raise ValueError(f"{self.name}: pressure_drop_kpa must be >= 0.")

    def head_loss_m(self, flow_m3_s: float, fluid: Fluid, gravity_m_s2: float = 9.80665) -> float:
        self.validate()

        if flow_m3_s <= 0:
            return 0.0

        return pressure_to_head_m(self.pressure_drop_kpa * 1000, fluid.density_kg_m3, gravity_m_s2)
