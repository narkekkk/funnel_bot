import logging
import json
from datetime import datetime
from typing import Dict, Any, Optional
from pathlib import Path


class AIDecisionLogger:
    """Dedicated logger for AI thoughts, decisions, and reasoning"""
    
    def __init__(self, log_directory: str):
        self.log_directory = Path(log_directory)
        self.log_directory.mkdir(parents=True, exist_ok=True)
        
        # Create separate AI decision log file
        self.ai_log_file = self.log_directory / "ai_decisions.log"
        
        # Setup dedicated AI logger
        self.logger = logging.getLogger("ai_decision_logger")
        self.logger.setLevel(logging.INFO)
        
        # Remove existing handlers to avoid duplicates
        for handler in self.logger.handlers[:]:
            self.logger.removeHandler(handler)
        
        # Create file handler for AI decisions
        handler = logging.FileHandler(self.ai_log_file, mode='a', encoding='utf-8')
        handler.setLevel(logging.INFO)
        
        # Create detailed formatter for AI decisions
        formatter = logging.Formatter(
            '%(asctime)s - AI_DECISION - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        self.logger.addHandler(handler)
        
        # Prevent propagation to root logger
        self.logger.propagate = False
    
    def log_ai_analysis(self, 
                       interaction_num: int,
                       screenshot_path: str, 
                       ai_decision: Dict[str, Any],
                       is_stuck: bool = False,
                       alternatives_tried: list = None):
        """Log detailed AI analysis and decision making"""
        
        if alternatives_tried is None:
            alternatives_tried = []
        
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "interaction": interaction_num,
            "screenshot": Path(screenshot_path).name,
            "stuck_detection": {
                "is_stuck": is_stuck,
                "alternatives_tried": alternatives_tried
            },
            "ai_decision": {
                "action": ai_decision.get("action", "unknown"),
                "selector": ai_decision.get("selector", ""),
                "value": ai_decision.get("value", ""),
                "reason": ai_decision.get("reason", ""),
                "confidence": ai_decision.get("confidence", 0.0),
                "observations": ai_decision.get("observations", "")
            }
        }
        
        # Log human-readable format
        self.logger.info(f"INTERACTION {interaction_num}")
        self.logger.info(f"Screenshot: {Path(screenshot_path).name}")
        
        if is_stuck:
            self.logger.info(f"🔄 STUCK DETECTED - Previously tried: {alternatives_tried}")
        
        self.logger.info(f"🤖 AI REASONING: {ai_decision.get('reason', 'No reason provided')}")
        self.logger.info(f"🎯 DECISION: {ai_decision.get('action')} on '{ai_decision.get('selector', '')}' with value '{ai_decision.get('value', '')}'")
        self.logger.info(f"📊 CONFIDENCE: {ai_decision.get('confidence', 0.0)}")
        self.logger.info(f"👁️ OBSERVATIONS: {ai_decision.get('observations', 'None')}")
        self.logger.info("-" * 80)
        
        # Also log JSON format for programmatic parsing
        self.logger.info(f"JSON: {json.dumps(log_entry, indent=2)}")
        self.logger.info("=" * 100)
    
    def log_action_result(self, 
                         interaction_num: int,
                         action_result: Dict[str, Any]):
        """Log the result of executing the AI's decision"""
        
        self.logger.info(f"RESULT {interaction_num}")
        self.logger.info(f"✅ SUCCESS: {action_result.get('success', False)}")
        self.logger.info(f"🎬 ACTION: {action_result.get('action', 'unknown')}")
        
        if action_result.get("clicked_text"):
            self.logger.info(f"📝 CLICKED TEXT: '{action_result.get('clicked_text')}'")
        
        if action_result.get("error"):
            self.logger.info(f"❌ ERROR: {action_result.get('error')}")
        
        self.logger.info(f"⏰ TIMESTAMP: {action_result.get('timestamp', datetime.now())}")
        self.logger.info("-" * 80)
    
    def log_stuck_detection(self, 
                           screenshot_hash: str,
                           question_id: str,
                           is_stuck: bool,
                           recent_hashes: list):
        """Log stuck detection analysis"""
        
        self.logger.info("🔍 STUCK DETECTION ANALYSIS")
        self.logger.info(f"Current Hash: {screenshot_hash}")
        self.logger.info(f"Question ID: {question_id}")
        self.logger.info(f"Is Stuck: {is_stuck}")
        self.logger.info(f"Recent Hashes: {recent_hashes}")
        self.logger.info("-" * 80)
    
    def log_navigation_attempt(self, url: str, success: bool, current_url: str = ""):
        """Log navigation attempts"""
        
        self.logger.info("🌐 NAVIGATION ATTEMPT")
        self.logger.info(f"Target URL: {url}")
        self.logger.info(f"Success: {success}")
        if current_url:
            self.logger.info(f"Current URL: {current_url}")
        self.logger.info("-" * 80)