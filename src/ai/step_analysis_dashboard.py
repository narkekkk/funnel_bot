"""
Step-by-Step Analysis Dashboard

This module creates an interactive web dashboard that displays AI reasoning 
for each screenshot analysis step, providing detailed insights into the 
automation decision-making process.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from .screenshot_analysis_reporter import ScreenshotAnalysisReporter


class StepAnalysisDashboard:
    """Interactive dashboard for step-by-step analysis visualization."""
    
    def __init__(self, log_directory: str, dashboard_directory: str = None):
        """
        Initialize the step analysis dashboard.
        
        Args:
            log_directory: Directory containing step analysis logs
            dashboard_directory: Directory to save dashboard files (defaults to log_directory/dashboard)
        """
        self.log_directory = Path(log_directory)
        self.dashboard_directory = Path(dashboard_directory) if dashboard_directory else self.log_directory / "dashboard"
        self.dashboard_directory.mkdir(exist_ok=True)
        self.logger = logging.getLogger(__name__)
        
        # Initialize reporter for data access
        self.reporter = ScreenshotAnalysisReporter(str(self.log_directory))
        
    def create_interactive_dashboard(self) -> str:
        """
        Create a comprehensive interactive dashboard with step-by-step analysis.
        
        Returns:
            Path to the generated dashboard HTML file
        """
        # Load all analysis data
        analysis_data = self.reporter.load_analysis_data()
        
        if not analysis_data:
            self.logger.warning("No analysis data available for dashboard")
            return self._create_empty_dashboard()
        
        # Generate comprehensive report for dashboard data
        report_data = self.reporter.generate_comprehensive_report()
        
        # Create enhanced HTML dashboard
        dashboard_html = self._create_enhanced_dashboard_html(analysis_data, report_data)
        
        # Save dashboard
        dashboard_file = self.dashboard_directory / f"step_analysis_dashboard_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        with open(dashboard_file, 'w') as f:
            f.write(dashboard_html)
        
        # Create CSS and JS files
        self._create_dashboard_assets()
        
        self.logger.info(f"Interactive step analysis dashboard created: {dashboard_file}")
        return str(dashboard_file)
    
    def _create_enhanced_dashboard_html(self, analysis_data: List[Dict[str, Any]], 
                                      report_data: Dict[str, Any]) -> str:
        """Create enhanced HTML dashboard with interactive features."""
        
        # Prepare data for JavaScript
        steps_data = self._prepare_steps_data(analysis_data)
        metrics_data = self._prepare_metrics_data(report_data)
        
        html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Step-by-Step Analysis Dashboard</title>
    <link rel="stylesheet" href="dashboard.css">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <script src="https://cdn.plot.ly/plotly-latest.min.js"></script>
</head>
<body>
    <div class="dashboard-container">
        <!-- Header Section -->
        <header class="dashboard-header">
            <h1>🔬 Step-by-Step Analysis Dashboard</h1>
            <div class="header-stats">
                <div class="stat-item">
                    <span class="stat-value">{len(analysis_data)}</span>
                    <span class="stat-label">Total Steps</span>
                </div>
                <div class="stat-item">
                    <span class="stat-value">{metrics_data.get('avg_duration', 0):.0f}ms</span>
                    <span class="stat-label">Avg Duration</span>
                </div>
                <div class="stat-item">
                    <span class="stat-value">{metrics_data.get('total_recommendations', 0)}</span>
                    <span class="stat-label">Recommendations</span>
                </div>
            </div>
            <div class="timestamp">Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</div>
        </header>

        <!-- Navigation Tabs -->
        <nav class="dashboard-nav">
            <button class="nav-tab active" onclick="showTab('timeline')">📈 Timeline View</button>
            <button class="nav-tab" onclick="showTab('steps')">📋 Step Details</button>
            <button class="nav-tab" onclick="showTab('insights')">💡 AI Insights</button>
            <button class="nav-tab" onclick="showTab('metrics')">📊 Metrics</button>
        </nav>

        <!-- Timeline View -->
        <div id="timeline-view" class="tab-content active">
            <div class="section-header">
                <h2>🔄 Analysis Timeline</h2>
                <div class="controls">
                    <label>
                        Show: 
                        <select id="timeline-filter">
                            <option value="all">All Steps</option>
                            <option value="with-recommendations">With Recommendations</option>
                            <option value="slow">Slow Steps (>2s)</option>
                            <option value="errors">With Concerns</option>
                        </select>
                    </label>
                </div>
            </div>
            
            <div class="timeline-container">
                <div id="timeline-chart"></div>
            </div>
            
            <div class="timeline-legend">
                <div class="legend-item"><span class="dot success"></span>Successful Analysis</div>
                <div class="legend-item"><span class="dot warning"></span>With Recommendations</div>
                <div class="legend-item"><span class="dot error"></span>With Concerns</div>
                <div class="legend-item"><span class="dot slow"></span>Slow Analysis (>2s)</div>
            </div>
        </div>

        <!-- Step Details View -->
        <div id="steps-view" class="tab-content">
            <div class="section-header">
                <h2>📋 Detailed Step Analysis</h2>
                <div class="controls">
                    <input type="search" id="step-search" placeholder="Search steps..." onkeyup="filterSteps()">
                    <select id="step-filter" onchange="filterSteps()">
                        <option value="all">All Steps</option>
                        <option value="click">Click Actions</option>
                        <option value="type">Type Actions</option>
                        <option value="errors">With Errors</option>
                    </select>
                </div>
            </div>
            
            <div class="steps-container" id="steps-container">
                {self._generate_step_cards(analysis_data)}
            </div>
        </div>

        <!-- AI Insights View -->
        <div id="insights-view" class="tab-content">
            <div class="section-header">
                <h2>🧠 AI Reasoning Analysis</h2>
            </div>
            
            <div class="insights-grid">
                <div class="insight-card">
                    <h3>🎯 Decision Quality</h3>
                    <div id="decision-quality-chart"></div>
                </div>
                
                <div class="insight-card">
                    <h3>💡 Common Recommendations</h3>
                    <div id="recommendations-chart"></div>
                </div>
                
                <div class="insight-card">
                    <h3>🔄 Visual Changes Detection</h3>
                    <div id="changes-timeline"></div>
                </div>
                
                <div class="insight-card">
                    <h3>🔘 Button State Analysis</h3>
                    <div id="button-states-chart"></div>
                </div>
            </div>
        </div>

        <!-- Metrics View -->
        <div id="metrics-view" class="tab-content">
            <div class="section-header">
                <h2>📊 Performance Metrics</h2>
            </div>
            
            <div class="metrics-grid">
                <div class="metric-card large">
                    <h3>⏱️ Analysis Duration Trends</h3>
                    <div id="duration-trend-chart"></div>
                </div>
                
                <div class="metric-card">
                    <h3>📦 Element Detection</h3>
                    <div id="elements-chart"></div>
                </div>
                
                <div class="metric-card">
                    <h3>🎯 Success Rates</h3>
                    <div class="success-metrics">
                        <div class="metric-row">
                            <span>Active Button Detection:</span>
                            <span class="metric-value">{metrics_data.get('active_button_rate', 0):.1%}</span>
                        </div>
                        <div class="metric-row">
                            <span>Selection Detection:</span>
                            <span class="metric-value">{metrics_data.get('selection_detection_rate', 0):.1%}</span>
                        </div>
                        <div class="metric-row">
                            <span>Visual Change Detection:</span>
                            <span class="metric-value">{metrics_data.get('visual_change_rate', 0):.1%}</span>
                        </div>
                    </div>
                </div>
                
                <div class="metric-card">
                    <h3>🚀 Performance Stats</h3>
                    <div class="performance-stats">
                        <div class="stat-row">
                            <span>Fast Analyses (&lt;1s):</span>
                            <span class="stat-value success">{metrics_data.get('fast_interactions', 0)}</span>
                        </div>
                        <div class="stat-row">
                            <span>Slow Analyses (&gt;5s):</span>
                            <span class="stat-value warning">{metrics_data.get('slow_interactions', 0)}</span>
                        </div>
                        <div class="stat-row">
                            <span>Total Analysis Time:</span>
                            <span class="stat-value">{metrics_data.get('total_analysis_time_ms', 0)/1000:.1f}s</span>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <!-- JavaScript Data and Functionality -->
    <script>
        // Data for charts and interactions
        const stepsData = {json.dumps(steps_data, default=str)};
        const metricsData = {json.dumps(metrics_data, default=str)};
        
        // Initialize dashboard
        document.addEventListener('DOMContentLoaded', function() {{
            initializeCharts();
            initializeTimeline();
            initializeFilters();
        }});
    </script>
    <script src="dashboard.js"></script>
</body>
</html>
"""
        return html
    
    def _prepare_steps_data(self, analysis_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Prepare step data for JavaScript consumption."""
        steps_data = []
        
        for step in analysis_data:
            step_info = {
                'interaction': step.get('interaction_count', 0),
                'timestamp': step.get('timestamp', ''),
                'duration_ms': step.get('analysis_duration_ms', 0),
                'visual_insights': step.get('visual_insights', {}),
                'recommendations': step.get('recommendations', []),
                'ai_reasoning': step.get('ai_reasoning', {}),
                'analysis_results': step.get('analysis_results', {}),
                'has_concerns': len(step.get('recommendations', [])) > 0,
                'is_slow': step.get('analysis_duration_ms', 0) > 2000,
                'screenshot_path': step.get('screenshot_metadata', {}).get('path', '')
            }
            steps_data.append(step_info)
        
        return steps_data
    
    def _prepare_metrics_data(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Prepare metrics data for dashboard visualization."""
        summary_metrics = report_data.get('summary_metrics', {})
        performance_metrics = report_data.get('performance_metrics', {})
        recommendations_analysis = report_data.get('recommendations_analysis', {})
        
        return {
            'avg_duration': summary_metrics.get('avg_analysis_duration_ms', 0),
            'total_recommendations': summary_metrics.get('total_recommendations', 0),
            'active_button_rate': summary_metrics.get('active_button_rate', 0),
            'selection_detection_rate': summary_metrics.get('selection_detection_rate', 0),
            'visual_change_rate': summary_metrics.get('visual_change_rate', 0),
            'fast_interactions': performance_metrics.get('performance_insights', {}).get('fast_interactions', 0),
            'slow_interactions': performance_metrics.get('performance_insights', {}).get('slow_interactions', 0),
            'total_analysis_time_ms': performance_metrics.get('performance_insights', {}).get('total_analysis_time_ms', 0),
            'common_recommendations': recommendations_analysis.get('most_common_recommendations', [])
        }
    
    def _generate_step_cards(self, analysis_data: List[Dict[str, Any]]) -> str:
        """Generate HTML for individual step cards."""
        cards_html = ""
        
        for i, step in enumerate(analysis_data):
            interaction_num = step.get('interaction_count', i)
            visual_insights = step.get('visual_insights', {})
            recommendations = step.get('recommendations', [])
            ai_reasoning = step.get('ai_reasoning', {})
            duration_ms = step.get('analysis_duration_ms', 0)
            
            # Determine card status
            status_class = "normal"
            if recommendations:
                status_class = "warning"
            if duration_ms > 5000:
                status_class = "slow"
            if step.get('error'):
                status_class = "error"
            
            recommendations_html = ""
            if recommendations:
                recommendations_html = "<div class='recommendations'>"
                recommendations_html += "<h4>💡 Recommendations:</h4><ul>"
                for rec in recommendations[:3]:  # Show top 3
                    recommendations_html += f"<li>{rec}</li>"
                recommendations_html += "</ul></div>"
            
            ai_reasoning_html = ""
            if ai_reasoning:
                decision_summary = ai_reasoning.get('decision_summary', {})
                if decision_summary:
                    ai_reasoning_html = f"""
                    <div class='ai-reasoning'>
                        <h4>🧠 AI Decision:</h4>
                        <div class='decision-details'>
                            <span class='action'>{decision_summary.get('action', 'Unknown')}</span>
                            <span class='confidence'>Confidence: {decision_summary.get('confidence', 0):.2f}</span>
                        </div>
                        <p class='reason'>{decision_summary.get('reason', 'No reason provided')}</p>
                    </div>
                    """
            
            cards_html += f"""
            <div class="step-card {status_class}" data-interaction="{interaction_num}">
                <div class="step-header">
                    <h3>Step {interaction_num}</h3>
                    <div class="step-meta">
                        <span class="duration">{duration_ms}ms</span>
                        <span class="timestamp">{step.get('timestamp', '')[:19]}</span>
                    </div>
                </div>
                
                <div class="step-content">
                    <div class="visual-metrics">
                        <div class="metric">
                            <span class="metric-label">Elements:</span>
                            <span class="metric-value">{visual_insights.get('element_count', 0)}</span>
                        </div>
                        <div class="metric">
                            <span class="metric-label">Active Buttons:</span>
                            <span class="metric-value">{visual_insights.get('active_buttons', 0)}</span>
                        </div>
                        <div class="metric">
                            <span class="metric-label">Selected:</span>
                            <span class="metric-value">{visual_insights.get('selected_elements', 0)}</span>
                        </div>
                        <div class="metric">
                            <span class="metric-label">Changes:</span>
                            <span class="metric-value">{visual_insights.get('significant_changes', 0)}</span>
                        </div>
                    </div>
                    
                    {ai_reasoning_html}
                    {recommendations_html}
                </div>
                
                <div class="step-actions">
                    <button onclick="showStepDetails({interaction_num})" class="btn-details">View Details</button>
                    <button onclick="showScreenshot({interaction_num})" class="btn-screenshot">Screenshot</button>
                </div>
            </div>
            """
        
        return cards_html
    
    def _create_dashboard_assets(self):
        """Create CSS and JavaScript files for the dashboard."""
        
        # Create CSS file
        css_content = """
/* Dashboard Styles */
* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    min-height: 100vh;
}

.dashboard-container {
    max-width: 1400px;
    margin: 0 auto;
    padding: 20px;
}

/* Header Styles */
.dashboard-header {
    background: rgba(255, 255, 255, 0.95);
    backdrop-filter: blur(10px);
    padding: 30px;
    border-radius: 15px;
    margin-bottom: 20px;
    box-shadow: 0 8px 32px rgba(31, 38, 135, 0.37);
}

.dashboard-header h1 {
    color: #2c3e50;
    margin-bottom: 20px;
    font-size: 2.5em;
    text-align: center;
}

.header-stats {
    display: flex;
    justify-content: center;
    gap: 40px;
    margin-bottom: 15px;
}

.stat-item {
    text-align: center;
    padding: 15px;
    background: rgba(52, 152, 219, 0.1);
    border-radius: 10px;
    min-width: 120px;
}

.stat-value {
    display: block;
    font-size: 2em;
    font-weight: bold;
    color: #3498db;
    margin-bottom: 5px;
}

.stat-label {
    color: #7f8c8d;
    font-size: 0.9em;
}

.timestamp {
    text-align: center;
    color: #95a5a6;
    font-size: 0.9em;
}

/* Navigation Styles */
.dashboard-nav {
    display: flex;
    gap: 10px;
    margin-bottom: 30px;
    justify-content: center;
}

.nav-tab {
    padding: 12px 24px;
    background: rgba(255, 255, 255, 0.2);
    border: none;
    border-radius: 25px;
    color: white;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.3s ease;
    backdrop-filter: blur(10px);
}

.nav-tab:hover {
    background: rgba(255, 255, 255, 0.3);
    transform: translateY(-2px);
}

.nav-tab.active {
    background: rgba(255, 255, 255, 0.9);
    color: #2c3e50;
    box-shadow: 0 4px 15px rgba(0, 0, 0, 0.2);
}

/* Tab Content */
.tab-content {
    display: none;
}

.tab-content.active {
    display: block;
}

/* Section Headers */
.section-header {
    background: rgba(255, 255, 255, 0.95);
    padding: 20px;
    border-radius: 10px;
    margin-bottom: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
}

.section-header h2 {
    color: #2c3e50;
    margin: 0;
}

.controls {
    display: flex;
    gap: 15px;
    align-items: center;
}

.controls input, .controls select {
    padding: 8px 12px;
    border: 2px solid #ddd;
    border-radius: 6px;
    font-size: 14px;
}

.controls input:focus, .controls select:focus {
    outline: none;
    border-color: #3498db;
}

/* Timeline Styles */
.timeline-container {
    background: rgba(255, 255, 255, 0.95);
    padding: 20px;
    border-radius: 10px;
    margin-bottom: 20px;
    min-height: 400px;
}

.timeline-legend {
    display: flex;
    justify-content: center;
    gap: 30px;
    background: rgba(255, 255, 255, 0.95);
    padding: 15px;
    border-radius: 10px;
}

.legend-item {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 14px;
    color: #2c3e50;
}

.dot {
    width: 12px;
    height: 12px;
    border-radius: 50%;
}

.dot.success { background: #27ae60; }
.dot.warning { background: #f39c12; }
.dot.error { background: #e74c3c; }
.dot.slow { background: #9b59b6; }

/* Step Cards */
.steps-container {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(400px, 1fr));
    gap: 20px;
}

.step-card {
    background: rgba(255, 255, 255, 0.95);
    border-radius: 12px;
    padding: 20px;
    box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
    transition: all 0.3s ease;
    border-left: 5px solid #3498db;
}

.step-card:hover {
    transform: translateY(-3px);
    box-shadow: 0 8px 25px rgba(0, 0, 0, 0.15);
}

.step-card.warning {
    border-left-color: #f39c12;
}

.step-card.error {
    border-left-color: #e74c3c;
}

.step-card.slow {
    border-left-color: #9b59b6;
}

.step-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 15px;
    padding-bottom: 10px;
    border-bottom: 2px solid #ecf0f1;
}

.step-header h3 {
    color: #2c3e50;
    margin: 0;
}

.step-meta {
    display: flex;
    gap: 10px;
    font-size: 12px;
    color: #7f8c8d;
}

.duration {
    background: #ecf0f1;
    padding: 2px 6px;
    border-radius: 4px;
}

.visual-metrics {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 10px;
    margin-bottom: 15px;
}

.metric {
    display: flex;
    justify-content: space-between;
    padding: 8px;
    background: #f8f9fa;
    border-radius: 6px;
    font-size: 14px;
}

.metric-label {
    color: #7f8c8d;
}

.metric-value {
    font-weight: bold;
    color: #2c3e50;
}

.ai-reasoning {
    margin-bottom: 15px;
    padding: 12px;
    background: #e8f5e8;
    border-radius: 6px;
    border-left: 3px solid #27ae60;
}

.ai-reasoning h4 {
    color: #27ae60;
    margin-bottom: 8px;
    font-size: 14px;
}

.decision-details {
    display: flex;
    justify-content: space-between;
    margin-bottom: 8px;
}

.action {
    background: #27ae60;
    color: white;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 12px;
    font-weight: bold;
    text-transform: uppercase;
}

.confidence {
    font-size: 12px;
    color: #7f8c8d;
}

.reason {
    font-size: 13px;
    color: #2c3e50;
    margin: 0;
    line-height: 1.4;
}

.recommendations {
    padding: 12px;
    background: #fff3cd;
    border-radius: 6px;
    border-left: 3px solid #f39c12;
}

.recommendations h4 {
    color: #f39c12;
    margin-bottom: 8px;
    font-size: 14px;
}

.recommendations ul {
    margin: 0;
    padding-left: 16px;
}

.recommendations li {
    font-size: 13px;
    color: #2c3e50;
    margin-bottom: 4px;
    line-height: 1.3;
}

.step-actions {
    display: flex;
    gap: 10px;
    margin-top: 15px;
    padding-top: 15px;
    border-top: 1px solid #ecf0f1;
}

.btn-details, .btn-screenshot {
    flex: 1;
    padding: 8px 12px;
    border: none;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.2s ease;
}

.btn-details {
    background: #3498db;
    color: white;
}

.btn-details:hover {
    background: #2980b9;
}

.btn-screenshot {
    background: #95a5a6;
    color: white;
}

.btn-screenshot:hover {
    background: #7f8c8d;
}

/* Insights Grid */
.insights-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
    gap: 20px;
}

.insight-card {
    background: rgba(255, 255, 255, 0.95);
    padding: 20px;
    border-radius: 12px;
    box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
}

.insight-card h3 {
    color: #2c3e50;
    margin-bottom: 15px;
    font-size: 1.2em;
}

/* Metrics Grid */
.metrics-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 20px;
}

.metric-card {
    background: rgba(255, 255, 255, 0.95);
    padding: 20px;
    border-radius: 12px;
    box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
}

.metric-card.large {
    grid-column: span 2;
}

.metric-card h3 {
    color: #2c3e50;
    margin-bottom: 15px;
    font-size: 1.1em;
}

.success-metrics, .performance-stats {
    space-y: 10px;
}

.metric-row, .stat-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 8px 0;
    border-bottom: 1px solid #ecf0f1;
}

.metric-row:last-child, .stat-row:last-child {
    border-bottom: none;
}

.metric-value.success {
    color: #27ae60;
    font-weight: bold;
}

.metric-value.warning {
    color: #f39c12;
    font-weight: bold;
}

/* Responsive Design */
@media (max-width: 768px) {
    .dashboard-container {
        padding: 10px;
    }
    
    .header-stats {
        flex-direction: column;
        gap: 15px;
    }
    
    .dashboard-nav {
        flex-wrap: wrap;
    }
    
    .section-header {
        flex-direction: column;
        gap: 15px;
        align-items: stretch;
    }
    
    .steps-container {
        grid-template-columns: 1fr;
    }
    
    .insights-grid, .metrics-grid {
        grid-template-columns: 1fr;
    }
    
    .metric-card.large {
        grid-column: span 1;
    }
}
"""
        
        css_file = self.dashboard_directory / "dashboard.css"
        with open(css_file, 'w') as f:
            f.write(css_content)
        
        # Create JavaScript file
        js_content = """
// Dashboard JavaScript Functionality

let currentTab = 'timeline';
let filteredSteps = [];

// Tab Management
function showTab(tabName) {
    // Hide all tab contents
    document.querySelectorAll('.tab-content').forEach(tab => {
        tab.classList.remove('active');
    });
    
    // Remove active class from all nav tabs
    document.querySelectorAll('.nav-tab').forEach(tab => {
        tab.classList.remove('active');
    });
    
    // Show selected tab
    document.getElementById(tabName + '-view').classList.add('active');
    
    // Add active class to clicked nav tab
    event.target.classList.add('active');
    
    currentTab = tabName;
    
    // Initialize tab-specific content
    if (tabName === 'timeline') {
        initializeTimeline();
    } else if (tabName === 'insights') {
        initializeInsightCharts();
    } else if (tabName === 'metrics') {
        initializeMetricCharts();
    }
}

// Initialize Charts
function initializeCharts() {
    if (typeof Chart === 'undefined' || typeof Plotly === 'undefined') {
        console.log('Chart libraries not loaded yet');
        return;
    }
    
    initializeTimeline();
    initializeInsightCharts();
    initializeMetricCharts();
}

// Timeline Initialization
function initializeTimeline() {
    if (!stepsData || stepsData.length === 0) return;
    
    const timelineData = stepsData.map(step => ({
        x: new Date(step.timestamp),
        y: step.duration_ms,
        text: `Step ${step.interaction}: ${step.duration_ms}ms`,
        mode: 'markers',
        marker: {
            size: 8,
            color: getStepColor(step),
            line: { width: 1, color: 'white' }
        },
        hovertemplate: `
            <b>Step %{text}</b><br>
            Duration: %{y}ms<br>
            Elements: ${step.visual_insights.element_count || 0}<br>
            Active Buttons: ${step.visual_insights.active_buttons || 0}<br>
            Recommendations: ${step.recommendations.length}<br>
            <extra></extra>
        `
    }));
    
    const layout = {
        title: 'Analysis Timeline',
        xaxis: { title: 'Time' },
        yaxis: { title: 'Duration (ms)' },
        hovermode: 'closest',
        plot_bgcolor: 'rgba(0,0,0,0)',
        paper_bgcolor: 'rgba(0,0,0,0)',
        font: { family: 'Segoe UI, sans-serif' }
    };
    
    Plotly.newPlot('timeline-chart', [timelineData], layout, {responsive: true});
}

// Get color for step based on its properties
function getStepColor(step) {
    if (step.has_concerns) return '#e74c3c';  // Red for concerns
    if (step.is_slow) return '#9b59b6';       // Purple for slow
    if (step.recommendations.length > 0) return '#f39c12';  // Orange for recommendations
    return '#27ae60';  // Green for normal
}

// Initialize Insight Charts
function initializeInsightCharts() {
    if (!metricsData) return;
    
    // Decision Quality Chart
    const decisionCtx = document.getElementById('decision-quality-chart');
    if (decisionCtx) {
        new Chart(decisionCtx, {
            type: 'doughnut',
            data: {
                labels: ['Good Decisions', 'Poor Decisions', 'Uncertain'],
                datasets: [{
                    data: [70, 20, 10], // Example data
                    backgroundColor: ['#27ae60', '#e74c3c', '#95a5a6']
                }]
            },
            options: {
                responsive: true,
                plugins: {
                    legend: { position: 'bottom' }
                }
            }
        });
    }
    
    // Common Recommendations Chart
    const recCtx = document.getElementById('recommendations-chart');
    if (recCtx && metricsData.common_recommendations) {
        const labels = metricsData.common_recommendations.slice(0, 5).map(r => r[0]);
        const data = metricsData.common_recommendations.slice(0, 5).map(r => r[1]);
        
        new Chart(recCtx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [{
                    data: data,
                    backgroundColor: '#3498db'
                }]
            },
            options: {
                responsive: true,
                plugins: {
                    legend: { display: false }
                },
                scales: {
                    y: { beginAtZero: true }
                }
            }
        });
    }
}

// Initialize Metric Charts
function initializeMetricCharts() {
    if (!stepsData || stepsData.length === 0) return;
    
    // Duration Trend Chart
    const durationData = stepsData.map(step => ({
        x: step.interaction,
        y: step.duration_ms
    }));
    
    const durationTrace = {
        x: durationData.map(d => d.x),
        y: durationData.map(d => d.y),
        type: 'scatter',
        mode: 'lines+markers',
        name: 'Duration',
        line: { color: '#3498db' }
    };
    
    const durationLayout = {
        title: 'Analysis Duration Over Time',
        xaxis: { title: 'Interaction Number' },
        yaxis: { title: 'Duration (ms)' },
        plot_bgcolor: 'rgba(0,0,0,0)',
        paper_bgcolor: 'rgba(0,0,0,0)'
    };
    
    Plotly.newPlot('duration-trend-chart', [durationTrace], durationLayout, {responsive: true});
    
    // Elements Detection Chart
    const elementsData = stepsData.map(step => step.visual_insights.element_count || 0);
    const elementsTrace = {
        x: stepsData.map(step => step.interaction),
        y: elementsData,
        type: 'bar',
        name: 'Elements Detected',
        marker: { color: '#27ae60' }
    };
    
    const elementsLayout = {
        title: 'Elements Detected Per Step',
        xaxis: { title: 'Interaction Number' },
        yaxis: { title: 'Element Count' },
        plot_bgcolor: 'rgba(0,0,0,0)',
        paper_bgcolor: 'rgba(0,0,0,0)'
    };
    
    Plotly.newPlot('elements-chart', [elementsTrace], elementsLayout, {responsive: true});
}

// Filter Functions
function filterSteps() {
    const searchTerm = document.getElementById('step-search').value.toLowerCase();
    const filterType = document.getElementById('step-filter').value;
    
    filteredSteps = stepsData.filter(step => {
        // Search filter
        const matchesSearch = searchTerm === '' || 
            step.interaction.toString().includes(searchTerm) ||
            step.recommendations.some(rec => rec.toLowerCase().includes(searchTerm));
        
        // Type filter
        let matchesType = true;
        switch(filterType) {
            case 'click':
                matchesType = step.ai_reasoning?.decision_summary?.action === 'click';
                break;
            case 'type':
                matchesType = step.ai_reasoning?.decision_summary?.action === 'type';
                break;
            case 'errors':
                matchesType = step.has_concerns;
                break;
            default:
                matchesType = true;
        }
        
        return matchesSearch && matchesType;
    });
    
    updateStepsDisplay();
}

// Update Steps Display
function updateStepsDisplay() {
    const container = document.getElementById('steps-container');
    if (!container) return;
    
    // Hide all step cards
    container.querySelectorAll('.step-card').forEach(card => {
        card.style.display = 'none';
    });
    
    // Show filtered step cards
    filteredSteps.forEach(step => {
        const card = container.querySelector(`[data-interaction="${step.interaction}"]`);
        if (card) {
            card.style.display = 'block';
        }
    });
}

// Initialize Filters
function initializeFilters() {
    filteredSteps = [...stepsData];
    
    // Timeline filter
    const timelineFilter = document.getElementById('timeline-filter');
    if (timelineFilter) {
        timelineFilter.addEventListener('change', function() {
            // Apply timeline filter and update chart
            initializeTimeline();
        });
    }
}

// Step Detail Functions
function showStepDetails(interaction) {
    const step = stepsData.find(s => s.interaction === interaction);
    if (!step) return;
    
    // Create and show modal with detailed step information
    const modal = document.createElement('div');
    modal.className = 'step-modal';
    modal.innerHTML = `
        <div class="modal-content">
            <div class="modal-header">
                <h2>Step ${interaction} Details</h2>
                <button onclick="closeModal()" class="close-btn">&times;</button>
            </div>
            <div class="modal-body">
                <div class="detail-section">
                    <h3>Visual Insights</h3>
                    <pre>${JSON.stringify(step.visual_insights, null, 2)}</pre>
                </div>
                <div class="detail-section">
                    <h3>AI Reasoning</h3>
                    <pre>${JSON.stringify(step.ai_reasoning, null, 2)}</pre>
                </div>
                <div class="detail-section">
                    <h3>Analysis Results</h3>
                    <pre>${JSON.stringify(step.analysis_results, null, 2)}</pre>
                </div>
            </div>
        </div>
    `;
    
    document.body.appendChild(modal);
}

function showScreenshot(interaction) {
    const step = stepsData.find(s => s.interaction === interaction);
    if (!step || !step.screenshot_path) {
        alert('Screenshot not available for this step');
        return;
    }
    
    // Open screenshot in new window
    window.open(step.screenshot_path, '_blank');
}

function closeModal() {
    const modal = document.querySelector('.step-modal');
    if (modal) {
        modal.remove();
    }
}

// Add modal styles
const modalStyles = `
.step-modal {
    position: fixed;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background: rgba(0, 0, 0, 0.8);
    display: flex;
    justify-content: center;
    align-items: center;
    z-index: 1000;
}

.modal-content {
    background: white;
    border-radius: 12px;
    padding: 20px;
    max-width: 80%;
    max-height: 80%;
    overflow: auto;
}

.modal-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20px;
    padding-bottom: 10px;
    border-bottom: 2px solid #ecf0f1;
}

.close-btn {
    background: none;
    border: none;
    font-size: 24px;
    cursor: pointer;
    color: #7f8c8d;
}

.close-btn:hover {
    color: #e74c3c;
}

.detail-section {
    margin-bottom: 20px;
}

.detail-section h3 {
    color: #2c3e50;
    margin-bottom: 10px;
}

.detail-section pre {
    background: #f8f9fa;
    padding: 15px;
    border-radius: 6px;
    overflow: auto;
    font-size: 12px;
    line-height: 1.4;
}
`;

// Add modal styles to head
const style = document.createElement('style');
style.textContent = modalStyles;
document.head.appendChild(style);
"""
        
        js_file = self.dashboard_directory / "dashboard.js"
        with open(js_file, 'w') as f:
            f.write(js_content)
        
        self.logger.info("Dashboard assets (CSS and JS) created successfully")
    
    def _create_empty_dashboard(self) -> str:
        """Create a simple dashboard when no data is available."""
        html = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Step Analysis Dashboard - No Data</title>
    <style>
        body { font-family: Arial, sans-serif; text-align: center; padding: 50px; background: #f5f5f5; }
        .message { background: white; padding: 40px; border-radius: 10px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); }
        h1 { color: #2c3e50; }
        p { color: #7f8c8d; font-size: 1.1em; }
    </style>
</head>
<body>
    <div class="message">
        <h1>📊 Step Analysis Dashboard</h1>
        <p>No analysis data available yet.</p>
        <p>Run some automation steps to see detailed analysis here.</p>
    </div>
</body>
</html>
"""
        
        dashboard_file = self.dashboard_directory / "empty_dashboard.html"
        with open(dashboard_file, 'w') as f:
            f.write(html)
        
        return str(dashboard_file)
    
    def create_live_dashboard(self, port: int = 8080) -> str:
        """
        Create a live dashboard that updates automatically.
        
        Args:
            port: Port to serve the dashboard on
            
        Returns:
            URL to access the live dashboard
        """
        try:
            import threading
            import http.server
            import socketserver
            
            # Create dashboard
            dashboard_path = self.create_interactive_dashboard()
            
            # Set up simple HTTP server
            class DashboardHandler(http.server.SimpleHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, directory=str(self.dashboard_directory), **kwargs)
            
            def serve_dashboard():
                with socketserver.TCPServer(("", port), DashboardHandler) as httpd:
                    self.logger.info(f"Serving dashboard at http://localhost:{port}")
                    httpd.serve_forever()
            
            # Start server in background thread
            server_thread = threading.Thread(target=serve_dashboard, daemon=True)
            server_thread.start()
            
            return f"http://localhost:{port}/{Path(dashboard_path).name}"
            
        except Exception as e:
            self.logger.error(f"Failed to create live dashboard: {e}")
            # Fall back to static dashboard
            return self.create_interactive_dashboard() 