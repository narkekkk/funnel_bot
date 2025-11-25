import google.generativeai as genai
import logging
import base64
import re
import html
from typing import Optional, Dict, Any, List
from pathlib import Path
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json

from ..config.models import WebsiteConfig


class GeminiError(Exception):
    pass


class GeminiClient:
    def __init__(self, api_key: str, use_vertex_ai: bool = False, 
                 google_cloud_project: Optional[str] = None, google_cloud_location: Optional[str] = None):
        self.api_key = api_key
        self.use_vertex_ai = use_vertex_ai
        self.google_cloud_project = google_cloud_project
        self.google_cloud_location = google_cloud_location
        self.logger = logging.getLogger(__name__)
        self._setup_client()
        self.executor = ThreadPoolExecutor(max_workers=3)
    
    def _setup_client(self):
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
                # Use Vertex AI
                api_key = os.environ.get("GOOGLE_API_KEY", self.api_key)
                genai.configure(api_key=api_key)
                self.logger.info(f"Vertex AI client initialized successfully (project: {self.google_cloud_project}, location: {self.google_cloud_location})")
            else:
                # Use standard Gemini API
                genai.configure(api_key=self.api_key)
                self.logger.info("Gemini 2.5 Pro client initialized successfully")
            
            self.model = genai.GenerativeModel('gemini-2.5-pro')
            
        except Exception as e:
            raise GeminiError(f"Failed to initialize Gemini client: {e}")
    
    def _load_image(self, image_path: str) -> str:
        try:
            with open(image_path, 'rb') as image_file:
                return base64.b64encode(image_file.read()).decode('utf-8')
        except Exception as e:
            raise GeminiError(f"Failed to load image {image_path}: {e}")
    
    async def analyze_screenshot_for_action(
        self, 
        screenshot_path: str, 
        website_config: WebsiteConfig,
        interaction_count: int = 0,
        is_stuck: bool = False,
        question_id: str = "",
        alternatives_tried: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        if alternatives_tried is None:
            alternatives_tried = []
        
        # Detect if this is an icon-based question
        has_icons = await self._detect_icon_question(screenshot_path)
        
        prompt = self._build_action_prompt(
            website_config, 
            interaction_count, 
            is_stuck=is_stuck, 
            alternatives_tried=alternatives_tried,
            has_icons=has_icons
        )
        
        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                self.executor, 
                self._sync_analyze_screenshot, 
                screenshot_path, 
                prompt
            )
            return result
        except Exception as e:
            self.logger.error(f"Failed to analyze screenshot for action: {e}")
            return {
                "action": "stop",
                "reason": f"Analysis failed: {str(e)}",
                "confidence": 0.0
            }
    
    def _sync_analyze_screenshot(self, screenshot_path: str, prompt: str) -> Dict[str, Any]:
        try:
            with open(screenshot_path, 'rb') as image_file:
                image_data = image_file.read()
            
            response = self.model.generate_content([
                prompt,
                {
                    "mime_type": "image/jpeg",
                    "data": image_data
                }
            ])
            
            result = self._parse_action_response(response.text)
            self.logger.debug(f"AI action analysis result: {result}")
            return result
            
        except Exception as e:
            raise GeminiError(f"Sync screenshot analysis failed: {e}")
    
    def _build_action_prompt(self, website_config: WebsiteConfig, interaction_count: int, is_stuck: bool = False, alternatives_tried: Optional[List[str]] = None, has_icons: bool = False) -> str:
        base_instructions = website_config.instructions or "Interact with this website appropriately."
        if alternatives_tried is None:
            alternatives_tried = []
        
        stuck_instruction = ""
        if is_stuck and alternatives_tried:
            stuck_instruction = f"""
⚠️ STUCK DETECTION ALERT:
You've been on the same screen for multiple interactions. You've already tried these answers: {', '.join(alternatives_tried)}
IMPORTANT: Try a DIFFERENT answer option this time. Do NOT select any of the previously tried answers.
Look for alternative answer choices that you haven't selected yet.
"""
        elif is_stuck:
            stuck_instruction = """
⚠️ STUCK DETECTION ALERT: 
You've been on the same screen for multiple interactions. Try a different approach or answer option.
"""
        
        icon_instruction = ""
        if has_icons:
            icon_instruction = """
🎯 ICON QUESTION DETECTED:
This screenshot appears to contain icon-based or visual rating questions.
PRIORITY: Focus on positional selectors and visual element clicking strategies.
Use :nth-child(N), [role="radio"], or data attributes to target options.
Prefer middle options (3rd or 4th) for rating scales.
"""
        
        prompt = f"""
🤖 AGGRESSIVE QUIZ COMPLETION AI - MISSION: COMPLETE THE ENTIRE QUIZ

🎯 PRIMARY OBJECTIVE: Complete this quiz by ANY means necessary. Progress through ALL questions until final completion.

🔥 AGGRESSIVE COMPLETION STRATEGY:
1. **ALWAYS PROGRESS FORWARD** - Never go back, never hesitate
2. **CLICK EVERYTHING INTERACTIVE** - Answer options, buttons, forms, sliders, checkboxes
3. **EXHAUST ALL POSSIBILITIES** - Try multiple approaches if one fails
4. **DETECT COMPLETION SIGNALS** - Look for "Results", "Complete", "Finished", "Your Score", "Thank You"

🎲 SMART ANSWER SELECTION:
- For multiple choice: Pick the MOST REASONABLE option
- For ratings/scales: Choose middle values (3-4 out of 5)
- For yes/no: Prefer positive responses unless context suggests otherwise  
- For demographics: Use common/safe choices
- For preferences: Select varied but logical options

🚨 CRITICAL ACTIONS TO TAKE:
- **CONTINUE buttons**: ALWAYS click these immediately
- **NEXT buttons**: Essential for progression  
- **SUBMIT buttons**: Click to complete sections
- **START/BEGIN buttons**: Click to initiate
- **FINISH buttons**: Click to complete quiz
- **Answer options**: Select one and move on quickly

❌ ABSOLUTE NEVER-DOS:
- NEVER click logos, headers, or branding
- NEVER click "Back" or navigation arrows
- NEVER click external links or ads
- NEVER stop until you see completion confirmation

🎯 COMPLETION DETECTION:
Stop ONLY when you see ANY of these completion indicators:
- "Quiz Complete" or "Finished"
- "Your Results" or "Your Score"
- "Thank you for taking the quiz"
- Final results page with recommendations
- Download/share results options
- "Start over" or "Take again" buttons

💡 ADVANCED TACTICS:
- If stuck on same screen: Try different answer combinations
- If no obvious buttons: Look for clickable text or icons
- If form fields: Fill with realistic data
- If loading screens: Wait and continue
- If multiple pages: Complete ALL pages systematically

🚀 RESPONSE FORMAT (ALWAYS USE THIS):
{{
    "action": "click|fill|coordinates",
    "selector": "specific_css_selector" or "coordinates",
    "coordinates": {{"x_pct": 50.0, "y_pct": 30.0}},
    "value": "text_to_type_if_filling",
    "reason": "Detailed explanation of why this action progresses the quiz",
    "confidence": 0.9
}}

{stuck_instruction}

{icon_instruction}

🔍 ANALYZE THE SCREENSHOT NOW:
Look for ANY interactive elements, questions, or progression opportunities.
Choose the action that MOST DIRECTLY advances toward quiz completion.
Be AGGRESSIVE and DECISIVE in your choice.

Base instructions: {base_instructions}
Current interaction: {interaction_count}
"""
        return prompt
    
    def _parse_action_response(self, response_text: str) -> Dict[str, Any]:
        try:
            # Security: Sanitize response text
            response_text = self._sanitize_ai_response(response_text)
            
            # Extract JSON from markdown code blocks
            response_text = response_text.strip()
            if response_text.startswith('```json'):
                response_text = response_text[7:-3].strip()
            elif response_text.startswith('```'):
                response_text = response_text[3:-3].strip()
            
            # Parse JSON with size limit
            if len(response_text) > 10000:  # 10KB limit
                raise ValueError("AI response too large")
            
            result = json.loads(response_text)
            
            # Validate response structure
            result = self._validate_and_sanitize_action_result(result)
            
            return result
            
        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to parse JSON response: {e}")
            return {
                "action": "stop",
                "reason": f"Failed to parse AI response: {response_text[:100]}...",
                "confidence": 0.0
            }
        except Exception as e:
            self.logger.error(f"Error parsing action response: {e}")
            return {
                "action": "stop",
                "reason": f"Response parsing error: {str(e)}",
                "confidence": 0.0
            }
    
    async def compare_screenshots(
        self, 
        screenshot1_path: str, 
        screenshot2_path: str,
        website_name: str
    ) -> Dict[str, Any]:
        prompt = f"""
Compare these two screenshots from the website "{website_name}" taken on different days.
Identify any meaningful changes that would be important to notify a user about.

IGNORE these types of changes:
- Advertisements and ad content
- Timestamps, dates, or "last updated" text
- Minor styling or color changes
- Cookie banners or popups
- Loading states or temporary elements

FOCUS on these important changes:
- New features or buttons
- Layout changes or reorganization
- New content sections
- Removed functionality
- Different forms or input fields
- Navigation changes
- Paywall appearance/removal

Return a JSON object:
{{
    "has_significant_changes": true/false,
    "changes": ["list of specific changes found"],
    "importance": "low|medium|high",
    "summary": "brief summary of what changed",
    "confidence": "number between 0.0 and 1.0"
}}

If no meaningful changes, return has_significant_changes: false.
"""
        
        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                self.executor,
                self._sync_compare_screenshots,
                screenshot1_path,
                screenshot2_path,
                prompt
            )
            return result
        except Exception as e:
            self.logger.error(f"Failed to compare screenshots: {e}")
            return {
                "has_significant_changes": False,
                "changes": [],
                "importance": "low",
                "summary": f"Comparison failed: {str(e)}",
                "confidence": 0.0
            }
    
    def _sync_compare_screenshots(self, path1: str, path2: str, prompt: str) -> Dict[str, Any]:
        try:
            with open(path1, 'rb') as f1, open(path2, 'rb') as f2:
                image1_data = f1.read()
                image2_data = f2.read()
            
            response = self.model.generate_content([
                prompt,
                {"mime_type": "image/jpeg", "data": image1_data},
                {"mime_type": "image/jpeg", "data": image2_data}
            ])
            
            result = self._parse_comparison_response(response.text)
            self.logger.debug(f"Screenshot comparison result: {result}")
            return result
            
        except Exception as e:
            raise GeminiError(f"Sync screenshot comparison failed: {e}")
    
    def _parse_comparison_response(self, response_text: str) -> Dict[str, Any]:
        try:
            response_text = response_text.strip()
            if response_text.startswith('```json'):
                response_text = response_text[7:-3].strip()
            elif response_text.startswith('```'):
                response_text = response_text[3:-3].strip()
            
            result = json.loads(response_text)
            
            result.setdefault("has_significant_changes", False)
            result.setdefault("changes", [])
            result.setdefault("importance", "low")
            result.setdefault("summary", "No significant changes detected")
            result.setdefault("confidence", 0.8)
            
            return result
            
        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to parse comparison JSON: {e}")
            return {
                "has_significant_changes": False,
                "changes": [],
                "importance": "low",
                "summary": f"Failed to parse comparison result",
                "confidence": 0.0
            }
        except Exception as e:
            self.logger.error(f"Error parsing comparison response: {e}")
            return {
                "has_significant_changes": False,
                "changes": [],
                "importance": "low", 
                "summary": f"Comparison parsing error: {str(e)}",
                "confidence": 0.0
            }
    
    def _sanitize_ai_response(self, response_text: str) -> str:
        """Sanitize AI response to prevent potential security issues."""
        if not isinstance(response_text, str):
            response_text = str(response_text)
        
        # Remove potentially dangerous content
        response_text = html.escape(response_text, quote=False)  # Escape HTML but keep quotes
        response_text = response_text.replace('\x00', '')  # Remove null bytes
        
        # Limit length
        if len(response_text) > 50000:  # 50KB limit
            self.logger.warning("AI response truncated due to length")
            response_text = response_text[:50000]
        
        return response_text
    
    def _validate_and_sanitize_action_result(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and sanitize action result from AI."""
        if not isinstance(result, dict):
            raise ValueError("AI response must be a JSON object")
        
        # Required fields validation
        required_fields = ["action", "reason"]
        for field in required_fields:
            if field not in result:
                raise ValueError(f"Missing required field: {field}")
        
        # Validate action
        valid_actions = ["click", "fill", "select", "upload", "submit", "navigate", "stop", "coordinates"]
        action = result.get("action", "").lower().strip()
        if action not in valid_actions:
            raise ValueError(f"Invalid action: {action}. Must be one of: {valid_actions}")
        result["action"] = action
        
        # Sanitize and validate selector
        if "selector" in result:
            result["selector"] = self._sanitize_css_selector(result["selector"])
        
        # Validate and sanitize coordinates if present
        if "coordinates" in result:
            result["coordinates"] = self._validate_coordinates(result["coordinates"])
        
        # Sanitize and validate value
        if "value" in result and result["value"] is not None:
            result["value"] = self._sanitize_input_value(result["value"])
        else:
            result["value"] = ""  # Default to empty string
        
        # Sanitize reason
        if "reason" in result:
            result["reason"] = self._sanitize_text_field(result["reason"], max_length=500)
        
        # Set defaults and validate confidence
        confidence = result.get("confidence", 0.8)
        if not isinstance(confidence, (int, float)) or not (0 <= confidence <= 1):
            confidence = 0.8
        result["confidence"] = confidence
        
        result.setdefault("observations", "")
        if "observations" in result:
            result["observations"] = self._sanitize_text_field(result["observations"], max_length=1000)
        
        # Add selector if missing for actions that need it
        if result["action"] in ["click", "fill", "select", "submit"] and "selector" not in result:
            result["selector"] = "body"
            result["confidence"] = 0.3
        
        return result
    
    def _sanitize_css_selector(self, selector: str) -> str:
        """Sanitize CSS selector to prevent injection attacks and fix format issues."""
        if not isinstance(selector, str):
            selector = str(selector)
        
        # Remove dangerous characters and limit length
        selector = selector.strip()[:200]  # Limit length
        
        # Fix common AI selector format mistakes
        selector = self._fix_selector_format(selector)
        
        # Allow only safe CSS selector characters
        safe_pattern = re.compile(r'^[a-zA-Z0-9\s\-_#.:,\[\]="\'()>+~*|^$=]+$')
        if not safe_pattern.match(selector):
            self.logger.warning(f"Potentially unsafe selector sanitized: {selector[:50]}...")
            # Replace unsafe characters with safe alternatives
            selector = re.sub(r'[^a-zA-Z0-9\s\-_#.:,\[\]="\'()>+~*|^$=]', '', selector)
        
        return selector
    
    def _fix_selector_format(self, selector: str) -> str:
        """Fix common AI selector format mistakes."""
        original_selector = selector
        
        # Fix text('...') format to text=...
        if ":text(" in selector:
            import re
            selector = re.sub(r':text\([\'"]([^\'"]+)[\'"]\)', r':has-text("\1")', selector)
            self.logger.info(f"Fixed selector format: '{original_selector}' → '{selector}'")
        
        # Fix text="..." to text=...
        if 'text="' in selector:
            selector = selector.replace('text="', 'text=').replace('"', '')
            self.logger.info(f"Fixed selector format: '{original_selector}' → '{selector}'")
        
        # Fix text='...' to text=...
        if "text='" in selector:
            selector = selector.replace("text='", 'text=').replace("'", '')
            self.logger.info(f"Fixed selector format: '{original_selector}' → '{selector}'")
        
        return selector
    
    def _sanitize_input_value(self, value: str) -> str:
        """Sanitize input value for form fields."""
        if value is None:
            return ""
        if not isinstance(value, str):
            value = str(value)
        
        # Limit length and remove dangerous content
        value = value.strip()[:1000]  # 1KB limit for input values
        
        # Remove control characters except common whitespace
        value = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', value)
        
        # Basic XSS prevention for form inputs
        dangerous_patterns = [
            r'<script[^>]*>.*?</script>',
            r'javascript:',
            r'on\w+\s*=',
            r'<iframe[^>]*>.*?</iframe>'
        ]
        
        for pattern in dangerous_patterns:
            value = re.sub(pattern, '', value, flags=re.IGNORECASE | re.DOTALL)
        
        return value
    
    def _sanitize_text_field(self, text: str, max_length: int = 1000) -> str:
        """Sanitize text fields like reason and observations."""
        if not isinstance(text, str):
            text = str(text)
        
        # Limit length and basic cleanup
        text = text.strip()[:max_length]
        
        # Remove control characters
        text = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', text)
        
        return text
    
    def _validate_coordinates(self, coordinates: Dict[str, Any]) -> Dict[str, float]:
        """Validate and sanitize coordinate data for clicking."""
        if not isinstance(coordinates, dict):
            raise ValueError("Coordinates must be a dictionary")
        
        validated = {}
        
        # Required fields
        for field in ["x_pct", "y_pct"]:
            if field not in coordinates:
                raise ValueError(f"Missing required coordinate field: {field}")
            
            value = coordinates[field]
            if not isinstance(value, (int, float)):
                raise ValueError(f"Coordinate {field} must be a number")
            
            # Validate percentage range
            if not (0 <= value <= 100):
                raise ValueError(f"Coordinate {field} must be between 0 and 100")
            
            validated[field] = float(value)
        
        # Optional fields for bounding box
        for field in ["w_pct", "h_pct"]:
            if field in coordinates:
                value = coordinates[field]
                if isinstance(value, (int, float)) and 0 <= value <= 100:
                    validated[field] = float(value)
        
        return validated
    
    def _validate_screenshot_path(self, screenshot_path: str) -> str:
        """Validate screenshot path to prevent directory traversal."""
        if not isinstance(screenshot_path, str):
            raise ValueError("Screenshot path must be a string")
        
        # Convert to Path object for safe handling
        path = Path(screenshot_path)
        
        # Check for directory traversal attempts
        if '..' in path.parts:
            raise ValueError("Directory traversal not allowed in screenshot path")
        
        # Ensure path exists and is a file
        if not path.exists():
            raise ValueError(f"Screenshot file does not exist: {screenshot_path}")
        
        if not path.is_file():
            raise ValueError(f"Screenshot path is not a file: {screenshot_path}")
        
        # Check file size (max 10MB)
        file_size = path.stat().st_size
        if file_size > 10 * 1024 * 1024:
            raise ValueError(f"Screenshot file too large: {file_size} bytes")
        
        return str(path.resolve())  # Return absolute path
    
    async def _detect_icon_question(self, screenshot_path: str) -> bool:
        """Detect if a screenshot contains icon-based or rating scale questions"""
        
        try:
            # Quick AI analysis to detect icons/rating scales
            detection_prompt = """
            Analyze this screenshot and determine if it contains:
            - Icon-based questions (emojis, symbols, stars, thumbs up/down, faces)
            - Rating scales (1-5 scales, Likert scales, agreement scales)
            - Visual elements instead of text options
            - Grid layouts with clickable icons or symbols
            
            Respond with only "YES" if you see icon-based/visual questions, or "NO" if you see regular text-based questions.
            """
            
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                self.executor,
                self._sync_detect_icons,
                screenshot_path,
                detection_prompt
            )
            
            # Simple text analysis of the response
            response_lower = str(result).lower().strip()
            has_icons = (
                response_lower.startswith('yes') or 
                'icon' in response_lower or 
                'rating' in response_lower or 
                'scale' in response_lower or
                'visual' in response_lower
            )
            
            if has_icons:
                self.logger.info("🎯 Icon-based question detected in screenshot")
            else:
                self.logger.debug("📝 Text-based question detected in screenshot")
                
            return has_icons
            
        except Exception as e:
            self.logger.debug(f"Icon detection failed, assuming text-based: {e}")
            return False
    
    def _sync_detect_icons(self, screenshot_path: str, prompt: str) -> str:
        """Synchronous icon detection"""
        try:
            with open(screenshot_path, 'rb') as image_file:
                image_data = image_file.read()
            
            response = self.model.generate_content([
                prompt,
                {
                    "mime_type": "image/jpeg",
                    "data": image_data
                }
            ])
            
            return response.text.strip()
            
        except Exception as e:
            raise GeminiError(f"Sync icon detection failed: {e}")
    
    def __del__(self):
        if hasattr(self, 'executor'):
            self.executor.shutdown(wait=False)