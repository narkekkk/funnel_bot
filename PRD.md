# Automated Web Interaction System - Simple PRD

## What This System Does

**Main Goal**: A Python script that runs every 24 hours, visits websites, takes screenshots, uses AI to decide what to click/fill, and alerts you when websites change.

**Key Benefits**:
- Runs automatically without your involvement
- Handles different types of websites (quizzes, PDF converters, etc.)
- Detects when websites change and notifies you on Slack
- Saves all results organized by website and date

## Core Components (Keep It Simple)

### 1. The Main Script
- Runs every 24 hours automatically
- Goes through a list of websites you configure
- Takes screenshots and asks Gemini AI what to do next
- Saves everything in organized folders

### 2. Website Configuration
Simple YAML file where you list:
- Website URLs to visit
- Any login details (if needed)
- Special instructions for each site
- How often to check each one

### 3. AI Brain (Gemini API)
- Looks at screenshots and decides what to click/type
- Compares new screenshots with old ones to spot changes
- Writes simple instructions like "click the blue button" or "fill this form"

### 4. Results Storage
Each website gets its own folder with subfolders by date:
```
results/
  quiz-site.com/
    2025-07-13/
    2025-07-12/
  pdf-converter.com/
    2025-07-13/
```

### 5. Change Detection & Slack Alerts
- AI compares today's screenshot with yesterday's
- If something important changed, sends you a Slack message
- Ignores stuff like ads or timestamps

## Essential Features (Must Have)

### Auto-Pilot Website Interaction
- Takes screenshot → AI analyzes → Executes action → Repeat
- Handles forms, buttons, dropdowns, file uploads
- Stops gracefully when hitting paywalls
- Tries a few times if something fails

### Smart Change Detection
- AI compares screenshots from different days
- Only alerts on meaningful changes (new buttons, different layout, etc.)
- Ignores irrelevant stuff (ads, dates, minor styling)
- Sends descriptive Slack messages about what changed

### Organized Data Collection
- Each website's data saved separately
- Screenshots, results, and logs all organized by date
- Easy to find and review any day's results
- Automatic cleanup of old data (keep 30 days)

### Simple Setup
- One configuration file to set everything up
- Environment variables for API keys and secrets
- Clear folder structure that creates itself
- Easy to add new websites

## What You Configure

### Website List (YAML file)
For each website, specify:
- URL to visit
- Login required? (yes/no)
- Special instructions for the AI
- How often to check
- What folder name to use

### Global Settings
- Your Gemini API key
- Slack webhook for notifications
- How many websites to process at once
- Retry settings

### AI Instructions
- General behavior ("fill out this type of form")
- Website-specific guidance ("this is a quiz site")
- What to do when stuck or confused

## Success Criteria

**Working System**:
- Runs automatically every day without issues
- Successfully completes tasks on 90%+ of websites
- Saves all data in organized folders
- Sends accurate change notifications

**Easy to Manage**:
- Add new websites by editing one config file
- Check results by browsing folders
- Get notified immediately when sites change
- Simple troubleshooting with clear logs

## Technical Stack (Simple)

**Core Technologies**:
- Python (main script language)
- Gemini API (AI brain for everything)
- Playwright (controls the web browser)
- APScheduler (runs tasks automatically)
- Slack SDK (sends notifications)

**No Complex Dependencies**:
- No computer vision libraries
- No database setup required
- No cloud services needed
- Just files and folders on your computer

## Implementation Phases

### Phase 1: Basic Automation (Week 1)
- Single website interaction working
- Screenshot + AI + browser automation
- Basic file saving

### Phase 2: Multi-Site & Scheduling (Week 2)
- Handle multiple websites
- 24-hour automatic scheduling
- Configuration file setup

### Phase 3: Change Detection (Week 3)
- AI-powered screenshot comparison
- Slack notifications
- Smart filtering of changes

### Phase 4: Polish & Production (Week 4)
- Error handling and retries
- Paywall detection
- Clean logging and monitoring
- Documentation

## Key Design Principles

### Keep It Simple
- One main Python script
- File-based storage (no databases)
- YAML configuration (human readable)
- Minimal dependencies

### Make It Reliable
- Automatic retries when things fail
- Clear error messages and logs
- Graceful handling of website changes
- Self-healing when possible

### Easy to Extend
- Add new websites just by editing config
- AI instructions can be customized per site
- Modular design for adding new features
- Clear separation of concerns

## Risk Management

### Common Issues & Solutions
- **Website changes**: AI adapts automatically, alerts you to major changes
- **API limits**: Monitor usage, implement delays between requests
- **Site blocks**: Use realistic browser settings, respectful timing
- **Storage growth**: Automatic cleanup of old data

### Fallback Plans
- If AI fails: Try a few times, then skip and log the issue
- If site is down: Skip and try again next cycle
- If Slack fails: Log locally and continue
- If config is wrong: Clear error messages

## What Success Looks Like

**Day 1**: You run the script manually and it works on one website
**Week 1**: Script runs automatically and handles 5-10 websites  
**Month 1**: Handling 50+ websites reliably with change detection
**Month 3**: Scaling to hundreds of sites with minimal maintenance

**You Know It's Working When**:
- You stop thinking about it (runs automatically)
- Slack only pings you for actual important changes
- Data folders fill up with organized results
- New websites are easy to add and just work

---

*This system prioritizes simplicity and reliability over technical complexity. Perfect for vibe-coding with Claude Code.*