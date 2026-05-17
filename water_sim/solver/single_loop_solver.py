from dataclasses import dataclass
from typing import Any, Dict, List

from water_sim.core.network import SeriesWaterNetwork
from water_sim.solver.errors import NoOperatingPointError
from water_sim.solver.friction import head_to_pressure_pa


@dataclass
class OperatingPoint:
    flow_m3_s: float
    flow_m3_h: float
    pump_head_m: float
    system_head_m: float
    pump_pressure_kpa: float
    tank_pressure_kpa: float | None
    outlet_pressure_kpa: float
    pipe_results: List[Dict[str, Any]]
    valve_results: List[Dict[str, Any]]
    resistance_results: List[Dict[str, Any]]


def _find_root_bisection(func, low: float, high: float, tolerance: float = 1e-9, max_iter: int = 100) -> float:
    f_low = func(low)
    f_high = func(high)

    if f_low == 0:
        return low
    if f_high == 0:
        return high
    if f_low * f_high > 0:
        raise ValueError("Bisection requires the root to be bracketed.")

    for _ in range(max_iter):
        mid = (low + high) / 2
        f_mid = func(mid)

        if abs(f_mid) <= tolerance or (high - low) / 2 <= tolerance:
            return mid

        if f_low * f_mid > 0:
            low = mid
            f_low = f_mid
        else:
            high = mid

    return (low + high) / 2


def solve_operating_point(network: SeriesWaterNetwork, max_flow_multiplier: float = 3.0) -> OperatingPoint:
    """
    Solve the pump operating point where pump_head(Q) - system_head(Q) = 0.
    """
    network.validate()

    if network.has_closed_valve():
        q = 0.0
        pump_head = network.pump.head_m(q)
        system_head = network.system_head_m(q)
        pressure_pa = head_to_pressure_pa(pump_head, network.fluid.density_kg_m3)
        return OperatingPoint(
            flow_m3_s=q,
            flow_m3_h=0.0,
            pump_head_m=pump_head,
            system_head_m=system_head,
            pump_pressure_kpa=pressure_pa / 1000,
            tank_pressure_kpa=network.tank_pressure_kpa if network.has_open_tank else None,
            outlet_pressure_kpa=network.outlet_pressure_kpa,
            pipe_results=[
                {
                    "name": pipe.name,
                    "length_m": pipe.length_m,
                    "diameter_m": pipe.diameter_m,
                    "flow_lpm": 0.0,
                    "velocity_m_s": 0.0,
                    "head_loss_m": 0.0,
                    "elevation_head_m": pipe.elevation_head_m,
                    "total_head_m": pipe.elevation_head_m,
                    "pressure_loss_kpa": 0.0,
                    "total_pressure_kpa": head_to_pressure_pa(pipe.elevation_head_m, network.fluid.density_kg_m3) / 1000,
                }
                for pipe in network.pipes
            ],
            valve_results=[
                {
                    "name": valve.name,
                    "opening_percent": valve.opening_percent,
                    "full_open_pressure_drop_kpa": valve.full_open_pressure_drop_kpa,
                    "reference_flow_lpm": valve.reference_flow_m3_s * 60000,
                    "pressure_drop_kpa": None,
                    "head_loss_m": None,
                    "is_closed": True,
                }
                for valve in network.valves
            ],
            resistance_results=[
                {
                    "name": resistance.name,
                    "element_type": resistance.element_type,
                    "pressure_drop_kpa": resistance.pressure_drop_kpa,
                    "head_loss_m": 0.0,
                }
                for resistance in network.resistances
            ],
        )

    def residual(q: float) -> float:
        return network.pump.head_m(q) - network.system_head_m(q)

    q_low = 0.0
    q_high = network.pump.rated_flow_m3_s * max_flow_multiplier

    r_low = residual(q_low)
    r_high = residual(q_high)

    if r_low < 0:
        raise NoOperatingPointError(
            "The pump shutoff head is lower than the static/system head. "
            "The pump cannot create a positive flow."
        )

    expand_count = 0
    while r_high > 0 and expand_count < 10:
        q_high *= 1.5
        r_high = residual(q_high)
        expand_count += 1

    if r_high > 0:
        raise NoOperatingPointError(
            "Could not find an intersection between the pump curve and system curve. "
            "Check the input values or pump curve."
        )

    q = _find_root_bisection(residual, q_low, q_high, tolerance=1e-9, max_iter=100)
    pump_head = network.pump.head_m(q)
    system_head = network.system_head_m(q)
    pressure_pa = head_to_pressure_pa(pump_head, network.fluid.density_kg_m3)

    pipe_results = []
    for pipe in network.pipes:
        head_loss_m = pipe.head_loss_m(q, network.fluid)
        total_head_m = head_loss_m + pipe.elevation_head_m
        pipe_results.append(
            {
                "name": pipe.name,
                "length_m": pipe.length_m,
                "diameter_m": pipe.diameter_m,
                "flow_lpm": q * 60000,
                "velocity_m_s": pipe.velocity_m_s(q),
                "head_loss_m": head_loss_m,
                "elevation_head_m": pipe.elevation_head_m,
                "total_head_m": total_head_m,
                "pressure_loss_kpa": head_to_pressure_pa(head_loss_m, network.fluid.density_kg_m3) / 1000,
                "total_pressure_kpa": head_to_pressure_pa(total_head_m, network.fluid.density_kg_m3) / 1000,
            }
        )

    valve_results = []
    for valve in network.valves:
        head_loss_m = valve.head_loss_m(q, network.fluid)
        valve_results.append(
            {
                "name": valve.name,
                "opening_percent": valve.opening_percent,
                "full_open_pressure_drop_kpa": valve.full_open_pressure_drop_kpa,
                "reference_flow_lpm": valve.reference_flow_m3_s * 60000,
                "pressure_drop_kpa": valve.pressure_drop_kpa(q),
                "head_loss_m": head_loss_m,
                "is_closed": False,
            }
        )

    resistance_results = []
    for resistance in network.resistances:
        head_loss_m = resistance.head_loss_m(q, network.fluid)
        resistance_results.append(
            {
                "name": resistance.name,
                "element_type": resistance.element_type,
                "pressure_drop_kpa": resistance.pressure_drop_kpa,
                "head_loss_m": head_loss_m,
            }
        )

    return OperatingPoint(
        flow_m3_s=q,
        flow_m3_h=q * 3600,
        pump_head_m=pump_head,
        system_head_m=system_head,
        pump_pressure_kpa=pressure_pa / 1000,
        tank_pressure_kpa=network.tank_pressure_kpa if network.has_open_tank else None,
        outlet_pressure_kpa=network.outlet_pressure_kpa,
        pipe_results=pipe_results,
        valve_results=valve_results,
        resistance_results=resistance_results,
    )
