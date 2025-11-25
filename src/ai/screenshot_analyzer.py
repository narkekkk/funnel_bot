"""
Screenshot Analysis Module

This module provides visual analysis capabilities to supplement HTML-based automation.
It analyzes screenshots to validate element states, detect visual cues, and handle edge cases.
"""

import base64
import io
import time
import hashlib
import logging
import json
from datetime import datetime
from PIL import Image, ImageStat, ImageDraw, ImageFont
from typing import Dict, Any, Optional, Tuple, List
from pathlib import Path

# Import the reporter for comprehensive analysis
from .screenshot_analysis_reporter import ScreenshotAnalysisReporter
from .step_analysis_dashboard import StepAnalysisDashboard
from ..config.models import ScreenshotAnalysisConfig


class EnhancedStepAnalyzer:
    """Enhanced step-by-step screenshot analyzer with detailed AI reasoning and logging."""
    
    def __init__(self, base_analyzer: 'ScreenshotAnalyzer', log_dir: str = "logs", 
                 config: Optional[ScreenshotAnalysisConfig] = None):
        self.base_analyzer = base_analyzer
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        self.logger = logging.getLogger(f"{__name__}.EnhancedStepAnalyzer")
        
        # Configuration
        self.config = config or ScreenshotAnalysisConfig()
        
        # Enhanced analysis tracking
        self.step_history: List[Dict[str, Any]] = []
        self.visual_changes_timeline: List[Dict[str, Any]] = []
        self.ai_reasoning_log: List[Dict[str, Any]] = []
        
        # Analysis configuration from config object
        self.analysis_levels = {
            'basic': ['element_detection', 'button_states'],
            'detailed': ['element_detection', 'button_states', 'visual_changes', 'selection_tracking'],
            'comprehensive': ['element_detection', 'button_states', 'visual_changes', 'selection_tracking', 'layout_analysis', 'text_recognition']
        }
        self.current_level = self.config.analysis_level
        
        # Initialize comprehensive reporter
        self.reporter = ScreenshotAnalysisReporter(str(self.log_dir))
        
        # Initialize interactive dashboard
        self.dashboard = StepAnalysisDashboard(str(self.log_dir))
        
        # Configuration-based settings
        self.auto_report_interval = self.config.auto_report_interval
        self.last_report_interaction = 0
        self.auto_dashboard_enabled = self.config.auto_dashboard_enabled
        
        # Validate and log configuration
        warnings = self.config.validate()
        if warnings:
            for warning in warnings:
                self.logger.warning(f"Screenshot analysis config: {warning}")
        
        self.logger.info(f"Enhanced step analyzer initialized with {self.current_level} analysis level")
        self.logger.info(f"Enabled components: {self.config.get_analysis_components()}")
        
    async def analyze_interaction_step(self, screenshot_data: Dict[str, Any], 
                                     parsed_data: Dict[str, Any], 
                                     interaction_count: int,
                                     ai_decision: Optional[Dict[str, Any]] = None,
                                     prev_screenshot: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Perform comprehensive step-by-step analysis with detailed AI reasoning.
        
        Args:
            screenshot_data: Current screenshot data with PIL image and metadata
            parsed_data: HTML accessibility data
            interaction_count: Current interaction number
            ai_decision: AI's decision for this step (if available)
            prev_screenshot: Previous screenshot for change detection
            
        Returns:
            Comprehensive analysis with visual insights and AI reasoning
        """
        step_start_time = time.time()
        step_analysis = {
            'interaction_count': interaction_count,
            'timestamp': datetime.now().isoformat(),
            'screenshot_metadata': {
                'width': screenshot_data['width'],
                'height': screenshot_data['height'],
                'path': screenshot_data['path'],
                'capture_timestamp': screenshot_data['timestamp']
            },
            'analysis_results': {},
            'visual_insights': {},
            'ai_reasoning': {},
            'recommendations': []
        }
        
        try:
            # Log comprehensive analysis start
            self.logger.info(f"📸 COMPREHENSIVE SCREENSHOT ANALYSIS - Step {interaction_count}")
            
            # 1. Element Detection and Classification
            if 'element_detection' in self.analysis_levels[self.current_level]:
                element_analysis = await self._analyze_interactive_elements(screenshot_data, parsed_data)
                step_analysis['analysis_results']['element_detection'] = element_analysis
                step_analysis['visual_insights']['element_count'] = len(element_analysis.get('detected_elements', []))
                
                self.logger.info(f"🔍 Element Detection: Found {step_analysis['visual_insights']['element_count']} interactive elements")
            
            # 2. Button State Analysis
            if 'button_states' in self.analysis_levels[self.current_level]:
                button_analysis = await self._analyze_button_states(screenshot_data, parsed_data)
                step_analysis['analysis_results']['button_states'] = button_analysis
                
                active_buttons = len([b for b in button_analysis.get('buttons', []) if b.get('is_active', False)])
                step_analysis['visual_insights']['active_buttons'] = active_buttons
                
                self.logger.info(f"🔘 Step {interaction_count}: {active_buttons} active buttons detected")
            
            # 3. Visual Changes Detection
            if 'visual_changes' in self.analysis_levels[self.current_level] and prev_screenshot is not None:
                change_analysis = self.base_analyzer.detect_visual_changes(prev_screenshot, screenshot_data)
                step_analysis['analysis_results']['visual_changes'] = change_analysis
                step_analysis['visual_insights']['significant_changes'] = len(change_analysis.get('significant_changes', []))
                
                self._track_visual_changes(change_analysis, interaction_count)
                
                self.logger.info(f"🔄 Step {interaction_count}: {step_analysis['visual_insights']['significant_changes']} significant visual changes")
            
            # 4. Selection State Tracking
            if 'selection_tracking' in self.analysis_levels[self.current_level]:
                selection_analysis = await self._analyze_selection_states(screenshot_data, parsed_data)
                step_analysis['analysis_results']['selection_tracking'] = selection_analysis
                
                selected_count = len([s for s in selection_analysis.get('selections', []) if s.get('is_selected', False)])
                step_analysis['visual_insights']['selected_elements'] = selected_count
                
                self.logger.info(f"✅ Step {interaction_count}: {selected_count} elements appear selected")
            
            # 5. Layout Analysis (comprehensive level)
            if 'layout_analysis' in self.analysis_levels[self.current_level]:
                layout_analysis = await self._analyze_page_layout(screenshot_data, parsed_data)
                step_analysis['analysis_results']['layout_analysis'] = layout_analysis
                
                self.logger.info(f"🎯 Layout Analysis: Detected page structure changes")
            
            # 6. AI Decision Reasoning
            if ai_decision:
                reasoning_analysis = self._analyze_ai_reasoning(ai_decision, step_analysis['analysis_results'])
                step_analysis['ai_reasoning'] = reasoning_analysis
                
                self.logger.info(f"🧠 Step {interaction_count}: AI reasoning analysis completed")
            
            # 7. Generate Recommendations
            recommendations = self._generate_step_recommendations(step_analysis)
            step_analysis['recommendations'] = recommendations
            
            # 8. Comprehensive Analysis Summary
            if self.current_level == 'comprehensive':
                insights = step_analysis.get('visual_insights', {})
                recommendations_count = len(recommendations)
                
                summary_parts = []
                if insights.get('element_count', 0) > 0:
                    summary_parts.append(f"{insights['element_count']} interactive elements")
                if insights.get('active_buttons', 0) > 0:
                    summary_parts.append(f"{insights['active_buttons']} active buttons")
                if insights.get('selected_elements', 0) > 0:
                    summary_parts.append(f"{insights['selected_elements']} selected elements")
                if insights.get('significant_changes', 0) > 0:
                    summary_parts.append(f"{insights['significant_changes']} visual changes")
                
                summary = "; ".join(summary_parts) if summary_parts else "no significant features"
                self.logger.info(f"💡 AI Reasoning: Detailed decision explanation - {summary}")
                if recommendations_count > 0:
                    self.logger.info(f"💡 Generated {recommendations_count} recommendations for next steps")
            
            # 9. Log Comprehensive Step Analysis
            step_duration = time.time() - step_start_time
            step_analysis['analysis_duration_ms'] = int(step_duration * 1000)
            
            await self._log_step_analysis(step_analysis)
            
            # 9. Save Annotated Screenshot (if debug mode)
            if self.logger.isEnabledFor(logging.DEBUG):
                await self._save_annotated_screenshot(screenshot_data, step_analysis, interaction_count)
            
            # Add to step history
            self.step_history.append(step_analysis)
            
            # Keep only last 20 steps in memory
            if len(self.step_history) > 20:
                self.step_history = self.step_history[-20:]
            
            # Check if we should generate an automatic comprehensive report
            await self._check_auto_report_generation(interaction_count)
            
            self.logger.info(f"🔬 Step {interaction_count}: Comprehensive analysis completed in {step_duration:.2f}s")
            
            return step_analysis
            
        except Exception as e:
            self.logger.error(f"Enhanced step analysis failed for interaction {interaction_count}: {e}")
            step_analysis['error'] = str(e)
            step_analysis['analysis_duration_ms'] = int((time.time() - step_start_time) * 1000)
            return step_analysis
    
    async def _analyze_interactive_elements(self, screenshot_data: Dict[str, Any], 
                                          parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze and classify interactive elements with visual context."""
        interactive_elements = parsed_data.get('interactive_elements', [])
        
        # Extract visual regions for analysis
        visual_regions = self.base_analyzer.extract_visual_regions(screenshot_data, interactive_elements)
        
        element_analysis = {
            'total_elements': len(interactive_elements),
            'detected_elements': [],
            'element_types': {},
            'visual_classification': {}
        }
        
        for elem in interactive_elements:
            element_info = {
                'ref': elem['ref'],
                'description': elem.get('description', ''),
                'role': elem.get('role', ''),
                'bounds': elem.get('bounds'),
                'visual_analysis': None
            }
            
            # Add visual analysis if region available
            if elem['ref'] in visual_regions:
                region_data = visual_regions[elem['ref']]
                visual_analysis = {
                    'dominant_color': region_data['dominant_color'],
                    'has_text': region_data['has_text'],
                    'visual_hash': region_data['visual_hash'],
                    'likely_clickable': self._assess_clickability(region_data, elem)
                }
                element_info['visual_analysis'] = visual_analysis
            
            element_analysis['detected_elements'].append(element_info)
            
            # Track element types
            role = elem.get('role', 'unknown')
            element_analysis['element_types'][role] = element_analysis['element_types'].get(role, 0) + 1
        
        return element_analysis
    
    async def _analyze_button_states(self, screenshot_data: Dict[str, Any], 
                                   parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze button states with enhanced visual detection."""
        interactive_elements = parsed_data.get('interactive_elements', [])
        visual_regions = self.base_analyzer.extract_visual_regions(screenshot_data, interactive_elements)
        
        button_analysis = {
            'total_buttons': 0,
            'active_buttons': 0,
            'inactive_buttons': 0,
            'buttons': [],
            'continue_buttons': []
        }
        
        for elem in interactive_elements:
            if elem.get('role') == 'button' or 'button' in elem.get('description', '').lower():
                button_analysis['total_buttons'] += 1
                
                button_info = {
                    'ref': elem['ref'],
                    'description': elem.get('description', ''),
                    'is_active': True,  # Default assumption
                    'confidence': 0.5,
                    'visual_indicators': []
                }
                
                # Visual state analysis
                if elem['ref'] in visual_regions:
                    region_data = visual_regions[elem['ref']]
                    visual_state = self.base_analyzer.analyze_button_visual_state(region_data, elem)
                    
                    button_info['is_active'] = visual_state['visually_active']
                    button_info['confidence'] = visual_state['confidence']
                    button_info['visual_indicators'] = visual_state['indicators']
                
                # Check if it's a Continue button
                desc_lower = elem.get('description', '').lower()
                continue_keywords = ['continue', 'next', 'submit', 'proceed', 'forward']
                if any(keyword in desc_lower for keyword in continue_keywords):
                    button_analysis['continue_buttons'].append(button_info)
                
                if button_info['is_active']:
                    button_analysis['active_buttons'] += 1
                else:
                    button_analysis['inactive_buttons'] += 1
                
                button_analysis['buttons'].append(button_info)
        
        return button_analysis
    
    async def _analyze_selection_states(self, screenshot_data: Dict[str, Any], 
                                      parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze element selection states using visual cues."""
        interactive_elements = parsed_data.get('interactive_elements', [])
        visual_regions = self.base_analyzer.extract_visual_regions(screenshot_data, interactive_elements)
        
        selection_analysis = {
            'total_selectable': 0,
            'selected_count': 0,
            'unselected_count': 0,
            'selections': []
        }
        
        for elem in interactive_elements:
            # Look for selectable elements (checkboxes, radio buttons, options)
            if elem.get('role') in ['checkbox', 'radio', 'option'] or \
               any(keyword in elem.get('description', '').lower() for keyword in ['checkbox', 'radio', 'option', 'select']):
                
                selection_analysis['total_selectable'] += 1
                
                selection_info = {
                    'ref': elem['ref'],
                    'description': elem.get('description', ''),
                    'role': elem.get('role', ''),
                    'is_selected': False,
                    'confidence': 0.5,
                    'visual_cues': []
                }
                
                # Visual selection detection
                if elem['ref'] in visual_regions:
                    region_data = visual_regions[elem['ref']]
                    is_selected = self.base_analyzer.is_visually_selected(region_data)
                    
                    selection_info['is_selected'] = is_selected
                    selection_info['confidence'] = 0.7 if is_selected else 0.6
                    
                    if is_selected:
                        selection_info['visual_cues'].append('color_highlighting')
                
                if selection_info['is_selected']:
                    selection_analysis['selected_count'] += 1
                else:
                    selection_analysis['unselected_count'] += 1
                
                selection_analysis['selections'].append(selection_info)
        
        return selection_analysis
    
    async def _analyze_page_layout(self, screenshot_data: Dict[str, Any], 
                                 parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze overall page layout and structure."""
        layout_analysis = {
            'page_structure': {},
            'content_regions': {},
            'navigation_elements': 0,
            'main_content_area': None
        }
        
        # Basic page structure analysis
        interactive_elements = parsed_data.get('interactive_elements', [])
        
        # Classify elements by position (rough estimation)
        top_elements = []
        middle_elements = []
        bottom_elements = []
        
        height = screenshot_data['height']
        for elem in interactive_elements:
            bounds = elem.get('bounds')
            if bounds and len(bounds) >= 2:
                y_pos = bounds[1]  # Y coordinate
                
                if y_pos < height * 0.3:  # Top 30%
                    top_elements.append(elem)
                elif y_pos > height * 0.7:  # Bottom 30%
                    bottom_elements.append(elem)
                else:
                    middle_elements.append(elem)
        
        layout_analysis['page_structure'] = {
            'top_elements': len(top_elements),
            'middle_elements': len(middle_elements),
            'bottom_elements': len(bottom_elements)
        }
        
        # Look for navigation elements
        nav_keywords = ['nav', 'menu', 'header', 'logo', 'home', 'back']
        for elem in interactive_elements:
            desc = elem.get('description', '').lower()
            if any(keyword in desc for keyword in nav_keywords):
                layout_analysis['navigation_elements'] += 1
        
        return layout_analysis
    
    def _analyze_ai_reasoning(self, ai_decision: Dict[str, Any], 
                            analysis_results: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze AI decision making in context of visual analysis."""
        reasoning_analysis = {
            'decision_summary': {
                'action': ai_decision.get('action'),
                'element_ref': ai_decision.get('element_ref'),
                'confidence': ai_decision.get('confidence', 0),
                'reason': ai_decision.get('reason', '')
            },
            'visual_alignment': {},
            'decision_quality': {},
            'recommendations': []
        }
        
        # Check alignment with visual analysis
        if ai_decision.get('action') == 'click' and ai_decision.get('element_ref'):
            element_ref = ai_decision['element_ref']
            
            # Check button state alignment
            button_states = analysis_results.get('button_states', {})
            continue_buttons = button_states.get('continue_buttons', [])
            
            target_button = None
            for button in continue_buttons:
                if button['ref'] == element_ref:
                    target_button = button
                    break
            
            if target_button:
                reasoning_analysis['visual_alignment']['button_state'] = {
                    'target_is_active': target_button['is_active'],
                    'confidence': target_button['confidence'],
                    'visual_indicators': target_button['visual_indicators']
                }
                
                # Quality assessment
                if target_button['is_active'] and target_button['confidence'] > 0.6:
                    reasoning_analysis['decision_quality']['button_choice'] = 'good'
                elif not target_button['is_active']:
                    reasoning_analysis['decision_quality']['button_choice'] = 'poor'
                    reasoning_analysis['recommendations'].append('Consider selecting active button instead')
                else:
                    reasoning_analysis['decision_quality']['button_choice'] = 'uncertain'
        
        return reasoning_analysis
    
    def _generate_step_recommendations(self, step_analysis: Dict[str, Any]) -> List[str]:
        """Generate actionable recommendations based on step analysis."""
        recommendations = []
        
        analysis_results = step_analysis.get('analysis_results', {})
        visual_insights = step_analysis.get('visual_insights', {})
        
        # Button state recommendations
        button_states = analysis_results.get('button_states', {})
        if button_states.get('inactive_buttons', 0) > button_states.get('active_buttons', 0):
            recommendations.append("Most buttons appear inactive - consider making selections first")
        
        # Selection recommendations
        selection_tracking = analysis_results.get('selection_tracking', {})
        if selection_tracking.get('unselected_count', 0) > 0 and selection_tracking.get('selected_count', 0) == 0:
            recommendations.append("No selections detected - consider selecting answer options")
        
        # Visual change recommendations
        if visual_insights.get('significant_changes', 0) == 0 and step_analysis.get('interaction_count', 0) > 0:
            recommendations.append("No visual changes detected - check if action was successful")
        
        # Element detection recommendations
        if visual_insights.get('element_count', 0) < 3:
            recommendations.append("Few interactive elements detected - page may still be loading")
        
        return recommendations
    
    def _assess_clickability(self, region_data: Dict[str, Any], element: Dict[str, Any]) -> bool:
        """Assess if an element appears visually clickable."""
        # Basic heuristics for clickability
        dominant_color = region_data['dominant_color']
        has_text = region_data['has_text']
        
        # Buttons typically have certain visual characteristics
        if element.get('role') == 'button':
            return True
        
        # Elements with moderate colors and text are often clickable
        r, g, b = dominant_color
        if has_text and (50 < r < 200 and 50 < g < 200 and 50 < b < 200):
            return True
        
        return False
    
    def _track_visual_changes(self, change_analysis: Dict[str, Any], interaction_count: int):
        """Track visual changes over time for pattern analysis."""
        change_entry = {
            'interaction_count': interaction_count,
            'timestamp': datetime.now().isoformat(),
            'changes': change_analysis
        }
        
        self.visual_changes_timeline.append(change_entry)
        
        # Keep only last 10 change entries
        if len(self.visual_changes_timeline) > 10:
            self.visual_changes_timeline = self.visual_changes_timeline[-10:]
    
    async def _log_step_analysis(self, step_analysis: Dict[str, Any]):
        """Log comprehensive step analysis to file."""
        log_file = self.log_dir / f"step_analysis_{step_analysis['interaction_count']:03d}.json"
        
        try:
            with open(log_file, 'w') as f:
                json.dump(step_analysis, f, indent=2, default=str)
            
            # Also log summary to main logger
            self._log_step_summary(step_analysis)
            
        except Exception as e:
            self.logger.error(f"Failed to log step analysis: {e}")
    
    def _log_step_summary(self, step_analysis: Dict[str, Any]):
        """Log a human-readable summary of the step analysis."""
        interaction_count = step_analysis['interaction_count']
        visual_insights = step_analysis.get('visual_insights', {})
        recommendations = step_analysis.get('recommendations', [])
        
        self.logger.info(f"📋 STEP {interaction_count} ANALYSIS SUMMARY:")
        self.logger.info(f"   📊 Elements: {visual_insights.get('element_count', 0)}")
        self.logger.info(f"   🔘 Active Buttons: {visual_insights.get('active_buttons', 0)}")
        self.logger.info(f"   ✅ Selected Elements: {visual_insights.get('selected_elements', 0)}")
        self.logger.info(f"   🔄 Visual Changes: {visual_insights.get('significant_changes', 0)}")
        self.logger.info(f"   ⏱️ Analysis Duration: {step_analysis.get('analysis_duration_ms', 0)}ms")
        
        if recommendations:
            self.logger.info(f"   💡 Recommendations:")
            for i, rec in enumerate(recommendations, 1):
                self.logger.info(f"      {i}. {rec}")
        
        self.logger.info(f"   📁 Detailed log: step_analysis_{interaction_count:03d}.json")
    
    async def _save_annotated_screenshot(self, screenshot_data: Dict[str, Any], 
                                       step_analysis: Dict[str, Any], 
                                       interaction_count: int):
        """Save screenshot with visual annotations for debugging."""
        try:
            # Create annotated version of screenshot
            image = screenshot_data['pil_image'].copy()
            draw = ImageDraw.Draw(image)
            
            # Try to load a font, fall back to default if not available
            try:
                font = ImageFont.truetype("Arial.ttf", 12)
            except:
                font = ImageFont.load_default()
            
            # Annotate with analysis results
            y_offset = 10
            analysis_summary = [
                f"Interaction {interaction_count}",
                f"Elements: {step_analysis.get('visual_insights', {}).get('element_count', 0)}",
                f"Active Buttons: {step_analysis.get('visual_insights', {}).get('active_buttons', 0)}",
                f"Selected: {step_analysis.get('visual_insights', {}).get('selected_elements', 0)}"
            ]
            
            for line in analysis_summary:
                draw.text((10, y_offset), line, fill=(255, 0, 0), font=font)
                y_offset += 20
            
            # Save annotated screenshot
            debug_path = self.log_dir / f"annotated_step_{interaction_count:03d}.png"
            image.save(debug_path)
            
            self.logger.debug(f"Saved annotated screenshot: {debug_path}")
            
        except Exception as e:
            self.logger.warning(f"Failed to save annotated screenshot: {e}")
    
    def get_step_history_summary(self) -> Dict[str, Any]:
        """Get summary of all analyzed steps."""
        if not self.step_history:
            return {"message": "No steps analyzed yet"}
        
        summary = {
            'total_steps': len(self.step_history),
            'analysis_levels_used': [self.current_level],
            'average_duration_ms': sum(step.get('analysis_duration_ms', 0) for step in self.step_history) / len(self.step_history),
            'total_recommendations': sum(len(step.get('recommendations', [])) for step in self.step_history),
            'step_progression': []
        }
        
        for step in self.step_history:
            step_summary = {
                'interaction': step['interaction_count'],
                'elements': step.get('visual_insights', {}).get('element_count', 0),
                'active_buttons': step.get('visual_insights', {}).get('active_buttons', 0),
                'recommendations_count': len(step.get('recommendations', []))
            }
            summary['step_progression'].append(step_summary)
        
        return summary
    
    def set_analysis_level(self, level: str):
        """Set the level of analysis detail."""
        if level in self.analysis_levels:
            self.current_level = level
            self.logger.info(f"Analysis level set to: {level}")
        else:
            self.logger.warning(f"Invalid analysis level: {level}. Available: {list(self.analysis_levels.keys())}")
    
    async def _check_auto_report_generation(self, interaction_count: int):
        """Check if we should automatically generate a comprehensive report."""
        if (interaction_count - self.last_report_interaction) >= self.auto_report_interval:
            try:
                self.logger.info(f"🔄 Auto-generating comprehensive report at interaction {interaction_count}")
                
                # Generate comprehensive report
                report = await self._generate_auto_report()
                
                # Generate HTML dashboard
                dashboard_path = self.reporter.generate_html_dashboard(report)
                
                # Generate interactive step-by-step dashboard
                if self.auto_dashboard_enabled:
                    interactive_dashboard_path = await self._generate_interactive_dashboard()
                    self.logger.info(f"🌐 Interactive dashboard available at: {interactive_dashboard_path}")
                
                self.last_report_interaction = interaction_count
                
                self.logger.info(f"📊 Auto-report generated: {len(report.get('summary_metrics', {}))} metrics analyzed")
                self.logger.info(f"🌐 Dashboard available at: {dashboard_path}")
                
                # Log key insights from the report
                await self._log_report_insights(report)
                
            except Exception as e:
                self.logger.error(f"Failed to generate auto-report: {e}")
    
    async def _generate_auto_report(self) -> Dict[str, Any]:
        """Generate a comprehensive report asynchronously."""
        # Run the report generation in a separate thread to avoid blocking
        import asyncio
        loop = asyncio.get_event_loop()
        
        # Use run_in_executor for CPU-intensive report generation
        def generate_report():
            return self.reporter.generate_comprehensive_report()
        
        report = await loop.run_in_executor(None, generate_report)
        return report
    
    async def _log_report_insights(self, report: Dict[str, Any]):
        """Log key insights from the generated report."""
        try:
            summary_metrics = report.get('summary_metrics', {})
            recommendations_analysis = report.get('recommendations_analysis', {})
            performance_metrics = report.get('performance_metrics', {})
            
            # Log summary insights
            self.logger.info("📈 AUTO-REPORT INSIGHTS:")
            self.logger.info(f"   📊 Total interactions analyzed: {summary_metrics.get('total_interactions', 0)}")
            self.logger.info(f"   🎯 Avg elements per interaction: {summary_metrics.get('avg_elements_per_interaction', 0):.1f}")
            self.logger.info(f"   🔘 Active button detection rate: {summary_metrics.get('active_button_rate', 0):.1%}")
            self.logger.info(f"   ⏱️ Avg analysis duration: {summary_metrics.get('avg_analysis_duration_ms', 0):.0f}ms")
            
            # Log performance insights
            perf_insights = performance_metrics.get('performance_insights', {})
            if perf_insights:
                self.logger.info(f"   🚀 Fast interactions (<1s): {perf_insights.get('fast_interactions', 0)}")
                self.logger.info(f"   🐌 Slow interactions (>5s): {perf_insights.get('slow_interactions', 0)}")
            
            # Log top recommendations
            common_recommendations = recommendations_analysis.get('most_common_recommendations', [])
            if common_recommendations:
                self.logger.info(f"   💡 Top recommendation: {common_recommendations[0][0]} ({common_recommendations[0][1]} times)")
            
            # Log any concerning trends
            await self._check_concerning_trends(report)
            
        except Exception as e:
            self.logger.warning(f"Failed to log report insights: {e}")
    
    async def _check_concerning_trends(self, report: Dict[str, Any]):
        """Check for concerning trends in the analysis data."""
        try:
            progress_tracking = report.get('progress_tracking', {})
            trends = progress_tracking.get('trends', {})
            
            concerning_trends = []
            
            # Check for decreasing performance
            if 'analysis_duration_ms' in trends:
                duration_trend = trends['analysis_duration_ms']
                if duration_trend.get('trend') == 'increasing' and duration_trend.get('change_percentage', 0) > 50:
                    concerning_trends.append(f"Analysis duration increasing by {duration_trend.get('change_percentage', 0):.1f}%")
            
            # Check for decreasing element detection
            if 'elements_detected' in trends:
                elements_trend = trends['elements_detected']
                if elements_trend.get('trend') == 'decreasing' and elements_trend.get('change_percentage', 0) < -30:
                    concerning_trends.append(f"Element detection decreasing by {abs(elements_trend.get('change_percentage', 0)):.1f}%")
            
            # Check for low active button rates
            summary_metrics = report.get('summary_metrics', {})
            if summary_metrics.get('active_button_rate', 1) < 0.3:  # Less than 30% active buttons
                concerning_trends.append(f"Low active button rate: {summary_metrics.get('active_button_rate', 0):.1%}")
            
            # Log concerning trends
            if concerning_trends:
                self.logger.warning("⚠️ CONCERNING TRENDS DETECTED:")
                for trend in concerning_trends:
                    self.logger.warning(f"   • {trend}")
            else:
                self.logger.info("✅ No concerning trends detected in analysis")
        
        except Exception as e:
            self.logger.warning(f"Failed to check concerning trends: {e}")
    
    def get_current_analysis_summary(self) -> Dict[str, Any]:
        """Get a summary of current analysis state."""
        if not self.step_history:
            return {"message": "No analysis data available"}
        
        latest_insights = self.reporter.get_latest_insights()
        
        return {
            'current_analysis_level': self.current_level,
            'steps_analyzed': len(self.step_history),
            'auto_report_interval': self.auto_report_interval,
            'interactions_since_last_report': len(self.step_history) - self.last_report_interaction if self.last_report_interaction else len(self.step_history),
            'latest_insights': latest_insights
        }
    
    def set_auto_report_interval(self, interval: int):
        """Set the automatic report generation interval."""
        if interval > 0:
            self.auto_report_interval = interval
            self.logger.info(f"Auto-report interval set to {interval} interactions")
        else:
            self.logger.warning("Auto-report interval must be greater than 0")
    
    async def generate_manual_report(self) -> str:
        """Manually generate a comprehensive report and dashboard."""
        try:
            self.logger.info("🔄 Generating manual comprehensive report...")
            
            # Generate comprehensive report
            report = await self._generate_auto_report()
            
            # Generate HTML dashboard
            dashboard_path = self.reporter.generate_html_dashboard(report)
            
            # Log insights
            await self._log_report_insights(report)
            
            self.logger.info(f"📊 Manual report generated successfully")
            self.logger.info(f"🌐 Dashboard available at: {dashboard_path}")
            
            return dashboard_path
            
        except Exception as e:
            self.logger.error(f"Failed to generate manual report: {e}")
            raise 
    
    async def _generate_interactive_dashboard(self) -> str:
        """Generate an interactive step-by-step analysis dashboard."""
        try:
            # Run dashboard generation in executor to avoid blocking
            import asyncio
            loop = asyncio.get_event_loop()
            
            def create_dashboard():
                return self.dashboard.create_interactive_dashboard()
            
            dashboard_path = await loop.run_in_executor(None, create_dashboard)
            return dashboard_path
            
        except Exception as e:
            self.logger.error(f"Failed to generate interactive dashboard: {e}")
            raise
    
    def generate_live_dashboard(self, port: int = 8080) -> str:
        """
        Generate a live dashboard that serves on a local port.
        
        Args:
            port: Port to serve the dashboard on
            
        Returns:
            URL to access the live dashboard
        """
        try:
            return self.dashboard.create_live_dashboard(port)
        except Exception as e:
            self.logger.error(f"Failed to create live dashboard: {e}")
            # Fall back to static dashboard
            return self.dashboard.create_interactive_dashboard()
    
    def set_dashboard_enabled(self, enabled: bool):
        """Enable or disable automatic dashboard generation."""
        self.auto_dashboard_enabled = enabled
        self.logger.info(f"Automatic dashboard generation {'enabled' if enabled else 'disabled'}")
    
    def get_dashboard_summary(self) -> Dict[str, Any]:
        """Get summary information about available dashboards."""
        try:
            # Check for existing dashboard files
            dashboard_files = list(self.dashboard.dashboard_directory.glob("*.html"))
            
            return {
                'dashboard_directory': str(self.dashboard.dashboard_directory),
                'available_dashboards': len(dashboard_files),
                'latest_dashboard': max(dashboard_files, key=lambda f: f.stat().st_mtime).name if dashboard_files else None,
                'auto_dashboard_enabled': self.auto_dashboard_enabled,
                'auto_report_interval': self.auto_report_interval
            }
        except Exception as e:
            self.logger.warning(f"Failed to get dashboard summary: {e}")
            return {'error': str(e)}


class ScreenshotAnalyzer:
    """Analyzes screenshots to provide visual validation and additional context."""
    
    def __init__(self):
        self.last_screenshot = None
        self.last_analysis = None
        self.logger = logging.getLogger(__name__)
        
    async def capture_and_encode(self, mcp_client, temp_dir: str = "/tmp") -> Dict[str, Any]:
        """Capture screenshot and encode for AI analysis."""
        timestamp = int(time.time())
        screenshot_path = f"{temp_dir}/quiz_screenshot_{timestamp}.png"
        
        try:
            # Take screenshot using existing MCP client
            await mcp_client.take_screenshot(screenshot_path)
            
            # Read and encode image
            with open(screenshot_path, 'rb') as f:
                image_data = f.read()
                
            # Also keep PIL image for analysis
            pil_image = Image.open(io.BytesIO(image_data))
            
            return {
                'base64': base64.b64encode(image_data).decode('utf-8'),
                'pil_image': pil_image,
                'width': pil_image.width,
                'height': pil_image.height,
                'path': screenshot_path,
                'timestamp': timestamp
            }
            
        except Exception as e:
            self.logger.error(f"Failed to capture and encode screenshot: {e}")
            raise
    
    def extract_visual_regions(self, screenshot_data: Dict, 
                            interactive_elements: List[Dict]) -> Dict[str, Any]:
        """Extract visual regions corresponding to interactive elements."""
        regions = {}
        pil_image = screenshot_data['pil_image']
        
        for elem in interactive_elements:
            # Check if element has bounds information
            bounds = elem.get('bounds')
            if bounds and len(bounds) >= 4:
                try:
                    x, y, w, h = bounds[:4]
                    # Ensure bounds are within image dimensions
                    x = max(0, min(x, pil_image.width))
                    y = max(0, min(y, pil_image.height))
                    w = max(1, min(w, pil_image.width - x))
                    h = max(1, min(h, pil_image.height - y))
                    
                    region = pil_image.crop((x, y, x + w, y + h))
                    regions[elem['ref']] = {
                        'image': region,
                        'visual_hash': self._compute_visual_hash(region),
                        'dominant_color': self._get_dominant_color(region),
                        'has_text': self._detect_text_presence(region),
                        'bounds': (x, y, w, h)
                    }
                except Exception as e:
                    self.logger.warning(f"Failed to extract region for element {elem['ref']}: {e}")
        
        return regions
    
    def _compute_visual_hash(self, image: Image.Image) -> str:
        """Compute a hash of the visual content for comparison."""
        try:
            # Convert to grayscale and resize for consistent hashing
            gray_image = image.convert('L').resize((8, 8), Image.Resampling.LANCZOS)
            pixels = list(gray_image.getdata())
            avg = sum(pixels) / len(pixels)
            
            # Create binary hash
            hash_bits = []
            for pixel in pixels:
                hash_bits.append('1' if pixel > avg else '0')
            
            return ''.join(hash_bits)
        except Exception:
            return ""
    
    def _get_dominant_color(self, image: Image.Image) -> Tuple[int, int, int]:
        """Get the dominant color of an image region."""
        try:
            # Convert to RGB if not already
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # Get average color
            stat = ImageStat.Stat(image)
            r, g, b = stat.mean[:3]  # Ensure we only get RGB values
            return (int(r), int(g), int(b))
        except Exception:
            return (128, 128, 128)  # Default gray
    
    def _detect_text_presence(self, image: Image.Image) -> bool:
        """Detect if there's likely text in the image region."""
        try:
            # Simple heuristic: check for contrast variations
            gray = image.convert('L')
            width, height = gray.size
            
            if width < 10 or height < 10:
                return False
            
            # Sample pixels to check for contrast
            pixels = list(gray.getdata())
            if not pixels:
                return False
                
            # Calculate simple variance as text indicator
            avg = sum(pixels) / len(pixels)
            variance = sum((p - avg) ** 2 for p in pixels) / len(pixels)
            
            # Text areas typically have higher variance
            return variance > 100
            
        except Exception:
            return False
    
    def analyze_button_visual_state(self, region_data: Dict, button_element: Dict) -> Dict[str, Any]:
        """Analyze visual state of a button."""
        
        state = {
            'visually_active': True,
            'confidence': 0.0,
            'indicators': []
        }
        
        try:
            # Get dominant color for analysis
            dominant_color = region_data['dominant_color']
            
            # Check for disabled colors (light gray)
            if self._is_disabled_color(dominant_color):
                state['visually_active'] = False
                state['indicators'].append('disabled_color_scheme')
                state['confidence'] = 0.7
            
            # Check for very light colors (faded appearance)
            r, g, b = dominant_color
            if r > 220 and g > 220 and b > 220:
                state['visually_active'] = False
                state['indicators'].append('high_luminance_faded')
                state['confidence'] = max(state['confidence'], 0.6)
            
            # If no disabled indicators found, assume active
            if not state['indicators']:
                state['visually_active'] = True
                state['confidence'] = 0.5
        
        except Exception as e:
            self.logger.warning(f"Error analyzing button visual state: {e}")
            state['confidence'] = 0.0
        
        return state
    
    def _is_disabled_color(self, color: Tuple[int, int, int]) -> bool:
        """Check if color indicates disabled state."""
        r, g, b = color
        
        # Check for light gray colors commonly used for disabled elements
        if 180 <= r <= 220 and 180 <= g <= 220 and 180 <= b <= 220:
            return True
        
        # Check for very light colors (washed out)
        if r > 240 and g > 240 and b > 240:
            return True
        
        return False
    
    def is_visually_selected(self, region_data: Dict) -> bool:
        """Detect if an element appears visually selected."""
        try:
            dominant_color = region_data['dominant_color']
            r, g, b = dominant_color
            
            # Check for blue highlighting (common selection indicator)
            if b > r + 50 and b > g + 50 and b > 100:
                return True
            
            # Check for green highlighting
            if g > r + 50 and g > b + 50 and g > 100:
                return True
            
            # Check for high saturation colors that might indicate selection
            max_component = max(r, g, b)
            min_component = min(r, g, b)
            if max_component - min_component > 80:  # High saturation
                return True
            
            return False
            
        except Exception:
            return False
    
    def detect_visual_changes(self, previous_screenshot: Dict, current_screenshot: Dict) -> Dict[str, Any]:
        """Detect visual changes between screenshots."""
        changes = {
            'elements_changed': 0,
            'significant_changes': [],
            'change_regions': []
        }
        
        try:
            if not previous_screenshot or not current_screenshot:
                return changes
            
            prev_img = previous_screenshot['pil_image']
            curr_img = current_screenshot['pil_image']
            
            # Simple comparison using image histograms
            prev_hist = prev_img.histogram()
            curr_hist = curr_img.histogram()
            
            # Calculate histogram difference
            diff_sum = sum(abs(a - b) for a, b in zip(prev_hist, curr_hist))
            total_pixels = prev_img.width * prev_img.height
            
            # Normalize difference
            if total_pixels > 0:
                normalized_diff = diff_sum / (total_pixels * 255)
                
                if normalized_diff > 0.05:  # 5% change threshold
                    changes['elements_changed'] = 1
                    changes['significant_changes'].append(f"Visual difference: {normalized_diff:.2%}")
            
        except Exception as e:
            self.logger.warning(f"Error detecting visual changes: {e}")
        
        return changes


class ScreenshotCache:
    """Cache screenshots to avoid redundant captures."""
    
    def __init__(self, ttl_seconds: int = 5):
        self.cache = {}
        self.ttl = ttl_seconds
        self.logger = logging.getLogger(f"{__name__}.ScreenshotCache")
    
    async def get_or_capture(self, cache_key: str, capture_func):
        """Get from cache or capture new screenshot."""
        if cache_key in self.cache:
            cached_time, data = self.cache[cache_key]
            if time.time() - cached_time < self.ttl:
                self.logger.debug(f"Using cached screenshot for key: {cache_key}")
                return data
        
        # Capture new screenshot
        self.logger.debug(f"Capturing new screenshot for key: {cache_key}")
        data = await capture_func()
        self.cache[cache_key] = (time.time(), data)
        
        # Clean old entries
        self._cleanup_old_entries()
        
        return data
    
    def _cleanup_old_entries(self):
        """Remove expired entries from cache."""
        current_time = time.time()
        expired_keys = []
        
        for key, (cached_time, _) in self.cache.items():
            if current_time - cached_time > self.ttl:
                expired_keys.append(key)
        
        for key in expired_keys:
            del self.cache[key]
    
    def clear(self):
        """Clear all cached screenshots."""
        self.cache.clear() 