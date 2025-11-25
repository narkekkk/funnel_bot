"""
Comprehensive Flow Logger for Automation System

This module provides detailed logging of the entire automation flow including:
- Session lifecycle and initialization
- Navigation events and page changes  
- MCP operations and server communication
- AI interactions and decision making
- Browser actions and interactions
- Error handling and recovery
- Performance metrics and timing
- State transitions and flow control

This gives complete visibility into the automation process for debugging and optimization.
"""

import logging
import json
import time
import uuid
from datetime import datetime
from typing import Dict, Any, Optional, List
from pathlib import Path
from dataclasses import dataclass, asdict


@dataclass
class FlowEvent:
    """Represents a single event in the automation flow."""
    session_id: str
    timestamp: str
    component: str  # mcp_client, ai_client, parser, browser, engine, etc.
    event_type: str  # navigation, ai_decision, mcp_operation, error, action, etc.
    data: Dict[str, Any]
    duration_ms: Optional[int] = None
    success: bool = True
    interaction_num: Optional[int] = None
    error_message: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)


class ComprehensiveFlowLogger:
    """Comprehensive logger for the entire automation flow."""
    
    def __init__(self, log_directory: str, session_name: str = None):
        """
        Initialize comprehensive flow logger.
        
        Args:
            log_directory: Directory to store log files
            session_name: Optional session name, defaults to timestamp
        """
        self.log_directory = Path(log_directory)
        self.log_directory.mkdir(parents=True, exist_ok=True)
        
        # Generate unique session ID
        self.session_id = str(uuid.uuid4())
        self.session_start_time = datetime.now()
        
        # Create session-specific log file
        if session_name:
            log_filename = f"flow_log_{session_name}_{self.session_start_time.strftime('%Y%m%d_%H%M%S')}.log"
        else:
            log_filename = f"flow_log_{self.session_start_time.strftime('%Y%m%d_%H%M%S')}.log"
            
        self.log_file = self.log_directory / log_filename
        
        # Setup dedicated flow logger
        self.logger = logging.getLogger(f"comprehensive_flow_logger_{self.session_id}")
        self.logger.setLevel(logging.INFO)
        
        # Remove existing handlers to avoid duplicates
        for handler in self.logger.handlers[:]:
            self.logger.removeHandler(handler)
        
        # Create file handler for flow events
        handler = logging.FileHandler(self.log_file, mode='w', encoding='utf-8')
        handler.setLevel(logging.INFO)
        
        # Create detailed formatter
        formatter = logging.Formatter(
            '%(asctime)s - FLOW - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        self.logger.addHandler(handler)
        
        # Prevent propagation to root logger
        self.logger.propagate = False
        
        # Track current operation timing
        self._operation_start_times = {}
        
        # Log session start
        self.log_session_start()
    
    def log_session_start(self, config_data: Dict[str, Any] = None):
        """Log the start of an automation session."""
        event_data = {
            "session_id": self.session_id,
            "start_time": self.session_start_time.isoformat(),
            "log_file": str(self.log_file)
        }
        
        if config_data:
            event_data["config"] = config_data
            
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component="session",
            event_type="session_start",
            data=event_data,
            success=True
        )
        
        self._log_event(event)
        
    def log_session_end(self, status: str = "completed", final_stats: Dict[str, Any] = None):
        """Log the end of an automation session."""
        session_duration = (datetime.now() - self.session_start_time).total_seconds()
        
        event_data = {
            "session_id": self.session_id,
            "status": status,
            "duration_seconds": session_duration,
            "end_time": datetime.now().isoformat()
        }
        
        if final_stats:
            event_data["stats"] = final_stats
            
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component="session",
            event_type="session_end",
            data=event_data,
            duration_ms=int(session_duration * 1000),
            success=(status == "completed")
        )
        
        self._log_event(event)
    
    def start_operation(self, operation_id: str) -> str:
        """Start timing an operation and return the operation ID."""
        self._operation_start_times[operation_id] = time.time()
        return operation_id
    
    def end_operation(self, operation_id: str) -> int:
        """End timing an operation and return duration in milliseconds."""
        if operation_id in self._operation_start_times:
            duration_ms = int((time.time() - self._operation_start_times[operation_id]) * 1000)
            del self._operation_start_times[operation_id]
            return duration_ms
        return 0
    
    def log_navigation(self, url: str, success: bool, current_url: str = "", 
                      interaction_num: int = None, error: str = None):
        """Log navigation attempts and results."""
        event_data = {
            "target_url": url,
            "current_url": current_url,
            "navigation_type": "browser_navigate"
        }
        
        if error:
            event_data["error_details"] = error
            
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component="browser",
            event_type="navigation",
            data=event_data,
            success=success,
            interaction_num=interaction_num,
            error_message=error
        )
        
        self._log_event(event)
    
    def log_mcp_operation(self, operation: str, request_data: Dict[str, Any] = None, 
                         response_data: Dict[str, Any] = None, success: bool = True,
                         duration_ms: int = None, error: str = None):
        """Log MCP server operations."""
        event_data = {
            "operation": operation,
            "request": request_data or {},
            "response_preview": self._truncate_data(response_data) if response_data else {}
        }
        
        if error:
            event_data["error_details"] = error
            
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component="mcp_client",
            event_type="mcp_operation",
            data=event_data,
            duration_ms=duration_ms,
            success=success,
            error_message=error
        )
        
        self._log_event(event)
    
    def log_accessibility_parsing(self, raw_response: Dict[str, Any] = None,
                                 parsed_result: Dict[str, Any] = None, success: bool = True,
                                 duration_ms: int = None, error: str = None):
        """Log accessibility tree parsing attempts."""
        event_data = {
            "parsing_method": "yaml_accessibility_tree"
        }
        
        if raw_response:
            event_data["raw_response_preview"] = self._truncate_data(raw_response)
            
        if parsed_result:
            event_data["parsed_result"] = {
                "total_elements": parsed_result.get("total_elements", 0),
                "interactive_elements": len(parsed_result.get("interactive_elements", [])),
                "has_yaml_content": "yaml_content" in parsed_result
            }
            
        if error:
            event_data["error_details"] = error
            
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component="accessibility_parser",
            event_type="parsing",
            data=event_data,
            duration_ms=duration_ms,
            success=success,
            error_message=error
        )
        
        self._log_event(event)
    
    def log_ai_interaction(self, prompt: str, response: str, model: str = "gemini-2.5-flash-lite-preview-06-17",
                          decision_data: Dict[str, Any] = None, interaction_num: int = None,
                          duration_ms: int = None, success: bool = True, error: str = None):
        """Log AI interactions and decisions."""
        event_data = {
            "model": model,
            "prompt_preview": self._truncate_text(prompt, 200),
            "response_preview": self._truncate_text(response, 300),
            "prompt_length": len(prompt),
            "response_length": len(response)
        }
        
        if decision_data:
            event_data["decision"] = {
                "action": decision_data.get("action"),
                "element_ref": decision_data.get("element_ref"),
                "confidence": decision_data.get("confidence"),
                "reason_preview": self._truncate_text(decision_data.get("reason", ""), 100)
            }
            
        if error:
            event_data["error_details"] = error
            
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component="ai_client",
            event_type="ai_interaction",
            data=event_data,
            duration_ms=duration_ms,
            success=success,
            interaction_num=interaction_num,
            error_message=error
        )
        
        self._log_event(event)
    
    def log_browser_action(self, action: str, element_data: Dict[str, Any] = None,
                          success: bool = True, interaction_num: int = None,
                          duration_ms: int = None, error: str = None):
        """Log browser actions like clicking, filling forms, taking screenshots."""
        event_data = {
            "action": action,
            "element": element_data or {}
        }
        
        if error:
            event_data["error_details"] = error
            
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component="browser",
            event_type="action",
            data=event_data,
            duration_ms=duration_ms,
            success=success,
            interaction_num=interaction_num,
            error_message=error
        )
        
        self._log_event(event)
    
    def log_state_change(self, from_state: str, to_state: str, reason: str,
                        interaction_num: int = None, context_data: Dict[str, Any] = None):
        """Log automation state changes like stuck detection, fallback switches."""
        event_data = {
            "from_state": from_state,
            "to_state": to_state,
            "reason": reason,
            "context": context_data or {}
        }
        
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component="engine",
            event_type="state_change",
            data=event_data,
            success=True,
            interaction_num=interaction_num
        )
        
        self._log_event(event)
    
    def log_error(self, component: str, error_type: str, error_message: str,
                 context_data: Dict[str, Any] = None, interaction_num: int = None):
        """Log errors with full context."""
        event_data = {
            "error_type": error_type,
            "error_message": error_message,
            "context": context_data or {}
        }
        
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component=component,
            event_type="error",
            data=event_data,
            success=False,
            interaction_num=interaction_num,
            error_message=error_message
        )
        
        self._log_event(event)
    
    def log_retry_attempt(self, operation: str, attempt_num: int, max_attempts: int,
                         reason: str, interaction_num: int = None):
        """Log retry attempts for operations."""
        event_data = {
            "operation": operation,
            "attempt": attempt_num,
            "max_attempts": max_attempts,
            "reason": reason
        }
        
        event = FlowEvent(
            session_id=self.session_id,
            timestamp=datetime.now().isoformat(),
            component="engine",
            event_type="retry_attempt",
            data=event_data,
            success=True,
            interaction_num=interaction_num
        )
        
        self._log_event(event)
    
    def _log_event(self, event: FlowEvent):
        """Internal method to log an event."""
        # Log human-readable format
        status_emoji = "✅" if event.success else "❌"
        component_emoji = {
            "session": "🎬",
            "browser": "🌐", 
            "mcp_client": "🔗",
            "accessibility_parser": "🌳",
            "ai_client": "🤖",
            "engine": "⚙️"
        }.get(event.component, "📋")
        
        interaction_prefix = f"[{event.interaction_num}] " if event.interaction_num is not None else ""
        duration_suffix = f" ({event.duration_ms}ms)" if event.duration_ms else ""
        
        self.logger.info(f"{component_emoji} {status_emoji} {interaction_prefix}{event.component.upper()}: {event.event_type}{duration_suffix}")
        
        if event.error_message:
            self.logger.info(f"   ❌ Error: {event.error_message}")
        
        # Log key data points
        for key, value in event.data.items():
            if key in ["operation", "action", "target_url", "decision", "error_type"]:
                self.logger.info(f"   📋 {key}: {value}")
        
        self.logger.info("-" * 80)
        
        # Log full JSON for programmatic parsing
        self.logger.info(f"JSON: {json.dumps(event.to_dict(), indent=2)}")
        self.logger.info("=" * 100)
    
    def _truncate_text(self, text: str, max_length: int) -> str:
        """Truncate text to a maximum length."""
        if not text:
            return ""
        if len(text) <= max_length:
            return text
        return text[:max_length] + "..."
    
    def _truncate_data(self, data: Dict[str, Any], max_size: int = 500) -> Dict[str, Any]:
        """Truncate data dictionary for preview."""
        if not data:
            return {}
        
        data_str = json.dumps(data)
        if len(data_str) <= max_size:
            return data
        
        # Return truncated version with key info
        truncated = {}
        for key, value in data.items():
            if len(json.dumps(truncated)) > max_size:
                truncated["..."] = f"truncated ({len(data)} total keys)"
                break
            truncated[key] = value
            
        return truncated
    
    def get_session_summary(self) -> Dict[str, Any]:
        """Get a summary of the current session."""
        return {
            "session_id": self.session_id,
            "start_time": self.session_start_time.isoformat(),
            "log_file": str(self.log_file),
            "duration_seconds": (datetime.now() - self.session_start_time).total_seconds()
        }