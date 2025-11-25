# Automated Web Interaction System

A Python-based automation system that uses AI to navigate websites, detect changes, and send notifications. Perfect for monitoring quiz sites, PDF converters, and other web applications.

## 🚀 Quick Start

### 1. Installation
```bash
# Clone or download this project
cd quiz-automation

# Run the installation script
python install.py
```

### 2. Configuration
```bash
# Copy environment file and add your API keys
cp .env.example .env
# Edit .env with your Gemini API key and Slack webhook

# Edit config.yaml to add your websites
# Example configuration is already created for you
```

### 3. Test Run
```bash
# Test with a single website
python main.py run --website "Example Quiz Site"

# Run all websites once
python main.py run
```

### 4. Start Automation
```bash
# Start the scheduler (runs 24/7)
python main.py start
```

## 📋 Features

- **🤖 AI-Powered Navigation**: Uses Gemini AI to analyze screenshots and decide actions
- **📸 Change Detection**: Compares daily screenshots to detect meaningful changes
- **📱 Slack Notifications**: Get notified when websites change or automation fails
- **🗂️ Organized Storage**: All results saved in structured folders by website and date
- **⏰ Flexible Scheduling**: Daily, weekly, or hourly checks per website
- **🔄 Auto-Retry**: Automatically retries failed attempts
- **🧹 Auto-Cleanup**: Removes old data after 30 days

## 📁 Project Structure

```
quiz-automation/
├── src/
│   ├── core/           # Main automation engine and scheduler
│   ├── automation/     # Browser automation (Playwright)
│   ├── ai/            # Gemini AI integration
│   ├── config/        # Configuration management
│   └── utils/         # Storage, notifications, logging
├── results/           # Generated data (screenshots, logs, results)
├── config.yaml        # Website configuration
├── .env              # API keys and secrets
└── main.py           # Main entry point
```

## 🛠️ Configuration

### Environment Variables (.env)
```bash
GEMINI_API_KEY=your_gemini_api_key_here
SLACK_WEBHOOK_URL=your_slack_webhook_url_here
LOG_LEVEL=INFO
```

### Website Configuration (config.yaml)
```yaml
global_settings:
  gemini_api_key: ${GEMINI_API_KEY}
  slack_webhook_url: ${SLACK_WEBHOOK_URL}
  max_concurrent_sites: 3
  retry_attempts: 3
  browser_headless: true

websites:
  - name: Quiz Site
    url: https://example-quiz.com
    folder_name: quiz-site
    check_frequency: daily
    login_required: false
    instructions: Fill out any quiz forms and submit them
    max_interactions: 10
```

## 📖 Commands

```bash
# Show system status
python main.py status

# Run manual check for all websites
python main.py run

# Run manual check for specific website
python main.py run --website "Quiz Site"

# Start scheduled automation
python main.py start

# Create fresh example config
python main.py init
```

## 📊 Results Structure

```
results/
├── quiz-site/
│   ├── 2025-07-13/
│   │   ├── screenshots/     # All screenshots taken
│   │   ├── logs/           # Action logs
│   │   └── results/        # Session data
│   └── 2025-07-12/
└── pdf-converter/
    └── 2025-07-13/
```

## 🔧 How It Works

1. **Scheduled Execution**: System runs every 24 hours (configurable)
2. **Navigation**: Opens each website in a browser
3. **AI Analysis**: Takes screenshots and asks Gemini what to do
4. **Action Execution**: Clicks buttons, fills forms, submits data
5. **Change Detection**: Compares with previous day's screenshots
6. **Notifications**: Sends Slack alerts for significant changes
7. **Data Storage**: Saves everything in organized folders

## 🎯 Supported Actions

- **Click**: Buttons, links, interactive elements
- **Fill**: Text inputs, email fields, text areas
- **Select**: Dropdown menus and option lists
- **Submit**: Form submissions
- **Navigate**: URL navigation
- **Upload**: File uploads (simulated)
- **Stop**: Graceful completion or error handling

## 🚨 Error Handling

- **Automatic Retries**: Failed attempts are retried up to 3 times
- **Graceful Failures**: System continues with other websites if one fails
- **Error Notifications**: Slack alerts for persistent failures
- **Detailed Logging**: All activities logged for troubleshooting

## 📱 Slack Integration

### Setup Webhook
1. Go to your Slack workspace settings
2. Create a new incoming webhook
3. Copy the webhook URL to your `.env` file

### Notification Types
- **Changes Detected**: When AI finds meaningful website changes
- **Automation Errors**: When websites fail repeatedly
- **Daily Summary**: End-of-day statistics

## 🔒 Security Best Practices

- **Environment Variables**: API keys stored in `.env` file (not committed)
- **Realistic Browsing**: Uses normal browser headers and timing
- **Respectful Automation**: Includes delays and follows robots.txt
- **Local Storage**: All data stays on your machine

## 🧪 Development

### Adding New Websites
1. Edit `config.yaml`
2. Add website configuration
3. Test with manual run: `python main.py run --website "New Site"`

### Customizing AI Instructions
```yaml
websites:
  - name: Custom Site
    instructions: |
      This is a special quiz site. 
      Always click "Advanced Mode" first.
      Fill forms with realistic data.
      Stop if you see "Premium" features.
```

### Log Levels
- `DEBUG`: Detailed action logs
- `INFO`: General operation info  
- `WARNING`: Non-critical issues
- `ERROR`: Serious problems

## 📈 Monitoring

### Status Command
```bash
python main.py status
```
Shows:
- Total websites configured
- Storage usage
- Latest session dates
- System health

### Log Files
```
logs/
├── automation.log    # All activities
└── errors.log       # Errors only
```

## 🤝 Troubleshooting

### Common Issues

**"Configuration Error"**
- Check `config.yaml` syntax
- Verify all required fields are present
- Ensure API keys are in `.env`

**"Browser Failed"**
- Run `playwright install chromium`
- Check system permissions
- Try headless: false for debugging

**"AI Analysis Failed"**
- Verify Gemini API key
- Check internet connection
- Review screenshot quality

**"No Changes Detected"**
- AI ignores ads, timestamps, minor changes
- Only reports significant layout/content changes
- Check previous screenshots exist

### Debug Mode
```bash
# Run with debug logging
LOG_LEVEL=DEBUG python main.py run --website "Test Site"

# Run with visible browser (non-headless)
# Edit config.yaml: browser_headless: false
```

## 📄 License

This project is open source. Use responsibly and respect website terms of service.

## 🆘 Support

For issues and questions:
1. Check the troubleshooting section
2. Review log files in `logs/`
3. Test with a simple website first
4. Ensure all dependencies are installed

---

*Built for reliable, autonomous web interaction monitoring* 🤖