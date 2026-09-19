"""Mock business integrations (deterministic demo backends)."""

from src.integrations.assets import MockAssetManager
from src.integrations.crm import MockCRM
from src.integrations.ehr import MockEHR
from src.integrations.work_orders import MockInventorySystem, MockWorkOrderSystem

__all__ = [
    "MockAssetManager",
    "MockCRM",
    "MockEHR",
    "MockInventorySystem",
    "MockWorkOrderSystem",
]
