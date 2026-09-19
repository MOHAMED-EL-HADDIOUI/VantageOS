"""
Vertical-Specific Implementations Module

Provides vertical-specific configurations, tools, and workflows for different professional domains.
"""

__version__ = "0.1.0"

from .field_technician import FieldTechnicianConfig
from .clinician import ClinicianConfig
from .creative import CreativeConfig
from .sales import SalesConfig

__all__ = ['FieldTechnicianConfig', 'ClinicianConfig', 'CreativeConfig', 'SalesConfig']
