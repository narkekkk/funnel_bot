import yaml
import os
import re
from typing import Dict, Any, Optional
from pathlib import Path
from dotenv import load_dotenv
from pydantic import ValidationError
import logging

from .models import SystemConfig, GlobalConfig


class ConfigError(Exception):
    pass


class ConfigLoader:
    def __init__(self, config_path: str = "config.yaml", env_path: str = ".env"):
        self.config_path = Path(config_path)
        self.env_path = Path(env_path)
        self.logger = logging.getLogger(__name__)
        
        # Load environment variables with validation
        if self.env_path.exists():
            load_dotenv(self.env_path)
        else:
            self.logger.warning(f"Environment file not found: {self.env_path}. Using default values.")
        
        # Validate required environment variables
        self._validate_environment()
    
    def load_config(self) -> SystemConfig:
        if not self.config_path.exists():
            raise ConfigError(f"Configuration file not found: {self.config_path}")
        
        try:
            with open(self.config_path, 'r') as file:
                raw_config = yaml.safe_load(file)
        except yaml.YAMLError as e:
            raise ConfigError(f"Invalid YAML in config file: {e}")
        except Exception as e:
            raise ConfigError(f"Failed to read config file: {e}")
        
        # Validate configuration structure
        self._validate_config_structure(raw_config)
        
        try:
            config_dict = self._merge_env_vars(raw_config)
            return SystemConfig(**config_dict)
        except ValidationError as e:
            raise ConfigError(f"Configuration validation failed: {e}")
    
    def _merge_env_vars(self, config: Dict[str, Any]) -> Dict[str, Any]:
        env_mappings = {
            'GEMINI_API_KEY': ['global_settings', 'gemini_api_key'],
            'SLACK_WEBHOOK_URL': ['global_settings', 'slack_webhook_url'],
            'LOG_LEVEL': ['global_settings', 'log_level'],
            'MAX_CONCURRENT_SITES': ['global_settings', 'max_concurrent_sites'],
            'BROWSER_HEADLESS': ['global_settings', 'browser_headless'],
            'SCREENSHOT_QUALITY': ['global_settings', 'screenshot_quality'],
            'RESULTS_RETENTION_DAYS': ['global_settings', 'results_retention_days'],
            'MAX_RETRY_ATTEMPTS': ['global_settings', 'retry_attempts'],
            'RETRY_DELAY_SECONDS': ['global_settings', 'retry_delay_seconds'],
            'DEFAULT_TIMEOUT_SECONDS': ['global_settings', 'timeout_seconds'],
        }
        
        for env_var, config_path in env_mappings.items():
            env_value = os.getenv(env_var)
            if env_value is not None and env_value.strip():
                current = config
                for key in config_path[:-1]:
                    if key not in current:
                        current[key] = {}
                    current = current[key]
                
                # Type conversion with validation
                try:
                    if env_var in ['MAX_CONCURRENT_SITES', 'SCREENSHOT_QUALITY', 
                                   'RESULTS_RETENTION_DAYS', 'MAX_RETRY_ATTEMPTS', 
                                   'RETRY_DELAY_SECONDS', 'DEFAULT_TIMEOUT_SECONDS']:
                        env_value = int(env_value)
                        self._validate_numeric_env_var(env_var, env_value)
                    elif env_var in ['BROWSER_HEADLESS']:
                        env_value = env_value.lower() in ('true', '1', 'yes', 'on')
                    elif env_var == 'LOG_LEVEL':
                        env_value = env_value.upper()
                        if env_value not in ['DEBUG', 'INFO', 'WARNING', 'ERROR']:
                            raise ValueError(f"Invalid LOG_LEVEL: {env_value}")
                except (ValueError, TypeError) as e:
                    raise ConfigError(f"Invalid environment variable {env_var}: {e}")
                
                current[config_path[-1]] = env_value
        
        return config
    
    def create_example_config(self, output_path: str = "config.example.yaml"):
        example_config = {
            'global_settings': {
                'gemini_api_key': 'your_gemini_api_key_here',
                'slack_webhook_url': 'your_slack_webhook_url_here',
                'max_concurrent_sites': 3,
                'retry_attempts': 3,
                'retry_delay_seconds': 5,
                'results_retention_days': 30,
                'screenshot_quality': 90,
                'browser_headless': True
            },
            'websites': [
                {
                    'name': 'Example Quiz Site',
                    'url': 'https://example-quiz.com',
                    'folder_name': 'example-quiz',
                    'check_frequency': 'daily',
                    'login_required': False,
                    'instructions': 'This is a quiz site. Fill out any forms you see and submit them.',
                    'max_interactions': 10,
                    'timeout_seconds': 30
                },
                {
                    'name': 'PDF Converter',
                    'url': 'https://example-pdf-converter.com',
                    'folder_name': 'pdf-converter',
                    'check_frequency': 'daily',
                    'login_required': True,
                    'username': 'your_username',
                    'password': 'your_password',
                    'instructions': 'Upload a test file and convert it to PDF.',
                    'max_interactions': 5,
                    'timeout_seconds': 60
                }
            ]
        }
        
        with open(output_path, 'w') as file:
            yaml.dump(example_config, file, default_flow_style=False, sort_keys=False)
        
        return output_path
    
    def _validate_environment(self) -> None:
        """Validate required environment variables and their formats."""
        gemini_key = os.getenv('GEMINI_API_KEY')
        if not gemini_key or gemini_key == 'your_gemini_api_key_here':
            raise ConfigError(
                "GEMINI_API_KEY is required. Please set it in your .env file. "
                "Get your API key from: https://makersuite.google.com/app/apikey"
            )
        
        # Validate Gemini API key format (basic check)
        if not re.match(r'^AIza[0-9A-Za-z_-]{35}$', gemini_key):
            self.logger.warning("GEMINI_API_KEY format appears invalid. Expected format: AIzaXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX")
        
        # Validate Slack webhook URL if provided
        slack_url = os.getenv('SLACK_WEBHOOK_URL')
        if slack_url and slack_url != 'your_slack_webhook_url_here':
            if not slack_url.startswith('https://hooks.slack.com/services/'):
                self.logger.warning("SLACK_WEBHOOK_URL format appears invalid. Expected Slack webhook URL.")
    
    def _validate_config_structure(self, config: Dict[str, Any]) -> None:
        """Validate basic configuration file structure."""
        if not isinstance(config, dict):
            raise ConfigError("Configuration must be a dictionary")
        
        if 'global_settings' not in config:
            raise ConfigError("Configuration must contain 'global_settings' section")
        
        if 'websites' not in config:
            raise ConfigError("Configuration must contain 'websites' section")
        
        if not isinstance(config['websites'], list):
            raise ConfigError("'websites' must be a list")
        
        if len(config['websites']) == 0:
            self.logger.warning("No websites configured")
    
    def _validate_numeric_env_var(self, var_name: str, value: int) -> None:
        """Validate numeric environment variables are within acceptable ranges."""
        validations = {
            'MAX_CONCURRENT_SITES': (1, 10),
            'SCREENSHOT_QUALITY': (1, 100),
            'RESULTS_RETENTION_DAYS': (1, 365),
            'MAX_RETRY_ATTEMPTS': (0, 10),
            'RETRY_DELAY_SECONDS': (0, 300),
            'DEFAULT_TIMEOUT_SECONDS': (5, 300),
        }
        
        if var_name in validations:
            min_val, max_val = validations[var_name]
            if not (min_val <= value <= max_val):
                raise ValueError(f"{var_name} must be between {min_val} and {max_val}, got {value}")
    
    def validate_config_health(self) -> Dict[str, Any]:
        """Perform health check on configuration and environment."""
        health = {
            'status': 'healthy',
            'issues': [],
            'warnings': []
        }
        
        try:
            # Check if .env file exists
            if not self.env_path.exists():
                health['warnings'].append(f"Environment file {self.env_path} not found")
            
            # Check if config file exists
            if not self.config_path.exists():
                health['issues'].append(f"Configuration file {self.config_path} not found")
                health['status'] = 'unhealthy'
                return health
            
            # Try to load and validate configuration
            config = self.load_config()
            
            # Check for placeholder values
            if config.global_settings.gemini_api_key == 'your_gemini_api_key_here':
                health['issues'].append("GEMINI_API_KEY not configured")
                health['status'] = 'unhealthy'
            
            if (config.global_settings.slack_webhook_url and 
                config.global_settings.slack_webhook_url == 'your_slack_webhook_url_here'):
                health['warnings'].append("SLACK_WEBHOOK_URL not configured (notifications disabled)")
            
            # Check website configurations
            for website in config.websites:
                if not website.url:
                    health['issues'].append(f"Website '{website.name}' has no URL configured")
                    health['status'] = 'unhealthy'
        
        except ConfigError as e:
            health['issues'].append(str(e))
            health['status'] = 'unhealthy'
        except Exception as e:
            health['issues'].append(f"Unexpected error: {str(e)}")
            health['status'] = 'unhealthy'
        
        return health