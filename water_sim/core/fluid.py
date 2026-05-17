from dataclasses import dataclass


@dataclass(frozen=True)
class Fluid:
    name: str
    density_kg_m3: float
    dynamic_viscosity_pa_s: float


WATER_20C = Fluid(
    name="Water 20C",
    density_kg_m3=998.2,
    dynamic_viscosity_pa_s=1.002e-3,
)
