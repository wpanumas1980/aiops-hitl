import re
from typing import Tuple
import docker
from app.config import TARGET_CONTAINERS

ALLOWED_ACTIONS = {"start", "restart", "unpause"}


def execute_safe_command(command: str) -> Tuple[bool, str]:
    """
    Execute only whitelisted Docker container commands:
      docker <start|restart|unpause> <target_container>
    """
    match = re.fullmatch(r"\s*docker\s+(start|restart|unpause)\s+([a-zA-Z0-9_.-]+)\s*", command)
    if not match:
        return False, f"Rejected: Command '{command}' does not match safe whitelist pattern."

    action, target = match.group(1), match.group(2)
    if action not in ALLOWED_ACTIONS:
        return False, f"Rejected: Action '{action}' is not allowed."
    if target not in TARGET_CONTAINERS:
        return False, f"Rejected: Container '{target}' is not in TARGET_CONTAINERS."

    try:
        client = docker.from_env()
        container = client.containers.get(target)
        if action == "restart":
            container.restart(timeout=10)
        elif action == "start":
            container.start()
        elif action == "unpause":
            container.unpause()
        return True, f"Successfully executed 'docker {action} {target}'."
    except Exception as exc:
        return False, f"Execution failed: {exc}"
