import asyncio
import logging
import traceback
import hashlib
from datetime import datetime
from typing import Dict, Any, List, Optional, Union
from pathlib import Path
from contextlib import asynccontextmanager
from enum import Enum

from ..automation.browser import BrowserManager, BrowserError
from ..ai.gemini_client import GeminiClient, GeminiError
from ..utils.storage import StorageManager, StorageError
from ..utils.ai_decision_logger import AIDecisionLogger
from ..config.models import WebsiteConfig, GlobalConfig


class AutomationErrorType(str, Enum):
    NAVIGATION_FAILED = "navigation_failed"
    AI_ANALYSIS_FAILED = "ai_analysis_failed"
    BROWSER_ERROR = "browser_error"
    TIMEOUT_ERROR = "timeout_error"
    CONFIGURATION_ERROR = "configuration_error"
    STORAGE_ERROR = "storage_error"
    NETWORK_ERROR = "network_error"
    UNEXPECTED_ERROR = "unexpected_error"


class AutomationError(Exception):
    def __init__(self, message: str, error_type: AutomationErrorType = AutomationErrorType.UNEXPECTED_ERROR, 
                 original_error: Optional[Exception] = None, retry_count: int = 0):
        super().__init__(message)
        self.error_type = error_type
        self.original_error = original_error
        self.retry_count = retry_count
        self.timestamp = datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "message": str(self),
            "error_type": self.error_type.value,
            "retry_count": self.retry_count,
            "timestamp": self.timestamp.isoformat(),
            "original_error": str(self.original_error) if self.original_error else None
        }


class WebsiteAutomationEngine:
    def __init__(self, global_config: GlobalConfig, storage_manager: StorageManager):
        self.global_config = global_config
        self.storage_manager = storage_manager
        self.logger = logging.getLogger(__name__)
        
        self.gemini_client = GeminiClient(
            global_config.gemini_api_key,
            use_vertex_ai=getattr(global_config, 'use_vertex_ai', False),
            google_cloud_project=getattr(global_config, 'google_cloud_project', None),
            google_cloud_location=getattr(global_config, 'google_cloud_location', None)
        )
        self.browser_manager = BrowserManager(
            headless=global_config.browser_headless,
            screenshot_quality=global_config.screenshot_quality
        )
        
        # Track screenshots for stuck detection
        self.screenshot_hashes = []
        self.stuck_detection_window = 3  # Number of screenshots to compare
        self.alternative_answers_tried = {}  # Track alternative answers tried per question
        
        # AI decision logger
        self.ai_logger = None
        
    async def run_website_session(self, website_config: WebsiteConfig) -> Dict[str, Any]:
        session_start_time = datetime.now()
        session_data = {
            "website_name": website_config.name,
            "website_url": str(website_config.url),
            "start_time": session_start_time,
            "end_time": None,
            "status": "running",
            "actions_taken": [],
            "screenshots_captured": [],
            "final_url": None,
            "error_message": None,
            "interactions_count": 0
        }
        
        self.logger.info(f"Starting automation session for {website_config.name}")
        
        # Create new session directory with timestamp and website name
        session_dir = self.storage_manager.create_new_session_directory(
            website_config.name,
            website_config.folder_name,
            session_start_time
        )
        
        # Initialize AI decision logger for this session
        self.ai_logger = AIDecisionLogger(str(session_dir / "logs"))
        
        try:
            self.logger.info(f"🚀 Starting browser session...")
            async with self.browser_manager.session():
                self.logger.info(f"✅ Browser session started successfully")
                session_data = await self._execute_automation_workflow(website_config, session_data)
                self.logger.info(f"✅ Automation workflow completed")
            
            session_data["status"] = "completed"
            session_data["end_time"] = datetime.now()
            self.logger.info(f"🎉 Session completed successfully for {website_config.name}")
            
        except Exception as e:
            self.logger.error(f"💥 Session failed for {website_config.name}: {e}")
            import traceback
            self.logger.error(f"Full error traceback: {traceback.format_exc()}")
            session_data["status"] = "failed"
            session_data["error_message"] = str(e)
            session_data["end_time"] = datetime.now()
        
        finally:
            try:
                self.storage_manager.save_current_session_data(session_data)
                self.storage_manager.save_current_session_action_log(session_data["actions_taken"])
            except StorageError as e:
                self.logger.error(f"Failed to save session data: {e}")
        
        return session_data
    
    async def _execute_automation_workflow(self, website_config: WebsiteConfig, session_data: Dict[str, Any]) -> Dict[str, Any]:
        self.logger.info(f"🌐 Starting workflow for {website_config.name}")
        
        # Navigation with retry
        self.logger.info(f"📍 Navigating to: {website_config.url}")
        # Use default timeout of 30 seconds if not specified in global config
        timeout_ms = getattr(self.global_config, 'timeout_seconds', 30) * 1000
        nav_success = await self.browser_manager.navigate_to(str(website_config.url), timeout_ms)
        
        if not nav_success:
            self.logger.error(f"❌ Navigation failed to {website_config.url}")
            raise AutomationError(f"Failed to navigate to {website_config.url}")
        
        self.logger.info("✅ Navigation successful")
        session_data["final_url"] = await self.browser_manager.get_current_url()
        self.logger.info(f"📍 Current URL: {session_data['final_url']}")
        
        # Wait for page to load
        self.logger.info("⏳ Waiting for page to fully load...")
        await asyncio.sleep(3)
        
        if website_config.login_required and website_config.username and website_config.password:
            self.logger.info("🔐 Login required - handling authentication...")
            await self._handle_login(website_config, session_data)
        
        self.logger.info(f"🎯 Starting automation loop - {website_config.max_interactions} max interactions")
        
        for interaction_num in range(website_config.max_interactions):
            try:
                self.logger.info(f"🔄 Interaction {interaction_num + 1}/{website_config.max_interactions}")
                
                # Take screenshot with numeric naming
                screenshot_path = self.storage_manager.get_next_screenshot_path()
                screenshot_filename = Path(screenshot_path).name
                
                self.logger.info(f"📸 Taking screenshot: {screenshot_filename}")
                if not await self.browser_manager.take_screenshot(screenshot_path):
                    self.logger.warning(f"❌ Failed to take screenshot {interaction_num}")
                    continue
                
                session_data["screenshots_captured"].append(screenshot_filename)
                self.logger.info(f"✅ Screenshot saved: {screenshot_path}")
                
                # Check for stuck detection
                screenshot_hash = self._get_screenshot_hash(screenshot_path)
                self.screenshot_hashes.append(screenshot_hash)
                
                is_stuck = self._is_stuck_on_same_screen(screenshot_hash)
                if is_stuck:
                    self.logger.warning(f"🔄 Detected stuck on same screen - trying alternative approach")
                
                # AI Analysis
                self.logger.info(f"🤖 Analyzing screenshot with AI...")
                alternatives_tried = self.alternative_answers_tried.get(self._get_question_id_from_hash(screenshot_hash), [])
                
                ai_decision = await self.gemini_client.analyze_screenshot_for_action(
                    screenshot_path, 
                    website_config,
                    interaction_num,
                    is_stuck=is_stuck,
                    question_id=self._get_question_id_from_hash(screenshot_hash),
                    alternatives_tried=alternatives_tried
                )
                
                # Log AI decision to dedicated AI log
                if self.ai_logger:
                    self.ai_logger.log_ai_analysis(
                        interaction_num, 
                        screenshot_path, 
                        ai_decision, 
                        is_stuck, 
                        alternatives_tried
                    )
                
                self.logger.info(f"🎯 AI Decision: {ai_decision.get('action')} - {ai_decision.get('reason')}")
                
                # Check if AI is trying to click on logo/header that would restart quiz
                if self._is_logo_or_restart_click(ai_decision):
                    self.logger.warning(f"🚫 BLOCKED: AI attempted to click logo/restart element: {ai_decision.get('selector')}")
                    ai_decision = {
                        "action": "stop",
                        "reason": "Blocked logo click that would restart quiz",
                        "confidence": 1.0
                    }
                
                # Execute action
                self.logger.info(f"⚡ Executing action...")
                action_result = await self._execute_ai_action(ai_decision, session_data)
                
                # Log action result to AI log
                if self.ai_logger:
                    self.ai_logger.log_action_result(interaction_num, action_result)
                
                # Track alternative answers tried for stuck detection
                if action_result["action"] == "click" and action_result.get("success"):
                    question_id = self._get_question_id_from_hash(screenshot_hash)
                    # Extract the clicked text from the selector or action result
                    answer_text = (
                        action_result.get("clicked_text") or 
                        action_result.get("value") or 
                        self._extract_text_from_selector(ai_decision.get("selector", ""))
                    )
                    
                    if question_id not in self.alternative_answers_tried:
                        self.alternative_answers_tried[question_id] = []
                    
                    if answer_text and answer_text not in self.alternative_answers_tried[question_id]:
                        self.alternative_answers_tried[question_id].append(answer_text)
                        self.logger.info(f"📝 Tracked answer '{answer_text}' for question {question_id}")
                
                if action_result["action"] == "stop" or action_result.get("should_stop", False):
                    self.logger.info(f"🛑 Automation stopped: {action_result.get('reason', 'AI decided to stop')}")
                    break
                
                if action_result.get("success"):
                    self.logger.info(f"✅ Action successful: {action_result['action']}")
                    
                    # Wait longer after successful actions to allow page transitions
                    self.logger.info("⏳ Waiting for page transition...")
                    await asyncio.sleep(4)  # Increased wait time for page transitions
                    
                else:
                    self.logger.warning(f"❌ Action failed: {action_result['action']}")
                    # Brief pause after failed actions
                    await asyncio.sleep(1)
                
                session_data["interactions_count"] = interaction_num + 1
                
            except Exception as e:
                self.logger.error(f"💥 Error in interaction {interaction_num}: {e}")
                import traceback
                self.logger.error(f"Full traceback: {traceback.format_exc()}")
                
                session_data["actions_taken"].append({
                    "interaction": interaction_num,
                    "action": "error",
                    "error": str(e),
                    "timestamp": datetime.now()
                })
                
                if interaction_num >= 2:
                    self.logger.error("Too many consecutive errors, stopping automation")
                    break
            
        
        final_screenshot_path = self.storage_manager.get_next_screenshot_path()
        await self.browser_manager.take_screenshot(final_screenshot_path)
        session_data["screenshots_captured"].append(Path(final_screenshot_path).name)
        
        session_data["final_url"] = await self.browser_manager.get_current_url()
        
        return session_data
    
    async def _handle_login(self, website_config: WebsiteConfig, session_data: Dict[str, Any]):
        self.logger.info(f"Attempting login for {website_config.name}")
        
        await asyncio.sleep(2)
        
        username_selectors = [
            "input[name='username']", "input[name='email']", "input[type='email']",
            "#username", "#email", ".username", ".email"
        ]
        
        password_selectors = [
            "input[name='password']", "input[type='password']",
            "#password", ".password"
        ]
        
        submit_selectors = [
            "button[type='submit']", "input[type='submit']", 
            "button:contains('Login')", "button:contains('Sign In')",
            ".login-button", ".submit-button"
        ]
        
        login_successful = False
        
        for username_sel in username_selectors:
            if await self.browser_manager.is_element_present(username_sel):
                if await self.browser_manager.fill_input(username_sel, website_config.username):
                    self.logger.debug(f"Filled username field: {username_sel}")
                    break
        
        for password_sel in password_selectors:
            if await self.browser_manager.is_element_present(password_sel):
                if await self.browser_manager.fill_input(password_sel, website_config.password):
                    self.logger.debug(f"Filled password field: {password_sel}")
                    break
        
        for submit_sel in submit_selectors:
            if await self.browser_manager.is_element_present(submit_sel):
                if await self.browser_manager.click_element(submit_sel):
                    self.logger.debug(f"Clicked submit button: {submit_sel}")
                    await self.browser_manager.wait_for_navigation()
                    login_successful = True
                    break
        
        session_data["actions_taken"].append({
            "interaction": "login",
            "action": "login_attempt",
            "success": login_successful,
            "timestamp": datetime.now()
        })
        
        if login_successful:
            self.logger.info("Login attempt completed")
        else:
            self.logger.warning("Login attempt failed - no suitable elements found")
    
    async def _execute_ai_action(self, ai_decision: Dict[str, Any], session_data: Dict[str, Any]) -> Dict[str, Any]:
        action = ai_decision.get("action", "stop")
        selector = ai_decision.get("selector", "")
        coordinates = ai_decision.get("coordinates", {})
        value = ai_decision.get("value", "")
        reason = ai_decision.get("reason", "No reason provided")
        
        action_result = {
            "action": action,
            "selector": selector,
            "coordinates": coordinates,
            "value": value,
            "reason": reason,
            "success": False,
            "timestamp": datetime.now(),
            "should_stop": False
        }
        
        self.logger.info(f"Executing AI action: {action} - {reason}")
        
        try:
            if action == "stop":
                action_result["success"] = True
                action_result["should_stop"] = True
            
            elif action == "click":
                click_result = await self._smart_click(selector, reason, coordinates)
                if isinstance(click_result, dict):
                    action_result["success"] = click_result.get("success", False)
                    action_result["clicked_text"] = click_result.get("clicked_text", "")
                else:
                    action_result["success"] = click_result
                
                if action_result["success"]:
                    await self.browser_manager.wait_for_navigation(5000)
            
            elif action == "fill":
                if selector and value:
                    action_result["success"] = await self.browser_manager.fill_input(selector, value)
                else:
                    self.logger.warning(f"Fill action missing selector or value: {selector}, {value}")
            
            elif action == "select":
                if selector and value:
                    action_result["success"] = await self.browser_manager.select_option(selector, value)
                else:
                    self.logger.warning(f"Select action missing selector or value: {selector}, {value}")
            
            elif action == "submit":
                submit_selectors = [
                    selector if selector else "button[type='submit']",
                    "input[type='submit']",
                    "button:has-text('Submit')",
                    "button:has-text('Send')",
                    ".submit-button"
                ]
                
                for submit_sel in submit_selectors:
                    if await self.browser_manager.is_element_present(submit_sel):
                        action_result["success"] = await self.browser_manager.click_element(submit_sel)
                        if action_result["success"]:
                            await self.browser_manager.wait_for_navigation(10000)
                            break
            
            elif action == "navigate":
                if value:
                    action_result["success"] = await self.browser_manager.navigate_to(value)
                else:
                    self.logger.warning("Navigate action missing URL value")
            
            elif action == "upload":
                self.logger.info("Upload action detected - skipping file upload for now")
                action_result["success"] = True
            
            elif action == "coordinates":
                # Handle coordinate-based clicking
                if coordinates and isinstance(coordinates, dict) and "x_pct" in coordinates and "y_pct" in coordinates:
                    self.logger.info(f"🎯 Attempting coordinate-based click at ({coordinates.get('x_pct')}%, {coordinates.get('y_pct')}%)")
                    try:
                        coord_success = await self.browser_manager.click_coordinates(
                            coordinates["x_pct"],
                            coordinates["y_pct"],
                            coordinates.get("w_pct"),
                            coordinates.get("h_pct")
                        )
                        action_result["success"] = coord_success
                        if coord_success:
                            self.logger.info(f"✅ Coordinate click successful")
                            await self.browser_manager.wait_for_navigation(5000)
                        else:
                            self.logger.warning(f"❌ Coordinate click failed")
                    except Exception as e:
                        self.logger.error(f"❌ Coordinate click error: {e}")
                        action_result["error"] = str(e)
                else:
                    self.logger.warning("Coordinates action missing valid coordinate data")
            
            else:
                self.logger.warning(f"Unknown action type: {action}")
        
        except Exception as e:
            self.logger.error(f"Action execution failed: {e}")
            action_result["error"] = str(e)
        
        session_data["actions_taken"].append(action_result)
        return action_result
    
    async def _smart_click(self, selector: str, reason: str, coordinates: Dict[str, Any] = None) -> Union[bool, Dict[str, Any]]:
        """Advanced intelligent clicking with comprehensive fallback strategies including coordinate and icon support"""
        
        self.logger.info(f"Smart click attempt - Selector: {selector}, Coordinates: {coordinates}, Reason: {reason}")
        
        # Strategy 1: Try coordinate-based clicking first (most reliable for icons)
        if coordinates and isinstance(coordinates, dict) and "x_pct" in coordinates and "y_pct" in coordinates:
            self.logger.info(f"🎯 Attempting coordinate-based click at ({coordinates.get('x_pct')}%, {coordinates.get('y_pct')}%)")
            try:
                coord_success = await self.browser_manager.click_coordinates(
                    coordinates["x_pct"],
                    coordinates["y_pct"],
                    coordinates.get("w_pct"),
                    coordinates.get("h_pct")
                )
                if coord_success:
                    self.logger.info(f"✅ Coordinate click successful at ({coordinates.get('x_pct')}%, {coordinates.get('y_pct')}%)")
                    return {"success": True, "clicked_text": "Coordinate-based click"}
                else:
                    self.logger.warning(f"❌ Coordinate click failed, falling back to selector methods")
            except Exception as e:
                self.logger.warning(f"❌ Coordinate click error: {e}, falling back to selector methods")
        
        # Strategy 2: Try the AI-provided selector
        if selector and selector.strip() and selector != "coordinates":
            if await self.browser_manager.click_element(selector):
                clicked_text = self._extract_text_from_selector(selector)
                self.logger.info(f"✅ Clicked using AI selector: {selector}")
                return {"success": True, "clicked_text": clicked_text}
            self.logger.debug(f"❌ AI selector failed: {selector}")
        
        # Strategy 3: Icon and rating scale detection + clicking
        if self._is_icon_or_rating_context(reason):
            icon_result = await self._try_icon_based_clicking(reason)
            if icon_result.get("success"):
                return icon_result
        
        # Strategy 4: Intelligent text-based search
        extracted_text = self._extract_button_text_from_reason(reason)
        if extracted_text:
            for text in extracted_text:
                try:
                    # Advanced text-based element finding
                    result = await self.browser_manager.page.evaluate(f"""
                        () => {{
                            // Find all potentially clickable elements
                            const selectors = [
                                'button', 'a', '[role="button"]', '[onclick]', 
                                'input[type="button"]', 'input[type="submit"]',
                                '.btn', '.button', '.clickable', '[data-testid]',
                                '[role="radio"]', 'input[type="radio"]'
                            ];
                            
                            const allElements = [];
                            selectors.forEach(sel => {{
                                document.querySelectorAll(sel).forEach(el => allElements.push(el));
                            }});
                            
                            // Look for exact text match first
                            let target = allElements.find(el => 
                                el.textContent && 
                                el.textContent.trim().toLowerCase() === '{text.lower()}' &&
                                el.offsetParent !== null
                            );
                            
                            // If no exact match, try partial match
                            if (!target) {{
                                target = allElements.find(el => 
                                    el.textContent && 
                                    el.textContent.toLowerCase().includes('{text.lower()}') &&
                                    el.offsetParent !== null
                                );
                            }}
                            
                            if (target) {{
                                target.click();
                                return {{success: true, text: target.textContent.trim(), tag: target.tagName}};
                            }}
                            return {{success: false}};
                        }}
                    """)
                    
                    if result and result.get('success'):
                        self.logger.info(f"✅ Clicked using text search: '{text}' -> {result.get('tag')} '{result.get('text')}'")
                        return {"success": True, "clicked_text": result.get('text', text)}
                except Exception as e:
                    self.logger.debug(f"Text-based click failed for '{text}': {e}")
        
        # Strategy 4: Positional clicking for nth-child selectors
        if ":nth-child(" in selector or ":nth-of-type(" in selector:
            positional_result = await self._try_positional_clicking(selector)
            if positional_result.get("success"):
                return positional_result
        
        # Strategy 5: Fallback to first visible button/clickable element
        try:
            result = await self.browser_manager.page.evaluate("""
                () => {
                    const clickableSelectors = [
                        'button:not([disabled])',
                        'a[href]', 
                        '[role="button"]',
                        '[role="radio"]',
                        'input[type="button"]:not([disabled])',
                        'input[type="submit"]:not([disabled])',
                        'input[type="radio"]:not([disabled])',
                        '.btn:not(.disabled)',
                        '.button:not(.disabled)',
                        '.option:not(.disabled)',
                        '.choice:not(.disabled)',
                        '.rating-option:not(.disabled)'
                    ];
                    
                    for (const selector of clickableSelectors) {
                        const elements = document.querySelectorAll(selector);
                        for (const el of elements) {
                            if (el.offsetParent !== null) { // visible
                                el.click();
                                return {success: true, selector: selector, text: el.textContent?.trim() || 'No text'};
                            }
                        }
                    }
                    return {success: false};
                }
            """)
            
            if result and result.get('success'):
                self.logger.info(f"✅ Clicked using fallback strategy: {result.get('selector')} '{result.get('text')}'")
                return {"success": True, "clicked_text": result.get('text', '')}
        except Exception as e:
            self.logger.debug(f"Fallback click strategy failed: {e}")
        
        # Strategy 6: Try specific selectors based on context
        context_selectors = self._get_context_selectors(reason)
        for context_sel in context_selectors:
            try:
                if await self.browser_manager.is_element_present(context_sel):
                    if await self.browser_manager.click_element(context_sel):
                        clicked_text = self._extract_text_from_selector(context_sel)
                        self.logger.info(f"✅ Clicked using context selector: {context_sel}")
                        return {"success": True, "clicked_text": clicked_text}
            except Exception as e:
                self.logger.debug(f"Context selector failed '{context_sel}': {e}")
        
        self.logger.warning(f"❌ All smart click strategies failed for: {selector} ({reason})")
        return {"success": False, "clicked_text": ""}
    
    def _extract_button_text_from_reason(self, reason: str) -> List[str]:
        """Extract potential button text from AI reasoning"""
        import re
        
        # Look for quoted text or text after common phrases
        patterns = [
            r"'([^']+)'",  # Single quotes
            r'"([^"]+)"',  # Double quotes
            r"click (?:the )?([a-zA-Z]+(?:\s+[a-zA-Z]+)?)",  # "click the X" or "click X"
            r"select (?:the )?([a-zA-Z]+(?:\s+[a-zA-Z]+)?)",  # "select the X" 
            r"press (?:the )?([a-zA-Z]+(?:\s+[a-zA-Z]+)?)",   # "press the X"
        ]
        
        extracted = []
        reason_lower = reason.lower()
        
        for pattern in patterns:
            matches = re.findall(pattern, reason_lower, re.IGNORECASE)
            extracted.extend(matches)
        
        # Common button text keywords
        button_keywords = [
            'male', 'female', 'man', 'woman',
            'next', 'continue', 'submit', 'start', 'begin', 'get started',
            'yes', 'no', 'agree', 'accept', 'ok', 'okay',
            'login', 'log in', 'sign in', 'sign up', 'register',
            'save', 'send', 'go', 'search', 'find',
            'cancel', 'close', 'back', 'done', 'finish'
        ]
        
        for keyword in button_keywords:
            if keyword in reason_lower and keyword not in extracted:
                extracted.append(keyword)
        
        return list(set(extracted))  # Remove duplicates
    
    def _get_context_selectors(self, reason: str) -> List[str]:
        """Generate context-specific selectors based on reasoning"""
        selectors = []
        reason_lower = reason.lower()
        
        # Gender selection context
        if any(word in reason_lower for word in ['male', 'female', 'gender']):
            selectors.extend([
                'button[data-gender]',
                '.gender-option',
                '.gender-button',
                '[data-testid*="gender"]',
                'button:has-text("Male")',
                'button:has-text("Female")'
            ])
        
        # Rating and agreement scale context
        if any(word in reason_lower for word in ['rating', 'scale', 'agree', 'disagree', 'satisfaction', 'likert']):
            selectors.extend([
                # Positional selectors for common rating scales (prefer middle options)
                '[role="radio"]:nth-child(3)',
                '[role="radio"]:nth-child(4)',
                '.option:nth-child(3)',
                '.choice:nth-child(3)',
                '.rating-option:nth-child(3)',
                '.scale-item:nth-child(3)',
                
                # Data attribute patterns for ratings
                '[data-value="3"]',
                '[data-rating="3"]',
                '[data-level="3"]',
                '[data-score="3"]',
                '[data-choice="3"]',
                
                # Class-based rating selectors
                '.rating-3',
                '.level-3',
                '.option-3',
                '.choice-3',
                
                # Agreement scale specific
                '.agree',
                '.neutral',
                '.somewhat-agree',
                '[data-agreement="agree"]',
                '[data-agreement="neutral"]'
            ])
        
        # Icon and visual element context
        if any(word in reason_lower for word in ['icon', 'emoji', 'symbol', 'visual', 'star', 'thumb']):
            selectors.extend([
                # Icon containers with positional targeting
                '.icons :nth-child(3)',
                '.symbols :nth-child(3)',
                '.rating-icons :nth-child(3)',
                '.stars :nth-child(3)',
                '.emojis :nth-child(3)',
                
                # Visual element selectors
                '[role="button"]:nth-child(3)',
                '.icon-option:nth-child(3)',
                '.visual-choice:nth-child(3)',
                
                # Star rating specific
                '.star:nth-child(3)',
                '.star:nth-child(4)',
                '[data-stars="3"]',
                '[data-stars="4"]'
            ])
        
        # Form submission context
        if any(word in reason_lower for word in ['submit', 'send', 'save']):
            selectors.extend([
                'button[type="submit"]',
                'input[type="submit"]',
                '.submit-btn',
                '[data-testid="submit"]'
            ])
        
        # Navigation context
        if any(word in reason_lower for word in ['next', 'continue', 'proceed']):
            selectors.extend([
                '.next-button',
                '.continue-btn',
                '[data-testid="next"]',
                'button:has-text("Next")',
                'button:has-text("Continue")'
            ])
        
        return selectors
    
    def _is_icon_or_rating_context(self, reason: str) -> bool:
        """Detect if the reason suggests icon-based or rating scale questions"""
        reason_lower = reason.lower()
        icon_keywords = [
            'icon', 'emoji', 'symbol', 'star', 'thumb', 'face', 'rating',
            'scale', 'agreement', 'likert', 'satisfaction', 'strongly',
            'disagree', 'agree', 'neutral', '1-5', 'grid', 'visual',
            'nth-child', 'position', 'option', 'choice'
        ]
        return any(keyword in reason_lower for keyword in icon_keywords)
    
    async def _try_icon_based_clicking(self, reason: str) -> Dict[str, Any]:
        """Attempt to click icon-based or rating scale elements using intelligent strategies"""
        
        self.logger.info(f"Attempting icon-based clicking for: {reason}")
        
        # Try common icon/rating selectors with positions
        icon_strategies = [
            # Rating scale patterns (prefer middle-to-positive options)
            (".rating-options > :nth-child(3)", "3rd rating option"),
            (".scale-items > :nth-child(4)", "4th scale item"), 
            (".options > :nth-child(3)", "3rd option"),
            ("[role='radio']:nth-child(3)", "3rd radio option"),
            ("[role='radio']:nth-child(4)", "4th radio option"),
            
            # Data attribute patterns
            ("[data-value='3']", "data-value 3"),
            ("[data-rating='3']", "data-rating 3"),
            ("[data-level='3']", "data-level 3"),
            ("[data-choice='3']", "data-choice 3"),
            
            # CSS class patterns for ratings
            (".option-3", "option 3 class"),
            (".choice-3", "choice 3 class"),
            (".rating-3", "rating 3 class"),
            
            # Grid-based patterns
            (".question .option:nth-child(3)", "3rd grid option"),
            (".row .choice:nth-child(3)", "3rd row choice"),
            (".scale .item:nth-child(3)", "3rd scale item"),
        ]
        
        for selector, description in icon_strategies:
            try:
                result = await self.browser_manager.page.evaluate(f"""
                    () => {{
                        const element = document.querySelector('{selector}');
                        if (element && element.offsetParent !== null) {{
                            element.click();
                            return {{
                                success: true, 
                                selector: '{selector}',
                                description: '{description}',
                                text: element.textContent?.trim() || 'Icon/Visual element'
                            }};
                        }}
                        return {{success: false}};
                    }}
                """)
                
                if result and result.get('success'):
                    self.logger.info(f"✅ Icon click successful: {description} ({selector})")
                    return {
                        "success": True, 
                        "clicked_text": result.get('text', description),
                        "selector": selector
                    }
            except Exception as e:
                self.logger.debug(f"Icon strategy failed '{selector}': {e}")
        
        # Fallback: try to find any clickable elements in a grid/rating layout
        try:
            result = await self.browser_manager.page.evaluate("""
                () => {
                    // Look for common rating/icon containers
                    const containers = [
                        '.rating', '.scale', '.options', '.choices', '.icons', 
                        '.agreement', '.satisfaction', '.likert'
                    ];
                    
                    for (const containerClass of containers) {
                        const container = document.querySelector(containerClass);
                        if (container) {
                            // Find clickable children (prefer middle options)
                            const clickables = container.querySelectorAll(
                                'button, [role="button"], [role="radio"], input[type="radio"], .option, .choice, .item'
                            );
                            
                            if (clickables.length >= 3) {
                                // Click the 3rd option (middle/neutral)
                                const target = clickables[2];
                                if (target.offsetParent !== null) {
                                    target.click();
                                    return {
                                        success: true,
                                        description: `3rd option in ${containerClass}`,
                                        text: target.textContent?.trim() || 'Visual option'
                                    };
                                }
                            } else if (clickables.length >= 1) {
                                // Click first available option
                                const target = clickables[0];
                                if (target.offsetParent !== null) {
                                    target.click();
                                    return {
                                        success: true,
                                        description: `1st option in ${containerClass}`,
                                        text: target.textContent?.trim() || 'Visual option'
                                    };
                                }
                            }
                        }
                    }
                    return {success: false};
                }
            """)
            
            if result and result.get('success'):
                self.logger.info(f"✅ Icon fallback successful: {result.get('description')}")
                return {
                    "success": True,
                    "clicked_text": result.get('text', 'Icon element')
                }
                
        except Exception as e:
            self.logger.debug(f"Icon fallback strategy failed: {e}")
        
        return {"success": False, "clicked_text": ""}
    
    async def _try_positional_clicking(self, selector: str) -> Dict[str, Any]:
        """Handle nth-child and nth-of-type selectors more robustly"""
        
        self.logger.info(f"Attempting positional clicking for selector: {selector}")
        
        try:
            # Try the exact selector first
            result = await self.browser_manager.page.evaluate(f"""
                () => {{
                    const element = document.querySelector('{selector}');
                    if (element && element.offsetParent !== null) {{
                        element.click();
                        return {{
                            success: true,
                            text: element.textContent?.trim() || 'Positional element',
                            tag: element.tagName
                        }};
                    }}
                    return {{success: false}};
                }}
            """)
            
            if result and result.get('success'):
                self.logger.info(f"✅ Positional click successful: {selector}")
                return {
                    "success": True,
                    "clicked_text": result.get('text', 'Positional element')
                }
            
            # If exact selector fails, try variations
            import re
            nth_match = re.search(r':nth-child\((\d+)\)|:nth-of-type\((\d+)\)', selector)
            if nth_match:
                position = int(nth_match.group(1) or nth_match.group(2))
                
                # Try alternative selectors with the same position
                alternative_selectors = [
                    f"*:nth-child({position})",
                    f"button:nth-child({position})",
                    f"[role='radio']:nth-child({position})",
                    f"input:nth-child({position})",
                    f".option:nth-child({position})",
                    f".choice:nth-child({position})"
                ]
                
                for alt_selector in alternative_selectors:
                    try:
                        alt_result = await self.browser_manager.page.evaluate(f"""
                            () => {{
                                const element = document.querySelector('{alt_selector}');
                                if (element && element.offsetParent !== null) {{
                                    element.click();
                                    return {{
                                        success: true,
                                        text: element.textContent?.trim() || 'Alternative positional element',
                                        selector: '{alt_selector}'
                                    }};
                                }}
                                return {{success: false}};
                            }}
                        """)
                        
                        if alt_result and alt_result.get('success'):
                            self.logger.info(f"✅ Alternative positional click successful: {alt_selector}")
                            return {
                                "success": True,
                                "clicked_text": alt_result.get('text', 'Alternative element')
                            }
                    except Exception as e:
                        self.logger.debug(f"Alternative positional selector failed '{alt_selector}': {e}")
            
        except Exception as e:
            self.logger.debug(f"Positional clicking failed for '{selector}': {e}")
        
        return {"success": False, "clicked_text": ""}
    
    async def _try_navigation_buttons(self) -> bool:
        """Try to find and click navigation buttons when stuck"""
        
        navigation_buttons = [
            "Next", "Continue", "Submit", "Proceed", "Go", "Start",
            "Next Question", "Continue Quiz", "Submit Answer", "Move Forward",
            "Skip", "Done", "Finish"
        ]
        
        # Try to find any navigation button by text
        for button_text in navigation_buttons:
            try:
                result = await self.browser_manager.page.evaluate(f"""
                    () => {{
                        const elements = Array.from(document.querySelectorAll('button, [role="button"], .button, input[type="submit"], a'));
                        const target = elements.find(el => 
                            el.textContent && 
                            el.textContent.toLowerCase().includes('{button_text.lower()}') &&
                            el.offsetParent !== null &&
                            !el.disabled
                        );
                        if (target) {{
                            target.click();
                            return {{success: true, text: target.textContent.trim()}};
                        }}
                        return {{success: false}};
                    }}
                """)
                
                if result and result.get('success'):
                    self.logger.info(f"✅ Clicked navigation button: '{result.get('text')}'")
                    await asyncio.sleep(3)
                    return True
            except Exception as e:
                self.logger.debug(f"Navigation button search failed for '{button_text}': {e}")
        
        # Try common navigation selectors
        navigation_selectors = [
            "button[type='submit']",
            ".next-button", ".continue-button", ".submit-button",
            "[data-testid*='next']", "[data-testid*='continue']", "[data-testid*='submit']",
            ".btn-primary", ".btn-next", ".btn-continue",
            "button:last-child", "input[type='submit']:last-child"
        ]
        
        for selector in navigation_selectors:
            try:
                if await self.browser_manager.is_element_present(selector):
                    if await self.browser_manager.click_element(selector):
                        self.logger.info(f"✅ Clicked navigation selector: {selector}")
                        await asyncio.sleep(3)
                        return True
            except Exception as e:
                self.logger.debug(f"Navigation selector failed '{selector}': {e}")
        
        # Try clicking anywhere to trigger potential hidden progression
        try:
            result = await self.browser_manager.page.evaluate("""
                () => {
                    // Try clicking on the main content area
                    const mainContent = document.querySelector('main, .main, .content, .quiz-container, .form-container');
                    if (mainContent) {
                        mainContent.click();
                        return {success: true, element: mainContent.tagName};
                    }
                    
                    // Try clicking on the body
                    document.body.click();
                    return {success: true, element: 'body'};
                }
            """)
            
            if result and result.get('success'):
                self.logger.info(f"✅ Clicked main content area: {result.get('element')}")
                await asyncio.sleep(3)
                return True
        except Exception as e:
            self.logger.debug(f"Main content click failed: {e}")
        
        return False
    
    def _get_screenshot_hash(self, screenshot_path: str) -> str:
        """Get MD5 hash of screenshot for stuck detection"""
        try:
            with open(screenshot_path, 'rb') as f:
                screenshot_data = f.read()
            return hashlib.md5(screenshot_data).hexdigest()
        except Exception as e:
            self.logger.warning(f"Failed to hash screenshot {screenshot_path}: {e}")
            return ""
    
    def _is_stuck_on_same_screen(self, current_hash: str) -> bool:
        """Check if we're stuck on the same screen by comparing recent screenshot hashes"""
        if len(self.screenshot_hashes) < self.stuck_detection_window:
            return False
        
        # Check if the last N screenshots are identical
        recent_hashes = self.screenshot_hashes[-self.stuck_detection_window:]
        return all(h == current_hash for h in recent_hashes if h)
    
    def _get_question_id_from_hash(self, screenshot_hash: str) -> str:
        """Generate a unique question ID from screenshot hash for tracking alternatives"""
        return screenshot_hash[:12]  # Use first 12 chars as question ID
    
    def _extract_text_from_selector(self, selector: str) -> str:
        """Extract meaningful text from CSS selector for answer tracking"""
        if not selector:
            return ""
        
        # Extract text from text= selectors
        if "text=" in selector:
            import re
            match = re.search(r'text=([^,\]]+)', selector)
            if match:
                return match.group(1).strip()
        
        # Extract text from :has-text() selectors
        if ":has-text(" in selector:
            import re
            match = re.search(r':has-text\([\'"]?([^\'"]+)[\'"]?\)', selector)
            if match:
                return match.group(1).strip()
        
        return ""
    
    def _is_logo_or_restart_click(self, ai_decision: Dict[str, Any]) -> bool:
        """Check if AI is trying to click on logo or elements that would restart the quiz"""
        selector = ai_decision.get("selector", "").lower()
        reason = ai_decision.get("reason", "").lower()
        
        # Check for logo-specific selectors
        logo_indicators = [
            "liven",  # The Liven brand name
            "logo",
            "brand",
            "header",
            # Position-based selectors that might target logo
            ":first-child",
            "top-left",
            # Specific selectors that target the logo area
            "[alt*='liven']",
            "[src*='logo']",
            ".logo",
            "#logo",
            # Navigation or restart elements
            "nav",
            "home",
            "restart",
            "start over"
        ]
        
        # Check reason for restart-related language
        restart_phrases = [
            "restart",
            "start over", 
            "go back to start",
            "return to beginning",
            "home",
            "logo",
            "brand",
            "header"
        ]
        
        # Check if selector contains logo indicators
        for indicator in logo_indicators:
            if indicator in selector:
                self.logger.warning(f"Logo detection: Found '{indicator}' in selector '{selector}'")
                return True
        
        # Check if reason mentions restarting
        for phrase in restart_phrases:
            if phrase in reason:
                self.logger.warning(f"Logo detection: Found restart phrase '{phrase}' in reason '{reason}'")
                return True
        
        # Check for position-based clicks that might target logo area
        if any(pos in selector for pos in ["top", "first", "header"]) and "click" in ai_decision.get("action", ""):
            self.logger.warning(f"Logo detection: Suspicious position-based selector '{selector}'")
            return True
        
        return False
    
    async def detect_changes(self, website_config: WebsiteConfig) -> Optional[Dict[str, Any]]:
        current_screenshot = self.storage_manager.get_screenshot_path(
            website_config.folder_name, 
            "final_screenshot.jpg"
        )
        
        previous_screenshot = self.storage_manager.get_previous_session_screenshot(
            website_config.folder_name,
            "final_screenshot.jpg"
        )
        
        if not previous_screenshot or not Path(current_screenshot).exists():
            self.logger.info(f"No previous screenshot found for {website_config.name}, skipping comparison")
            return None
        
        try:
            comparison_result = await self.gemini_client.compare_screenshots(
                previous_screenshot,
                current_screenshot,
                website_config.name
            )
            
            self.logger.debug(f"Change detection result for {website_config.name}: {comparison_result}")
            return comparison_result
            
        except Exception as e:
            self.logger.error(f"Change detection failed for {website_config.name}: {e}")
            return None
    
    async def get_session_health_status(self, website_config: WebsiteConfig) -> Dict[str, Any]:
        """Get health status for a website session."""
        health_status = {
            "website_name": website_config.name,
            "status": "unknown",
            "checks": {
                "url_reachable": False,
                "browser_ready": False,
                "ai_client_ready": False,
                "storage_ready": False
            },
            "errors": [],
            "timestamp": datetime.now().isoformat()
        }
        
        try:
            # Check URL reachability
            try:
                import aiohttp
                timeout = aiohttp.ClientTimeout(total=5)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.head(str(website_config.url)) as response:
                        health_status["checks"]["url_reachable"] = response.status < 500
            except Exception as e:
                health_status["errors"].append(f"URL check failed: {str(e)}")
            
            # Check browser readiness
            try:
                test_browser = BrowserManager(headless=True)
                await test_browser.start()
                await test_browser.stop()
                health_status["checks"]["browser_ready"] = True
            except Exception as e:
                health_status["errors"].append(f"Browser check failed: {str(e)}")
            
            # Check AI client readiness
            try:
                # Simple test to see if AI client can be initialized
                test_client = GeminiClient(self.global_config.gemini_api_key)
                health_status["checks"]["ai_client_ready"] = True
            except Exception as e:
                health_status["errors"].append(f"AI client check failed: {str(e)}")
            
            # Check storage readiness
            try:
                test_path = self.storage_manager.get_session_directory(website_config.folder_name)
                health_status["checks"]["storage_ready"] = test_path.exists()
            except Exception as e:
                health_status["errors"].append(f"Storage check failed: {str(e)}")
            
            # Determine overall status
            all_checks_passed = all(health_status["checks"].values())
            critical_checks_passed = (
                health_status["checks"]["browser_ready"] and 
                health_status["checks"]["ai_client_ready"]
            )
            
            if all_checks_passed:
                health_status["status"] = "healthy"
            elif critical_checks_passed:
                health_status["status"] = "warning"
            else:
                health_status["status"] = "unhealthy"
        
        except Exception as e:
            health_status["status"] = "error"
            health_status["errors"].append(f"Health check failed: {str(e)}")
        
        return health_status