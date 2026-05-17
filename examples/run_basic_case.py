from water_sim.core.pump import Pump, PumpCurvePoint
from water_sim.core.pipe import Pipe
from water_sim.core.valve import Valve
from water_sim.core.network import SeriesWaterNetwork
from water_sim.core.fluid import WATER_20C
from water_sim.solver.single_loop_solver import solve_operating_point


def main():
    pump = Pump(
        name="Pump-1",
        operating_hz=60.0,
        curve_points=[
            PumpCurvePoint(30, 22.5, 25.0 / 3600, 15.0),
            PumpCurvePoint(40, 33.0, 35.0 / 3600, 22.0),
            PumpCurvePoint(50, 42.0, 45.0 / 3600, 28.0),
            PumpCurvePoint(60, 45.0, 50.0 / 3600, 30.0),
        ],
    )

    pipes = [
        Pipe(name="Pipe-1", length_m=50.0, diameter_m=0.1, roughness_m=0.00015),
        Pipe(name="Pipe-2", length_m=50.0, diameter_m=0.1, roughness_m=0.00015),
    ]

    valves = [
        Valve(
            name="Valve-1",
            full_open_pressure_drop_kpa=10.0,
            reference_flow_m3_s=50.0 / 3600,
            opening_percent=70.0,
        )
    ]

    network = SeriesWaterNetwork(
        pump=pump,
        pipes=pipes,
        valves=valves,
        fluid=WATER_20C,
        static_head_m=0.0,
    )

    result = solve_operating_point(network)

    print("Flow:", round(result.flow_m3_h, 3), "m3/h")
    print("Pump head:", round(result.pump_head_m, 3), "m")
    print("Pump pressure:", round(result.pump_pressure_kpa, 3), "kPa")

    for pipe in result.pipe_results:
        print(pipe)

    for valve in result.valve_results:
        print(valve)


if __name__ == "__main__":
    main()
