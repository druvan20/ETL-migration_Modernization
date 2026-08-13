"""Deterministic helper tools for the BA worker layer."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VolumeEstimate:
    average_daily_rows: int
    peak_daily_rows: int
    peak_to_average_ratio: float
    peak_rows_per_sla_minute: float


def estimate_volume(
    average_daily_rows: int,
    peak_daily_rows: int,
    sla_minutes: float,
) -> VolumeEstimate:
    """Compute simple volume and SLA pressure metrics."""

    ratio = peak_daily_rows / average_daily_rows if average_daily_rows else 0.0
    rows_per_sla_minute = peak_daily_rows / sla_minutes if sla_minutes else 0.0
    return VolumeEstimate(
        average_daily_rows=average_daily_rows,
        peak_daily_rows=peak_daily_rows,
        peak_to_average_ratio=round(ratio, 2),
        peak_rows_per_sla_minute=round(rows_per_sla_minute, 2),
    )


def estimate_parallelism_units(peak_daily_rows: int, sla_minutes: float) -> int:
    """
    Produce a conservative sizing signal for downstream architecture.

    This is intentionally not a deployable cluster size. It is a pressure
    indicator used by BA and validated later by the Architecture Agent.
    """

    if peak_daily_rows <= 0 or sla_minutes <= 0:
        return 1
    billion_rows = peak_daily_rows / 1_000_000_000
    sla_hours = max(sla_minutes / 60, 1)
    return max(2, round(billion_rows * 8 / sla_hours))


def coarse_monthly_cost_band(peak_daily_rows: int, option_name: str) -> str:
    """Return a deliberately coarse FinOps band for review planning."""

    option_multiplier = 1.2 if "Databricks" in option_name else 1.0
    if "Snowflake" in option_name:
        option_multiplier = 1.1
    pressure = (peak_daily_rows / 1_000_000_000) * option_multiplier
    if pressure >= 4:
        return "very_high"
    if pressure >= 2:
        return "high"
    if pressure >= 1:
        return "medium"
    return "low"

