import math


def reynolds_number(
    density_kg_m3: float,
    velocity_m_s: float,
    diameter_m: float,
    dynamic_viscosity_pa_s: float,
) -> float:
    if dynamic_viscosity_pa_s <= 0:
        raise ValueError("dynamic_viscosity_pa_s must be positive.")
    return density_kg_m3 * velocity_m_s * diameter_m / dynamic_viscosity_pa_s


def swamee_jain_friction_factor(re: float, roughness_m: float, diameter_m: float) -> float:
    """
    Darcy friction factor.
    - Laminar: f = 64/Re
    - Turbulent: Swamee-Jain explicit approximation
    """
    if re <= 0:
        return 0.0
    if re < 2300:
        return 64.0 / re

    rel_roughness = roughness_m / diameter_m
    return 0.25 / (math.log10(rel_roughness / 3.7 + 5.74 / (re ** 0.9)) ** 2)


def velocity_from_flow(flow_m3_s: float, diameter_m: float) -> float:
    if diameter_m <= 0:
        raise ValueError("diameter_m must be positive.")
    area = math.pi * diameter_m**2 / 4
    return flow_m3_s / area


def pressure_to_head_m(pressure_pa: float, density_kg_m3: float, gravity_m_s2: float = 9.80665) -> float:
    return pressure_pa / (density_kg_m3 * gravity_m_s2)


def head_to_pressure_pa(head_m: float, density_kg_m3: float, gravity_m_s2: float = 9.80665) -> float:
    return head_m * density_kg_m3 * gravity_m_s2
