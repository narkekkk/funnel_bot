"""
Enhanced Quiz Automation Core Classes

This module contains the improved state management, validation, retry logic,
and debugging capabilities for the quiz automation system.
"""

import asyncio
import logging
import time
import json
import hashlib
from typing import Dict, Any, List, Optional, Callable
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum


class QuizState(Enum):
    """Quiz automation states for proper multi-step question handling."""
    INITIAL = "Starting or just arrived at a question"
    SELECTING = "Currently selecting answer options"
    SELECTIONS_COMPLETE = "Made required selections, ready for Continue"
    TRANSITIONING = "Clicked Continue, waiting for next question"
    STUCK = "Multiple failed attempts, need alternative strategy"
    COMPLETED = "Quiz completed successfully"
    ERROR = "Unrecoverable error state"


@dataclass
class StateTransition:
    """Records a state transition with context."""
    from_state: QuizState
    to_state: QuizState
    timestamp: float
    context: Dict[str, Any]
    reason: str


@dataclass
class QuizAnalysis:
    """Analysis of current quiz state and page."""
    question_type: str  # "single_select", "multi_select", "rating", "text_input"
    total_answer_choices: int
    unselected_choices: int
    selections_made: int
    continue_buttons_available: int
    active_continue_buttons: int
    ready_for_continue: bool
    needs_more_selections: bool
    min_selections_needed: int


class QuizStateManager:
    """Manages quiz progression state to handle multi-step questions properly."""
    
    def __init__(self):
        self.current_state = QuizState.INITIAL
        self.state_history: List[StateTransition] = []
        self.failed_attempts: Dict[str, int] = {}
        self.logger = logging.getLogger(f"{__name__}.QuizStateManager")
        
    def transition(self, new_state: QuizState, context: Dict[str, Any], reason: str = "") -> None:
        """Record state transition with context."""
        transition = StateTransition(
            from_state=self.current_state,
            to_state=new_state,
            timestamp=time.time(),
            context=context.copy(),
            reason=reason
        )
        
        self.state_history.append(transition)
        old_state = self.current_state
        self.current_state = new_state
        
        self.logger.info(f"🔄 State transition: {old_state.name} → {new_state.name} ({reason})")
        
    def get_recommended_action(self, page_analysis: QuizAnalysis, 
                             parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Determine next action based on current state and page analysis."""
        
        if self.current_state == QuizState.INITIAL:
            return self._handle_initial_state(page_analysis, parsed_data)
        elif self.current_state == QuizState.SELECTING:
            return self._handle_selecting_state(page_analysis, parsed_data)
        elif self.current_state == QuizState.SELECTIONS_COMPLETE:
            return self._handle_selections_complete_state(page_analysis, parsed_data)
        elif self.current_state == QuizState.TRANSITIONING:
            return self._handle_transitioning_state(page_analysis, parsed_data)
        elif self.current_state == QuizState.STUCK:
            return self._handle_stuck_state(page_analysis, parsed_data)
        else:
            return {"action": "stop", "reason": f"Unknown state: {self.current_state}"}
    
    def _handle_initial_state(self, analysis: QuizAnalysis, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle initial state - determine question type and first action."""
        if analysis.question_type == "multi_select":
            if analysis.selections_made > 0:
                if analysis.ready_for_continue:
                    self.transition(QuizState.SELECTIONS_COMPLETE, 
                                  {"analysis": analysis.__dict__}, 
                                  "Previous selections found, ready for continue")
                else:
                    self.transition(QuizState.SELECTING, 
                                  {"analysis": analysis.__dict__}, 
                                  "Previous selections found, need more")
            else:
                self.transition(QuizState.SELECTING, 
                              {"analysis": analysis.__dict__}, 
                              "Multi-select question, start selecting")
        else:
            self.transition(QuizState.SELECTING, 
                          {"analysis": analysis.__dict__}, 
                          f"{analysis.question_type} question detected")
        
        return self.get_recommended_action(analysis, parsed_data)
    
    def _handle_selecting_state(self, analysis: QuizAnalysis, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle selection state - choose answer options."""
        if analysis.ready_for_continue:
            self.transition(QuizState.SELECTIONS_COMPLETE, 
                          {"analysis": analysis.__dict__}, 
                          "Sufficient selections made")
            return self._handle_selections_complete_state(analysis, parsed_data)
        
        # Handle text input questions differently
        if analysis.question_type == "text_input":
            # Find textbox elements
            interactive_elements = parsed_data.get('interactive_elements', [])
            textbox_elements = [elem for elem in interactive_elements if elem.get('role') == 'textbox']
            
            if textbox_elements:
                best_textbox = textbox_elements[0]  # Use first textbox
                
                # Check if textbox already has text content
                textbox_desc = best_textbox.get('description', '').lower()
                textbox_value = best_textbox.get('value', '')
                textbox_text = best_textbox.get('text', '')
                
                # Determine if text is already present
                has_text_content = (
                    bool(textbox_value and textbox_value.strip()) or  # Has value attribute
                    bool(textbox_text and textbox_text.strip()) or    # Has text content
                    any(indicator in textbox_desc for indicator in [
                        'filled', 'contains', 'text:', 'value:', '@', '.com', 
                        'john', 'smith', 'test', 'example'
                    ])  # Description suggests content is present
                )
                
                self.logger.info(f"🔤 Text input analysis:")
                self.logger.info(f"   - Textbox ref: {best_textbox['ref']}")
                self.logger.info(f"   - Description: {textbox_desc}")
                self.logger.info(f"   - Value: '{textbox_value}'")
                self.logger.info(f"   - Text: '{textbox_text}'")
                self.logger.info(f"   - Has text content: {has_text_content}")
                self.logger.info(f"   - Selections made: {analysis.selections_made}")
                
                if analysis.selections_made == 0:
                    # Step 1: Click on textbox to focus it first
                    return {
                        "action": "click",
                        "element_ref": best_textbox['ref'],
                        "element_description": best_textbox['description'],
                        "reason": f"Clicking on text input field to focus it for typing",
                        "confidence": 0.9
                    }
                elif analysis.selections_made == 1:
                    if has_text_content:
                        # Text is already present, skip typing and mark as ready for continue
                        self.logger.info("✅ Text already present in field, skipping typing step")
                        # Force transition to selections complete by setting analysis values
                        analysis.selections_made = 2  # Mark as if we've completed both steps
                        analysis.ready_for_continue = True
                        
                        self.transition(QuizState.SELECTIONS_COMPLETE, 
                                      {"analysis": analysis.__dict__}, 
                                      "Text already present, ready for continue")
                        return self._handle_selections_complete_state(analysis, parsed_data)
                    else:
                        # Step 2: Type text into the focused textbox
                        return {
                            "action": "type",
                            "element_ref": best_textbox['ref'],
                            "element_description": best_textbox['description'],
                            "text": self._generate_text_for_context(parsed_data, best_textbox),
                            "reason": f"Typing text into focused text input field",
                            "confidence": 0.9
                        }
                else:
                    # selections_made >= 2: Text input complete, find Continue button
                    self.transition(QuizState.SELECTIONS_COMPLETE, 
                                  {"analysis": analysis.__dict__}, 
                                  "Text input steps completed")
                    return self._handle_selections_complete_state(analysis, parsed_data)
        
        # Find best unselected option for non-text-input questions
        interactive_elements = parsed_data.get('interactive_elements', [])
        best_option = self._find_best_unselected_option(interactive_elements, parsed_data)
        
        if best_option:
            return {
                "action": "click",
                "element_ref": best_option['ref'],
                "element_description": best_option['description'],
                "reason": f"Selecting option in {analysis.question_type} question",
                "confidence": 0.8
            }
        else:
            self.transition(QuizState.STUCK, 
                          {"analysis": analysis.__dict__}, 
                          "No unselected options found")
            return {
                "action": "stop",
                "reason": "No unselected options found in selecting state",
                "confidence": 0.3
            }
    
    def _handle_selections_complete_state(self, analysis: QuizAnalysis, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle selections complete state - find and click continue button."""
        if analysis.active_continue_buttons > 0:
            continue_button = self._find_best_continue_button(parsed_data)
            if continue_button:
                self.transition(QuizState.TRANSITIONING, 
                              {"analysis": analysis.__dict__}, 
                              "Clicking active continue button")
                return {
                    "action": "click",
                    "element_ref": continue_button['ref'],
                    "element_description": continue_button['description'],
                    "reason": "Continue button is active after making selections",
                    "confidence": 0.9
                }
        
        # No active continue button found
        self.transition(QuizState.STUCK, 
                      {"analysis": analysis.__dict__}, 
                      "No active continue button found")
        return {
            "action": "stop",
            "reason": "No active continue button found in selections complete state",
            "confidence": 0.4
        }
    
    def _handle_transitioning_state(self, analysis: QuizAnalysis, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle transitioning state - wait for page change or detect if stuck."""
        # Check if we're still on the same question
        recent_transitions = [t for t in self.state_history[-3:] if t.to_state == QuizState.TRANSITIONING]
        if len(recent_transitions) > 2:
            self.transition(QuizState.STUCK, 
                          {"analysis": analysis.__dict__}, 
                          "Multiple transition attempts without progress")
            return {
                "action": "stop",
                "reason": "Multiple transition attempts without progress",
                "confidence": 0.5
            }
        
        # Normal wait for page change
        return {
            "action": "wait",
            "duration": 3,
            "reason": "Waiting for page transition after continue button click",
            "confidence": 0.7
        }
    
    def _handle_stuck_state(self, analysis: QuizAnalysis, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Handle stuck state - try alternative approaches."""
        # Try different continue button
        if analysis.continue_buttons_available > 0:
            continue_button = self._find_alternative_continue_button(parsed_data)
            if continue_button:
                return {
                    "action": "click",
                    "element_ref": continue_button['ref'],
                    "element_description": continue_button['description'],
                    "reason": "Trying alternative continue button while stuck",
                    "confidence": 0.6
                }
        
        # Try selecting more options if multi-select
        if analysis.question_type == "multi_select" and analysis.unselected_choices > 0:
            self.transition(QuizState.SELECTING, 
                          {"analysis": analysis.__dict__}, 
                          "Trying more selections while stuck")
            # Find unselected option directly to avoid recursion
            interactive_elements = parsed_data.get('interactive_elements', [])
            best_option = self._find_best_unselected_option(interactive_elements, parsed_data)
            if best_option:
                return {
                    "action": "click",
                    "element_ref": best_option['ref'],
                    "element_description": best_option['description'],
                    "reason": "Stuck state recovery: selecting more options",
                    "confidence": 0.6
                }
            else:
                return {
                    "action": "stop",
                    "reason": "Stuck state: no unselected options available",
                    "confidence": 0.3
                }
        
        # Last resort - stop
        return {
            "action": "stop",
            "reason": "Stuck state with no viable alternatives",
            "confidence": 0.3
        }
    
    def _generate_text_for_context(self, parsed_data: Dict[str, Any], textbox_element: Dict[str, Any]) -> str:
        """Generate appropriate text content based on input field type and context."""
        
        # Get element attributes for field type detection
        element_description = textbox_element.get('description', '').lower()
        element_name = textbox_element.get('name', '').lower() if textbox_element.get('name') else ''
        element_role = textbox_element.get('role', '').lower()
        
        # Combine all text for analysis
        field_text = f"{element_description} {element_name}".lower()
        
        # Extract general page context
        interactive_elements = parsed_data.get('interactive_elements', [])
        page_text = ' '.join([elem.get('description', '') for elem in interactive_elements]).lower()
        
        # Field type detection with specific content generation
        
        # Email field detection
        if any(keyword in field_text for keyword in ['email', 'e-mail', 'mail address', '@']):
            return "test.user@example.com"
        
        # Phone number field detection
        elif any(keyword in field_text for keyword in ['phone', 'telephone', 'mobile', 'cell', 'number', 'contact number']):
            return "+1 555-123-4567"
        
        # Social media/username field detection (before name detection)
        elif any(keyword in field_text for keyword in ['username', 'handle', 'twitter', 'instagram', 'social']):
            return "@testuser"
        
        # Percentage field detection (before age detection)
        elif any(keyword in field_text for keyword in ['percent', '%', 'rate', 'ratio']):
            return "75%"
        
        # Name field detection (first name, last name, full name)
        elif any(keyword in field_text for keyword in ['first name', 'last name', 'full name', 'your name', 'name']):
            if 'first' in field_text:
                return "John"
            elif 'last' in field_text:
                return "Smith"
            else:
                return "John Smith"
        
        # Weight field detection
        elif any(keyword in field_text for keyword in ['weight', 'kg', 'pounds', 'lbs']):
            if 'kg' in field_text or 'kilogram' in field_text:
                return "70 kg"
            else:
                return "154 lbs"
        
        # Height field detection
        elif any(keyword in field_text for keyword in ['height', 'tall', 'cm', 'feet', 'inches', 'ft']):
            if 'cm' in field_text or 'centimeter' in field_text:
                return "175 cm"
            elif 'feet' in field_text or 'ft' in field_text:
                return "5'9\""
            else:
                return "175 cm"
        
        # Age field detection
        elif any(keyword in field_text for keyword in ['age', 'years old', 'how old']):
            return "28"
        
        # Date field detection
        elif any(keyword in field_text for keyword in ['date', 'birth', 'dob', 'birthday', 'day', 'month', 'year']):
            if 'birth' in field_text:
                return "01/15/1995"
            else:
                return "12/31/2023"
        
        # URL/Website field detection
        elif any(keyword in field_text for keyword in ['url', 'website', 'site', 'link', 'http']):
            return "https://example.com"
        
        # Address field detection
        elif any(keyword in field_text for keyword in ['address', 'street', 'city', 'zip', 'postal']):
            if 'street' in field_text:
                return "123 Main Street"
            elif 'city' in field_text:
                return "New York"
            elif 'zip' in field_text or 'postal' in field_text:
                return "10001"
            else:
                return "123 Main Street, New York, NY 10001"
        
        # Company/Organization field detection
        elif any(keyword in field_text for keyword in ['company', 'organization', 'employer', 'workplace']):
            return "Acme Corporation"
        
        # Job title field detection
        elif any(keyword in field_text for keyword in ['job', 'title', 'position', 'role', 'occupation']):
            return "Software Engineer"
        
        # Amount/price/money field detection
        elif any(keyword in field_text for keyword in ['amount', 'price', 'cost', 'money', 'dollar', '$', 'budget']):
            return "$100.00"
        
        # Now check page context for question-specific responses
        elif any(keyword in page_text for keyword in ['opinion', 'think', 'feel', 'believe', 'view']):
            return "I think this is a good approach and provides value."
        
        elif any(keyword in page_text for keyword in ['feedback', 'comment', 'suggestion', 'improve']):
            return "This is working well overall. Keep up the good work."
        
        elif any(keyword in page_text for keyword in ['experience', 'how was', 'rate your']):
            return "The experience was positive and met my expectations."
        
        elif any(keyword in page_text for keyword in ['describe', 'explain', 'tell us']):
            return "This is a thoughtful response that addresses the question clearly."
        
        elif any(keyword in page_text for keyword in ['reason', 'why', 'because']):
            return "This choice makes sense based on the available options."
        
        else:
            # Generic meaningful response
            return "This is my response to the question."
    
    def _find_best_unselected_option(self, interactive_elements: List[Dict[str, Any]], 
                                   parsed_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Find the best unselected answer option."""
        # Get previous selections to avoid duplicates
        page_context = self._get_page_context(parsed_data)
        previous_selections = getattr(self, 'previous_selections', {}).get(page_context, [])
        
        for elem in interactive_elements:
            if not elem.get('is_in_banner', False):
                # Skip if already selected
                if elem['ref'] in previous_selections:
                    continue
                    
                desc = elem.get('description', '').lower()
                # Skip continue buttons and navigation
                if not any(keyword in desc for keyword in ['continue', 'next', 'submit', 'logo', 'nav', 'contact', 'faq']):
                    return elem
        return None
    
    def _get_page_context(self, parsed_data: Dict[str, Any]) -> str:
        """Generate a context identifier for the current page."""
        page_info = parsed_data.get('page_info', {})
        url = page_info.get('url', '')
        
        # Simple hash based on URL
        import hashlib
        return hashlib.md5(url.encode()).hexdigest()[:8]
    
    def _find_best_continue_button(self, parsed_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Find the best active continue button."""
        interactive_elements = parsed_data.get('interactive_elements', [])
        
        candidates = []
        for elem in interactive_elements:
            desc = elem.get('description', '').lower()
            if any(keyword in desc for keyword in ['continue', 'next', 'submit']):
                # Check if not disabled
                states = elem.get('states', {})
                if not states.get('disabled'):
                    score = self._score_continue_button_candidate(elem)
                    candidates.append((elem, score))
        
        if candidates:
            candidates.sort(key=lambda x: x[1], reverse=True)
            return candidates[0][0]
        return None
    
    def _find_alternative_continue_button(self, parsed_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Find alternative continue button when stuck."""
        # Similar to _find_best_continue_button but with different scoring
        return self._find_best_continue_button(parsed_data)
    
    def _score_continue_button_candidate(self, elem: Dict[str, Any]) -> float:
        """Score element as potential Continue button (0-100)."""
        score = 0
        desc = elem.get('description', '').lower()
        role = elem.get('role', '').lower()
        
        # Positive indicators
        if 'continue' in desc: score += 40
        if 'next' in desc: score += 30
        if 'submit' in desc: score += 25
        if role == 'button': score += 20
        
        # Negative indicators
        if 'disabled' in elem.get('states', {}): score -= 50
        if any(word in desc for word in ['option', 'choice', 'select']): score -= 30
        
        return max(0, score)


class RetryStrategy:
    """Handles retry logic with exponential backoff and alternative strategies."""
    
    def __init__(self, max_attempts: int = 3):
        self.max_attempts = max_attempts
        self.strategies = [
            'primary',           # Normal click
            'wait_and_retry',    # Wait for element to become active
            'force_click',       # Click even if appears disabled
            'find_alternative',  # Look for different element
            'skip_question'      # Last resort
        ]
        self.logger = logging.getLogger(f"{__name__}.RetryStrategy")
        
    async def execute_with_retry(self, action_func: Callable, 
                               context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute action with retry logic."""
        for attempt in range(self.max_attempts):
            for strategy in self.strategies:
                try:
                    self.logger.info(f"🔄 Attempt {attempt + 1}/{self.max_attempts}, Strategy: {strategy}")
                    result = await action_func(strategy=strategy, attempt=attempt)
                    
                    if result.get('success'):
                        self.logger.info(f"✅ Strategy {strategy} succeeded on attempt {attempt + 1}")
                        return result
                    else:
                        self.logger.debug(f"❌ Strategy {strategy} failed: {result.get('error', 'Unknown error')}")
                        
                except Exception as e:
                    self.logger.warning(f"Strategy {strategy} failed with exception: {e}")
                    
                # Wait between strategies
                await asyncio.sleep(min(2 ** attempt, 10))  # Exponential backoff
                
        return {'success': False, 'error': 'All retry strategies exhausted'}


class ActionValidator:
    """Validates actions before and after execution."""
    
    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.ActionValidator")
        
    def validate_before_execution(self, action: Dict[str, Any], 
                                page_state: Dict[str, Any]) -> Dict[str, Any]:
        """Check if action is valid given current page state."""
        validations = {
            'element_exists': self._check_element_exists(action, page_state),
            'element_clickable': self._check_element_clickable(action, page_state),
            'not_duplicate': self._check_not_duplicate(action, page_state),
            'makes_sense': self._check_logical_progression(action, page_state)
        }
        
        is_valid = all(validations.values())
        
        return {
            'valid': is_valid,
            'validations': validations,
            'recommendation': self._get_recommendation(validations)
        }
    
    def validate_after_execution(self, action: Dict[str, Any], result: Dict[str, Any], 
                               state_before: Dict[str, Any], 
                               state_after: Dict[str, Any]) -> Dict[str, Any]:
        """Verify action had expected effect."""
        return {
            'page_changed': self._detect_page_change(state_before, state_after),
            'element_state_changed': self._detect_element_change(action, state_before, state_after),
            'progressed_quiz': self._detect_quiz_progression(state_before, state_after),
            'should_retry': self._should_retry(result, state_after)
        }
    
    def _check_element_exists(self, action: Dict[str, Any], page_state: Dict[str, Any]) -> bool:
        """Check if target element exists on page."""
        element_ref = action.get('element_ref')
        if not element_ref:
            return False
            
        interactive_elements = page_state.get('interactive_elements', [])
        return any(elem.get('ref') == element_ref for elem in interactive_elements)
    
    def _check_element_clickable(self, action: Dict[str, Any], page_state: Dict[str, Any]) -> bool:
        """Check if element is clickable (not disabled)."""
        element_ref = action.get('element_ref')
        if not element_ref:
            return False
            
        interactive_elements = page_state.get('interactive_elements', [])
        for elem in interactive_elements:
            if elem.get('ref') == element_ref:
                states = elem.get('states', {})
                return not states.get('disabled', False)
        return False
    
    def _check_not_duplicate(self, action: Dict[str, Any], page_state: Dict[str, Any]) -> bool:
        """Check if this action hasn't been performed recently."""
        # This would check against interaction history
        return True  # Simplified for now
    
    def _check_logical_progression(self, action: Dict[str, Any], page_state: Dict[str, Any]) -> bool:
        """Check if action makes logical sense given page state."""
        # This would implement business logic validation
        return True  # Simplified for now
    
    def _get_recommendation(self, validations: Dict[str, bool]) -> str:
        """Get recommendation based on validation results."""
        if all(validations.values()):
            return "proceed"
        elif not validations.get('element_exists'):
            return "find_alternative_element"
        elif not validations.get('element_clickable'):
            return "wait_for_element_or_find_alternative"
        else:
            return "reconsider_action"
    
    def _detect_page_change(self, state_before: Dict[str, Any], state_after: Dict[str, Any]) -> bool:
        """Detect if page changed after action."""
        url_before = state_before.get('page_info', {}).get('url', '')
        url_after = state_after.get('page_info', {}).get('url', '')
        return url_before != url_after
    
    def _detect_element_change(self, action: Dict[str, Any], 
                             state_before: Dict[str, Any], 
                             state_after: Dict[str, Any]) -> bool:
        """Detect if target element's state changed."""
        element_ref = action.get('element_ref')
        # Implementation would compare element states
        return True  # Simplified for now
    
    def _detect_quiz_progression(self, state_before: Dict[str, Any], state_after: Dict[str, Any]) -> bool:
        """Detect if quiz progressed to next question."""
        # This would implement logic to detect quiz progression
        return self._detect_page_change(state_before, state_after)
    
    def _should_retry(self, result: Dict[str, Any], state_after: Dict[str, Any]) -> bool:
        """Determine if action should be retried."""
        return not result.get('success', False) and not result.get('fatal_error', False)


class ErrorRecovery:
    """Handles various error scenarios gracefully."""
    
    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.ErrorRecovery")
        self.error_patterns = {
            'continue_button_disabled': self._handle_disabled_continue,
            'no_elements_found': self._handle_no_elements,
            'page_not_responding': self._handle_frozen_page,
            'repeated_failures': self._handle_stuck_state
        }
    
    async def recover_from_error(self, error_type: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Attempt to recover from known error patterns."""
        handler = self.error_patterns.get(error_type, self._handle_unknown_error)
        self.logger.info(f"🔧 Attempting error recovery for: {error_type}")
        return await handler(context)
    
    async def _handle_disabled_continue(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle disabled continue button by making more selections."""
        return {
            "strategy": "make_more_selections",
            "reason": "Continue button disabled, need more selections",
            "action": "select_more_options"
        }
    
    async def _handle_no_elements(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle case when no interactive elements found."""
        return {
            "strategy": "wait_for_content",
            "reason": "No elements found, waiting for page load",
            "action": "wait"
        }
    
    async def _handle_frozen_page(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle unresponsive page."""
        return {
            "strategy": "refresh_page",
            "reason": "Page appears frozen, need to refresh",
            "action": "refresh"
        }
    
    async def _handle_stuck_state(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle repeated failures."""
        return {
            "strategy": "alternative_approach",
            "reason": "Multiple failures, trying alternative approach",
            "action": "find_alternative"
        }
    
    async def _handle_unknown_error(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Handle unknown error types."""
        return {
            "strategy": "conservative_approach",
            "reason": "Unknown error, taking conservative approach",
            "action": "stop"
        }


class QuizDebugger:
    """Enhanced debugging for quiz automation."""
    
    def __init__(self, enable_screenshots: bool = True, debug_dir: str = "debug"):
        self.enable_screenshots = enable_screenshots
        self.debug_dir = Path(debug_dir)
        self.debug_dir.mkdir(exist_ok=True)
        self.interaction_log: List[Dict[str, Any]] = []
        self.logger = logging.getLogger(f"{__name__}.QuizDebugger")
        
    def log_decision_process(self, state: str, analysis: Dict[str, Any], 
                           decision: Dict[str, Any]) -> None:
        """Log complete decision-making process."""
        entry = {
            'timestamp': time.time(),
            'state': state,
            'page_analysis': self._summarize_page(analysis),
            'decision': decision,
            'confidence': decision.get('confidence', 0)
        }
        self.interaction_log.append(entry)
        
        self.logger.debug(f"🧠 Decision: {state} → {decision.get('action')} "
                         f"(confidence: {entry['confidence']})")
    
    async def capture_stuck_state(self, context: Dict[str, Any], 
                                mcp_client=None) -> Dict[str, Any]:
        """When stuck, capture comprehensive debug info."""
        timestamp = int(time.time())
        
        debug_info = {
            'timestamp': timestamp,
            'dom_snapshot': context.get('parsed_data'),
            'recent_actions': self.interaction_log[-5:],
            'element_states': self._analyze_all_elements(context),
            'screenshot_path': None
        }
        
        # Capture screenshot if enabled and client available
        if self.enable_screenshots and mcp_client:
            screenshot_path = self.debug_dir / f"stuck_state_{timestamp}.png"
            try:
                await mcp_client.take_screenshot(str(screenshot_path))
                debug_info['screenshot_path'] = str(screenshot_path)
                self.logger.info(f"📸 Captured stuck state screenshot: {screenshot_path}")
            except Exception as e:
                self.logger.warning(f"Failed to capture screenshot: {e}")
        
        # Save debug report
        report_path = self._save_debug_report(debug_info)
        debug_info['report_path'] = report_path
        
        return debug_info
    
    def _summarize_page(self, analysis: Dict[str, Any]) -> Dict[str, Any]:
        """Create summary of page analysis for logging."""
        return {
            'interactive_elements_count': len(analysis.get('interactive_elements', [])),
            'page_url': analysis.get('page_info', {}).get('url', 'unknown'),
            'has_continue_buttons': analysis.get('continue_buttons_available', 0) > 0
        }
    
    def _analyze_all_elements(self, context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Analyze all interactive elements for debugging."""
        interactive_elements = context.get('parsed_data', {}).get('interactive_elements', [])
        
        analysis = []
        for elem in interactive_elements:
            elem_analysis = {
                'ref': elem.get('ref'),
                'description': elem.get('description', '')[:50],  # Truncate for readability
                'role': elem.get('role'),
                'is_disabled': elem.get('states', {}).get('disabled', False),
                'is_in_banner': elem.get('is_in_banner', False)
            }
            analysis.append(elem_analysis)
        
        return analysis
    
    def _save_debug_report(self, debug_info: Dict[str, Any]) -> str:
        """Save debug report to file."""
        timestamp = debug_info['timestamp']
        report_path = self.debug_dir / f"debug_report_{timestamp}.json"
        
        try:
            with open(report_path, 'w') as f:
                json.dump(debug_info, f, indent=2, default=str)
            
            self.logger.info(f"💾 Saved debug report: {report_path}")
            return str(report_path)
            
        except Exception as e:
            self.logger.error(f"Failed to save debug report: {e}")
            return "" 