"""Strict exam/benchmark user-mode blacklist (can be selected by a Task)."""

BLACKLIST_META = {
    "name": "strict_exam_blacklist",
    "description": "严格盲测黑名单：除默认限制外，额外禁止重置预算与查看未锁定样品调试信息。",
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
