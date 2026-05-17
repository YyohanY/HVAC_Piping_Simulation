from dataclasses import dataclass


@dataclass
class PumpCurvePoint:
    frequency_hz: float
    shutoff_head_m: float
    flow_m3_s: float
    head_m: float


@dataclass
class Pump:
    name: str
    curve_points: list[PumpCurvePoint]
    operating_hz: float

    def validate(self) -> None:
        if len(self.curve_points) < 2:
            raise ValueError(f"{self.name}: at least two pump curve points are required.")

        frequencies = []
        for point in self.curve_points:
            if point.frequency_hz <= 0:
                raise ValueError(f"{self.name}: frequency_hz must be > 0.")
            if point.shutoff_head_m <= 0:
                raise ValueError(f"{self.name}: shutoff_head_m must be > 0.")
            if point.flow_m3_s <= 0:
                raise ValueError(f"{self.name}: pump flow must be > 0.")
            if point.head_m <= 0:
                raise ValueError(f"{self.name}: pump head must be > 0.")
            if point.head_m >= point.shutoff_head_m:
                raise ValueError(f"{self.name}: rated head must be smaller than shutoff head.")
            frequencies.append(point.frequency_hz)

        if len(set(frequencies)) != len(frequencies):
            raise ValueError(f"{self.name}: pump frequency points must be unique.")

        if self.operating_hz < min(frequencies) or self.operating_hz > max(frequencies):
            raise ValueError(
                f"{self.name}: operating_hz must be between {min(frequencies):.0f} Hz and {max(frequencies):.0f} Hz."
            )

    def interpolated_point(self) -> PumpCurvePoint:
        self.validate()
        points = sorted(self.curve_points, key=lambda item: item.frequency_hz)

        for point in points:
            if abs(point.frequency_hz - self.operating_hz) < 1e-9:
                return point

        for lower, upper in zip(points, points[1:]):
            if lower.frequency_hz <= self.operating_hz <= upper.frequency_hz:
                ratio = (self.operating_hz - lower.frequency_hz) / (upper.frequency_hz - lower.frequency_hz)
                return PumpCurvePoint(
                    frequency_hz=self.operating_hz,
                    shutoff_head_m=lower.shutoff_head_m + ratio * (upper.shutoff_head_m - lower.shutoff_head_m),
                    flow_m3_s=lower.flow_m3_s + ratio * (upper.flow_m3_s - lower.flow_m3_s),
                    head_m=lower.head_m + ratio * (upper.head_m - lower.head_m),
                )

        return points[-1]

    @property
    def rated_flow_m3_s(self) -> float:
        return self.interpolated_point().flow_m3_s

    def head_m(self, flow_m3_s: float) -> float:
        """
        Approximate a pump curve from shutoff head and one rated flow/head point
        at the selected Hz:
            H = H0 - a * Q^2
        """
        self.validate()

        if flow_m3_s < 0:
            raise ValueError("flow_m3_s must be >= 0.")

        point = self.interpolated_point()
        coefficient = (point.shutoff_head_m - point.head_m) / (point.flow_m3_s**2)
        return max(point.shutoff_head_m - coefficient * flow_m3_s**2, 0.0)
