from dataclasses import dataclass
from water_sim.core.fluid import Fluid
from water_sim.solver.friction import (
    reynolds_number,
    swamee_jain_friction_factor,
    velocity_from_flow,
    pressure_to_head_m,
)


@dataclass
class Pipe:
    name: str
    length_m: float
    diameter_m: float
    roughness_m: float = 0.00015  # commercial steel roughness approx.
    elevation_head_m: float = 0.0

    def validate(self) -> None:
        if self.length_m < 0:
            raise ValueError(f"{self.name}: pipe length must be >= 0.")
        if self.diameter_m <= 0:
            raise ValueError(f"{self.name}: pipe diameter must be > 0.")
        if self.roughness_m < 0:
            raise ValueError(f"{self.name}: roughness must be >= 0.")

    def velocity_m_s(self, flow_m3_s: float) -> float:
        return velocity_from_flow(flow_m3_s, self.diameter_m)

    def head_loss_m(self, flow_m3_s: float, fluid: Fluid, gravity_m_s2: float = 9.80665) -> float:
        self.validate()

        if flow_m3_s <= 0:
            return 0.0

        v = self.velocity_m_s(flow_m3_s)
        re = reynolds_number(
            fluid.density_kg_m3,
            v,
            self.diameter_m,
            fluid.dynamic_viscosity_pa_s,
        )
        f = swamee_jain_friction_factor(re, self.roughness_m, self.diameter_m)
        pressure_loss_pa = f * (self.length_m / self.diameter_m) * (fluid.density_kg_m3 * v**2 / 2)
        return pressure_to_head_m(pressure_loss_pa, fluid.density_kg_m3, gravity_m_s2)
