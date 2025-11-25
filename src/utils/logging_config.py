import logging
import logging.handlers
import os
import json
import traceback
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
from contextlib import contextmanager


def setup_logging(log_level: str = "INFO", log_dir: str = "logs"):
    log_dir_path = Path(log_dir)
    log_dir_path.mkdir(parents=True, exist_ok=True)
    
    level = getattr(logging, log_level.upper(), logging.INFO)
    
    main_log_file = log_dir_path / "automation.log"
    error_log_file = log_dir_path / "errors.log"
    
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.handlers.RotatingFileHandler(
                main_log_file,
                maxBytes=10*1024*1024,
                backupCount=5
            ),
            logging.StreamHandler()
        ]
    )
    
    error_handler = logging.handlers.RotatingFileHandler(
        error_log_file,
        maxBytes=5*1024*1024,
        backupCount=3
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(
        logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    )
    
    logging.getLogger().addHandler(error_handler)
    
    logging.getLogger("playwright").setLevel(logging.WARNING)
    logging.getLogger("google.generativeai").setLevel(logging.WARNING)
    
    logger = logging.getLogger(__name__)
    logger.info(f"Logging configured with level {log_level}")
    
    return logger


class StructuredFormatter(logging.Formatter):
    """Custom formatter that outputs structured JSON logs."""
    
    def format(self, record):
        log_entry = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno
        }
        
        # Add extra context if available
        if hasattr(record, 'website_name'):
            log_entry['website_name'] = record.website_name
        if hasattr(record, 'session_id'):
            log_entry['session_id'] = record.session_id
        if hasattr(record, 'action_type'):
            log_entry['action_type'] = record.action_type
        if hasattr(record, 'performance_data'):
            log_entry['performance_data'] = record.performance_data
        
        # Add exception info if present
        if record.exc_info:
            log_entry['exception'] = {
                'type': record.exc_info[0].__name__ if record.exc_info[0] else None,
                'message': str(record.exc_info[1]) if record.exc_info[1] else None,
                'traceback': traceback.format_exception(*record.exc_info)
            }
        
        return json.dumps(log_entry, default=str)


class ContextualLogger:
    """Logger with contextual information support."""
    
    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self.context = {}
    
    def set_context(self, **kwargs):
        """Set context for all subsequent log messages."""
        self.context.update(kwargs)
    
    def clear_context(self):
        """Clear all context."""
        self.context.clear()
    
    def _log_with_context(self, level, message, **kwargs):
        """Log message with context."""
        extra = {**self.context, **kwargs}
        self.logger.log(level, message, extra=extra)
    
    def debug(self, message, **kwargs):
        self._log_with_context(logging.DEBUG, message, **kwargs)
    
    def info(self, message, **kwargs):
        self._log_with_context(logging.INFO, message, **kwargs)
    
    def warning(self, message, **kwargs):
        self._log_with_context(logging.WARNING, message, **kwargs)
    
    def error(self, message, **kwargs):
        self._log_with_context(logging.ERROR, message, **kwargs)
    
    def critical(self, message, **kwargs):
        self._log_with_context(logging.CRITICAL, message, **kwargs)
    
    @contextmanager
    def session_context(self, website_name: str, session_id: str):
        """Context manager for session-specific logging."""
        old_context = self.context.copy()
        self.context.update({
            'website_name': website_name,
            'session_id': session_id
        })
        try:
            yield self
        finally:
            self.context = old_context
    
    @contextmanager
    def action_context(self, action_type: str, **action_data):
        """Context manager for action-specific logging."""
        old_context = self.context.copy()
        self.context.update({
            'action_type': action_type,
            **action_data
        })
        try:
            yield self
        finally:
            self.context = old_context


class HealthLogger:
    """Specialized logger for health checks and system monitoring."""
    
    def __init__(self, logger: ContextualLogger):
        self.logger = logger
    
    def log_health_check(self, component: str, status: str, details: Dict[str, Any] = None):
        """Log health check results."""
        self.logger.info(
            f"Health check: {component} is {status}",
            component=component,
            health_status=status,
            health_details=details or {}
        )
    
    def log_performance_metric(self, metric_name: str, value: float, unit: str = None, context: Dict[str, Any] = None):
        """Log performance metrics."""
        self.logger.info(
            f"Performance metric: {metric_name} = {value}{' ' + unit if unit else ''}",
            metric_name=metric_name,
            metric_value=value,
            metric_unit=unit,
            performance_data=context or {}
        )
    
    def log_system_event(self, event_type: str, description: str, severity: str = "info", data: Dict[str, Any] = None):
        """Log system-level events."""
        log_method = getattr(self.logger, severity.lower(), self.logger.info)
        log_method(
            f"System event: {description}",
            event_type=event_type,
            event_description=description,
            event_data=data or {}
        )
    
    def log_automation_milestone(self, milestone: str, website_name: str, session_id: str, details: Dict[str, Any] = None):
        """Log automation milestones."""
        self.logger.info(
            f"Automation milestone: {milestone}",
            milestone=milestone,
            website_name=website_name,
            session_id=session_id,
            milestone_details=details or {}
        )


def get_health_logger() -> HealthLogger:
    """Get a health logger instance."""
    base_logger = logging.getLogger("health")
    contextual_logger = ContextualLogger(base_logger)
    return HealthLogger(contextual_logger)


def setup_structured_logging(log_level: str = "INFO", log_dir: str = "logs") -> ContextualLogger:
    """Setup structured logging with JSON output."""
    log_dir_path = Path(log_dir)
    log_dir_path.mkdir(parents=True, exist_ok=True)
    
    level = getattr(logging, log_level.upper(), logging.INFO)
    
    # Clear existing handlers
    logging.getLogger().handlers.clear()
    
    structured_log_file = log_dir_path / "structured.log"
    
    # Structured log handler
    structured_handler = logging.handlers.RotatingFileHandler(
        structured_log_file,
        maxBytes=10*1024*1024,
        backupCount=5
    )
    structured_handler.setLevel(level)
    structured_handler.setFormatter(StructuredFormatter())
    
    # Console handler (human-readable)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(
        logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    )
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.addHandler(structured_handler)
    root_logger.addHandler(console_handler)
    
    # Configure third-party loggers
    logging.getLogger("playwright").setLevel(logging.WARNING)
    logging.getLogger("google.generativeai").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    
    # Create contextual logger
    base_logger = logging.getLogger(__name__)
    contextual_logger = ContextualLogger(base_logger)
    
    contextual_logger.info("Structured logging configured", 
                          log_level=log_level, 
                          log_directory=str(log_dir_path))
    
    return contextual_logger