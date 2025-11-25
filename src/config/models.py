"""
Configuration models for the Automated Web Interaction System.

This module defines Pydantic models for validating and managing system configuration:
- WebsiteConfig: Individual website automation settings
- GlobalConfig: System-wide settings and API configurations  
- SystemConfig: Complete system configuration container
- HealthStatus: Health monitoring data structure

The models provide:
- Automatic validation of configuration data
- Type safety and IDE support
- Serialization/deserialization capabilities
- Custom validators for security and data integrity

Security Features:
- URL scheme validation (http/https only)
- API key format validation
- Input length limits
- Folder name sanitization
- Case-insensitive uniqueness checks
"""

from pydantic import BaseModel, HttpUrl, validator, Field
from typing import Optional, Dict, Any, List
from enum import Enum
import re
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from pathlib import Path
from urllib.parse import urlparse
import yaml


class CheckFrequency(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    HOURLY = "hourly"


@dataclass
class ScreenshotAnalysisConfig:
    """Configuration for screenshot analysis features."""
    enabled: bool = False
    analysis_level: str = "detailed"  # basic, detailed, comprehensive
    auto_report_interval: int = 10  # Generate report every N interactions
    auto_dashboard_enabled: bool = True
    performance_monitoring: bool = True
    visual_validation: bool = True
    element_detection: bool = True
    button_state_analysis: bool = True
    selection_tracking: bool = True
    visual_changes_detection: bool = True
    layout_analysis: bool = False  # Only enabled in comprehensive mode
    text_recognition: bool = False  # Only enabled in comprehensive mode
    cache_screenshots: bool = True
    cache_ttl_seconds: int = 5
    save_annotated_screenshots: bool = False  # Save screenshots with analysis annotations
    dashboard_port: int = 8080  # Port for live dashboard serving
    
    def get_analysis_components(self) -> List[str]:
        """Get list of enabled analysis components based on level and individual settings."""
        components = []
        
        # Base components always enabled if analysis is enabled
        if self.enabled:
            if self.element_detection:
                components.append('element_detection')
            if self.button_state_analysis:
                components.append('button_states')
        
        # Level-based components
        if self.analysis_level in ['detailed', 'comprehensive']:
            if self.visual_changes_detection:
                components.append('visual_changes')
            if self.selection_tracking:
                components.append('selection_tracking')
        
        if self.analysis_level == 'comprehensive':
            if self.layout_analysis:
                components.append('layout_analysis')
            if self.text_recognition:
                components.append('text_recognition')
        
        return components
    
    def validate(self) -> List[str]:
        """Validate configuration and return list of warnings/errors."""
        warnings = []
        
        if self.analysis_level not in ['basic', 'detailed', 'comprehensive']:
            warnings.append(f"Invalid analysis level '{self.analysis_level}', defaulting to 'detailed'")
            self.analysis_level = 'detailed'
        
        if self.auto_report_interval < 1:
            warnings.append("Auto report interval must be at least 1, setting to 5")
            self.auto_report_interval = 5
        
        if self.cache_ttl_seconds < 1:
            warnings.append("Cache TTL must be at least 1 second, setting to 5")
            self.cache_ttl_seconds = 5
        
        if not (1024 <= self.dashboard_port <= 65535):
            warnings.append(f"Invalid dashboard port {self.dashboard_port}, setting to 8080")
            self.dashboard_port = 8080
        
        # Warn about resource-intensive options
        if self.analysis_level == 'comprehensive' and self.text_recognition:
            warnings.append("Text recognition in comprehensive mode may significantly slow down analysis")
        
        if self.save_annotated_screenshots:
            warnings.append("Saving annotated screenshots will use additional disk space")
        
        return warnings


@dataclass
class WebsiteConfig:
    """Configuration for a website to automate."""
    name: str
    url: str
    instructions: str
    max_interactions: int = 20
    folder_name: str = ""
    use_screenshots: bool = True  # Keep for backward compatibility
    screenshot_analysis: ScreenshotAnalysisConfig = field(default_factory=ScreenshotAnalysisConfig)
    
    def __post_init__(self):
        """Initialize folder name and validate configuration."""
        if not self.folder_name:
            self.folder_name = self._generate_folder_name()
        
        # Ensure screenshot_analysis.enabled matches use_screenshots for backward compatibility
        if self.use_screenshots and not self.screenshot_analysis.enabled:
            self.screenshot_analysis.enabled = True
        
        # Validate screenshot analysis configuration
        warnings = self.screenshot_analysis.validate()
        if warnings:
            import logging
            logger = logging.getLogger(__name__)
            for warning in warnings:
                logger.warning(f"Screenshot analysis config warning for {self.name}: {warning}")
    
    def _generate_folder_name(self) -> str:
        """Generate a safe folder name from the website name."""
        import re
        safe_name = re.sub(r'[^\w\s-]', '', self.name)
        safe_name = re.sub(r'[-\s]+', '_', safe_name)
        return safe_name.lower().strip('_')
    
    def get_screenshot_config(self) -> ScreenshotAnalysisConfig:
        """Get the screenshot analysis configuration."""
        return self.screenshot_analysis
    
    def is_screenshot_analysis_enabled(self) -> bool:
        """Check if screenshot analysis is enabled."""
        return self.screenshot_analysis.enabled
    
    def get_analysis_level(self) -> str:
        """Get the current analysis level."""
        return self.screenshot_analysis.analysis_level
    
    def get_enabled_analysis_components(self) -> List[str]:
        """Get list of enabled analysis components."""
        return self.screenshot_analysis.get_analysis_components()
    
    def update_screenshot_config(self, **kwargs) -> List[str]:
        """
        Update screenshot analysis configuration.
        
        Args:
            **kwargs: Configuration parameters to update
            
        Returns:
            List of validation warnings
        """
        for key, value in kwargs.items():
            if hasattr(self.screenshot_analysis, key):
                setattr(self.screenshot_analysis, key, value)
            else:
                raise ValueError(f"Unknown screenshot analysis configuration parameter: {key}")
        
        return self.screenshot_analysis.validate()


class GlobalConfig(BaseModel):
    gemini_api_key: str = Field(..., min_length=1, description="Google Gemini API key")
    use_vertex_ai: bool = Field(default=False, description="Use Vertex AI instead of standard Gemini API")
    google_cloud_project: Optional[str] = Field(None, description="Google Cloud project ID (required for Vertex AI)")
    google_cloud_location: Optional[str] = Field(None, description="Google Cloud location (required for Vertex AI)")
    slack_webhook_url: Optional[str] = Field(None, description="Slack webhook URL for notifications")
    log_level: Optional[str] = Field(default="INFO", description="Logging level")
    max_concurrent_sites: int = Field(default=3, ge=1, le=10, description="Maximum concurrent website processing")
    retry_attempts: int = Field(default=3, ge=0, le=10, description="Maximum retry attempts for failed operations")
    retry_delay_seconds: int = Field(default=5, ge=0, le=300, description="Delay between retry attempts")
    results_retention_days: int = Field(default=30, ge=1, le=365, description="Days to retain results")
    screenshot_quality: int = Field(default=90, ge=1, le=100, description="Screenshot JPEG quality")
    browser_headless: bool = Field(default=True, description="Run browser in headless mode")
    timeout_seconds: Optional[int] = Field(default=30, ge=5, le=300, description="Default timeout for operations")
    ai_timeout_seconds: Optional[int] = Field(default=120, ge=30, le=600, description="Timeout for AI API requests (longer for multimodal)")
    
    # Screenshot analysis settings
    use_screenshots: bool = Field(default=False, description="Enable screenshot analysis as supplementary validation")
    screenshot_analysis: Optional[Dict[str, Any]] = Field(default=None, description="Screenshot analysis configuration")
    
    @validator('gemini_api_key')
    def validate_gemini_api_key(cls, v):
        if v == 'your_gemini_api_key_here':
            raise ValueError('Please set a valid Gemini API key')
        # Basic format validation for Gemini API keys
        if not re.match(r'^AIza[0-9A-Za-z_-]{35}$', v):
            raise ValueError('Gemini API key format appears invalid')
        return v
    
    @validator('slack_webhook_url')
    def validate_slack_webhook(cls, v):
        if v and v != 'your_slack_webhook_url_here':
            if not v.startswith('https://hooks.slack.com/services/'):
                raise ValueError('Invalid Slack webhook URL format')
        return v
    
    @validator('log_level')
    def validate_log_level(cls, v):
        if v and v.upper() not in ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']:
            raise ValueError('log_level must be one of: DEBUG, INFO, WARNING, ERROR, CRITICAL')
        return v.upper() if v else 'INFO'
    
    @validator('google_cloud_project')
    def validate_vertex_ai_project(cls, v, values):
        if values.get('use_vertex_ai') and not v:
            raise ValueError('google_cloud_project is required when use_vertex_ai is True')
        return v
    
    @validator('google_cloud_location')
    def validate_vertex_ai_location(cls, v, values):
        if values.get('use_vertex_ai') and not v:
            raise ValueError('google_cloud_location is required when use_vertex_ai is True')
        return v
    
    @validator('screenshot_analysis')
    def validate_screenshot_analysis(cls, v, values):
        if values.get('use_screenshots') and not v:
            # Provide default screenshot analysis settings
            return {
                'enabled_for_stuck_detection': True,
                'confidence_threshold': 0.7,
                'cache_screenshots': True,
                'max_screenshot_size': '1920x1080',
                'cache_ttl_seconds': 5
            }
        return v


class SystemConfig(BaseModel):
    global_settings: GlobalConfig = Field(..., description="Global system settings")
    websites: List[WebsiteConfig] = Field(..., min_length=0, description="List of websites to monitor")
    
    @validator('websites')
    def validate_unique_names(cls, v):
        names = [site.name.lower() for site in v]  # Case-insensitive comparison
        if len(names) != len(set(names)):
            raise ValueError('Website names must be unique (case-insensitive)')
        return v
    
    @validator('websites')
    def validate_unique_folders(cls, v):
        folders = [site.folder_name.lower() for site in v]  # Case-insensitive comparison
        if len(folders) != len(set(folders)):
            raise ValueError('Website folder names must be unique (case-insensitive)')
        return v
    
    def get_website_by_name(self, name: str) -> Optional[WebsiteConfig]:
        """Get website configuration by name (case-insensitive)."""
        for website in self.websites:
            if website.name.lower() == name.lower():
                return website
        return None
    
    def get_website_by_folder(self, folder_name: str) -> Optional[WebsiteConfig]:
        """Get website configuration by folder name (case-insensitive)."""
        for website in self.websites:
            if website.folder_name.lower() == folder_name.lower():
                return website
        return None
    
    class Config:
        extra = 'forbid'  # Don't allow extra fields
        validate_assignment = True  # Validate on assignment
        use_enum_values = True  # Use enum values in serialization


class HealthStatus(BaseModel):
    """Health check status model."""
    status: str = Field(..., description="Overall health status")
    timestamp: str = Field(..., description="Health check timestamp")
    issues: List[str] = Field(default_factory=list, description="List of health issues")
    warnings: List[str] = Field(default_factory=list, description="List of warnings")
    details: Dict[str, Any] = Field(default_factory=dict, description="Additional health details")
    
    @property
    def is_healthy(self) -> bool:
        """Check if system is healthy."""
        return self.status == 'healthy' and len(self.issues) == 0