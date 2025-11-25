"""
Screenshot Analysis Reporter

This module provides comprehensive reporting capabilities for screenshot analysis data.
It generates visual insights, element detection summaries, progress tracking reports,
and analysis dashboards for debugging and optimization.
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import statistics
from dataclasses import dataclass, asdict


@dataclass
class AnalysisMetrics:
    """Metrics for screenshot analysis performance."""
    total_interactions: int
    avg_analysis_duration_ms: float
    total_elements_detected: int
    avg_elements_per_interaction: float
    total_recommendations: int
    avg_recommendations_per_interaction: float
    active_button_rate: float
    selection_detection_rate: float
    visual_change_rate: float
    

@dataclass
class ElementTypeStats:
    """Statistics for different element types."""
    element_type: str
    count: int
    percentage: float
    avg_confidence: float
    common_descriptions: List[str]


@dataclass
class ProgressMetrics:
    """Progress tracking metrics over time."""
    interaction_number: int
    elements_detected: int
    active_buttons: int
    selected_elements: int
    recommendations_count: int
    analysis_duration_ms: int
    significant_changes: int


class ScreenshotAnalysisReporter:
    """Comprehensive reporter for screenshot analysis data."""
    
    def __init__(self, log_directory: str, report_directory: str = None):
        """
        Initialize the analysis reporter.
        
        Args:
            log_directory: Directory containing step analysis logs
            report_directory: Directory to save reports (defaults to log_directory/reports)
        """
        self.log_directory = Path(log_directory)
        self.report_directory = Path(report_directory) if report_directory else self.log_directory / "reports"
        self.report_directory.mkdir(exist_ok=True)
        self.logger = logging.getLogger(__name__)
        
        # Cache for loaded analysis data
        self._analysis_cache: List[Dict[str, Any]] = []
        self._cache_timestamp: Optional[datetime] = None
        
    def load_analysis_data(self, force_reload: bool = False) -> List[Dict[str, Any]]:
        """
        Load all step analysis data from log files.
        
        Args:
            force_reload: Force reload even if cache is recent
            
        Returns:
            List of analysis data dictionaries
        """
        # Check if cache is still valid (within last 5 minutes)
        if (not force_reload and 
            self._cache_timestamp and 
            datetime.now() - self._cache_timestamp < timedelta(minutes=5)):
            return self._analysis_cache
        
        analysis_data = []
        
        # Find all step analysis JSON files
        pattern = "step_analysis_*.json"
        log_files = list(self.log_directory.glob(pattern))
        
        self.logger.info(f"Loading {len(log_files)} step analysis files from {self.log_directory}")
        
        for log_file in sorted(log_files):
            try:
                with open(log_file, 'r') as f:
                    data = json.load(f)
                    analysis_data.append(data)
            except Exception as e:
                self.logger.warning(f"Failed to load {log_file}: {e}")
        
        # Update cache
        self._analysis_cache = analysis_data
        self._cache_timestamp = datetime.now()
        
        self.logger.info(f"Loaded {len(analysis_data)} step analysis records")
        return analysis_data
    
    def generate_comprehensive_report(self) -> Dict[str, Any]:
        """
        Generate a comprehensive analysis report.
        
        Returns:
            Complete report with all metrics and insights
        """
        analysis_data = self.load_analysis_data()
        
        if not analysis_data:
            return {
                "error": "No analysis data available",
                "timestamp": datetime.now().isoformat()
            }
        
        report = {
            "metadata": {
                "generated_at": datetime.now().isoformat(),
                "total_interactions": len(analysis_data),
                "data_period": {
                    "start": analysis_data[0].get("timestamp") if analysis_data else None,
                    "end": analysis_data[-1].get("timestamp") if analysis_data else None
                }
            },
            "summary_metrics": self._calculate_summary_metrics(analysis_data),
            "element_analysis": self._analyze_element_patterns(analysis_data),
            "progress_tracking": self._track_analysis_progress(analysis_data),
            "performance_metrics": self._calculate_performance_metrics(analysis_data),
            "recommendations_analysis": self._analyze_recommendations(analysis_data),
            "visual_insights": self._extract_visual_insights(analysis_data),
            "ai_decision_analysis": self._analyze_ai_decisions(analysis_data)
        }
        
        # Save report to file
        report_file = self.report_directory / f"comprehensive_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        
        self.logger.info(f"Comprehensive report generated: {report_file}")
        return report
    
    def _calculate_summary_metrics(self, analysis_data: List[Dict[str, Any]]) -> AnalysisMetrics:
        """Calculate overall summary metrics."""
        if not analysis_data:
            return AnalysisMetrics(0, 0, 0, 0, 0, 0, 0, 0, 0)
        
        total_interactions = len(analysis_data)
        
        # Analysis duration metrics
        durations = [item.get('analysis_duration_ms', 0) for item in analysis_data]
        avg_duration = statistics.mean(durations) if durations else 0
        
        # Element detection metrics
        element_counts = []
        active_button_counts = []
        total_recommendations = 0
        visual_changes = 0
        
        for item in analysis_data:
            visual_insights = item.get('visual_insights', {})
            element_counts.append(visual_insights.get('element_count', 0))
            active_button_counts.append(visual_insights.get('active_buttons', 0))
            visual_changes += visual_insights.get('significant_changes', 0)
            total_recommendations += len(item.get('recommendations', []))
        
        total_elements = sum(element_counts)
        avg_elements = statistics.mean(element_counts) if element_counts else 0
        avg_recommendations = total_recommendations / total_interactions if total_interactions > 0 else 0
        
        # Calculate rates
        active_button_rate = statistics.mean([1 if count > 0 else 0 for count in active_button_counts])
        visual_change_rate = visual_changes / total_interactions if total_interactions > 0 else 0
        
        # Selection detection rate (from selection tracking)
        selection_rates = []
        for item in analysis_data:
            selection_tracking = item.get('analysis_results', {}).get('selection_tracking', {})
            if selection_tracking.get('total_selectable', 0) > 0:
                rate = selection_tracking.get('selected_count', 0) / selection_tracking['total_selectable']
                selection_rates.append(rate)
        
        selection_detection_rate = statistics.mean(selection_rates) if selection_rates else 0
        
        return AnalysisMetrics(
            total_interactions=total_interactions,
            avg_analysis_duration_ms=avg_duration,
            total_elements_detected=total_elements,
            avg_elements_per_interaction=avg_elements,
            total_recommendations=total_recommendations,
            avg_recommendations_per_interaction=avg_recommendations,
            active_button_rate=active_button_rate,
            selection_detection_rate=selection_detection_rate,
            visual_change_rate=visual_change_rate
        )
    
    def _analyze_element_patterns(self, analysis_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze patterns in element detection and classification."""
        element_types = {}
        element_descriptions = []
        visual_classifications = {}
        
        for item in analysis_data:
            element_detection = item.get('analysis_results', {}).get('element_detection', {})
            
            # Analyze element types
            detected_elements = element_detection.get('detected_elements', [])
            for element in detected_elements:
                role = element.get('role', 'unknown')
                desc = element.get('description', '')
                
                if role not in element_types:
                    element_types[role] = {
                        'count': 0,
                        'descriptions': [],
                        'visual_analyses': []
                    }
                
                element_types[role]['count'] += 1
                if desc and len(desc) < 100:  # Avoid very long descriptions
                    element_types[role]['descriptions'].append(desc)
                
                # Visual analysis data
                visual_analysis = element.get('visual_analysis')
                if visual_analysis:
                    element_types[role]['visual_analyses'].append(visual_analysis)
        
        # Process element type statistics
        total_elements = sum(data['count'] for data in element_types.values())
        element_stats = []
        
        for element_type, data in element_types.items():
            count = data['count']
            percentage = (count / total_elements * 100) if total_elements > 0 else 0
            
            # Calculate average confidence from visual analyses
            visual_analyses = data['visual_analyses']
            clickability_scores = [va.get('likely_clickable', False) for va in visual_analyses if va]
            avg_confidence = statistics.mean([1 if c else 0 for c in clickability_scores]) if clickability_scores else 0
            
            # Get most common descriptions
            descriptions = data['descriptions']
            common_descriptions = list(set(descriptions))[:5]  # Top 5 unique descriptions
            
            element_stats.append(ElementTypeStats(
                element_type=element_type,
                count=count,
                percentage=percentage,
                avg_confidence=avg_confidence,
                common_descriptions=common_descriptions
            ))
        
        # Sort by count
        element_stats.sort(key=lambda x: x.count, reverse=True)
        
        return {
            'total_unique_element_types': len(element_types),
            'element_type_distribution': [asdict(stat) for stat in element_stats],
            'most_common_element_type': element_stats[0].element_type if element_stats else None,
            'visual_classification_insights': self._analyze_visual_classifications(analysis_data)
        }
    
    def _analyze_visual_classifications(self, analysis_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze visual classification patterns."""
        color_patterns = {}
        text_detection_rate = 0
        clickability_insights = {}
        
        total_visual_analyses = 0
        
        for item in analysis_data:
            element_detection = item.get('analysis_results', {}).get('element_detection', {})
            detected_elements = element_detection.get('detected_elements', [])
            
            for element in detected_elements:
                visual_analysis = element.get('visual_analysis')
                if not visual_analysis:
                    continue
                
                total_visual_analyses += 1
                
                # Color analysis
                dominant_color = visual_analysis.get('dominant_color')
                if dominant_color:
                    color_key = f"rgb({dominant_color[0]}, {dominant_color[1]}, {dominant_color[2]})"
                    color_patterns[color_key] = color_patterns.get(color_key, 0) + 1
                
                # Text detection
                if visual_analysis.get('has_text'):
                    text_detection_rate += 1
                
                # Clickability analysis
                role = element.get('role', 'unknown')
                is_clickable = visual_analysis.get('likely_clickable', False)
                
                if role not in clickability_insights:
                    clickability_insights[role] = {'total': 0, 'clickable': 0}
                
                clickability_insights[role]['total'] += 1
                if is_clickable:
                    clickability_insights[role]['clickable'] += 1
        
        # Calculate text detection rate
        text_detection_rate = text_detection_rate / total_visual_analyses if total_visual_analyses > 0 else 0
        
        # Process clickability insights
        for role_data in clickability_insights.values():
            role_data['clickability_rate'] = role_data['clickable'] / role_data['total']
        
        return {
            'text_detection_rate': text_detection_rate,
            'total_visual_analyses': total_visual_analyses,
            'most_common_colors': sorted(color_patterns.items(), key=lambda x: x[1], reverse=True)[:10],
            'clickability_by_role': clickability_insights
        }
    
    def _track_analysis_progress(self, analysis_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Track analysis progress over time."""
        progress_data = []
        
        for item in analysis_data:
            interaction_num = item.get('interaction_count', 0)
            visual_insights = item.get('visual_insights', {})
            
            progress_metrics = ProgressMetrics(
                interaction_number=interaction_num,
                elements_detected=visual_insights.get('element_count', 0),
                active_buttons=visual_insights.get('active_buttons', 0),
                selected_elements=visual_insights.get('selected_elements', 0),
                recommendations_count=len(item.get('recommendations', [])),
                analysis_duration_ms=item.get('analysis_duration_ms', 0),
                significant_changes=visual_insights.get('significant_changes', 0)
            )
            
            progress_data.append(asdict(progress_metrics))
        
        # Calculate trends
        if len(progress_data) >= 2:
            trends = self._calculate_trends(progress_data)
        else:
            trends = {}
        
        return {
            'progress_timeline': progress_data,
            'trends': trends,
            'total_interactions_tracked': len(progress_data)
        }
    
    def _calculate_trends(self, progress_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate trends in progress metrics."""
        if len(progress_data) < 2:
            return {}
        
        # Calculate simple trends (increasing/decreasing/stable)
        metrics = ['elements_detected', 'active_buttons', 'selected_elements', 'analysis_duration_ms']
        trends = {}
        
        for metric in metrics:
            values = [item[metric] for item in progress_data]
            
            if len(values) >= 3:
                # Calculate trend using simple linear approximation
                first_half = statistics.mean(values[:len(values)//2])
                second_half = statistics.mean(values[len(values)//2:])
                
                if second_half > first_half * 1.1:
                    trend = 'increasing'
                elif second_half < first_half * 0.9:
                    trend = 'decreasing'
                else:
                    trend = 'stable'
                
                trends[metric] = {
                    'trend': trend,
                    'first_half_avg': first_half,
                    'second_half_avg': second_half,
                    'change_percentage': ((second_half - first_half) / first_half * 100) if first_half > 0 else 0
                }
        
        return trends
    
    def _calculate_performance_metrics(self, analysis_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate performance-related metrics."""
        durations = [item.get('analysis_duration_ms', 0) for item in analysis_data]
        
        if not durations:
            return {}
        
        return {
            'analysis_duration': {
                'min_ms': min(durations),
                'max_ms': max(durations),
                'avg_ms': statistics.mean(durations),
                'median_ms': statistics.median(durations),
                'std_dev_ms': statistics.stdev(durations) if len(durations) > 1 else 0
            },
            'performance_insights': {
                'fast_interactions': len([d for d in durations if d < 1000]),  # Under 1 second
                'slow_interactions': len([d for d in durations if d > 5000]),   # Over 5 seconds
                'total_analysis_time_ms': sum(durations)
            }
        }
    
    def _analyze_recommendations(self, analysis_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze recommendation patterns and effectiveness."""
        all_recommendations = []
        recommendation_frequency = {}
        interactions_with_recommendations = 0
        
        for item in analysis_data:
            recommendations = item.get('recommendations', [])
            if recommendations:
                interactions_with_recommendations += 1
                all_recommendations.extend(recommendations)
                
                for rec in recommendations:
                    recommendation_frequency[rec] = recommendation_frequency.get(rec, 0) + 1
        
        # Most common recommendations
        common_recommendations = sorted(
            recommendation_frequency.items(), 
            key=lambda x: x[1], 
            reverse=True
        )[:10]
        
        return {
            'total_recommendations': len(all_recommendations),
            'interactions_with_recommendations': interactions_with_recommendations,
            'recommendation_rate': interactions_with_recommendations / len(analysis_data) if analysis_data else 0,
            'most_common_recommendations': common_recommendations,
            'unique_recommendation_types': len(recommendation_frequency)
        }
    
    def _extract_visual_insights(self, analysis_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract key visual insights from the analysis data."""
        button_state_analysis = {'total_active': 0, 'total_inactive': 0}
        selection_analysis = {'total_selected': 0, 'total_unselected': 0}
        layout_insights = {}
        
        for item in analysis_data:
            analysis_results = item.get('analysis_results', {})
            
            # Button state analysis
            button_states = analysis_results.get('button_states', {})
            button_state_analysis['total_active'] += button_states.get('active_buttons', 0)
            button_state_analysis['total_inactive'] += button_states.get('inactive_buttons', 0)
            
            # Selection analysis
            selection_tracking = analysis_results.get('selection_tracking', {})
            selection_analysis['total_selected'] += selection_tracking.get('selected_count', 0)
            selection_analysis['total_unselected'] += selection_tracking.get('unselected_count', 0)
            
            # Layout analysis
            layout_analysis = analysis_results.get('layout_analysis', {})
            if layout_analysis:
                page_structure = layout_analysis.get('page_structure', {})
                for position, count in page_structure.items():
                    layout_insights[position] = layout_insights.get(position, 0) + count
        
        return {
            'button_state_distribution': button_state_analysis,
            'selection_state_distribution': selection_analysis,
            'layout_element_distribution': layout_insights,
            'visual_analysis_coverage': self._calculate_visual_coverage(analysis_data)
        }
    
    def _calculate_visual_coverage(self, analysis_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculate how much visual analysis coverage we have."""
        total_interactions = len(analysis_data)
        
        interactions_with_visual = 0
        interactions_with_screenshots = 0
        interactions_with_changes = 0
        
        for item in analysis_data:
            analysis_results = item.get('analysis_results', {})
            
            if 'element_detection' in analysis_results:
                interactions_with_visual += 1
            
            if item.get('screenshot_metadata'):
                interactions_with_screenshots += 1
            
            if 'visual_changes' in analysis_results:
                interactions_with_changes += 1
        
        return {
            'visual_analysis_coverage': interactions_with_visual / total_interactions if total_interactions > 0 else 0,
            'screenshot_coverage': interactions_with_screenshots / total_interactions if total_interactions > 0 else 0,
            'change_detection_coverage': interactions_with_changes / total_interactions if total_interactions > 0 else 0
        }
    
    def _analyze_ai_decisions(self, analysis_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze AI decision patterns and quality."""
        decision_analysis = {
            'total_decisions_analyzed': 0,
            'decision_quality_distribution': {'good': 0, 'poor': 0, 'uncertain': 0},
            'visual_alignment_issues': 0,
            'ai_recommendation_frequency': {}
        }
        
        for item in analysis_data:
            ai_reasoning = item.get('ai_reasoning', {})
            if not ai_reasoning:
                continue
            
            decision_analysis['total_decisions_analyzed'] += 1
            
            # Decision quality analysis
            decision_quality = ai_reasoning.get('decision_quality', {})
            button_choice = decision_quality.get('button_choice')
            if button_choice in decision_analysis['decision_quality_distribution']:
                decision_analysis['decision_quality_distribution'][button_choice] += 1
            
            # Visual alignment analysis
            visual_alignment = ai_reasoning.get('visual_alignment', {})
            if visual_alignment.get('button_state', {}).get('target_is_active') is False:
                decision_analysis['visual_alignment_issues'] += 1
            
            # AI recommendations
            ai_recommendations = ai_reasoning.get('recommendations', [])
            for rec in ai_recommendations:
                decision_analysis['ai_recommendation_frequency'][rec] = decision_analysis['ai_recommendation_frequency'].get(rec, 0) + 1
        
        return decision_analysis
    
    def generate_html_dashboard(self, report_data: Dict[str, Any] = None) -> str:
        """
        Generate an HTML dashboard for visual report viewing.
        
        Args:
            report_data: Report data to visualize (generates new if None)
            
        Returns:
            Path to generated HTML file
        """
        if report_data is None:
            report_data = self.generate_comprehensive_report()
        
        html_content = self._create_html_dashboard(report_data)
        
        # Save HTML dashboard
        dashboard_file = self.report_directory / f"analysis_dashboard_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        with open(dashboard_file, 'w') as f:
            f.write(html_content)
        
        self.logger.info(f"HTML dashboard generated: {dashboard_file}")
        return str(dashboard_file)
    
    def _create_html_dashboard(self, report_data: Dict[str, Any]) -> str:
        """Create HTML content for the analysis dashboard."""
        summary_metrics = report_data.get('summary_metrics', {})
        progress_tracking = report_data.get('progress_tracking', {})
        element_analysis = report_data.get('element_analysis', {})
        
        html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Screenshot Analysis Dashboard</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; background-color: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        .header {{ background: #2c3e50; color: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
        .metrics-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 20px; margin-bottom: 20px; }}
        .metric-card {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .metric-value {{ font-size: 2em; font-weight: bold; color: #3498db; }}
        .metric-label {{ color: #7f8c8d; margin-top: 5px; }}
        .section {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); margin-bottom: 20px; }}
        .section h2 {{ color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
        .progress-table {{ width: 100%; border-collapse: collapse; }}
        .progress-table th, .progress-table td {{ padding: 8px; text-align: left; border-bottom: 1px solid #ddd; }}
        .progress-table th {{ background-color: #f8f9fa; }}
        .element-stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; }}
        .element-stat {{ background: #ecf0f1; padding: 15px; border-radius: 5px; }}
        .recommendations {{ background: #fff3cd; border: 1px solid #ffeaa7; padding: 15px; border-radius: 5px; }}
        .timestamp {{ color: #7f8c8d; font-size: 0.9em; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 Screenshot Analysis Dashboard</h1>
            <p class="timestamp">Generated: {report_data.get('metadata', {}).get('generated_at', 'Unknown')}</p>
            <p>Total Interactions: {summary_metrics.get('total_interactions', 0)}</p>
        </div>
        
        <div class="metrics-grid">
            <div class="metric-card">
                <div class="metric-value">{summary_metrics.get('avg_elements_per_interaction', 0):.1f}</div>
                <div class="metric-label">Avg Elements per Interaction</div>
            </div>
            <div class="metric-card">
                <div class="metric-value">{summary_metrics.get('active_button_rate', 0):.1%}</div>
                <div class="metric-label">Active Button Detection Rate</div>
            </div>
            <div class="metric-card">
                <div class="metric-value">{summary_metrics.get('avg_analysis_duration_ms', 0):.0f}ms</div>
                <div class="metric-label">Avg Analysis Duration</div>
            </div>
            <div class="metric-card">
                <div class="metric-value">{summary_metrics.get('total_recommendations', 0)}</div>
                <div class="metric-label">Total Recommendations</div>
            </div>
        </div>
        
        <div class="section">
            <h2>📈 Progress Tracking</h2>
            <table class="progress-table">
                <thead>
                    <tr>
                        <th>Interaction</th>
                        <th>Elements</th>
                        <th>Active Buttons</th>
                        <th>Selected</th>
                        <th>Recommendations</th>
                        <th>Duration (ms)</th>
                    </tr>
                </thead>
                <tbody>
"""
        
        # Add progress data
        progress_timeline = progress_tracking.get('progress_timeline', [])
        for progress in progress_timeline[-10:]:  # Show last 10 interactions
            html += f"""
                    <tr>
                        <td>{progress.get('interaction_number', 0)}</td>
                        <td>{progress.get('elements_detected', 0)}</td>
                        <td>{progress.get('active_buttons', 0)}</td>
                        <td>{progress.get('selected_elements', 0)}</td>
                        <td>{progress.get('recommendations_count', 0)}</td>
                        <td>{progress.get('analysis_duration_ms', 0)}</td>
                    </tr>
"""
        
        html += """
                </tbody>
            </table>
        </div>
        
        <div class="section">
            <h2>🎯 Element Analysis</h2>
            <div class="element-stats">
"""
        
        # Add element type distribution
        element_distribution = element_analysis.get('element_type_distribution', [])
        for elem_stat in element_distribution[:6]:  # Top 6 element types
            html += f"""
                <div class="element-stat">
                    <strong>{elem_stat.get('element_type', 'Unknown')}</strong><br>
                    Count: {elem_stat.get('count', 0)}<br>
                    Percentage: {elem_stat.get('percentage', 0):.1f}%<br>
                    Avg Confidence: {elem_stat.get('avg_confidence', 0):.2f}
                </div>
"""
        
        html += """
            </div>
        </div>
        
        <div class="section">
            <h2>💡 Recommendations Analysis</h2>
            <div class="recommendations">
"""
        
        # Add recommendations analysis
        recommendations_analysis = report_data.get('recommendations_analysis', {})
        common_recommendations = recommendations_analysis.get('most_common_recommendations', [])
        
        html += f"""
                <p><strong>Total Recommendations:</strong> {recommendations_analysis.get('total_recommendations', 0)}</p>
                <p><strong>Recommendation Rate:</strong> {recommendations_analysis.get('recommendation_rate', 0):.1%}</p>
                
                <h3>Most Common Recommendations:</h3>
                <ul>
"""
        
        for rec, count in common_recommendations[:5]:
            html += f"<li>{rec} ({count} times)</li>"
        
        html += """
                </ul>
            </div>
        </div>
        
    </div>
</body>
</html>
"""
        
        return html
    
    def get_latest_insights(self) -> Dict[str, Any]:
        """Get the most recent insights and recommendations."""
        analysis_data = self.load_analysis_data()
        
        if not analysis_data:
            return {"message": "No analysis data available"}
        
        # Get the latest analysis
        latest = analysis_data[-1]
        
        # Get trend information if we have multiple data points
        if len(analysis_data) >= 3:
            progress_data = [
                {
                    'elements_detected': item.get('visual_insights', {}).get('element_count', 0),
                    'active_buttons': item.get('visual_insights', {}).get('active_buttons', 0),
                    'analysis_duration_ms': item.get('analysis_duration_ms', 0)
                }
                for item in analysis_data[-3:]
            ]
            trends = self._calculate_trends(progress_data)
        else:
            trends = {}
        
        return {
            'latest_interaction': latest.get('interaction_count', 0),
            'latest_metrics': latest.get('visual_insights', {}),
            'latest_recommendations': latest.get('recommendations', []),
            'recent_trends': trends,
            'timestamp': latest.get('timestamp')
        } 