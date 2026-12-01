from config.settings import Settings
from core.tool_registry import ToolRegistry
from tools.files import Workspace, register_file_tools
from tools.system import register_system_tools


def build_registry(settings: Settings) -> ToolRegistry:
    registry = ToolRegistry()
    register_system_tools(registry)
    register_file_tools(registry, Workspace(settings.data_dir / "workspace"))
    return registry