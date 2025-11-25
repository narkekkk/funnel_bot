#!/usr/bin/env python3
"""
Automated Web Interaction System
Main entry point for the automation system

This system provides AI-powered website automation and monitoring capabilities.
It can navigate websites, interact with forms, detect changes, and send notifications.

Features:
- AI-powered navigation using Google Gemini
- Automated form filling and interaction
- Change detection through screenshot comparison
- Slack notifications for changes and errors
- Scheduled execution with flexible timing
- Comprehensive error handling and retry mechanisms
- Structured logging and health monitoring

Safety and Security:
- Input validation and sanitization
- Rate limiting and respectful browsing
- Secure configuration management
- No malicious capabilities - defensive automation only
"""

import asyncio
import argparse
import signal
import sys
from pathlib import Path
from typing import Optional, Dict, Any

from src.config.loader import ConfigLoader, ConfigError
from src.core.scheduler import AutomationScheduler
from src.utils.logging_config import setup_logging, get_health_logger
from src.utils.storage import StorageManager


class AutomationSystem:
    """Main automation system orchestrator.
    
    This class manages the entire automation system lifecycle including:
    - Configuration loading and validation
    - Logging setup
    - Scheduler management
    - Graceful shutdown handling
    """
    
    def __init__(self, config_path: str = "config.yaml") -> None:
        """Initialize the automation system.
        
        Args:
            config_path: Path to the configuration YAML file
        """
        self.config_path: str = config_path
        self.scheduler: Optional[AutomationScheduler] = None
        self.logger: Optional[Any] = None  # Will be set to actual logger type
        self.running: bool = False
    
    async def start(self, use_mcp: bool = True) -> None:
        """Start the automation system in continuous mode.
        
        This method:
        1. Loads and validates configuration
        2. Sets up logging
        3. Initializes the scheduler with MCP support
        4. Starts background automation
        5. Waits for shutdown signals
        
        Args:
            use_mcp: Whether to use MCP-enhanced automation (default: True)
        
        Raises:
            ConfigError: If configuration is invalid
            SystemExit: On startup failure
        """
        try:
            config_loader = ConfigLoader(self.config_path)
            config = config_loader.load_config()
            
            log_level = getattr(config.global_settings, 'log_level', 'INFO')
            self.logger = setup_logging(log_level)
            
            automation_type = "MCP-enhanced" if use_mcp else "Screenshot-based"
            self.logger.info(f"Starting Automated Web Interaction System ({automation_type})")
            self.logger.info(f"Loaded configuration for {len(config.websites)} websites")
            
            self.scheduler = AutomationScheduler(config, use_mcp=use_mcp)
            self.scheduler.start()
            
            self.running = True
            self.logger.info("System started successfully - Running in background")
            
            await self._wait_for_shutdown()
            
        except ConfigError as e:
            print(f"Configuration Error: {e}")
            sys.exit(1)
        except Exception as e:
            if self.logger:
                self.logger.error(f"System startup failed: {e}")
            else:
                print(f"Startup Error: {e}")
            sys.exit(1)
    
    async def _wait_for_shutdown(self):
        def signal_handler(signum, frame):
            self.logger.info(f"Received signal {signum}, shutting down...")
            self.running = False
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        while self.running:
            await asyncio.sleep(1)
        
        await self.stop()
    
    async def stop(self) -> None:
        """Stop the automation system gracefully."""
        if self.scheduler:
            self.scheduler.stop()
        if self.logger:
            self.logger.info("System shutdown complete")
    
    async def run_manual_check(self, website_name: Optional[str] = None, use_mcp: bool = True) -> None:
        """Run a manual check for one or all websites.
        
        Args:
            website_name: Optional name of specific website to check.
                         If None, checks all configured websites.
            use_mcp: Whether to use MCP-enhanced automation (default: True)
        
        This method is useful for:
        - Testing configurations
        - On-demand website checks
        - Debugging automation issues
        """
        try:
            config_loader = ConfigLoader(self.config_path)
            config = config_loader.load_config()
            
            self.logger = setup_logging('INFO')
            automation_type = "MCP-enhanced" if use_mcp else "Screenshot-based"
            self.logger.info(f"Running manual check ({automation_type})...")
            
            scheduler = AutomationScheduler(config, use_mcp=use_mcp)
            
            if website_name:
                self.logger.info(f"Processing single website: {website_name}")
                await scheduler.run_manual_check(website_name)
            else:
                self.logger.info("Processing all websites")
                await scheduler.run_manual_check()
            
            self.logger.info("Manual check completed")
            
        except Exception as e:
            if self.logger:
                self.logger.error(f"Manual check failed: {e}")
            else:
                print(f"Manual check error: {e}")
    
    def create_example_config(self) -> None:
        """Create an example configuration file.
        
        This generates a template configuration with:
        - Sample website configurations
        - Default settings with explanations
        - Placeholder values for API keys
        """
        config_loader = ConfigLoader()
        example_path = config_loader.create_example_config()
        print(f"Example configuration created: {example_path}")
        print("Edit this file with your websites and API keys, then rename it to 'config.yaml'")
    
    def show_status(self) -> None:
        """Display current system status and statistics.
        
        Shows:
        - Configuration summary
        - Storage usage statistics
        - Website session history
        - System health information
        """
        try:
            config_loader = ConfigLoader(self.config_path)
            config = config_loader.load_config()
            
            storage = StorageManager()
            stats = storage.get_storage_stats()
            
            print("\n=== Automation System Status ===")
            print(f"Configuration: {self.config_path}")
            print(f"Websites configured: {len(config.websites)}")
            print(f"Total data storage: {stats['total_size_mb']} MB")
            print(f"Total sessions: {stats['total_sessions']}")
            
            print("\n=== Website Status ===")
            for website in config.websites:
                website_stats = stats['websites'].get(website.folder_name, {})
                sessions = website_stats.get('sessions', 0)
                latest = website_stats.get('latest_session', 'Never')
                print(f"  {website.name}: {sessions} sessions, latest: {latest}")
            
        except Exception as e:
            print(f"Status check failed: {e}")


async def main() -> None:
    """Main entry point for the automation system.
    
    Handles command-line argument parsing and delegates to appropriate
    system methods based on user commands.
    
    Commands:
    - start: Run continuous automation
    - run: Execute manual check
    - status: Show system status
    - init: Create example configuration
    """
    parser = argparse.ArgumentParser(description="Automated Web Interaction System")
    parser.add_argument("--config", default="config.yaml", help="Configuration file path")
    parser.add_argument("--automation-mode", choices=["mcp", "screenshot"], default="mcp", 
                       help="Automation method: 'mcp' for accessibility-based (default) or 'screenshot' for traditional")
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    subparsers.add_parser("start", help="Start the automation system")
    subparsers.add_parser("status", help="Show system status")
    subparsers.add_parser("init", help="Create example configuration")
    
    manual_parser = subparsers.add_parser("run", help="Run manual check")
    manual_parser.add_argument("--website", help="Specific website to check")
    
    args = parser.parse_args()
    
    system = AutomationSystem(args.config)
    use_mcp = args.automation_mode == "mcp"
    
    if args.command == "start":
        await system.start(use_mcp=use_mcp)
    elif args.command == "run":
        await system.run_manual_check(args.website, use_mcp=use_mcp)
    elif args.command == "status":
        system.show_status()
    elif args.command == "init":
        system.create_example_config()
    else:
        parser.print_help()


if __name__ == "__main__":
    """Entry point when script is run directly.
    
    Provides graceful error handling for:
    - User interruption (Ctrl+C)
    - Configuration errors
    - Unexpected system errors
    """
    try:
        # Log system startup
        health_logger = get_health_logger()
        health_logger.log_system_event(
            "startup",
            "Automation system starting",
            "info",
            {"command_line_args": sys.argv}
        )
        
        asyncio.run(main())
        
    except KeyboardInterrupt:
        print("\nShutdown requested by user")
        health_logger = get_health_logger()
        health_logger.log_system_event(
            "shutdown",
            "System shutdown by user interrupt",
            "info"
        )
    except ConfigError as e:
        print(f"Configuration Error: {e}")
        print("\nPlease check your config.yaml file and environment variables.")
        print("Run 'python main.py init' to create an example configuration.")
        sys.exit(1)
    except Exception as e:
        print(f"Fatal error: {e}")
        health_logger = get_health_logger()
        health_logger.log_system_event(
            "crash",
            f"System crashed with error: {str(e)}",
            "critical",
            {"error_type": type(e).__name__}
        )
        sys.exit(1)