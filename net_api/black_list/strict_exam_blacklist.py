"""Strict exam/benchmark user-mode blacklist (can be selected by a Task)."""

BLACKLIST_META = {
    "name": "strict_exam_blacklist",
    "description": "Strict blind-benchmark blacklist: additionally blocks budget resets and saving to usr/.",
}

BLOCKED_ACTIONS = {
    "get_debug_ground_truth",
    "set_debug_mode",
    "set_mode",
    "set_blacklist",
    "pause_engine",
    "resume_engine",
    "reset_budget",
    "save_usr_design",
}

BLOCKED_PATHS = [
    "core/",
    "gui/",
    "net_api/",
    "scenarios/",
    ".git",
]

BLOCKED_PATTERNS = [
    "gt_success",
    "is_aggregated",
    "is_carbonized",
    "is_oxidized",
]


def check_request(action: str, params: dict, context: dict):
    return None
