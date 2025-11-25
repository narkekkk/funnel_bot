#!/usr/bin/env python3
"""
Installation script for Automated Web Interaction System
Installs dependencies and sets up Playwright browsers
"""

import subprocess
import sys
import os
from pathlib import Path


def run_command(command, description):
    print(f"\n🔧 {description}...")
    try:
        result = subprocess.run(command, shell=True, check=True, capture_output=True, text=True)
        print(f"✅ {description} completed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ {description} failed:")
        print(f"Error: {e.stderr}")
        return False


def main():
    print("🚀 Installing Automated Web Interaction System")
    print("=" * 50)
    
    project_dir = Path(__file__).parent
    os.chdir(project_dir)
    
    steps = [
        ("pip install -r requirements.txt", "Installing Python dependencies"),
        ("playwright install chromium", "Installing Playwright browsers"),
        ("python -c \"from src.config.loader import ConfigLoader; ConfigLoader().create_example_config('config.yaml')\"", "Creating example configuration"),
    ]
    
    success_count = 0
    for command, description in steps:
        if run_command(command, description):
            success_count += 1
    
    print(f"\n📊 Installation Summary: {success_count}/{len(steps)} steps completed")
    
    if success_count == len(steps):
        print("\n🎉 Installation completed successfully!")
        print("\n📝 Next steps:")
        print("1. Copy .env.example to .env and add your API keys")
        print("2. Edit config.yaml with your websites")
        print("3. Run: python main.py run --website \"Example Quiz Site\"")
        print("4. Start scheduled automation: python main.py start")
    else:
        print("\n⚠️  Installation incomplete. Please check the errors above.")
        sys.exit(1)


if __name__ == "__main__":
    main()