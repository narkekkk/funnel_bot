import logging
import json
from typing import Dict, Any, Optional
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
import requests


class NotificationError(Exception):
    pass


class SlackNotifier:
    def __init__(self, webhook_url: Optional[str] = None, token: Optional[str] = None):
        self.webhook_url = webhook_url
        self.token = token
        self.client = WebClient(token=token) if token else None
        self.logger = logging.getLogger(__name__)
    
    async def send_change_notification(self, website_name: str, changes: Dict[str, Any]) -> bool:
        if not self.webhook_url and not self.client:
            self.logger.warning("No Slack configuration provided, skipping notification")
            return False
        
        try:
            message = self._format_change_message(website_name, changes)
            
            if self.webhook_url:
                return await self._send_webhook_message(message)
            elif self.client:
                return await self._send_client_message(message)
            
            return False
            
        except Exception as e:
            self.logger.error(f"Failed to send Slack notification: {e}")
            return False
    
    def _format_change_message(self, website_name: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        has_changes = changes.get("has_significant_changes", False)
        importance = changes.get("importance", "low")
        summary = changes.get("summary", "No changes detected")
        change_list = changes.get("changes", [])
        confidence = changes.get("confidence", 0.0)
        
        if not has_changes:
            return {
                "text": f"✅ No significant changes detected on {website_name}",
                "blocks": [
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": f"*{website_name}* - Daily Check Complete\n✅ No significant changes detected"
                        }
                    }
                ]
            }
        
        importance_emoji = {
            "low": "🟡",
            "medium": "🟠", 
            "high": "🔴"
        }
        
        emoji = importance_emoji.get(importance, "🟡")
        
        blocks = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*{website_name}* - Changes Detected {emoji}\n*Summary:* {summary}"
                }
            }
        ]
        
        if change_list:
            changes_text = "\n".join([f"• {change}" for change in change_list[:5]])
            if len(change_list) > 5:
                changes_text += f"\n• ... and {len(change_list) - 5} more changes"
            
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Changes Found:*\n{changes_text}"
                }
            })
        
        blocks.append({
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"Importance: {importance.upper()} | Confidence: {confidence:.1%}"
                }
            ]
        })
        
        return {
            "text": f"{emoji} Changes detected on {website_name}",
            "blocks": blocks
        }
    
    async def _send_webhook_message(self, message: Dict[str, Any]) -> bool:
        try:
            response = requests.post(
                self.webhook_url,
                json=message,
                timeout=10
            )
            response.raise_for_status()
            self.logger.debug("Slack webhook message sent successfully")
            return True
            
        except requests.RequestException as e:
            self.logger.error(f"Failed to send webhook message: {e}")
            return False
    
    async def _send_client_message(self, message: Dict[str, Any]) -> bool:
        try:
            response = self.client.chat_postMessage(
                channel="#general",
                text=message["text"],
                blocks=message.get("blocks", [])
            )
            self.logger.debug("Slack client message sent successfully")
            return True
            
        except SlackApiError as e:
            self.logger.error(f"Failed to send client message: {e}")
            return False
    
    async def send_error_notification(self, website_name: str, error_message: str) -> bool:
        if not self.webhook_url and not self.client:
            return False
        
        message = {
            "text": f"❌ Automation Error: {website_name}",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*{website_name}* - Automation Failed ❌\n*Error:* {error_message}"
                    }
                }
            ]
        }
        
        try:
            if self.webhook_url:
                return await self._send_webhook_message(message)
            elif self.client:
                return await self._send_client_message(message)
            return False
            
        except Exception as e:
            self.logger.error(f"Failed to send error notification: {e}")
            return False
    
    async def send_daily_summary(self, summary_data: Dict[str, Any]) -> bool:
        if not self.webhook_url and not self.client:
            return False
        
        total_sites = summary_data.get("total_sites", 0)
        successful = summary_data.get("successful", 0)
        failed = summary_data.get("failed", 0)
        changes_detected = summary_data.get("changes_detected", 0)
        
        status_emoji = "✅" if failed == 0 else "⚠️"
        
        message = {
            "text": f"{status_emoji} Daily Automation Summary",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*Daily Automation Summary* {status_emoji}\n\n*Sites Processed:* {total_sites}\n*Successful:* {successful}\n*Failed:* {failed}\n*Changes Detected:* {changes_detected}"
                    }
                }
            ]
        }
        
        if summary_data.get("errors"):
            error_text = "\n".join([f"• {error}" for error in summary_data["errors"][:3]])
            message["blocks"].append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Recent Errors:*\n{error_text}"
                }
            })
        
        try:
            if self.webhook_url:
                return await self._send_webhook_message(message)
            elif self.client:
                return await self._send_client_message(message)
            return False
            
        except Exception as e:
            self.logger.error(f"Failed to send daily summary: {e}")
            return False