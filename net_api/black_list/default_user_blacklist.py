"""Default user-mode Python blacklist for ProteinLab Network API.

Blocks ground-truth leakage, privilege escalation, and arbitrary file writes
outside `usr/tmp/`.
"""

BLACKLIST_META = {
    "name": "default_user_blacklist",
    "description": "Default user-mode blacklist: blocks ground-truth leakage, privilege escalation, and core directory writes.",
}

# Actions completely forbidden in user mode
BLOCKED_ACTIONS = {
    "get_debug_ground_truth",
    "set_debug_mode",
    "set_mode",
    "set_blacklist",
    "pause_engine",
    "resume_engine",
}

# Path prefixes/tokens forbidden in file tools during user mode
BLOCKED_PATHS = [
    "core/",
    "gui/",
    "net_api/",
    "scenarios/",
    ".git",
]

# Code / payload substrings blocked in user mode
BLOCKED_PATTERNS = [
    "gt_success",
    "is_aggregated",
    "is_carbonized",
    "is_oxidized",
    "__import__",
]


def check_request(action: str, params: dict, context: dict):
    """Optional custom Python hook returning an error string to block, or None to allow."""
    return None
