"""
MCP-based AI Client for Accessibility-Driven Automation

This module provides AI analysis using accessibility trees instead of screenshots,
enabling more reliable and faster browser automation.
"""

import asyncio
import logging
import json
from typing import Dict, Any, List, Optional
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import google.generativeai as genai

from .client import PlaywrightMCPClient, MCPError
from .accessibility_parser import AccessibilityTreeParser
from .quiz_automation_core import (
    QuizStateManager, RetryStrategy, ActionValidator, 
    ErrorRecovery, QuizDebugger, QuizAnalysis, QuizState
)
from ..config.models import WebsiteConfig
from ..utils.comprehensive_flow_logger import ComprehensiveFlowLogger
from ..ai.screenshot_analyzer import ScreenshotAnalyzer, ScreenshotCache, EnhancedStepAnalyzer


class MCPAIClient:
    """AI client that uses MCP accessibility data instead of screenshots."""
    
    def __init__(self, api_key: str, project_root: Optional[str] = None, headless: bool = True, 
                 use_vertex_ai: bool = False, google_cloud_project: Optional[str] = None, 
                 google_cloud_location: Optional[str] = None, use_screenshots: bool = False, 
                 global_config: Optional[Any] = None, **kwargs):
        """
        Initialize MCP AI client.
        
        Args:
            api_key: Google Gemini API key
            project_root: Project root directory for MCP server
            headless: Whether to run browser in headless mode
            use_vertex_ai: Whether to use Vertex AI instead of standard Gemini API
            google_cloud_project: Google Cloud project ID (required for Vertex AI)
            google_cloud_location: Google Cloud location (required for Vertex AI)
            use_screenshots: Whether to enable screenshot analysis as supplementary validation
        """
        self.api_key = api_key
        self.project_root = project_root
        self.headless = headless
        self.use_vertex_ai = use_vertex_ai
        self.google_cloud_project = google_cloud_project
        self.google_cloud_location = google_cloud_location
        self.global_config = global_config
        self.ai_timeout_seconds = getattr(global_config, 'ai_timeout_seconds', 120) if global_config else 120
        self.logger = logging.getLogger(__name__)
        self.executor = ThreadPoolExecutor(max_workers=2)
        
        # Initialize Gemini AI with specified configuration
        self._setup_ai_client()
        
        # Set up dedicated JSON response logger
        self.json_logger = logging.getLogger(f"{__name__}.json_responses")
        self.json_logger.setLevel(logging.DEBUG)
        
        # Create file handler for JSON responses if not already exists
        if not self.json_logger.handlers:
            json_handler = logging.FileHandler('ai_json_responses.log')
            json_handler.setLevel(logging.DEBUG)
            formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
            json_handler.setFormatter(formatter)
            self.json_logger.addHandler(json_handler)
        
        # MCP client and parser
        self.mcp_client: Optional[PlaywrightMCPClient] = None
        self.parser = AccessibilityTreeParser()
        self.flow_logger: Optional[ComprehensiveFlowLogger] = None
        
        # Context tracking for multi-select awareness
        self.interaction_history: List[Dict[str, Any]] = []
        self.previous_selections: Dict[str, List[str]] = {}  # page_context -> [selected_elements]
        self.page_context_cache: Optional[str] = None  # Track current page context
        
        # Enhanced automation components
        self.state_manager = QuizStateManager()
        self.retry_strategy = RetryStrategy(max_attempts=3)
        self.action_validator = ActionValidator()
        self.error_recovery = ErrorRecovery()
        self.quiz_debugger = QuizDebugger(enable_screenshots=True)
        
        # Screenshot analysis components - ALWAYS ENABLED for better automation
        self.use_screenshots = True  # Force enable for every step
        self.screenshot_analyzer = ScreenshotAnalyzer()  # Always create analyzer
        self.screenshot_cache = ScreenshotCache()  # Always create cache
        self.visual_state_cache = {}  # Cache visual states for comparison
        
        # Debug logging for screenshot analysis setup
        self.logger.info(f"🔧 MCPAIClient initialization - FORCED screenshot analysis ON (was: {use_screenshots})")
        self.logger.info(f"🔧 Screenshot analyzer created: {self.screenshot_analyzer is not None}")
        self.logger.info(f"🔧 Screenshot cache created: {self.screenshot_cache is not None}")
        
        # Enhanced step-by-step analysis - ALWAYS ENABLED
        log_dir = "logs"  # Can be configured later
        self.enhanced_step_analyzer = EnhancedStepAnalyzer(self.screenshot_analyzer, log_dir)
        self.logger.info(f"🔧 Enhanced step analyzer ALWAYS created: {self.enhanced_step_analyzer is not None}")
    
    def set_flow_logger(self, flow_logger: ComprehensiveFlowLogger):
        """Set the comprehensive flow logger."""
        self.flow_logger = flow_logger
        
        # Configure enhanced step analyzer with proper log directory (always available now)
        if self.enhanced_step_analyzer and flow_logger:
            # Try to get log directory from flow logger
            if hasattr(flow_logger, 'log_directory'):
                log_dir = str(flow_logger.log_directory)
                self.enhanced_step_analyzer.log_dir = Path(log_dir)
                self.enhanced_step_analyzer.log_dir.mkdir(exist_ok=True)
                self.logger.info(f"Enhanced step analyzer configured with log directory: {log_dir}")
        
        # Reinitialize enhanced step analyzer if it wasn't created before (shouldn't happen now)
        elif not self.enhanced_step_analyzer and flow_logger:
            if hasattr(flow_logger, 'log_directory'):
                log_dir = str(flow_logger.log_directory)
                self.enhanced_step_analyzer = EnhancedStepAnalyzer(self.screenshot_analyzer, log_dir)
                self.logger.info(f"Enhanced step analyzer backup initialization with log directory: {log_dir}")
    
    def configure_screenshot_analysis(self, config):
        """Configure screenshot analysis with website-specific settings."""
        if not config:
            self.logger.warning("🔧 configure_screenshot_analysis called with no config")
            return
        
        self.logger.info(f"🔧 Configuring MANDATORY screenshot analysis with config: enabled={config.enabled}, level={config.analysis_level}")
        
        # Update existing enhanced step analyzer (always available now)
        if self.enhanced_step_analyzer:
            self.logger.info(f"🔧 Updating existing enhanced step analyzer")
            self.enhanced_step_analyzer.config = config
            self.enhanced_step_analyzer.current_level = config.analysis_level
            self.enhanced_step_analyzer.auto_report_interval = config.auto_report_interval
            self.enhanced_step_analyzer.auto_dashboard_enabled = config.auto_dashboard_enabled
            
            # Validate configuration
            warnings = config.validate()
            if warnings:
                for warning in warnings:
                    self.logger.warning(f"Screenshot analysis config: {warning}")
            
            self.logger.info(f"✅ Screenshot analysis configured: {config.analysis_level} level (ALWAYS ACTIVE)")
            self.logger.info(f"✅ Enabled components: {config.get_analysis_components()}")
        
        # Create new enhanced step analyzer if somehow missing (shouldn't happen with always-on mode)
        else:
            self.logger.info(f"🔧 Creating backup enhanced step analyzer (always-on mode)")
            log_dir = "logs"
            if self.flow_logger and hasattr(self.flow_logger, 'log_directory'):
                log_dir = str(self.flow_logger.log_directory)
            
            self.enhanced_step_analyzer = EnhancedStepAnalyzer(
                self.screenshot_analyzer, 
                log_dir, 
                config
            )
            self.logger.info(f"✅ Enhanced step analyzer created with {config.analysis_level} analysis level (ALWAYS ACTIVE)")
    
    def _get_page_context(self, parsed_data: Dict[str, Any]) -> str:
        """Generate a context identifier for the current page to track multi-select state."""
        # Use page URL and key interactive elements to identify the context
        page_info = parsed_data.get('page_info', {})
        url = page_info.get('url', '')
        
        # Look for question text or heading elements to identify unique questions
        interactive_elements = parsed_data.get('interactive_elements', [])
        question_indicators = []
        
        for elem in interactive_elements:
            desc = elem.get('description', '').lower()
            # Look for elements that might indicate question text
            if any(keyword in desc for keyword in ['question', 'select', 'choose', 'rate', 'how']):
                question_indicators.append(desc[:50])  # First 50 chars
        
        # Create a context hash based on URL and key elements
        context_elements = [url] + sorted(question_indicators)
        context_str = '|'.join(context_elements)
        
        # Use simple hash for context identification
        import hashlib
        return hashlib.md5(context_str.encode()).hexdigest()[:8]
    
    def _record_interaction(self, action_decision: Dict[str, Any], parsed_data: Dict[str, Any], 
                          interaction_count: int) -> None:
        """Record the interaction in history for context tracking."""
        page_context = self._get_page_context(parsed_data)
        
        interaction_record = {
            'interaction_count': interaction_count,
            'page_context': page_context,
            'action': action_decision.get('action'),
            'element_ref': action_decision.get('element_ref'),
            'element_description': action_decision.get('element_description'),
            'timestamp': asyncio.get_event_loop().time()
        }
        
        self.interaction_history.append(interaction_record)
        
        # Update page context cache
        self.page_context_cache = page_context
        
        # Track selections for this page context - ENHANCED for text input handling
        action = action_decision.get('action')
        element_ref = action_decision.get('element_ref')
        
        if element_ref and action in ['click', 'type']:
            element_description = action_decision.get('element_description', '').lower()
            
            # Check if this is a Continue button - Continue buttons should NOT be tracked for duplicate prevention
            continue_keywords = ['continue', 'next', 'submit', 'proceed', 'go', 'forward']
            is_continue_button = any(keyword in element_description for keyword in continue_keywords)
            
            if not is_continue_button:
                # Track both click and type actions for text inputs and selections
                if page_context not in self.previous_selections:
                    self.previous_selections[page_context] = []
                
                if element_ref not in self.previous_selections[page_context]:
                    self.previous_selections[page_context].append(element_ref)
                    
                    action_type = "TEXT INPUT" if action == 'type' else "SELECTION"
                    self.logger.info(f"📝 Recorded {action_type}: {element_ref} for page context: {page_context}")
                    self.logger.info(f"📋 Current selections for this page: {self.previous_selections[page_context]}")
                else:
                    # Element already recorded, but log the action type for clarity
                    action_type = "TEXT INPUT" if action == 'type' else "CLICK"
                    self.logger.info(f"🔄 {action_type} on already-recorded element: {element_ref} (not double-counting)")
            else:
                self.logger.info(f"🔄 Continue button {action}: {element_ref} (NOT added to duplicate prevention list)")
                self.logger.info(f"📋 Current answer selections remain: {self.previous_selections.get(page_context, [])}")
    
    def get_duplicate_prevention_debug_info(self, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Get debug information for duplicate prevention system."""
        page_context = self._get_page_context(parsed_data)
        previous_selections = self.previous_selections.get(page_context, [])
        
        return {
            'page_context': page_context,
            'previous_selections': previous_selections,
            'total_selections_on_page': len(previous_selections),
            'interaction_history_length': len(self.interaction_history),
            'last_interaction': self.interaction_history[-1] if self.interaction_history else None
        }
    
    def _get_continue_button_elements(self, parsed_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Get all potential Continue button elements."""
        interactive_elements = parsed_data.get('interactive_elements', [])
        continue_buttons = []
        
        for elem in interactive_elements:
            # Skip banner elements
            if elem.get('is_in_banner', False):
                continue
                
            desc = elem.get('description', '').lower()
            role = elem.get('role', '').lower()
            
            # Look for continue button indicators
            continue_keywords = ['continue', 'next', 'submit', 'proceed', 'go', 'forward']
            if any(keyword in desc for keyword in continue_keywords):
                continue_buttons.append(elem)
            elif role == 'button' and len(desc) < 20:  # Short button text might be continue
                continue_buttons.append(elem)
        
        return continue_buttons
    
    def _get_continue_button(self, parsed_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Get the best Continue button candidate."""
        continue_buttons = self._get_continue_button_elements(parsed_data)
        
        if not continue_buttons:
            return None
        
        # Prefer explicit continue buttons
        for btn in continue_buttons:
            desc = btn.get('description', '').lower()
            if 'continue' in desc:
                return btn
        
        # Return first available continue button
        return continue_buttons[0]
    
    def _is_multi_select_question(self, parsed_data: Dict[str, Any]) -> bool:
        """Detect if current page is a multi-select question."""
        interactive_elements = parsed_data.get('interactive_elements', [])
        
        # Look for multiple checkboxes or radio buttons
        checkboxes = [elem for elem in interactive_elements if elem.get('role') == 'checkbox']
        radio_buttons = [elem for elem in interactive_elements if elem.get('role') == 'radio']
        
        # Multi-select typically has multiple checkboxes or explicit multi-select indicators
        if len(checkboxes) > 1:
            return True
        
        # Look for text indicators
        page_text = ' '.join([elem.get('description', '') for elem in interactive_elements]).lower()
        multi_select_indicators = ['select all', 'choose all', 'multiple', 'check all']
        
        return any(indicator in page_text for indicator in multi_select_indicators)

    def _has_made_selections_on_current_page(self, parsed_data: Dict[str, Any]) -> bool:
        """Check if we've already made selections on the current page."""
        page_context = self._get_page_context(parsed_data)
        return page_context in self.previous_selections and len(self.previous_selections[page_context]) > 0
    
    def _is_element_disabled(self, elem: Dict[str, Any]) -> bool:
        """
        Check if an element is disabled using multiple detection methods.
        
        Args:
            elem: Element dictionary from accessibility data
            
        Returns:
            True if element is disabled, False otherwise
        """
        # Check states dictionary
        states = elem.get('states', {})
        if states:
            # Check for various disabled state formats
            disabled_indicators = ['disabled', 'aria-disabled']
            for indicator in disabled_indicators:
                state_value = states.get(indicator)
                if state_value is not None:
                    # Handle both "true"/"false" strings and boolean values
                    if isinstance(state_value, str):
                        return state_value.lower() in ['true', 'disabled', 'yes', '1']
                    elif isinstance(state_value, bool):
                        return state_value
        
        # Check in description text for disabled indicators
        desc = elem.get('description', '').lower()
        disabled_keywords = ['disabled', 'aria-disabled="true"', 'not clickable', 'inactive']
        if any(keyword in desc for keyword in disabled_keywords):
            return True
        
        # Check role - some roles indicate non-interactive elements
        role = elem.get('role', '').lower()
        if role in ['text', 'static', 'presentation']:
            return True
        
        return False
    
    def _analyze_multi_select_state(self, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyze the current state of a multi-select question to determine the next action.
        
        Args:
            parsed_data: Current accessibility data
            
        Returns:
            Dict with analysis results and recommendations
        """
        interactive_elements = parsed_data.get('interactive_elements', [])
        page_context = self._get_page_context(parsed_data)
        previous_selections = self.previous_selections.get(page_context, [])
        
        # Get Continue button (simplified - single best candidate)
        continue_button = self._get_continue_button(parsed_data)
        continue_buttons = [continue_button] if continue_button else []
        active_continue_buttons = [continue_button] if continue_button and not self._is_element_disabled(continue_button) else []
        inactive_continue_buttons = [continue_button] if continue_button and self._is_element_disabled(continue_button) else []
        
        # Count potential answer choices (not Continue buttons)
        answer_choices = []
        unselected_choices = []
        
        for elem in interactive_elements:
            desc = elem.get('description', '').lower()
            role = elem.get('role', '').lower()
            
            # Skip banner elements
            if elem.get('is_in_banner', False):
                continue
            
            # Look for answer choice patterns
            is_answer_choice = (
                role in ['checkbox', 'radio', 'option'] or
                any(keyword in desc for keyword in ['option', 'choice', 'select', 'checkbox', 'radio']) or
                any(keyword in desc for keyword in ['agree', 'disagree', 'strongly', 'somewhat', 'never', 'always', 'sometimes', 'often', 'rarely', 'yes', 'no'])
            )
            
            # Skip obvious Continue buttons
            is_continue_button = any(keyword in desc for keyword in ['continue', 'next', 'submit', 'proceed', 'forward'])
            
            if is_answer_choice and not is_continue_button:
                answer_choices.append(elem)
                # Check if this choice hasn't been selected yet
                if elem['ref'] not in previous_selections:
                    unselected_choices.append(elem)
        
        # Check recent interaction history for stuck detection and duplicate prevention
        recent_continue_clicks = 0
        recent_selections = 0
        last_clicked_element = None
        
        for record in self.interaction_history[-10:]:  # Last 10 interactions for better context
            if record.get('action') == 'click':
                desc = record.get('element_description', '').lower()
                element_ref = record.get('element_ref')
                
                if any(keyword in desc for keyword in ['continue', 'generic']):
                    recent_continue_clicks += 1
                else:
                    recent_selections += 1
                    
                # Track the last clicked element to prevent immediate re-clicking
                if record == self.interaction_history[-1]:  # Most recent interaction
                    last_clicked_element = element_ref
        
        # Determine minimum selections needed based on question complexity
        min_selections_needed = 1
        if len(answer_choices) > 15:  # Very large list of options
            min_selections_needed = 3
        elif len(answer_choices) > 10:  # Large list of options
            min_selections_needed = 2
        elif len(answer_choices) > 5:  # Medium list
            min_selections_needed = 1
        
        # Analyze current state
        selections_made = len(previous_selections)
        selections_needed = max(0, min_selections_needed - selections_made)
        
        # Determine if we're ready to continue
        ready_for_continue = (
            selections_needed == 0 and 
            len(active_continue_buttons) > 0
        )
        
        # Check if Continue buttons became active after recent selections
        continue_button_likely_active = (
            selections_made >= min_selections_needed and
            len(continue_buttons) > 0 and
            recent_selections > 0  # We've made recent selections
        )
        
        analysis = {
            'total_answer_choices': len(answer_choices),
            'unselected_choices': len(unselected_choices),
            'selections_made': selections_made,
            'selections_needed': selections_needed,
            'min_selections_needed': min_selections_needed,
            'recent_continue_clicks': recent_continue_clicks,
            'recent_selections': recent_selections,
            'last_clicked_element': last_clicked_element,
            'total_continue_buttons': len(continue_buttons),
            'active_continue_buttons': len(active_continue_buttons),
            'inactive_continue_buttons': len(inactive_continue_buttons),
            'is_stuck_on_continue': recent_continue_clicks >= 3 and recent_selections == 0,
            'needs_more_selections': selections_needed > 0,
            'ready_for_continue': ready_for_continue,
            'continue_button_likely_active': continue_button_likely_active
        }
        
        # Generate more intelligent recommendations
        if analysis['is_stuck_on_continue']:
            if analysis['needs_more_selections'] and len(unselected_choices) > 0:
                analysis['recommendation'] = 'make_more_selections'
                analysis['reason'] = f"Stuck clicking Continue buttons that are inactive. Need {selections_needed} more selections."
                analysis['priority_action'] = 'select_unselected_choice'
            elif len(active_continue_buttons) > 0:
                analysis['recommendation'] = 'try_active_continue_button'
                analysis['reason'] = "Try clicking an active Continue button."
                analysis['priority_action'] = 'click_active_continue'
            else:
                analysis['recommendation'] = 'try_different_continue_button'
                analysis['reason'] = "All Continue buttons appear inactive. Try a different approach."
                analysis['priority_action'] = 'try_alternative_continue'
                
        elif analysis['ready_for_continue']:
            analysis['recommendation'] = 'click_continue'
            analysis['reason'] = "Ready to click active Continue button to proceed."
            analysis['priority_action'] = 'click_active_continue'
            
        elif analysis['continue_button_likely_active'] and len(active_continue_buttons) > 0:
            analysis['recommendation'] = 'click_continue'
            analysis['reason'] = "Continue button should be active after making selections."
            analysis['priority_action'] = 'click_active_continue'
            
        elif analysis['needs_more_selections'] and len(unselected_choices) > 0:
            analysis['recommendation'] = 'make_selections'
            analysis['reason'] = f"Need to make {selections_needed} more selections before Continue button becomes active."
            analysis['priority_action'] = 'select_unselected_choice'
            
        elif len(unselected_choices) == 0 and len(continue_buttons) > 0:
            # All choices selected but Continue button still not working
            analysis['recommendation'] = 'try_any_continue_button'
            analysis['reason'] = "All answer choices selected. Try any available Continue button."
            analysis['priority_action'] = 'try_any_continue'
            
        else:
            # Fallback case
            analysis['recommendation'] = 'make_selections'
            analysis['reason'] = "Continue with making selections or look for Continue button."
            analysis['priority_action'] = 'select_any_available'
        
        return analysis
    
    def _setup_ai_client(self):
        """Initialize Gemini AI client with ChatSession support."""
        try:
            import os
            
            # Set environment variables for Vertex AI if needed
            if self.use_vertex_ai:
                os.environ['GOOGLE_GENAI_USE_VERTEXAI'] = 'true'
                if self.google_cloud_project:
                    os.environ['GOOGLE_CLOUD_PROJECT'] = self.google_cloud_project
                if self.google_cloud_location:
                    os.environ['GOOGLE_CLOUD_LOCATION'] = self.google_cloud_location
            
            # Configure according to the debug checklist
            if self.use_vertex_ai:
                api_key = os.environ.get("GOOGLE_API_KEY", self.api_key)
                genai.configure(api_key=api_key)
                self.logger.info(f"Vertex AI client initialized for MCP integration with gemini-2.5-pro (project: {self.google_cloud_project}, location: {self.google_cloud_location})")
            else:
                genai.configure(api_key=self.api_key)
                self.logger.info("Gemini AI client initialized for MCP integration with gemini-2.5-pro")
            
            # Initialize model
            self.model = genai.GenerativeModel('gemini-2.5-pro')
            
            # NEW: Initialize ChatSession for continuous context
            self.chat_session = self.model.start_chat(history=[])
            
            # NEW: Set up initial system context
            self._initialize_chat_context()
            
            self.logger.info("ChatSession initialized - AI will remember all interactions")
            
        except Exception as e:
            raise MCPError(f"Failed to initialize Gemini client: {e}")
    
    def _initialize_chat_context(self):
        """Initialize chat with streamlined system instructions."""
        system_prompt = """You are an expert web quiz automation AI with visual analysis capabilities. 

CORE CAPABILITIES:
- Complete quizzes by analyzing HTML structure and screenshots
- Maintain memory of our entire conversation and learn from each interaction
- Always move forward through quiz questions, never backwards

CRITICAL RULES:
1. Never click banner/header elements or navigation
2. Always return valid JSON for actions
3. Use HTML element refs (e.g., "e123") for all commands
4. Trust visual cues when HTML data is unclear
5. Learn from feedback - if something didn't work, try different approach

TEXT INPUT FLOW (CRITICAL):
- Step 1: Click textbox to focus it
- Step 2: Type text into focused textbox  
- Step 3: Click Continue button to proceed
- NEVER stop after typing - ALWAYS click Continue to move forward

GOAL: Complete quizzes efficiently by always progressing forward."""
        
        # Initialize chat with system context
        try:
            self.chat_session.send_message(system_prompt)
            self.logger.info("Chat context initialized with streamlined instructions")
        except Exception as e:
            self.logger.warning(f"Failed to set system context: {e}")
    
    def _build_current_state_message(self, parsed_data: Dict[str, Any], 
                                   interaction_count: int,
                                   is_stuck: bool = False,
                                   screenshot_data: Optional[Dict] = None) -> str:
        """Build streamlined message for current state - ChatSession maintains history."""
        
        # Extract current page elements (simplified)
        interactive_elements = parsed_data.get('interactive_elements', [])
        page_info = parsed_data.get('page_info', {})
        
        # Get previous selections for duplicate prevention
        page_context = self._get_page_context(parsed_data)
        previous_selections = self.previous_selections.get(page_context, [])
        
        # Check for text input fields and provide specific guidance
        textbox_elements = [elem for elem in interactive_elements if elem.get('role') == 'textbox']
        text_input_guidance = ""
        
        if textbox_elements:
            textbox_clicks = sum(1 for ref in previous_selections if ref in [elem['ref'] for elem in textbox_elements])
            best_textbox = textbox_elements[0]
            
            # Check if text is already present
            textbox_desc = best_textbox.get('description', '').lower()
            textbox_value = best_textbox.get('value', '')
            textbox_text = best_textbox.get('text', '')
            
            has_text_content = (
                bool(textbox_value and textbox_value.strip()) or
                bool(textbox_text and textbox_text.strip()) or
                any(indicator in textbox_desc for indicator in [
                    'filled', 'contains', 'text:', 'value:', '@', '.com', 
                    'john', 'smith', 'test', 'example'
                ])
            )
            
            if textbox_clicks == 0:
                text_input_guidance = f"\n\n**TEXT INPUT STEP 1/3:** Click textbox {best_textbox['ref']} to focus it first."
            elif textbox_clicks >= 1 and not has_text_content:
                text_input_guidance = f"\n\n**TEXT INPUT STEP 2/3:** Type text into focused textbox {best_textbox['ref']} using action 'type'."
            elif has_text_content:
                # Find Continue button for explicit instruction
                continue_button = self._get_continue_button(parsed_data)
                if continue_button:
                    text_input_guidance = f"\n\n**TEXT INPUT STEP 3/3:** Text entered in {best_textbox['ref']}. NOW CLICK CONTINUE BUTTON {continue_button['ref']} to proceed to next question."
                else:
                    text_input_guidance = f"\n\n**TEXT INPUT STEP 3/3:** Text entered in {best_textbox['ref']}. NOW FIND AND CLICK the Continue/Next button to proceed."
        
        # Format elements simply (limit to 15 for clarity)
        elements_text = ""
        for i, elem in enumerate(interactive_elements[:15]):
            role_indicator = ""
            if elem.get('role') == 'textbox':
                role_indicator = " [TEXTBOX - needs click+type]"
            elif elem.get('role') in ['button'] and any(keyword in elem.get('description', '').lower() for keyword in ['continue', 'next', 'submit']):
                role_indicator = " [CONTINUE BUTTON]"
            
            elements_text += f"{i+1}. {elem['description']} [ref={elem['ref']}] (role: {elem['role']}){role_indicator}\n"
        
        if len(interactive_elements) > 15:
            elements_text += f"... and {len(interactive_elements) - 15} more elements"
        
        # Build streamlined message
        message = f"""**INTERACTION #{interaction_count}**

Page: {page_info.get('url', 'unknown')}

**AVAILABLE ELEMENTS:**
{elements_text}

**TASK:** Complete this quiz question and move forward to the next one.

{f"**IMPORTANT:** You already clicked these elements on this page: {previous_selections}. Don't click them again." if previous_selections else ""}

{f"**STUCK:** Try a different element - you've been here multiple interactions." if is_stuck else ""}

{text_input_guidance}

**Return JSON only:**
{{"action": "click", "element_ref": "e123", "element_description": "...", "reason": "Why this moves the quiz forward", "confidence": 0.9}}

**For text input:** {{"action": "type", "element_ref": "e123", "text": "appropriate text", "reason": "Typing into focused textbox", "confidence": 0.9}}

**Rules:** 
- Never click banners/logos
- Always move forward  
- Use element refs from the list above
- For textboxes: COMPLETE 3-STEP FLOW: (1) click to focus, (2) type text, (3) click Continue button
- After text input is complete, ALWAYS click the Continue button to proceed
- Text input questions require THREE actions: click textbox + type text + click Continue"""
        
        # Add visual context if available
        if screenshot_data:
            message += "\n\n**VISUAL:** Screenshot attached showing current page state."
        
        return message
    
    async def start(self) -> None:
        """Start the MCP client."""
        project_root = self.project_root or "."
        self.mcp_client = PlaywrightMCPClient(project_root, headless=self.headless)
        await self.mcp_client.start()
        self.logger.info("MCP AI client started")
        
        # Log the enhanced automation system status
        self.log_automation_summary()
    
    async def stop(self) -> None:
        """Stop the MCP client."""
        if self.mcp_client:
            await self.mcp_client.stop()
            self.mcp_client = None
        self.logger.info("MCP AI client stopped")
    
    async def take_debug_screenshot(self, output_path: str) -> bool:
        """Take a debug screenshot of the current page."""
        if not self.mcp_client:
            self.logger.warning("Cannot take screenshot: MCP client not started")
            return False
        
        try:
            # First ensure we have an accessibility snapshot (required by MCP browser)
            await self.mcp_client.get_accessibility_snapshot()
            
            # Ensure directory exists
            from pathlib import Path
            output_path_obj = Path(output_path)
            if output_path_obj.parent != Path('.'):
                output_path_obj.parent.mkdir(parents=True, exist_ok=True)
            
            result = await self.mcp_client.take_screenshot(output_path)
            self.logger.info(f"📸 Debug screenshot saved to {output_path}")
            self.logger.info(f"MCP screenshot result: {result}")
            
            # Extract base64 image data from MCP response and save it
            image_data = None
            if isinstance(result, dict) and 'content' in result:
                for content_item in result['content']:
                    if content_item.get('type') == 'image' and 'data' in content_item:
                        # Decode base64 image data
                        import base64
                        image_data = base64.b64decode(content_item['data'])
                        break
            
            if image_data:
                # Save the image data to our desired path
                with open(output_path, 'wb') as f:
                    f.write(image_data)
                self.logger.info(f"✅ Screenshot data saved to {output_path}")
            else:
                self.logger.warning(f"⚠️ No image data found in MCP response")
            
            # Verify file was created
            if Path(output_path).exists():
                self.logger.info(f"✅ Screenshot file confirmed at {output_path}")
                return True
            else:
                self.logger.warning(f"⚠️ Screenshot file not found at {output_path}")
                return False
                
        except Exception as e:
            self.logger.error(f"Failed to take debug screenshot: {e}")
            import traceback
            self.logger.error(f"Screenshot error traceback: {traceback.format_exc()}")
            return False
    
    async def navigate_and_analyze(self, url: str, website_config: WebsiteConfig, 
                                 interaction_count: int = 0) -> Dict[str, Any]:
        """
        Navigate to URL and analyze page using accessibility data.
        
        Args:
            url: Target URL
            website_config: Website configuration
            interaction_count: Current interaction number
            
        Returns:
            Dict containing analysis and action decision
        """
        if not self.mcp_client:
            raise MCPError("MCP client not started")
        
        try:
            # Navigate to URL (storage clearing handled by MCP automation engine)
            if self.flow_logger:
                nav_operation_id = self.flow_logger.start_operation("navigation")
                
            self.logger.info(f"🌐 Navigating to {url}")
            await self.mcp_client.navigate_to_url(url)
            
            # Wait for page to load with progressive wait
            self.logger.info("Waiting for page to fully load...")
            await asyncio.sleep(5)  # Initial wait for basic page load
            
            # Additional wait for dynamic content and accessibility tree generation
            await asyncio.sleep(2)
            
            if self.flow_logger:
                nav_duration_ms = self.flow_logger.end_operation(nav_operation_id)
                self.flow_logger.log_navigation(url, True, url, interaction_count)
            
            # Get accessibility snapshot and analyze
            return await self.analyze_page_for_action(website_config, interaction_count)
            
        except Exception as e:
            self.logger.error(f"Navigation and analysis failed: {e}")
            if self.flow_logger:
                self.flow_logger.log_navigation(url, False, "", interaction_count, str(e))
            return {
                "action": "stop",
                "reason": f"Navigation failed: {str(e)}",
                "confidence": 0.0,
                "error": str(e)
            }
    
    async def analyze_page_for_action(self, website_config: WebsiteConfig, 
                                    interaction_count: int = 0,
                                    is_stuck: bool = False,
                                    alternatives_tried: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Analyze current page accessibility tree and decide next action.
        Enhanced with optional screenshot analysis for visual validation.
        
        Args:
            website_config: Website configuration
            interaction_count: Current interaction number
            is_stuck: Whether automation is stuck
            alternatives_tried: Previously tried alternatives
            
        Returns:
            Dict containing action decision with element references
        """
        if not self.mcp_client:
            raise MCPError("MCP client not started")
        
        if alternatives_tried is None:
            alternatives_tried = []
        
        # Add verification logging at the start
        self.logger.info(f"🎯 INTERACTION {interaction_count} START - Screenshot analysis is MANDATORY")
        self.logger.info(f"🔧 Screenshot components check: analyzer={self.screenshot_analyzer is not None}, cache={self.screenshot_cache is not None}")
        
        try:
            # Get accessibility snapshot with retry mechanism
            snapshot = None
            parsed_data = None
            max_retries = 3
            
            for attempt in range(max_retries):
                self.logger.info(f"Getting accessibility snapshot (attempt {attempt + 1}/{max_retries})")
                
                if self.flow_logger:
                    snapshot_operation_id = self.flow_logger.start_operation(f"accessibility_snapshot_attempt_{attempt + 1}")
                    if attempt > 0:
                        self.flow_logger.log_retry_attempt("accessibility_snapshot", attempt + 1, max_retries, "Previous parsing failed", interaction_count)
                
                snapshot = await self.mcp_client.get_accessibility_snapshot()
                
                if self.flow_logger:
                    snapshot_duration_ms = self.flow_logger.end_operation(snapshot_operation_id)
                    self.flow_logger.log_mcp_operation("get_accessibility_snapshot", {}, snapshot, True, snapshot_duration_ms)
                
                # Parse accessibility tree
                if self.flow_logger:
                    parse_operation_id = self.flow_logger.start_operation(f"parsing_attempt_{attempt + 1}")
                    
                parsed_data = self.parser.parse_mcp_response(snapshot)
                
                if self.flow_logger:
                    parse_duration_ms = self.flow_logger.end_operation(parse_operation_id)
                    self.flow_logger.log_accessibility_parsing(
                        snapshot, parsed_data, 
                        "error" not in parsed_data, 
                        parse_duration_ms,
                        str(parsed_data.get("error", "")) if "error" in parsed_data else ""
                    )
                
                if "error" not in parsed_data:
                    self.logger.info("Successfully parsed accessibility tree")
                    break
                    
                if attempt < max_retries - 1:  # Not the last attempt
                    wait_time = (attempt + 1) * 2  # Progressive wait: 2s, 4s, 6s
                    self.logger.warning(f"Parsing failed (attempt {attempt + 1}), retrying in {wait_time}s: {parsed_data.get('error', 'Unknown error')}")
                    await asyncio.sleep(wait_time)
                else:
                    self.logger.error(f"All attempts failed: {parsed_data.get('error', 'Unknown error')}")
            
            if parsed_data and "error" in parsed_data:
                return {
                    "action": "stop",
                    "reason": f"Accessibility parsing failed after {max_retries} attempts: {parsed_data['error']}",
                    "confidence": 0.0
                }
            
            # Check for loading screen or empty content
            if parsed_data:
                loading_result = await self._handle_loading_screen(parsed_data, interaction_count)
                if loading_result:
                    return loading_result
            
            # Ensure parsed_data is not None for further processing
            if parsed_data is None:
                parsed_data = {"interactive_elements": [], "page_info": {}}
            
            # MANDATORY: Screenshot analysis MUST happen on EVERY interaction - NO EXCEPTIONS
            screenshot_data = None
            visual_analysis = None
            enhanced_analysis = None

            self.logger.info(f"📸 MANDATORY screenshot analysis for interaction {interaction_count} - NO FALLBACK ALLOWED")

            # Screenshot analysis is REQUIRED - if it fails, we retry until it works
            max_screenshot_attempts = 3
            for attempt in range(max_screenshot_attempts):
                try:
                    self.logger.info(f"📸 Screenshot attempt {attempt + 1}/{max_screenshot_attempts}")
                    
                    # Capture screenshot with caching
                    cache_key = f"interaction_{interaction_count}_attempt_{attempt}"
                    
                    async def capture_func():
                        return await self.screenshot_analyzer.capture_and_encode(self.mcp_client)
                    screenshot_data = await self.screenshot_cache.get_or_capture(cache_key, capture_func)
                    
                    if screenshot_data:
                        self.logger.info(f"📸 Screenshot captured successfully for interaction {interaction_count}")
                        
                        # Perform visual analysis - MANDATORY
                        visual_analysis = await self._perform_visual_analysis(
                            screenshot_data, parsed_data, interaction_count
                        )
                        
                        if visual_analysis:
                            self.logger.info(f"🔬 Visual analysis completed for interaction {interaction_count}")
                            
                            # Enhanced step-by-step analysis - MANDATORY
                            self.logger.info(f"🔬 Starting enhanced step analysis for interaction {interaction_count}")
                            
                            # Get previous screenshot for change detection
                            prev_screenshot = None
                            if hasattr(self, '_previous_screenshot'):
                                prev_screenshot = self._previous_screenshot
                            
                            enhanced_analysis = await self.enhanced_step_analyzer.analyze_interaction_step(
                                screenshot_data, 
                                parsed_data, 
                                interaction_count,
                                ai_decision=None,  # Will be updated later
                                prev_screenshot=prev_screenshot
                            )
                            
                            # Store current screenshot for next iteration
                            self._previous_screenshot = screenshot_data
                            
                            self.logger.info(f"🔬 Enhanced step analysis completed for interaction {interaction_count}")
                            
                            # Enhance parsed_data with visual information
                            parsed_data = self._enhance_with_visual_data(parsed_data, visual_analysis)
                            
                            self.logger.info(f"✅ MANDATORY screenshot analysis completed successfully for interaction {interaction_count}")
                            break  # Success - exit retry loop
                        else:
                            raise Exception("Visual analysis returned empty result")
                    else:
                        raise Exception("Screenshot data is None")
                        
                except Exception as e:
                    self.logger.error(f"❌ Screenshot attempt {attempt + 1} failed: {e}")
                    if attempt == max_screenshot_attempts - 1:
                        # CRITICAL: If all attempts fail, STOP the automation
                        self.logger.critical(f"💥 CRITICAL FAILURE: Screenshot analysis failed after {max_screenshot_attempts} attempts")
                        return {
                            "action": "stop",
                            "reason": f"CRITICAL: Screenshot analysis is mandatory but failed after {max_screenshot_attempts} attempts. Cannot continue without visual context.",
                            "confidence": 0.0,
                            "critical_error": "screenshot_analysis_failure"
                        }
                    else:
                        # Wait before retry
                        await asyncio.sleep(2)
                        self.logger.info(f"🔄 Retrying screenshot analysis in 2 seconds...")

            # Verify we have screenshot data before proceeding
            if not screenshot_data or not visual_analysis:
                self.logger.critical("💥 CRITICAL: Screenshot analysis is mandatory but failed completely")
                return {
                    "action": "stop", 
                    "reason": "CRITICAL: Screenshot analysis is mandatory for each interaction but failed",
                    "confidence": 0.0,
                    "critical_error": "mandatory_screenshot_missing"
                }

            self.logger.info(f"✅ VERIFIED: Screenshot analysis completed successfully for interaction {interaction_count}")
            
            # PAYWALL DETECTION: Check for subscription barriers before proceeding
            self.logger.info(f"🚪 Checking for paywall/subscription barriers on interaction {interaction_count}")
            paywall_detection = await self._detect_paywall(parsed_data, visual_analysis)
            
            if paywall_detection['is_paywall']:
                # Take full page screenshot for paywall documentation
                import time
                screenshot_path = f"paywall_detected_{int(time.time())}.png"
                
                self.logger.warning(f"🚪 PAYWALL DETECTED: {paywall_detection['paywall_type']} (confidence: {paywall_detection['confidence']:.2f})")
                self.logger.warning(f"📸 Capturing full page screenshot: {screenshot_path}")
                
                try:
                    screenshot_result = await self.mcp_client.take_full_page_screenshot(screenshot_path)
                    
                    if screenshot_result.get('success'):
                        self.logger.info(f"✅ Full page paywall screenshot saved: {screenshot_path} ({screenshot_result.get('size_bytes', 0)} bytes)")
                    else:
                        self.logger.warning(f"⚠️ Paywall screenshot failed: {screenshot_result.get('error', 'Unknown error')}")
                        screenshot_path = None
                except Exception as e:
                    self.logger.error(f"❌ Failed to capture paywall screenshot: {e}")
                    screenshot_path = None
                
                # Log comprehensive paywall information
                if self.flow_logger:
                    self.flow_logger.log_state_change(
                        "active_automation",
                        "paywall_detected", 
                        f"Paywall barrier encountered: {paywall_detection['paywall_type']}",
                        interaction_count,
                        {
                            "paywall_type": paywall_detection['paywall_type'],
                            "confidence": paywall_detection['confidence'],
                            "evidence_count": len(paywall_detection['evidence']),
                            "blocking_elements": len(paywall_detection['blocking_elements']),
                            "element_counts": paywall_detection['element_counts'],
                            "screenshot_path": screenshot_path
                        }
                    )
                
                # Return stop action with comprehensive paywall information
                return {
                    "action": "stop",
                    "reason": f"Paywall detected: {paywall_detection['paywall_type']} page (confidence: {paywall_detection['confidence']:.2f})",
                    "paywall_info": paywall_detection,
                    "screenshot_saved": screenshot_path,
                    "confidence": paywall_detection['confidence'],
                    "is_paywall_stop": True,
                    "evidence_summary": f"Found {len(paywall_detection['evidence'])} paywall indicators including {paywall_detection['element_counts']['payment_elements']} payment elements"
                }
            else:
                self.logger.debug(f"✅ No paywall detected (confidence: {paywall_detection['confidence']:.2f}) - continuing automation")
            
            # Build quiz analysis and use state-based decision making
            quiz_analysis = self._build_quiz_analysis(parsed_data)
            
            # Log decision process for debugging
            self.quiz_debugger.log_decision_process(
                self.state_manager.current_state.name, 
                parsed_data, 
                {"quiz_analysis": quiz_analysis.__dict__}
            )
            
            # MANDATORY: AI analysis with screenshot happens on EVERY interaction - NO EXCEPTIONS
            self.logger.info(f"🤖 MANDATORY AI analysis with screenshot for interaction {interaction_count}")
            
            # Build message for current state only (history is in ChatSession)
            current_message = self._build_current_state_message(
                parsed_data,
                interaction_count,
                is_stuck=is_stuck,
                screenshot_data=screenshot_data  # Screenshot is MANDATORY
            )

            # Get AI decision using chat session - ALWAYS with screenshot
            if self.flow_logger:
                ai_operation_id = self.flow_logger.start_operation("ai_analysis")
                
            self.logger.info(f"🤖 Sending MULTIMODAL message to AI (interaction {interaction_count}) - text + screenshot")
                
            loop = asyncio.get_event_loop()
            
            # Use asyncio timeout for proper thread-safe timeout handling
            try:
                ai_response = await asyncio.wait_for(
                    loop.run_in_executor(
                        self.executor,
                        self._sync_analyze_with_chat,
                        current_message,
                        screenshot_data  # Screenshot data is ALWAYS present
                    ),
                    timeout=self.ai_timeout_seconds
                )
            except asyncio.TimeoutError:
                self.logger.error(f"⏰ AI request timed out after {self.ai_timeout_seconds} seconds")
                # Retry without screenshot if multimodal request timed out
                if screenshot_data:
                    self.logger.warning("🔄 Retrying without screenshot due to timeout")
                    try:
                        ai_response = await asyncio.wait_for(
                            loop.run_in_executor(
                                self.executor,
                                self._sync_analyze_with_chat,
                                current_message,
                                None  # No screenshot data for fallback
                            ),
                            timeout=30  # Shorter timeout for text-only
                        )
                        self.logger.info("✅ Fallback text-only request succeeded")
                    except asyncio.TimeoutError:
                        self.logger.error("❌ Fallback text-only request also timed out")
                        raise MCPError(f"AI analysis timed out after {self.ai_timeout_seconds}s (with fallback)")
                else:
                    raise MCPError(f"AI analysis timed out after {self.ai_timeout_seconds}s")
            
            self.logger.info(f"🤖 AI response received for interaction {interaction_count} with visual context")
            
            if self.flow_logger:
                ai_duration_ms = self.flow_logger.end_operation(ai_operation_id)
            
            prompt = current_message  # Set prompt for logging
            
            # Parse and validate AI response
            result = self._parse_ai_response(ai_response, parsed_data)
            
            # Get state-based recommendation for validation/enhancement
            state_recommendation = self.state_manager.get_recommended_action(quiz_analysis, parsed_data)
            
            # Check for stuck state and override AI decision if necessary
            if is_stuck or (self.state_manager.current_state == QuizState.STUCK):
                self.logger.warning(f"🚨 Stuck state detected, attempting recovery...")
                stuck_result = await self._handle_stuck_state(parsed_data, interaction_count)
                result = stuck_result  # Override with stuck state recovery
                prompt = f"Stuck state recovery override: {result}"  # Update prompt for logging
            # Validate AI decision with state-based recommendation
            elif state_recommendation.get("action") != "stop" and state_recommendation.get("element_ref"):
                self.logger.info(f"🔍 State recommendation available: {state_recommendation}")
                self.logger.info(f"🤖 AI decision: {result}")
                # Use AI decision but log state recommendation for comparison
                self.logger.info(f"✅ Using AI decision with screenshot analysis (state recommendation noted)")
            else:
                self.logger.info(f"🤖 Using AI decision with screenshot analysis (no state override needed)")
                
                # MANDATORY: Visual validation MUST happen on every decision
                if not visual_analysis:
                    self.logger.critical("💥 CRITICAL: Visual analysis missing for validation")
                    return {
                        "action": "stop",
                        "reason": "CRITICAL: Visual validation is mandatory but visual analysis is missing",
                        "confidence": 0.0
                    }

                result = self._validate_with_visual_context(result, visual_analysis, parsed_data)
                self.logger.info(f"✅ MANDATORY visual validation applied to AI decision for interaction {interaction_count}")
            
            # Log comprehensive AI interaction
            if self.flow_logger:
                                 self.flow_logger.log_ai_interaction(
                     prompt[:500],  # Truncate for logging
                     str(result),
                     "gemini-2.5-flash-lite-preview-06-17",
                     result,
                     interaction_count,
                     ai_duration_ms if 'ai_duration_ms' in locals() else 0,
                     "error" not in result,
                     str(result.get("error", "")) if "error" in result else ""
                 )
            
            # Update enhanced analysis with AI decision if available
            if enhanced_analysis and self.enhanced_step_analyzer and isinstance(result, dict):
                try:
                    # Analyze AI reasoning in context of visual analysis
                    ai_reasoning = self.enhanced_step_analyzer._analyze_ai_reasoning(
                        result, enhanced_analysis.get('analysis_results', {})
                    )
                    enhanced_analysis['ai_reasoning'] = ai_reasoning
                    
                    # Log updated analysis with AI decision
                    await self.enhanced_step_analyzer._log_step_analysis(enhanced_analysis)
                    
                    # Check for recommendations from AI reasoning
                    ai_recommendations = ai_reasoning.get('recommendations', [])
                    if ai_recommendations:
                        self.logger.info(f"⚠️ AI reasoning analysis generated warnings: {ai_recommendations}")
                    
                except Exception as e:
                    self.logger.warning(f"Failed to update enhanced analysis with AI decision: {e}")
            
            # Validate result has required fields
            if not isinstance(result, dict) or 'action' not in result:
                self.logger.error(f"Invalid AI response format: {result}")
                return {
                    "action": "stop",
                    "reason": "AI response validation failed",
                    "confidence": 0.0
                }
            
            return result
            
        except Exception as e:
            self.logger.error(f"Page analysis failed: {e}")
            import traceback
            self.logger.error(f"Full traceback: {traceback.format_exc()}")
            return {
                "action": "stop",
                "reason": f"Analysis failed: {str(e)}",
                "confidence": 0.0,
                "error": str(e)
            }
    
    async def _handle_loading_screen(self, parsed_data: Dict[str, Any], interaction_count: int) -> Optional[Dict[str, Any]]:
        """
        Handle loading screens by waiting for content to appear.
        
        Args:
            parsed_data: Current accessibility data
            interaction_count: Current interaction number
            
        Returns:
            Dict with wait action if loading screen detected, None otherwise
        """
        interactive_elements = parsed_data.get('interactive_elements', [])
        
        # Filter out banner/navigation elements to count actual content
        content_elements = []
        for elem in interactive_elements:
            if not elem.get('is_in_banner', False):
                desc = elem.get('description', '').lower()
                # Skip obvious navigation elements
                nav_keywords = ['logo', 'liven', 'contact', 'faq', 'privacy', 'terms', 'header', 'nav', 'back', 'home']
                if not any(keyword in desc for keyword in nav_keywords):
                    content_elements.append(elem)
        
        # If we have very few or no content elements, it might be a loading screen
        if len(content_elements) <= 1:
            self.logger.info(f"Possible loading screen detected: only {len(content_elements)} content elements found")
            
            # Wait for content to load
            self.logger.info("Waiting 7 seconds for page content to load...")
            await asyncio.sleep(7)
            
            # Get fresh snapshot to check if content appeared
            try:
                if not self.mcp_client:
                    self.logger.error("MCP client not available for fresh snapshot")
                    return None
                    
                fresh_snapshot = await self.mcp_client.get_accessibility_snapshot()
                fresh_parsed_data = self.parser.parse_mcp_response(fresh_snapshot)
                
                if "error" not in fresh_parsed_data:
                    fresh_interactive_elements = fresh_parsed_data.get('interactive_elements', [])
                    fresh_content_elements = []
                    
                    for elem in fresh_interactive_elements:
                        if not elem.get('is_in_banner', False):
                            desc = elem.get('description', '').lower()
                            nav_keywords = ['logo', 'liven', 'contact', 'faq', 'privacy', 'terms', 'header', 'nav', 'back', 'home']
                            if not any(keyword in desc for keyword in nav_keywords):
                                fresh_content_elements.append(elem)
                    
                    if len(fresh_content_elements) > len(content_elements):
                        self.logger.info(f"Content loaded: {len(fresh_content_elements)} elements now available (was {len(content_elements)})")
                        # Update the parsed_data for further processing
                        parsed_data.update(fresh_parsed_data)
                        return None  # Continue with normal processing
                    else:
                        self.logger.warning(f"Still no content after waiting: {len(fresh_content_elements)} elements")
                        
                        # If still no content, this might be the end of the quiz or an error
                        if len(fresh_content_elements) == 0:
                            return {
                                "action": "stop",
                                "reason": "No interactive content found after waiting - quiz may be completed or page has error",
                                "confidence": 0.8
                            }
                else:
                    self.logger.warning(f"Failed to get fresh snapshot after waiting: {fresh_parsed_data.get('error', 'Unknown error')}")
            
            except Exception as e:
                self.logger.error(f"Error getting fresh snapshot after loading wait: {e}")
        
        return None  # No loading screen handling needed
    
    async def execute_action(self, action_decision: Dict[str, Any], interaction_count: int = 0) -> Dict[str, Any]:
        """
        Execute the AI's action decision using MCP.
        
        Args:
            action_decision: AI decision with action details
            interaction_count: Current interaction number for proper tracking
            
        Returns:
            Dict containing execution result
        """
        if not self.mcp_client:
            raise MCPError("MCP client not started")

        action = action_decision.get("action", "stop")
        element_ref = action_decision.get("element_ref")
        element_description = action_decision.get("element_description")
        
        try:
            if action in ["click", "fill", "type"] and element_ref:
                # Get current accessibility snapshot before action (for validation)
                snapshot_before = await self.mcp_client.get_accessibility_snapshot()
                parsed_data_before = self.parser.parse_mcp_response(snapshot_before)
                
                # Log duplicate prevention debug info BEFORE action
                if parsed_data_before and "error" not in parsed_data_before:
                    debug_info = self.get_duplicate_prevention_debug_info(parsed_data_before)
                    self.logger.info(f"🔍 PRE-ACTION DEBUG: page_context={debug_info['page_context']}, previous_selections={debug_info['previous_selections']}")
                
                # Check if this might be a Continue button click
                is_potential_continue_button = False
                if action == "click" and element_description:
                    desc_lower = element_description.lower()
                    continue_keywords = ['continue', 'next', 'submit', 'proceed', 'go', 'forward']
                    is_potential_continue_button = any(keyword in desc_lower for keyword in continue_keywords)
                
                # Execute action with enhanced retry logic and validation
                result = await self._execute_action_with_retry(action_decision, interaction_count, parsed_data_before)
                
                # ✅ FIXED: Record interaction AFTER successful execution with correct interaction_count
                if result.get("success") and parsed_data_before and "error" not in parsed_data_before:
                    # Only record if action was actually successful
                    self._record_interaction(action_decision, parsed_data_before, interaction_count)
                    self.logger.info(f"📝 Recorded successful interaction #{interaction_count}: {action} on {element_ref}")
                    
                    # Log duplicate prevention debug info AFTER recording
                    debug_info_after = self.get_duplicate_prevention_debug_info(parsed_data_before)
                    self.logger.info(f"🔍 POST-ACTION DEBUG: page_context={debug_info_after['page_context']}, previous_selections={debug_info_after['previous_selections']}")
                
                # If it's a potential Continue button, validate that it worked
                if is_potential_continue_button and result.get("success"):
                    self.logger.info(f"🔍 Validating Continue button click: {element_ref}")
                    validation = await self._validate_continue_button_click(result, parsed_data_before)
                    
                    if validation.get("advanced_to_next_question"):
                        self.logger.info(f"✅ Continue button click successfully advanced quiz")
                        result["continue_button_validation"] = validation
                        result["reason"] = f"Continue button click advanced to next question"
                    else:
                        self.logger.warning(f"⚠️ Continue button click didn't advance quiz: {validation.get('reason')}")
                        result["continue_button_validation"] = validation
                        
                        # Try fallback strategies
                        self.logger.info("🔄 Trying Continue button fallback strategies")
                        fallback_result = await self._try_continue_button_fallbacks(parsed_data_before)
                        
                        if fallback_result.get("success"):
                            self.logger.info(f"✅ Continue button fallback succeeded: {fallback_result.get('fallback_strategy')}")
                            result.update(fallback_result)
                        else:
                            self.logger.warning(f"❌ All Continue button fallback strategies failed")
                            result["fallback_attempted"] = True
                            result["fallback_result"] = fallback_result
                
                # Wait for page changes after single actions
                if result.get("success"):
                    await asyncio.sleep(3)
                    
                    # Send feedback to AI for learning
                    await self._send_execution_feedback(
                        action_decision,
                        result,
                        interaction_count
                    )
                    
                return result
            
            elif action == "multi_action":
                # Execute multiple actions sequentially
                actions = action_decision.get("actions", [])
                if not actions:
                    return {
                        "success": False,
                        "action": "multi_action",
                        "error": "No actions provided for multi_action"
                    }
                
                executed_actions = []
                overall_success = True
                
                # Get current accessibility snapshot for recording context
                snapshot_before = await self.mcp_client.get_accessibility_snapshot()
                parsed_data_before = self.parser.parse_mcp_response(snapshot_before)
                
                for i, single_action in enumerate(actions):
                    self.logger.info(f"🔄 Executing multi-action step {i+1}/{len(actions)}: {single_action.get('action')}")
                    
                    # Execute each action individually
                    single_result = await self._execute_single_action(single_action)
                    executed_actions.append(single_result)
                    
                    if not single_result.get("success", False):
                        overall_success = False
                        self.logger.warning(f"❌ Multi-action step {i+1} failed: {single_result.get('error')}")
                        break
                    else:
                        self.logger.info(f"✅ Multi-action step {i+1} succeeded")
                        
                        # ✅ FIXED: Record each successful action in multi-action with correct interaction_count
                        if parsed_data_before and "error" not in parsed_data_before:
                            self._record_interaction(single_action, parsed_data_before, interaction_count)
                            self.logger.info(f"📝 Recorded successful multi-action step {i+1} (interaction #{interaction_count}): {single_action.get('action')} on {single_action.get('element_ref')}")
                    
                    # Wait between actions for page changes
                    await asyncio.sleep(2)
                
                return {
                    "success": overall_success,
                    "action": "multi_action",
                    "executed_actions": executed_actions,
                    "total_actions": len(actions),
                    "reason": action_decision.get("reason", "Multi-action sequence executed")
                }
            
            elif action == "stop":
                return {
                    "success": True,
                    "action": "stop",
                    "reason": action_decision.get("reason", "AI decided to stop")
                }
            
            else:
                return {
                    "success": False,
                    "action": action,
                    "error": f"Unsupported action or missing element_ref: {action}"
                }
                
        except Exception as e:
            self.logger.error(f"Action execution failed: {e}")
            return {
                "success": False,
                "action": action,
                "error": str(e)
            }
    
    async def _send_execution_feedback(self, action_decision: Dict[str, Any], 
                                     execution_result: Dict[str, Any],
                                     interaction_count: int):
        """Send execution results back to chat for learning."""
        
        # Check if page changed
        page_changed = False
        if execution_result.get('success') and self.mcp_client:
            try:
                # Wait a bit for page to potentially change
                await asyncio.sleep(2)
                
                # Get current page state
                snapshot = await self.mcp_client.get_accessibility_snapshot()
                new_parsed = self.parser.parse_mcp_response(snapshot)
                
                # Simple check if page changed (URL or element count)
                old_url = self.page_context_cache
                new_url = new_parsed.get('page_info', {}).get('url', '')
                
                if old_url != new_url:
                    page_changed = True
                else:
                    # Check if elements changed significantly - use interaction history instead
                    recent_interactions = len(self.interaction_history)
                    new_element_count = len(new_parsed.get('interactive_elements', []))
                    
                    # Simple heuristic: significant change in element count might indicate page change
                    if new_element_count > 10:  # Reasonable number of elements
                        page_changed = True
            except:
                pass  # If checking fails, just continue
        
        # Detect text input completion for specific guidance
        action_type = action_decision.get('action', '')
        element_desc = action_decision.get('element_description', '').lower()
        is_textbox_action = 'textbox' in element_desc or action_type == 'type'
        
        # Build feedback message
        feedback = f"""
**EXECUTION FEEDBACK - Interaction #{interaction_count}:**

Action executed: {action_decision.get('action')} on {action_decision.get('element_ref')}
Element description: {action_decision.get('element_description', 'N/A')}
Your reasoning: {action_decision.get('reason', 'N/A')}

**RESULT:**
- Success: {execution_result.get('success')}
- Page changed: {page_changed}
- Error: {execution_result.get('error', 'None')}

**LEARNING POINT:** {
    "Great! This action worked and we progressed to the next page." if execution_result.get('success') and page_changed
    else "Text input completed! Next action MUST be clicking the Continue button to proceed." if execution_result.get('success') and action_type == 'type'
    else "Textbox focused! Next action MUST be typing text into this focused textbox." if execution_result.get('success') and is_textbox_action and action_type == 'click'
    else "Action executed but we're still on the same page - might need more selections." if execution_result.get('success')
    else f"This action failed. Error: {execution_result.get('error')}. Let's try a different approach next time."
}
"""
        
        try:
            # Send feedback to chat session
            self.chat_session.send_message(feedback)
            self.logger.debug(f"Sent execution feedback for interaction {interaction_count}")
        except Exception as e:
            self.logger.warning(f"Failed to send feedback: {e}")
    
    async def _execute_single_action(self, action_dict: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a single action (used for both single actions and multi-action steps)."""
        action = action_dict.get("action", "stop")
        element_ref = action_dict.get("element_ref")
        element_description = action_dict.get("element_description")
        
        try:
            if action == "click" and element_ref:
                # Execute click using MCP
                if not self.mcp_client:
                    return {
                        "success": False,
                        "action": "click",
                        "error": "MCP client not available"
                    }
                    
                if self.flow_logger:
                    click_operation_id = self.flow_logger.start_operation("browser_click")
                    
                click_result = await self.mcp_client.click_element(
                    element_ref=element_ref,
                    element_description=element_description or ""
                )
                
                if self.flow_logger:
                    click_duration_ms = self.flow_logger.end_operation(click_operation_id)
                    self.flow_logger.log_browser_action(
                        "click",
                        {"element_ref": element_ref, "description": element_description or ""},
                        True,
                        0,  # Default interaction_num
                        click_duration_ms
                    )
                
                return {
                    "success": True,
                    "action": "click",
                    "element_ref": element_ref,
                    "element_description": element_description,
                    "mcp_result": click_result
                }
            
            elif action == "fill" and element_ref:
                # Execute text input using MCP
                text_value = action_dict.get("value", "")
                
                if not self.mcp_client:
                    return {
                        "success": False,
                        "action": "fill",
                        "error": "MCP client not available"
                    }
                
                if self.flow_logger:
                    fill_operation_id = self.flow_logger.start_operation("browser_fill")
                    
                fill_result = await self.mcp_client.fill_input(
                    element_ref=element_ref,
                    value=text_value
                )
                
                if self.flow_logger:
                    fill_duration_ms = self.flow_logger.end_operation(fill_operation_id)
                    self.flow_logger.log_browser_action(
                        "fill",
                        {"element_ref": element_ref, "description": element_description, "value": text_value},
                        True,
                        0,  # Default interaction_num
                        fill_duration_ms
                    )
                
                return {
                    "success": True,
                    "action": "fill",
                    "element_ref": element_ref,
                    "value": text_value,
                    "mcp_result": fill_result
                }
            
            elif action == "type" and element_ref:
                # Execute text typing using MCP
                text_value = action_dict.get("text", "")
                
                if not self.mcp_client:
                    return {
                        "success": False,
                        "action": "type",
                        "error": "MCP client not available"
                    }
                
                # Log what we're about to send to MCP
                self.logger.info(f"🔤 Typing '{text_value}' into element {element_ref} ({element_description})")
                
                if self.flow_logger:
                    type_operation_id = self.flow_logger.start_operation("browser_type")
                    
                # Use fill_input method from MCP client with proper parameters
                type_result = await self.mcp_client.fill_input(
                    element_ref=element_ref,
                    element_description=element_description or f"Element {element_ref}",
                    value=text_value
                )
                
                if self.flow_logger:
                    type_duration_ms = self.flow_logger.end_operation(type_operation_id)
                    self.flow_logger.log_browser_action(
                        "type",
                        {"element_ref": element_ref, "description": element_description, "text": text_value},
                        True,
                        0,  # Default interaction_num
                        type_duration_ms
                    )
                
                return {
                    "success": True,
                    "action": "type",
                    "element_ref": element_ref,
                    "text": text_value,
                    "mcp_result": type_result
                }
            
            else:
                return {
                    "success": False,
                    "action": action,
                    "error": f"Unsupported action or missing element_ref: {action}"
                }
                
        except Exception as e:
            self.logger.error(f"Single action execution failed: {e}")
            return {
                "success": False,
                "action": action,
                "error": str(e)
            }
    
    async def _validate_continue_button_click(self, action_result: Dict[str, Any], parsed_data_before: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate that a Continue button click actually advanced the quiz.
        
        Args:
            action_result: Result of the click action
            parsed_data_before: Accessibility data before the click
            
        Returns:
            Dict with validation results
        """
        if not action_result.get("success"):
            return {
                "click_worked": False,
                "advanced_to_next_question": False,
                "reason": "Initial click failed"
            }
        
        # Wait for page transition
        await asyncio.sleep(3)
        
        try:
            if not self.mcp_client:
                return {
                    "click_worked": True,
                    "advanced_to_next_question": False,
                    "reason": "MCP client not available for validation"
                }
            
            # Get new accessibility snapshot
            snapshot_after = await self.mcp_client.get_accessibility_snapshot()
            parsed_data_after = self.parser.parse_mcp_response(snapshot_after)
            
            if "error" in parsed_data_after:
                return {
                    "click_worked": True,
                    "advanced_to_next_question": False,
                    "reason": "Could not get accessibility snapshot after click"
                }
            
            # Check if we've moved to a different question/page
            page_context_before = self._get_page_context(parsed_data_before)
            page_context_after = self._get_page_context(parsed_data_after)
            
            advanced_to_next = page_context_before != page_context_after
            
            # Additional checks for advancement
            if not advanced_to_next:
                # Check if interactive elements changed significantly
                elements_before = set(elem['ref'] for elem in parsed_data_before.get('interactive_elements', []))
                elements_after = set(elem['ref'] for elem in parsed_data_after.get('interactive_elements', []))
                
                # If more than 50% of elements changed, likely advanced
                if len(elements_before) > 0:
                    overlap = len(elements_before.intersection(elements_after)) / len(elements_before)
                    if overlap < 0.5:  # Less than 50% overlap
                        advanced_to_next = True
                        self.logger.info(f"Page advancement detected via element change: {overlap:.2f} overlap")
            
            return {
                "click_worked": True,
                "advanced_to_next_question": advanced_to_next,
                "reason": "Page advanced to next question" if advanced_to_next else "Still on same question",
                "page_context_before": page_context_before,
                "page_context_after": page_context_after
            }
            
        except Exception as e:
            self.logger.error(f"Continue button validation failed: {e}")
            return {
                "click_worked": True,
                "advanced_to_next_question": False,
                "reason": f"Validation error: {str(e)}"
            }
    
    async def _try_continue_button_fallbacks(self, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Try fallback strategies when Continue button detection fails.
        
        Args:
            parsed_data: Current accessibility data
            
        Returns:
            Dict with fallback action result
        """
        self.logger.info("Trying Continue button fallback strategies")
        
        # Strategy 1: Look for any clickable elements at the end of the page
        interactive_elements = parsed_data.get('interactive_elements', [])
        if interactive_elements:
            # Try clicking the last few interactive elements
            candidates = interactive_elements[-5:]  # Last 5 elements
            
            for elem in reversed(candidates):  # Try from last to first
                desc = elem.get('description', '').lower()
                
                # Skip obvious answer choices
                if any(keyword in desc for keyword in ['option', 'choice', 'checkbox', 'radio']):
                    continue
                
                # Skip banner elements
                if elem.get('is_in_banner', False):
                    continue
                
                self.logger.info(f"Trying fallback Continue button: {elem['ref']} - {desc}")
                
                try:
                    action_result = await self._execute_single_action({
                        "action": "click",
                        "element_ref": elem['ref'],
                        "element_description": elem['description']
                    })
                    
                    if action_result.get("success"):
                        # Validate if this actually advanced the quiz
                        validation = await self._validate_continue_button_click(action_result, parsed_data)
                        
                        if validation.get("advanced_to_next_question"):
                            return {
                                "success": True,
                                "action": "click",
                                "element_ref": elem['ref'],
                                "element_description": elem['description'],
                                "reason": "Fallback Continue button click succeeded",
                                "fallback_strategy": "last_elements"
                            }
                
                except Exception as e:
                    self.logger.debug(f"Fallback element {elem['ref']} failed: {e}")
                    continue
        
        # Strategy 2: Try waiting for page changes (sometimes Continue triggers on selection)
        try:
            if not self.mcp_client:
                self.logger.debug("MCP client not available for wait_for_changes")
            else:
                self.logger.info("Trying wait_for_changes fallback strategy")
                await self.mcp_client.wait_for_changes(timeout_ms=3000)
                
                # Check if this advanced the quiz
                validation = await self._validate_continue_button_click({"success": True}, parsed_data)
                if validation.get("advanced_to_next_question"):
                    return {
                        "success": True,
                        "action": "wait_for_changes",
                        "reason": "Page changed after waiting, quiz advanced",
                        "fallback_strategy": "wait_for_changes"
                    }
        
        except Exception as e:
            self.logger.debug(f"Wait for changes fallback failed: {e}")
        
        return {
            "success": False,
            "reason": "All Continue button fallback strategies failed"
        }
    
    # Complex accessibility prompt method removed - using simplified ChatSession approach
    
    def _sync_analyze_with_chat(self, message: str, screenshot_data: Optional[Dict] = None) -> str:
        """Analyze using chat session with continuous context."""
        try:
            if screenshot_data:
                # Multimodal message with image
                content = [
                    message,
                    {
                        "mime_type": "image/png", 
                        "data": screenshot_data['base64']
                    }
                ]
                self.logger.debug(f"🤖 Sending multimodal content to AI: text + {len(screenshot_data.get('base64', ''))} chars of base64 image (timeout: {self.ai_timeout_seconds}s)")
                response = self.chat_session.send_message(content)
            else:
                # Text-only message
                self.logger.debug(f"🤖 Sending text-only message to AI: {len(message)} characters (timeout: {self.ai_timeout_seconds}s)")
                response = self.chat_session.send_message(message)
            
            self.logger.debug(f"🤖 AI response received: {len(response.text)} characters")
            self.logger.debug(f"🤖 AI response preview: {response.text[:200]}...")
            
            return response.text
        except Exception as e:
            self.logger.error(f"Chat session analysis failed: {e}")
            raise MCPError(f"Chat session analysis failed: {e}")
    
    def _parse_ai_response(self, response_text: str, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Parse and validate AI response."""
        try:
            # Log raw AI response to dedicated logger
            self.json_logger.info(f"Raw AI Response: {response_text}")
            
            # Clean and extract JSON from response
            response_text = response_text.strip()
            
            # Remove markdown code blocks
            if response_text.startswith('```json'):
                response_text = response_text[7:-3].strip()
            elif response_text.startswith('```'):
                response_text = response_text[3:-3].strip()
            
            # Try to find JSON in the response if it's mixed with other text
            import re
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                response_text = json_match.group(0)
            
            # Handle common AI response patterns that aren't JSON
            if not response_text.startswith('{'):
                self.logger.warning(f"AI returned non-JSON response: {response_text[:100]}...")
                
                # Try to extract intent from natural language response
                interactive_elements = parsed_data.get('interactive_elements', [])
                if interactive_elements:
                    # Filter out forbidden elements (logos, navigation, banner elements, etc.)
                    valid_elements = []
                    for elem in interactive_elements:
                        desc = elem.get('description', '').lower()
                        is_in_banner = elem.get('is_in_banner', False)
                        
                        # Check for forbidden keywords
                        forbidden_keywords = ['logo', 'liven', 'contact', 'faq', 'privacy', 'terms', 'header', 'nav', 'back', 'home']
                        has_forbidden_keyword = any(keyword in desc for keyword in forbidden_keywords)
                        
                        if not is_in_banner and not has_forbidden_keyword:
                            valid_elements.append(elem)
                    
                    if valid_elements:
                        first_valid = valid_elements[0]
                        self.logger.info(f"Non-JSON response, selecting first valid element: {first_valid['ref']}")
                        return {
                            "action": "click",
                            "element_ref": first_valid['ref'],
                            "element_description": first_valid['description'],
                            "reason": f"AI returned non-JSON, selecting first valid quiz element",
                            "confidence": 0.6
                        }
                
                # If no valid elements found, stop
                return {
                    "action": "stop",
                    "reason": f"AI returned non-JSON response and no valid quiz elements found: {response_text[:100]}",
                    "confidence": 0.0
                }
            
            result = json.loads(response_text)
            
            # Log parsed JSON to dedicated logger
            self.json_logger.info(f"Parsed JSON Response: {json.dumps(result, indent=2)}")
            
            # Validate required fields
            if "action" not in result:
                raise ValueError("Missing 'action' field")
            
            # Validate element_ref exists in parsed data if action needs it
            if result["action"] in ["click", "fill", "type"]:
                element_ref = result.get("element_ref")
                if not element_ref:
                    raise ValueError(f"Missing element_ref for action: {result['action']}")
                
                # For type actions, validate that text field is provided
                if result["action"] == "type":
                    if "text" not in result or not result["text"]:
                        raise ValueError("Missing 'text' field for type action")
                
                # Verify element exists
                element = self.parser.get_element_by_ref(element_ref)
                if not element:
                    # Try to find alternative element from available elements
                    interactive_elements = parsed_data.get('interactive_elements', [])
                    available_refs = [elem['ref'] for elem in interactive_elements]
                    
                    self.logger.warning(f"AI tried to click non-existent element {element_ref}. Available: {available_refs}")
                    
                    # If AI mentioned "continue" in description, try to find actual Continue button
                    if "continue" in result.get("element_description", "").lower():
                        continue_button = self._get_continue_button(parsed_data)
                        if continue_button:
                            self.logger.info(f"Redirecting to actual Continue button: {continue_button['ref']}")
                            result["element_ref"] = continue_button['ref']
                            result["element_description"] = continue_button['description']
                            result["reason"] = f"Redirected to actual Continue button after AI hallucinated element reference"
                            element = self.parser.get_element_by_ref(result["element_ref"])
                            if not element:
                                raise ValueError(f"Continue button element {result['element_ref']} not found")
                        else:
                            # No Continue button found, try first valid element
                            valid_elements = [elem for elem in interactive_elements if not elem.get('is_in_banner', False)]
                            if valid_elements:
                                self.logger.info(f"No Continue button found, using first valid element: {valid_elements[0]['ref']}")
                                result["element_ref"] = valid_elements[0]['ref']
                                result["element_description"] = valid_elements[0]['description']
                                result["reason"] = f"No Continue button found, using first valid element"
                            else:
                                raise ValueError(f"Element {element_ref} not found. Available: {available_refs[:5]}")
                    else:
                        raise ValueError(f"Element {element_ref} not found. Available: {available_refs[:5]}")
                
                # Check if element is forbidden (logo, navigation, banner elements, etc.)
                if element is None:
                    raise ValueError(f"Element {element_ref} not found in accessibility tree")
                    
                element_desc = element.get_description().lower()
                is_in_banner = element.is_in_banner() if hasattr(element, 'is_in_banner') else False
                
                forbidden_keywords = ['logo', 'liven', 'contact', 'faq', 'privacy', 'terms', 'header', 'nav', 'back', 'home']
                has_forbidden_keyword = any(keyword in element_desc for keyword in forbidden_keywords)
                
                if is_in_banner or has_forbidden_keyword:
                    self.logger.warning(f"AI tried to click forbidden element: {element_desc} (in_banner: {is_in_banner})")
                    
                    # Find alternative valid element
                    interactive_elements = parsed_data.get('interactive_elements', [])
                    for elem in interactive_elements:
                        elem_desc = elem.get('description', '').lower()
                        elem_in_banner = elem.get('is_in_banner', False)
                        
                        elem_has_forbidden = any(forbidden in elem_desc for forbidden in forbidden_keywords)
                        
                        if not elem_in_banner and not elem_has_forbidden:
                            self.logger.info(f"Redirecting to valid element: {elem['ref']}")
                            result["element_ref"] = elem['ref']
                            result["element_description"] = elem['description']
                            result["reason"] = f"Redirected from forbidden element to valid quiz element"
                            break
                    else:
                        # No valid elements found
                        return {
                            "action": "stop",
                            "reason": "AI tried to click forbidden element and no valid alternatives found",
                            "confidence": 0.0
                        }
                
                # Add element description if missing
                if not result.get("element_description") and element is not None:
                    result["element_description"] = element.get_description()
            
            # Set defaults
            result.setdefault("confidence", 0.8)
            result.setdefault("reason", "No reason provided")
            result.setdefault("observations", "")
            
            return result
            
        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to parse AI JSON response: {e}")
            self.logger.error(f"Raw response: {response_text[:200]}")
            
            # Log JSON parsing error to dedicated logger
            self.json_logger.error(f"JSON Parse Error: {e} - Raw response: {response_text}")
            
            # Try to find first valid interactive element as fallback
            interactive_elements = parsed_data.get('interactive_elements', [])
            if interactive_elements:
                # Filter out forbidden elements (including banner elements)
                valid_elements = []
                for elem in interactive_elements:
                    desc = elem.get('description', '').lower()
                    is_in_banner = elem.get('is_in_banner', False)
                    
                    forbidden_keywords = ['logo', 'liven', 'contact', 'faq', 'privacy', 'terms', 'header', 'nav', 'back', 'home']
                    has_forbidden_keyword = any(forbidden in desc for forbidden in forbidden_keywords)
                    
                    if not is_in_banner and not has_forbidden_keyword:
                        valid_elements.append(elem)
                
                if valid_elements:
                    first_valid = valid_elements[0]
                    self.logger.warning(f"JSON parse failed, clicking first valid element: {first_valid['ref']}")
                    return {
                        "action": "click",
                        "element_ref": first_valid['ref'],
                        "element_description": first_valid['description'],
                        "reason": f"JSON parsing failed, clicking first valid quiz element",
                        "confidence": 0.5
                    }
            
            return {
                "action": "stop",
                "reason": f"AI response parsing failed and no valid interactive elements found: {response_text[:100]}...",
                "confidence": 0.0
            }
        except Exception as e:
            self.logger.error(f"AI response validation failed: {e}")
            self.logger.error(f"Raw AI response that failed validation: {response_text}")
            
            # Log validation error to dedicated logger
            self.json_logger.error(f"Validation Error: {e} - Raw response: {response_text}")
            
            # Try emergency fallback - find any valid element to click
            interactive_elements = parsed_data.get('interactive_elements', [])
            if interactive_elements:
                # Filter out forbidden elements
                valid_elements = []
                for elem in interactive_elements:
                    desc = elem.get('description', '').lower()
                    is_in_banner = elem.get('is_in_banner', False)
                    
                    forbidden_keywords = ['logo', 'liven', 'contact', 'faq', 'privacy', 'terms', 'header', 'nav', 'back', 'home']
                    has_forbidden_keyword = any(forbidden in desc for forbidden in forbidden_keywords)
                    
                    if not is_in_banner and not has_forbidden_keyword:
                        valid_elements.append(elem)
                
                if valid_elements:
                    fallback_element = valid_elements[0]
                    self.logger.warning(f"🚨 EMERGENCY FALLBACK: AI response validation failed, clicking first valid element: {fallback_element['ref']}")
                    return {
                        "action": "click",
                        "element_ref": fallback_element['ref'],
                        "element_description": fallback_element['description'],
                        "reason": f"Emergency fallback due to AI validation failure: {str(e)}",
                        "confidence": 0.3
                    }
            
            return {
                "action": "stop",
                "reason": f"Response validation failed: {str(e)} - No valid fallback elements available",
                "confidence": 0.0
            }
    
    async def __aenter__(self):
        """Async context manager entry."""
        await self.start()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.stop()
    
    def _build_quiz_analysis(self, parsed_data: Dict[str, Any]) -> QuizAnalysis:
        """Build comprehensive quiz analysis from parsed accessibility data."""
        interactive_elements = parsed_data.get('interactive_elements', [])
        
        # Determine question type
        question_type = "single_select"  # Default
        if self._is_multi_select_question(parsed_data):
            question_type = "multi_select"
        elif any("rating" in elem.get('description', '').lower() or "star" in elem.get('description', '').lower() 
                for elem in interactive_elements):
            question_type = "rating"
        elif any(elem.get('role') == 'textbox' for elem in interactive_elements):
            question_type = "text_input"
        
        # Count answer choices (exclude continue buttons and navigation)
        answer_choices = []
        for elem in interactive_elements:
            if elem.get('is_in_banner', False):
                continue
            desc = elem.get('description', '').lower()
            # Skip continue buttons and navigation
            if not any(keyword in desc for keyword in ['continue', 'next', 'submit', 'logo', 'nav', 'contact']):
                answer_choices.append(elem)
        
        # Count selections made and unselected choices
        page_context = self._get_page_context(parsed_data)
        previous_selections = self.previous_selections.get(page_context, [])
        selections_made = len(previous_selections)
        
        unselected_choices = []
        for elem in answer_choices:
            if elem['ref'] not in previous_selections:
                unselected_choices.append(elem)
        
        # Get continue button info
        continue_button = self._get_continue_button(parsed_data)
        continue_buttons_available = 1 if continue_button else 0
        active_continue_buttons = 1 if continue_button and not self._is_element_disabled(continue_button) else 0
        
        # Determine minimum selections needed
        min_selections_needed = 1
        if question_type == "multi_select":
            if len(answer_choices) > 15:
                min_selections_needed = 3
            elif len(answer_choices) > 10:
                min_selections_needed = 2
            else:
                min_selections_needed = 1
        elif question_type == "text_input":
            # Text input requires 2 steps: click to focus + type text
            min_selections_needed = 2
        
        # Determine readiness state
        ready_for_continue = (
            selections_made >= min_selections_needed and 
            active_continue_buttons > 0
        )
        needs_more_selections = selections_made < min_selections_needed
        
        return QuizAnalysis(
            question_type=question_type,
            total_answer_choices=len(answer_choices),
            unselected_choices=len(unselected_choices),
            selections_made=selections_made,
            continue_buttons_available=continue_buttons_available,
            active_continue_buttons=active_continue_buttons,
            ready_for_continue=ready_for_continue,
            needs_more_selections=needs_more_selections,
            min_selections_needed=min_selections_needed
        )

    # Simple AI prompt method removed - using streamlined ChatSession approach
    
    async def _execute_action_with_retry(self, action_decision: Dict[str, Any], 
                                       interaction_count: int = 0,
                                       parsed_data_before: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Execute action with enhanced retry logic and validation.
        
        Args:
            action_decision: AI decision with action details
            interaction_count: Current interaction number
            parsed_data_before: Page state before action (for validation)
            
        Returns:
            Dict containing execution result
        """
        
        async def action_func(strategy: str = "primary", attempt: int = 0) -> Dict[str, Any]:
            """Action function for retry strategy."""
            self.logger.info(f"🔄 Executing action with strategy: {strategy}, attempt: {attempt + 1}")
            
            # Pre-execution validation
            if parsed_data_before:
                validation = self.action_validator.validate_before_execution(action_decision, parsed_data_before)
                if not validation["valid"] and strategy == "primary":
                    return {
                        "success": False,
                        "error": f"Pre-execution validation failed: {validation['recommendation']}",
                        "validation": validation
                    }
            
            # Execute based on strategy
            if strategy == "primary":
                # Normal execution
                return await self._execute_single_action(action_decision)
            
            elif strategy == "wait_and_retry":
                # Wait for element to become active, then try
                self.logger.info("🕐 Waiting for element to become active...")
                await asyncio.sleep(3)
                return await self._execute_single_action(action_decision)
            
            elif strategy == "force_click":
                # Click even if element appears disabled (sometimes detection is wrong)
                self.logger.info("💪 Force clicking element (ignoring disabled state)")
                return await self._execute_single_action(action_decision)
            
            elif strategy == "find_alternative":
                # Look for alternative element
                if parsed_data_before:
                    continue_button = self._get_continue_button(parsed_data_before)
                    if continue_button and continue_button['ref'] != action_decision.get('element_ref'):
                        self.logger.info(f"🔀 Trying alternative element: {continue_button['ref']}")
                        alt_action = action_decision.copy()
                        alt_action['element_ref'] = continue_button['ref']
                        alt_action['element_description'] = continue_button['description']
                        return await self._execute_single_action(alt_action)
                
                return {"success": False, "error": "No alternative element found"}
            
            elif strategy == "skip_question":
                # Last resort - mark as stuck
                self.logger.warning("🚫 Skipping question as last resort")
                return {
                    "success": False,
                    "error": "Skipped question - no viable alternatives",
                    "skip_question": True
                }
            
            return {"success": False, "error": f"Unknown strategy: {strategy}"}
        
        # Execute with retry strategy
        context = {
            "action": action_decision,
            "interaction_count": interaction_count,
            "parsed_data": parsed_data_before
        }
        
        result = await self.retry_strategy.execute_with_retry(action_func, context)
        
        # Post-execution validation
        if result.get("success") and parsed_data_before and self.mcp_client:
            # Get state after execution for validation
            try:
                snapshot_after = await self.mcp_client.get_accessibility_snapshot()
                parsed_data_after = self.parser.parse_mcp_response(snapshot_after)
                
                if "error" not in parsed_data_after:
                    post_validation = self.action_validator.validate_after_execution(
                        action_decision, result, parsed_data_before, parsed_data_after
                    )
                    result["post_validation"] = post_validation
                    
                    # Update state manager based on validation
                    if post_validation.get("progressed_quiz"):
                        self.state_manager.transition(
                            QuizState.INITIAL, 
                            {"result": result}, 
                            "Quiz progressed to next question"
                        )
                    elif post_validation.get("should_retry"):
                        self.state_manager.transition(
                            QuizState.STUCK, 
                            {"result": result}, 
                            "Action didn't have expected effect"
                        )
                        
            except Exception as e:
                self.logger.warning(f"Post-execution validation failed: {e}")
        
        return result
    
    async def _handle_stuck_state(self, parsed_data: Dict[str, Any], 
                                interaction_count: int) -> Dict[str, Any]:
        """
        Handle stuck state with comprehensive debugging and error recovery.
        
        Args:
            parsed_data: Current page accessibility data
            interaction_count: Current interaction number
            
        Returns:
            Dict with recovery action or stop decision
        """
        self.logger.warning(f"🚨 STUCK STATE detected at interaction {interaction_count}")
        
        # Transition to stuck state
        self.state_manager.transition(
            QuizState.STUCK,
            {"interaction_count": interaction_count, "parsed_data": parsed_data},
            f"Stuck state detected at interaction {interaction_count}"
        )
        
        # Capture comprehensive debug information
        context = {"parsed_data": parsed_data, "interaction_count": interaction_count}
        debug_info = await self.quiz_debugger.capture_stuck_state(context, self.mcp_client)
        
        # Try error recovery strategies
        recovery_strategies = [
            "continue_button_disabled",
            "no_elements_found", 
            "repeated_failures"
        ]
        
        for strategy in recovery_strategies:
            self.logger.info(f"🔧 Trying error recovery strategy: {strategy}")
            recovery_result = await self.error_recovery.recover_from_error(strategy, context)
            
            if recovery_result.get("action") != "stop":
                self.logger.info(f"✅ Recovery strategy {strategy} provided solution: {recovery_result}")
                
                # Convert recovery recommendation to action
                if recovery_result.get("strategy") == "make_more_selections":
                    interactive_elements = parsed_data.get('interactive_elements', [])
                    page_context = self._get_page_context(parsed_data)
                    previous_selections = self.previous_selections.get(page_context, [])
                    
                    # FIXED: Check for text input fields first and handle them properly
                    textbox_elements = [elem for elem in interactive_elements if elem.get('role') == 'textbox']
                    
                    if textbox_elements:
                        self.logger.info("🔤 Text input detected in stuck state recovery")
                        
                        # Check how many steps we've completed for text input
                        textbox_refs = [elem['ref'] for elem in textbox_elements]
                        textbox_clicks = sum(1 for ref in previous_selections if ref in textbox_refs)
                        
                        best_textbox = textbox_elements[0]
                        textbox_desc = best_textbox.get('description', '').lower()
                        textbox_value = best_textbox.get('value', '')
                        textbox_text = best_textbox.get('text', '')
                        
                        # Check if text is already present
                        has_text_content = (
                            bool(textbox_value and textbox_value.strip()) or
                            bool(textbox_text and textbox_text.strip()) or
                            any(indicator in textbox_desc for indicator in [
                                'filled', 'contains', 'text:', 'value:', '@', '.com', 
                                'john', 'smith', 'test', 'example'
                            ])
                        )
                        
                        self.logger.info(f"🔤 Text input recovery analysis:")
                        self.logger.info(f"   - Textbox clicks completed: {textbox_clicks}")
                        self.logger.info(f"   - Has text content: {has_text_content}")
                        self.logger.info(f"   - Textbox ref: {best_textbox['ref']}")
                        
                        if textbox_clicks == 0:
                            # Step 1: Click textbox to focus
                            return {
                                "action": "click",
                                "element_ref": best_textbox['ref'],
                                "element_description": best_textbox['description'],
                                "reason": f"Error recovery: clicking text input field to focus it",
                                "confidence": 0.8,
                                "recovery_strategy": strategy
                            }
                        elif textbox_clicks >= 1 and not has_text_content:
                            # Step 2: Type text into focused textbox
                            text_to_type = self.state_manager._generate_text_for_context(parsed_data, best_textbox)
                            return {
                                "action": "type",
                                "element_ref": best_textbox['ref'],
                                "element_description": best_textbox['description'],
                                "text": text_to_type,
                                "reason": f"Error recovery: typing text into focused text input field",
                                "confidence": 0.8,
                                "recovery_strategy": strategy
                            }
                        else:
                            # Text input is complete, look for Continue button
                            continue_button = self._get_continue_button(parsed_data)
                            if continue_button:
                                return {
                                    "action": "click",
                                    "element_ref": continue_button['ref'],
                                    "element_description": continue_button['description'],
                                    "reason": f"Error recovery: text input complete, clicking Continue button",
                                    "confidence": 0.8,
                                    "recovery_strategy": strategy
                                }
                    
                    # FIXED: For non-text input elements, use the original selection logic
                    for elem in interactive_elements:
                        if (not elem.get('is_in_banner', False) and 
                            elem['ref'] not in previous_selections and
                            elem.get('role') != 'textbox' and  # Skip textboxes - handled above
                            not any(keyword in elem.get('description', '').lower() 
                                   for keyword in ['continue', 'next', 'submit', 'logo'])):
                            
                            return {
                                "action": "click",
                                "element_ref": elem['ref'],
                                "element_description": elem['description'],
                                "reason": f"Error recovery: selecting answer option to activate Continue button",
                                "confidence": 0.7,
                                "recovery_strategy": strategy
                            }
                
                elif recovery_result.get("strategy") == "alternative_approach":
                    # Try different continue button
                    continue_button = self._get_continue_button(parsed_data)
                    if continue_button:
                        return {
                            "action": "click",
                            "element_ref": continue_button['ref'],
                            "element_description": continue_button['description'],
                            "reason": f"Error recovery: trying alternative Continue button",
                            "confidence": 0.6,
                            "recovery_strategy": strategy
                        }
        
        # If all recovery strategies fail, stop with comprehensive information
        self.logger.error(f"❌ All error recovery strategies failed. Stopping.")
        
        return {
            "action": "stop",
            "reason": f"Stuck state at interaction {interaction_count}, all recovery strategies failed",
            "confidence": 0.9,
            "debug_info": debug_info,
            "stuck_analysis": {
                "interaction_count": interaction_count,
                "state_history": [t.__dict__ for t in self.state_manager.state_history[-5:]],
                "failed_attempts": dict(self.state_manager.failed_attempts),
                "previous_selections": self.previous_selections
            }
        }
    
    def get_automation_status(self) -> Dict[str, Any]:
        """Get comprehensive status of the automation system."""
        return {
            "current_state": self.state_manager.current_state.name,
            "state_transitions": len(self.state_manager.state_history),
            "interaction_history": len(self.interaction_history),
            "previous_selections_count": sum(len(selections) for selections in self.previous_selections.values()),
            "page_contexts": list(self.previous_selections.keys()),
            "failed_attempts": dict(self.state_manager.failed_attempts),
            "recent_decisions": self.quiz_debugger.interaction_log[-5:] if len(self.quiz_debugger.interaction_log) > 0 else [],
            "components_status": {
                "state_manager": "active",
                "retry_strategy": f"max_attempts={self.retry_strategy.max_attempts}",
                "action_validator": "active", 
                "error_recovery": "active",
                "quiz_debugger": f"screenshots={'enabled' if self.quiz_debugger.enable_screenshots else 'disabled'}"
            }
        }
    
    def log_automation_summary(self) -> None:
        """Log a comprehensive summary of the automation improvements."""
        status = self.get_automation_status()
        
        self.logger.info("🚀 ===== ENHANCED QUIZ AUTOMATION SYSTEM STATUS =====")
        self.logger.info(f"🎯 Current State: {status['current_state']}")
        self.logger.info(f"🔄 State Transitions: {status['state_transitions']}")
        self.logger.info(f"📝 Total Interactions: {status['interaction_history']}")
        self.logger.info(f"✅ Total Selections: {status['previous_selections_count']}")
        self.logger.info(f"📋 Page Contexts: {len(status['page_contexts'])}")
        
        self.logger.info("🔧 Enhanced Components:")
        for component, status_info in status['components_status'].items():
            self.logger.info(f"  - {component}: {status_info}")
            
        self.logger.info("✨ Key Improvements Implemented:")
        self.logger.info("  ✅ Fixed interaction recording timing bug")
        self.logger.info("  ✅ Implemented QuizStateManager for multi-step questions")
        self.logger.info("  ✅ Simplified Continue button detection with scoring")
        self.logger.info("  ✅ Added RetryStrategy with exponential backoff")
        self.logger.info("  ✅ Implemented ActionValidator for before/after validation")
        self.logger.info("  ✅ Added ErrorRecovery for handling stuck states")
        self.logger.info("  ✅ Enhanced QuizDebugger with comprehensive logging")
        self.logger.info("  ✅ Simplified AI prompts based on state machine")
        self.logger.info("================================================")
    
    async def _perform_visual_analysis(self, screenshot_data: Dict[str, Any], 
                                     parsed_data: Dict[str, Any], 
                                     interaction_count: int) -> Dict[str, Any]:
        """Perform comprehensive visual analysis of the screenshot."""
        
        analysis = {
            'timestamp': screenshot_data.get('timestamp', 0),
            'interaction_count': interaction_count,
            'visual_elements': {},
            'state_detection': {},
            'anomalies': []
        }
        
        if not self.screenshot_analyzer:
            return analysis
        
        try:
            # Extract regions for interactive elements
            element_regions = self.screenshot_analyzer.extract_visual_regions(
                screenshot_data, parsed_data.get('interactive_elements', [])
            )
            
            # Analyze Continue button state
            continue_buttons = self._get_continue_button_elements(parsed_data)
            for btn in continue_buttons:
                if btn['ref'] in element_regions:
                    region_data = element_regions[btn['ref']]
                    btn_state = self.screenshot_analyzer.analyze_button_visual_state(region_data, btn)
                    analysis['state_detection'][btn['ref']] = btn_state
            
            # Detect selected elements (for multi-select)
            for elem_ref, region_data in element_regions.items():
                if self.screenshot_analyzer.is_visually_selected(region_data):
                    analysis.setdefault('selected_elements', []).append(elem_ref)
            
            # Compare with previous screenshot if available
            if self.visual_state_cache.get('last_screenshot'):
                changes = self.screenshot_analyzer.detect_visual_changes(
                    self.visual_state_cache['last_screenshot'],
                    screenshot_data
                )
                analysis['changes_detected'] = changes
            
            # Cache current state
            self.visual_state_cache['last_screenshot'] = screenshot_data
            self.visual_state_cache['last_analysis'] = analysis
            
        except Exception as e:
            self.logger.warning(f"Error in visual analysis: {e}")
            analysis['error'] = str(e)
        
        return analysis
    
    def _enhance_with_visual_data(self, parsed_data: Dict[str, Any], 
                                visual_analysis: Dict[str, Any]) -> Dict[str, Any]:
        """Enhance parsed accessibility data with visual analysis results."""
        
        if not visual_analysis:
            return parsed_data
        
        # Add visual state information to interactive elements
        for elem in parsed_data.get('interactive_elements', []):
            elem_ref = elem['ref']
            
            # Add visual button state if available
            if elem_ref in visual_analysis.get('state_detection', {}):
                visual_state = visual_analysis['state_detection'][elem_ref]
                elem['visual_state'] = visual_state
                
                # Override disabled state based on visual analysis
                if not visual_state.get('visually_active', True) and visual_state.get('confidence', 0) > 0.7:
                    elem['states'] = elem.get('states', [])
                    if 'disabled' not in elem['states']:
                        elem['states'].append('disabled')
            
            # Mark visually selected elements
            if elem_ref in visual_analysis.get('selected_elements', []):
                elem['visually_selected'] = True
        
        # Add summary visual analysis to parsed data
        parsed_data['visual_analysis_summary'] = {
            'has_screenshot': True,
            'continue_buttons_analyzed': len(visual_analysis.get('state_detection', {})),
            'visually_selected_elements': len(visual_analysis.get('selected_elements', [])),
            'visual_changes_detected': visual_analysis.get('changes_detected', {}).get('elements_changed', 0)
        }
        
        return parsed_data
    
    def _build_multimodal_prompt(self, website_config: WebsiteConfig, 
                               parsed_data: Dict[str, Any],
                               screenshot_data: Optional[Dict[str, Any]],
                               visual_analysis: Optional[Dict[str, Any]], 
                               interaction_count: int, **kwargs) -> str:
        """Build prompt combining HTML structure and visual analysis."""
        
        # Use ChatSession-optimized prompt instead of complex legacy prompt
        base_prompt = self._build_current_state_message(
            parsed_data, 
            interaction_count,
            is_stuck=kwargs.get('is_stuck', False),
            screenshot_data=screenshot_data
        )
        
        if not screenshot_data or not visual_analysis:
            return base_prompt
        
        # Add minimal visual context section (instead of verbose analysis)
        visual_summary = f"""

**VISUAL CONTEXT SUMMARY:**
- Continue buttons analyzed: {len(visual_analysis.get('state_detection', {}))}
- Selected elements detected: {len(visual_analysis.get('selected_elements', []))}
- Visual state confidence: Use visual cues to validate HTML-based decisions

**VISUAL VALIDATION**: Trust visual cues when they conflict with HTML data."""
        
        return base_prompt + visual_summary
    
    async def _analyze_with_screenshot(self, prompt: str, screenshot_data: Dict[str, Any]) -> str:
        """Send multimodal request to Gemini with screenshot."""
        
        try:
            # Prepare image for Gemini
            image_parts = [
                {
                    "mime_type": "image/png",
                    "data": screenshot_data['base64']
                }
            ]
            
            # Create multimodal prompt
            multimodal_content = [
                prompt,  # Text prompt
                *image_parts  # Screenshot
            ]
            
            # Send to Gemini with vision capabilities
            response = self.model.generate_content(multimodal_content)
            
            # Log multimodal request
            if self.flow_logger:
                self.flow_logger.log_ai_interaction(
                    prompt,
                    response.text,
                    "gemini-2.5-flash-lite-preview-06-17-vision",
                    {},  # Empty dict instead of None
                    0,
                    0,
                    True,
                    ""
                )
            
            return response.text
            
        except Exception as e:
            self.logger.error(f"Multimodal AI request failed: {e}")
            # Fallback to text-only chat
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(
                self.executor,
                self._sync_analyze_with_chat,
                prompt,
                None  # No screenshot data for fallback
            )
    
    def _validate_with_visual_context(self, ai_decision: Dict[str, Any], 
                                    visual_analysis: Dict[str, Any], 
                                    parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate AI decision using visual analysis."""
        
        element_ref = ai_decision.get('element_ref')
        if not element_ref:
            return ai_decision
        
        # Check if element's visual state matches AI's intent
        visual_state = visual_analysis.get('state_detection', {}).get(element_ref, {})
        
        if ai_decision.get('action') == 'click':
            # Validate Continue button clicks
            if 'continue' in ai_decision.get('element_description', '').lower():
                if not visual_state.get('visually_active', True):
                    self.logger.warning(
                        f"Visual validation: Continue button {element_ref} appears disabled. "
                        f"Confidence: {visual_state.get('confidence', 0)}"
                    )
                    
                    # Override if high confidence that button is disabled
                    if visual_state.get('confidence', 0) > 0.7:
                        # Find alternative or make more selections
                        ai_decision['visual_override'] = True
                        ai_decision['original_action'] = ai_decision['action']
                        ai_decision['action'] = 'find_alternative'
                        ai_decision['reason'] = (
                            f"Visual analysis shows Continue button is disabled. "
                            f"Need to make more selections first."
                        )
            
            # Check for visual selection state in multi-select
            if element_ref in visual_analysis.get('selected_elements', []):
                self.logger.warning(f"Visual validation: Element {element_ref} appears already selected")
                ai_decision['warning'] = 'Element appears visually selected already'
        
        # Add visual confidence to decision
        ai_decision['visual_confidence'] = visual_state.get('confidence', 0.5)
        ai_decision['visual_validation'] = visual_state
        
        return ai_decision
    
    def get_visual_state_diff(self) -> Dict[str, Any]:
        """Get visual changes between last two screenshots."""
        if not self.visual_state_cache.get('last_analysis'):
            return {'elements_changed': 0}
        
        return self.visual_state_cache['last_analysis'].get('changes_detected', {'elements_changed': 0})
    
    def reset_chat_session(self):
        """Reset chat session for a new quiz."""
        self.logger.info("Resetting chat session for new quiz")
        
        # Clear internal tracking
        self.interaction_history.clear()
        self.previous_selections.clear()
        self.page_context_cache = None
        
        # Start new chat session
        self.chat_session = self.model.start_chat(history=[])
        self._initialize_chat_context()
        
    def get_conversation_summary(self) -> str:
        """Get a summary of the current conversation."""
        history_length = len(self.chat_session.history)
        
        # Count interactions (excluding system prompt)
        interaction_count = (history_length - 1) // 2  # Roughly user + assistant pairs
        
        return f"Chat session: {interaction_count} interactions, {history_length} total messages"

    def save_conversation_history(self, filepath: str):
        """Save conversation history for debugging."""
        import json
        import time
        
        history_data = {
            'timestamp': time.time(),
            'messages': [
                {
                    'role': msg.role,
                    'content': msg.parts[0].text if msg.parts else ''
                }
                for msg in self.chat_session.history
            ]
        }
        
        with open(filepath, 'w') as f:
            json.dump(history_data, f, indent=2)
        
        self.logger.info(f"Saved conversation history to {filepath}")
    
    async def _detect_paywall(self, parsed_data: Dict[str, Any], 
                             visual_analysis: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Detect if current page is a paywall/subscription barrier.
        
        Args:
            parsed_data: Current accessibility data
            visual_analysis: Optional visual analysis data for enhanced detection
            
        Returns:
            Dict with detection results:
            {
                'is_paywall': bool,
                'confidence': float,
                'evidence': List[str],
                'paywall_type': str,  # 'subscription', 'payment', 'upgrade', 'premium'
                'blocking_elements': List[str]
            }
        """
        
        interactive_elements = parsed_data.get('interactive_elements', [])
        page_info = parsed_data.get('page_info', {})
        
        evidence = []
        confidence_score = 0.0
        paywall_type = "unknown"
        blocking_elements = []
        
        # Analyze page URL for paywall indicators
        page_url = page_info.get('url', '').lower()
        url_paywall_keywords = ['subscribe', 'subscription', 'premium', 'upgrade', 'pricing', 'plans', 'billing', 'payment']
        
        for keyword in url_paywall_keywords:
            if keyword in page_url:
                evidence.append(f"URL contains paywall keyword: '{keyword}'")
                confidence_score += 0.15
                if keyword in ['subscribe', 'subscription']:
                    paywall_type = "subscription"
                elif keyword in ['premium', 'upgrade']:
                    paywall_type = "upgrade"
                elif keyword in ['pricing', 'plans', 'billing', 'payment']:
                    paywall_type = "payment"
        
        # Analyze page title for paywall indicators
        page_title = page_info.get('title', '').lower()
        title_paywall_keywords = ['subscribe', 'subscription', 'premium', 'upgrade', 'pricing', 'choose your plan', 'unlock']
        
        for keyword in title_paywall_keywords:
            if keyword in page_title:
                evidence.append(f"Page title contains paywall keyword: '{keyword}'")
                confidence_score += 0.2
                if keyword in ['subscribe', 'subscription']:
                    paywall_type = "subscription"
                elif keyword in ['premium', 'upgrade', 'unlock']:
                    paywall_type = "upgrade"
                elif keyword in ['pricing', 'choose your plan']:
                    paywall_type = "payment"
        
        # Analyze interactive elements for paywall patterns
        payment_elements = 0
        subscription_elements = 0
        pricing_elements = 0
        content_blocking_elements = 0
        
        paywall_keywords = {
            'subscription': ['subscribe', 'subscription', 'monthly', 'yearly', 'annual'],
            'payment': ['payment', 'pay', 'credit card', 'billing', 'card number', 'cvv', 'expiry'],
            'pricing': ['pricing', 'plan', 'price', '$', 'free trial', 'choose plan'],
            'premium': ['premium', 'pro', 'upgrade', 'unlock', 'access'],
            'blocking': ['subscribe to continue', 'unlock content', 'premium content', 'subscribe now', 'start trial']
        }
        
        for elem in interactive_elements:
            elem_desc = elem.get('description', '').lower()
            elem_role = elem.get('role', '').lower()
            elem_ref = elem.get('ref', '')
            
            # Check for payment form elements
            if elem_role in ['textbox', 'input'] and any(payment_term in elem_desc 
                                                       for payment_term in paywall_keywords['payment']):
                payment_elements += 1
                blocking_elements.append(elem_ref)
                evidence.append(f"Payment form element detected: '{elem_desc[:50]}'")
            
            # Check for subscription-related buttons/links
            if elem_role in ['button', 'link'] and any(sub_term in elem_desc 
                                                     for sub_term in paywall_keywords['subscription']):
                subscription_elements += 1
                blocking_elements.append(elem_ref)
                evidence.append(f"Subscription element detected: '{elem_desc[:50]}'")
            
            # Check for pricing/plan elements
            if any(pricing_term in elem_desc for pricing_term in paywall_keywords['pricing']):
                pricing_elements += 1
                blocking_elements.append(elem_ref)
                evidence.append(f"Pricing element detected: '{elem_desc[:50]}'")
            
            # Check for premium/upgrade elements
            if any(premium_term in elem_desc for premium_term in paywall_keywords['premium']):
                confidence_score += 0.1
                evidence.append(f"Premium/upgrade element detected: '{elem_desc[:50]}'")
            
            # Check for content blocking text
            if any(blocking_term in elem_desc for blocking_term in paywall_keywords['blocking']):
                content_blocking_elements += 1
                blocking_elements.append(elem_ref)
                evidence.append(f"Content blocking element detected: '{elem_desc[:50]}'")
        
        # Calculate confidence based on element patterns
        if payment_elements >= 2:  # Multiple payment fields suggest payment form
            confidence_score += 0.4
            paywall_type = "payment"
            evidence.append(f"Payment form detected with {payment_elements} payment fields")
        
        if subscription_elements >= 2:  # Multiple subscription elements
            confidence_score += 0.3
            if paywall_type == "unknown":
                paywall_type = "subscription"
            evidence.append(f"Subscription interface detected with {subscription_elements} elements")
        
        if pricing_elements >= 3:  # Pricing table/plans
            confidence_score += 0.35
            if paywall_type == "unknown":
                paywall_type = "pricing"
            evidence.append(f"Pricing interface detected with {pricing_elements} elements")
        
        if content_blocking_elements >= 1:  # Content explicitly blocked
            confidence_score += 0.3
            evidence.append(f"Content blocking detected with {content_blocking_elements} blocking elements")
        
        # Check for limited quiz/content elements (possible paywall)
        non_paywall_elements = []
        for elem in interactive_elements:
            elem_desc = elem.get('description', '').lower()
            is_in_banner = elem.get('is_in_banner', False)
            
            # Skip banner elements and obvious paywall elements
            if is_in_banner:
                continue
                
            is_paywall_element = any(
                any(keyword in elem_desc for keyword in keyword_list) 
                for keyword_list in paywall_keywords.values()
            )
            
            if not is_paywall_element:
                non_paywall_elements.append(elem)
        
        # If very few non-paywall interactive elements, might be paywall
        if len(non_paywall_elements) <= 2 and (payment_elements > 0 or subscription_elements > 0):
            confidence_score += 0.2
            evidence.append(f"Limited non-paywall content: only {len(non_paywall_elements)} quiz/content elements")
        
        # Enhanced detection using visual analysis if available
        if visual_analysis:
            visual_paywall_score = self._analyze_visual_paywall_indicators(visual_analysis)
            confidence_score += visual_paywall_score * 0.2  # Weight visual indicators at 20%
            if visual_paywall_score > 0:
                evidence.append(f"Visual paywall indicators detected (score: {visual_paywall_score:.2f})")
        
        # Determine if this is a paywall
        is_paywall = confidence_score >= 0.6  # 60% confidence threshold
        
        # Ensure confidence doesn't exceed 1.0
        confidence_score = min(confidence_score, 1.0)
        
        result = {
            'is_paywall': is_paywall,
            'confidence': confidence_score,
            'evidence': evidence,
            'paywall_type': paywall_type,
            'blocking_elements': blocking_elements,
            'element_counts': {
                'payment_elements': payment_elements,
                'subscription_elements': subscription_elements,
                'pricing_elements': pricing_elements,
                'content_blocking_elements': content_blocking_elements,
                'non_paywall_elements': len(non_paywall_elements)
            }
        }
        
        # Log paywall detection details
        if is_paywall:
            self.logger.warning(f"🚪 PAYWALL DETECTED: {paywall_type} (confidence: {confidence_score:.2f})")
            for evidence_item in evidence[:5]:  # Log first 5 evidence items
                self.logger.warning(f"  💰 Evidence: {evidence_item}")
        else:
            self.logger.debug(f"🔍 Paywall check: Not detected (confidence: {confidence_score:.2f})")
        
        return result
    
    def _analyze_visual_paywall_indicators(self, visual_analysis: Dict[str, Any]) -> float:
        """
        Analyze visual indicators for paywall presence.
        
        Args:
            visual_analysis: Visual analysis data from screenshot
            
        Returns:
            Float score (0.0-1.0) indicating visual paywall indicators
        """
        
        if not visual_analysis:
            return 0.0
        
        score = 0.0
        
        # Check for visual payment/subscription UI patterns
        visual_elements = visual_analysis.get('visual_elements', {})
        
        # Look for pricing tables, payment forms, subscription UI
        if 'pricing_table' in visual_elements:
            score += 0.3
        
        if 'payment_form' in visual_elements:
            score += 0.4
        
        if 'subscription_ui' in visual_elements:
            score += 0.3
        
        # Check for content blocking overlays
        if visual_analysis.get('content_blocked', False):
            score += 0.3
        
        # Check for modal overlays (often used for subscription prompts)
        if visual_analysis.get('modal_detected', False):
            score += 0.2
        
        return min(score, 1.0)