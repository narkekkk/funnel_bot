#!/usr/bin/env python3
"""
Test script for enhanced storage system
Demonstrates the new timestamped session directories and numeric screenshot naming
"""

import sys
from pathlib import Path
from datetime import datetime

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.utils.storage import StorageManager

def test_enhanced_storage():
    """Test the enhanced storage functionality."""
    print("🧪 Testing Enhanced Storage System")
    print("=" * 50)
    
    # Initialize storage manager
    storage = StorageManager(base_results_dir="test_results")
    
    # Test 1: Create new session directory
    print("\n1️⃣ Creating new session directory...")
    website_name = "The Liven Quiz"
    folder_name = "liven-quiz"
    
    session_dir = storage.create_new_session_directory(website_name, folder_name)
    print(f"📁 Created session directory: {session_dir.name}")
    print(f"   Full path: {session_dir}")
    
    # Test 2: Get numbered screenshot paths
    print("\n2️⃣ Testing numeric screenshot naming...")
    for i in range(5):
        screenshot_path = storage.get_next_screenshot_path()
        screenshot_name = Path(screenshot_path).name
        print(f"📸 Screenshot {i+1}: {screenshot_name} → {screenshot_path}")
    
    # Test 3: Test session paths
    print("\n3️⃣ Testing session path utilities...")
    log_path = storage.get_current_session_log_path("actions.json")
    results_path = storage.get_current_session_results_path("session.json")
    
    print(f"📝 Log path: {log_path}")
    print(f"📊 Results path: {results_path}")
    
    # Test 4: Save sample session data
    print("\n4️⃣ Testing session data saving...")
    sample_session_data = {
        "website_name": website_name,
        "website_url": "https://quiz.theliven.com",
        "start_time": datetime.now(),
        "status": "completed",
        "screenshots_captured": ["1.jpg", "2.jpg", "3.jpg", "4.jpg", "5.jpg"],
        "interactions_count": 5
    }
    
    sample_actions = [
        {"action": "click", "element": "Male", "success": True},
        {"action": "click", "element": "25-34", "success": True},
        {"action": "click", "element": "Continue", "success": True}
    ]
    
    try:
        session_file = storage.save_current_session_data(sample_session_data)
        action_file = storage.save_current_session_action_log(sample_actions)
        
        print(f"✅ Session data saved: {session_file}")
        print(f"✅ Action log saved: {action_file}")
    except Exception as e:
        print(f"❌ Error saving data: {e}")
    
    # Test 5: Show directory structure
    print("\n5️⃣ Final directory structure:")
    if session_dir.exists():
        for item in session_dir.rglob("*"):
            if item.is_file():
                rel_path = item.relative_to(session_dir.parent)
                print(f"   📄 {rel_path}")
            elif item.is_dir() and item != session_dir:
                rel_path = item.relative_to(session_dir.parent)
                print(f"   📁 {rel_path}/")
    
    print("\n✅ Enhanced storage system test completed!")
    print(f"💡 New session format: YYYY-MM-DD_HH-MM-SS_Website_Name")
    print(f"💡 Screenshot naming: 1.jpg, 2.jpg, 3.jpg, etc.")
    print(f"💡 Each run gets its own timestamped directory")

if __name__ == "__main__":
    test_enhanced_storage()
