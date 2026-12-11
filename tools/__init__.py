from config.settings import Settings
from core.tool_registry import ToolRegistry
from tools.applications import register_application_tools
from tools.files import Workspace, register_file_tools
from tools.keyboard import register_keyboard_tools
from tools.mouse import register_mouse_tools
from tools.system import register_system_tools
from tools.windows import register_window_tools
from tools.browser import BrowserSession, register_browser_tools
from tools.screen import register_screen_tools
from tools.memory import register_memory_tools
from tools.camera import register_camera_tools

def build_registry(settings: Settings, vision_fn=None, memory=None) -> ToolRegistry:
    registry = ToolRegistry()
    register_system_tools(registry)
    register_file_tools(registry, Workspace(settings.data_dir / "workspace", settings.allowed_dirs))
    register_application_tools(registry, settings.data_dir / "apps.json")
    register_window_tools(registry)
    register_keyboard_tools(registry)
    register_mouse_tools(registry)
    register_screen_tools(registry, settings.data_dir / "screenshots", vision_fn)
    if vision_fn is not None:
        register_camera_tools(registry, vision_fn)
    register_browser_tools(registry, BrowserSession(settings.data_dir / "browser_profile"))
    if memory is not None:
        register_memory_tools(registry, memory)
    return registry