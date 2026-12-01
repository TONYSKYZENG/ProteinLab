"""Built-in scientific scenarios for ProteinLab."""

from scenarios.scenario_hydrolysis import SCENARIO_HYDROLYSIS
from scenarios.scenario_pp_fusion import SCENARIO_PP_FUSION

SCENARIOS = {
    SCENARIO_HYDROLYSIS["id"]: SCENARIO_HYDROLYSIS,
    SCENARIO_PP_FUSION["id"]: SCENARIO_PP_FUSION,
}

__all__ = ["SCENARIOS", "SCENARIO_HYDROLYSIS", "SCENARIO_PP_FUSION"]
