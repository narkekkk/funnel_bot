import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from ..config.models import SystemConfig, WebsiteConfig, CheckFrequency
from ..utils.storage import StorageManager
from ..utils.notifications import SlackNotifier
from ..utils.logging_config import setup_logging
from .automation_engine import WebsiteAutomationEngine
from .mcp_automation_engine import MCPAutomationEngine


class AutomationScheduler:
    def __init__(self, config: SystemConfig, use_mcp: bool = True):
        self.config = config
        self.scheduler = AsyncIOScheduler()
        self.storage_manager = StorageManager()
        self.notifier = SlackNotifier(webhook_url=config.global_settings.slack_webhook_url)
        
        # Choose automation engine based on MCP preference
        if use_mcp:
            self.automation_engine = MCPAutomationEngine(config.global_settings, self.storage_manager)
            # Configure MCP mode with fallback enabled
            self.automation_engine.set_mcp_mode(enabled=True, fallback_enabled=True)
            self.logger = logging.getLogger(__name__)
            self.logger.info("🔬 Using MCP-enhanced automation engine with screenshot fallback")
        else:
            self.automation_engine = WebsiteAutomationEngine(config.global_settings, self.storage_manager)
            self.logger = logging.getLogger(__name__)
            self.logger.info("📸 Using traditional screenshot-based automation engine")
        
        self.daily_summary = {
            "total_sites": 0,
            "successful": 0,
            "failed": 0,
            "changes_detected": 0,
            "errors": []
        }
    
    def start(self):
        try:
            self._schedule_website_checks()
            self._schedule_maintenance_tasks()
            
            self.scheduler.start()
            self.logger.info("Automation scheduler started successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to start scheduler: {e}")
            raise
    
    def stop(self):
        try:
            self.scheduler.shutdown(wait=True)
            self.logger.info("Automation scheduler stopped")
        except Exception as e:
            self.logger.error(f"Error stopping scheduler: {e}")
    
    def _schedule_website_checks(self):
        for website in self.config.websites:
            if website.check_frequency == CheckFrequency.DAILY:
                trigger = CronTrigger(hour=9, minute=0)
            elif website.check_frequency == CheckFrequency.WEEKLY:
                trigger = CronTrigger(day_of_week=1, hour=9, minute=0)
            elif website.check_frequency == CheckFrequency.HOURLY:
                trigger = IntervalTrigger(hours=1)
            else:
                trigger = CronTrigger(hour=9, minute=0)
            
            self.scheduler.add_job(
                self._process_website_with_retry,
                trigger=trigger,
                args=[website],
                id=f"website_{website.name}",
                name=f"Process {website.name}",
                max_instances=1,
                coalesce=True
            )
            
            self.logger.info(f"Scheduled {website.name} for {website.check_frequency} checks")
    
    def _schedule_maintenance_tasks(self):
        self.scheduler.add_job(
            self._cleanup_old_data,
            CronTrigger(hour=2, minute=0),
            id="cleanup_task",
            name="Cleanup old data",
            max_instances=1
        )
        
        self.scheduler.add_job(
            self._send_daily_summary,
            CronTrigger(hour=18, minute=0),
            id="daily_summary",
            name="Send daily summary",
            max_instances=1
        )
        
        self.logger.info("Scheduled maintenance tasks")
    
    async def _process_website_with_retry(self, website_config: WebsiteConfig):
        max_retries = self.config.global_settings.retry_attempts
        retry_delay = self.config.global_settings.retry_delay_seconds
        
        self.daily_summary["total_sites"] += 1
        
        for attempt in range(max_retries + 1):
            try:
                self.logger.info(f"Processing {website_config.name} (attempt {attempt + 1}/{max_retries + 1})")
                
                session_result = await self.automation_engine.run_website_session(website_config)
                
                if session_result["status"] == "completed":
                    self.daily_summary["successful"] += 1
                    await self._handle_successful_session(website_config, session_result)
                    return
                else:
                    raise Exception(session_result.get("error_message", "Session failed"))
                
            except Exception as e:
                self.logger.error(f"Attempt {attempt + 1} failed for {website_config.name}: {e}")
                
                if attempt < max_retries:
                    self.logger.info(f"Retrying {website_config.name} in {retry_delay} seconds...")
                    await asyncio.sleep(retry_delay)
                else:
                    self.daily_summary["failed"] += 1
                    self.daily_summary["errors"].append(f"{website_config.name}: {str(e)}")
                    await self.notifier.send_error_notification(website_config.name, str(e))
                    break
    
    async def _handle_successful_session(self, website_config: WebsiteConfig, session_result: Dict[str, Any]):
        try:
            change_result = await self.automation_engine.detect_changes(website_config)
            
            if change_result and change_result.get("has_significant_changes", False):
                self.daily_summary["changes_detected"] += 1
                await self.notifier.send_change_notification(website_config.name, change_result)
                self.logger.info(f"Changes detected and notification sent for {website_config.name}")
            else:
                self.logger.info(f"No significant changes detected for {website_config.name}")
                
        except Exception as e:
            self.logger.error(f"Change detection failed for {website_config.name}: {e}")
    
    async def _cleanup_old_data(self):
        try:
            retention_days = self.config.global_settings.results_retention_days
            deleted_count = self.storage_manager.cleanup_old_data(retention_days)
            self.logger.info(f"Cleanup completed: {deleted_count} old sessions removed")
            
        except Exception as e:
            self.logger.error(f"Cleanup task failed: {e}")
    
    async def _send_daily_summary(self):
        try:
            if self.daily_summary["total_sites"] > 0:
                await self.notifier.send_daily_summary(self.daily_summary)
                self.logger.info("Daily summary sent")
            
            self.daily_summary = {
                "total_sites": 0,
                "successful": 0,
                "failed": 0,
                "changes_detected": 0,
                "errors": []
            }
            
        except Exception as e:
            self.logger.error(f"Failed to send daily summary: {e}")
    
    async def run_manual_check(self, website_name: str = None):
        """Run manual check and wait for completion"""
        if website_name:
            website = next((w for w in self.config.websites if w.name == website_name), None)
            if website:
                self.logger.info(f"Starting manual check for: {website_name}")
                await self._process_website_with_retry(website)
                self.logger.info(f"Manual check completed for: {website_name}")
            else:
                self.logger.error(f"Website {website_name} not found in configuration")
        else:
            self.logger.info("Starting manual check for all websites")
            tasks = []
            for website in self.config.websites:
                task = asyncio.create_task(self._process_website_with_retry(website))
                tasks.append(task)
            
            if tasks:
                await asyncio.gather(*tasks)
                self.logger.info("Manual check completed for all websites")
    
    def get_status(self) -> Dict[str, Any]:
        jobs = []
        for job in self.scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run": job.next_run_time,
                "trigger": str(job.trigger)
            })
        
        return {
            "scheduler_running": self.scheduler.running,
            "total_jobs": len(jobs),
            "jobs": jobs,
            "daily_summary": self.daily_summary.copy()
        }