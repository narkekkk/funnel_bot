import os
import json
import shutil
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional
import zipfile


class StorageError(Exception):
    pass


class StorageManager:
    def __init__(self, base_results_dir: str = "results"):
        self.base_results_dir = Path(base_results_dir)
        self.logger = logging.getLogger(__name__)
        self.current_session_id = None  # Track current session for screenshot numbering
        self.screenshot_counter = {}  # Track screenshot count per session
        self._ensure_base_directory()
    
    def _ensure_base_directory(self):
        try:
            self.base_results_dir.mkdir(parents=True, exist_ok=True)
            self.logger.debug(f"Base results directory: {self.base_results_dir}")
        except Exception as e:
            raise StorageError(f"Failed to create base directory: {e}")
    
    def get_website_directory(self, website_folder_name: str) -> Path:
        website_dir = self.base_results_dir / website_folder_name
        website_dir.mkdir(parents=True, exist_ok=True)
        return website_dir
    
    def create_new_session_directory(self, website_name: str, website_folder_name: str, session_start_time: Optional[datetime] = None) -> Path:
        """Create a new session directory with timestamp and website name."""
        if session_start_time is None:
            session_start_time = datetime.now()
        
        # Format: YYYY-MM-DD_HH-MM-SS_{website_name}
        timestamp_str = session_start_time.strftime("%Y-%m-%d_%H-%M-%S")
        session_dir_name = f"{timestamp_str}_{website_name.replace(' ', '_').replace('/', '_')}"
        
        session_dir = self.base_results_dir / session_dir_name
        session_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories
        for subdir in ["screenshots", "logs", "results"]:
            (session_dir / subdir).mkdir(exist_ok=True)
        
        # Set current session and reset screenshot counter
        self.current_session_id = session_dir_name
        self.screenshot_counter[self.current_session_id] = 0
        
        self.logger.info(f"📁 Created new session directory: {session_dir}")
        return session_dir
    
    def get_session_directory(self, website_folder_name: str, date: Optional[datetime] = None) -> Path:
        """Legacy method for backward compatibility - uses date-based structure."""
        if date is None:
            date = datetime.now()
        
        date_str = date.strftime("%Y-%m-%d")
        session_dir = self.get_website_directory(website_folder_name) / date_str
        session_dir.mkdir(parents=True, exist_ok=True)
        
        for subdir in ["screenshots", "logs", "results"]:
            (session_dir / subdir).mkdir(exist_ok=True)
        
        return session_dir
    
    def get_next_screenshot_path(self, session_dir: Optional[Path] = None, file_extension: str = "jpg") -> str:
        """Get the next numbered screenshot path (1.jpg, 2.jpg, etc.) for the current session."""
        if session_dir is None and self.current_session_id:
            session_dir = self.base_results_dir / self.current_session_id
        elif session_dir is None:
            raise StorageError("No session directory provided and no current session set")
        
        # Increment counter for this session
        if self.current_session_id not in self.screenshot_counter:
            self.screenshot_counter[self.current_session_id] = 0
        
        self.screenshot_counter[self.current_session_id] += 1
        screenshot_num = self.screenshot_counter[self.current_session_id]
        
        screenshot_filename = f"{screenshot_num}.{file_extension}"
        screenshot_path = session_dir / "screenshots" / screenshot_filename
        
        return str(screenshot_path)
    
    def get_screenshot_path(self, website_folder_name: str, filename: str, date: Optional[datetime] = None) -> str:
        """Legacy method for backward compatibility."""
        session_dir = self.get_session_directory(website_folder_name, date)
        screenshot_path = session_dir / "screenshots" / filename
        return str(screenshot_path)
    
    def get_current_session_log_path(self, filename: str, session_dir: Optional[Path] = None) -> str:
        """Get log path for the current session."""
        if session_dir is None and self.current_session_id:
            session_dir = self.base_results_dir / self.current_session_id
        elif session_dir is None:
            raise StorageError("No session directory provided and no current session set")
        
        log_path = session_dir / "logs" / filename
        return str(log_path)
    
    def get_current_session_results_path(self, filename: str, session_dir: Optional[Path] = None) -> str:
        """Get results path for the current session."""
        if session_dir is None and self.current_session_id:
            session_dir = self.base_results_dir / self.current_session_id
        elif session_dir is None:
            raise StorageError("No session directory provided and no current session set")
        
        results_path = session_dir / "results" / filename
        return str(results_path)
    
    def get_current_session_directory(self) -> Optional[Path]:
        """Get the current session directory."""
        if self.current_session_id:
            return self.base_results_dir / self.current_session_id
        return None
    
    def get_log_path(self, website_folder_name: str, filename: str, date: Optional[datetime] = None) -> str:
        """Legacy method for backward compatibility."""
        session_dir = self.get_session_directory(website_folder_name, date)
        log_path = session_dir / "logs" / filename
        return str(log_path)
    
    def get_results_path(self, website_folder_name: str, filename: str, date: Optional[datetime] = None) -> str:
        """Legacy method for backward compatibility."""
        session_dir = self.get_session_directory(website_folder_name, date)
        results_path = session_dir / "results" / filename
        return str(results_path)
    
    def save_current_session_data(self, session_data: Dict[str, Any], filename: str = "session.json") -> str:
        """Save session data to the current session directory."""
        session_file = self.get_current_session_results_path(filename)
        
        try:
            with open(session_file, 'w') as f:
                json.dump(session_data, f, indent=2, default=str)
            
            self.logger.debug(f"Session data saved to {session_file}")
            return session_file
            
        except Exception as e:
            raise StorageError(f"Failed to save session data: {e}")
    
    def save_session_data(self, website_folder_name: str, session_data: Dict[str, Any], date: Optional[datetime] = None) -> str:
        """Legacy method for backward compatibility."""
        session_file = self.get_results_path(website_folder_name, "session.json", date)
        
        try:
            with open(session_file, 'w') as f:
                json.dump(session_data, f, indent=2, default=str)
            
            self.logger.debug(f"Session data saved to {session_file}")
            return session_file
            
        except Exception as e:
            raise StorageError(f"Failed to save session data: {e}")
    
    def load_session_data(self, website_folder_name: str, date: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
        session_file = self.get_results_path(website_folder_name, "session.json", date)
        
        try:
            if os.path.exists(session_file):
                with open(session_file, 'r') as f:
                    return json.load(f)
            return None
            
        except Exception as e:
            self.logger.error(f"Failed to load session data from {session_file}: {e}")
            return None
    
    def save_current_session_action_log(self, actions: List[Dict[str, Any]], filename: str = "actions.json") -> str:
        """Save action log to the current session directory."""
        log_file = self.get_current_session_log_path(filename)
        
        try:
            with open(log_file, 'w') as f:
                json.dump(actions, f, indent=2, default=str)
            
            self.logger.debug(f"Action log saved to {log_file}")
            return log_file
            
        except Exception as e:
            raise StorageError(f"Failed to save action log: {e}")
    
    def save_action_log(self, website_folder_name: str, actions: List[Dict[str, Any]], date: Optional[datetime] = None) -> str:
        """Legacy method for backward compatibility."""
        log_file = self.get_log_path(website_folder_name, "actions.json", date)
        
        try:
            with open(log_file, 'w') as f:
                json.dump(actions, f, indent=2, default=str)
            
            self.logger.debug(f"Action log saved to {log_file}")
            return log_file
            
        except Exception as e:
            raise StorageError(f"Failed to save action log: {e}")
    
    def get_previous_session_screenshot(self, website_folder_name: str, filename: str = "final_screenshot.jpg") -> Optional[str]:
        website_dir = self.get_website_directory(website_folder_name)
        
        date_dirs = []
        for item in website_dir.iterdir():
            if item.is_dir() and item.name.count('-') == 2:
                try:
                    datetime.strptime(item.name, "%Y-%m-%d")
                    date_dirs.append(item)
                except ValueError:
                    continue
        
        if len(date_dirs) < 2:
            return None
        
        date_dirs.sort(key=lambda x: x.name, reverse=True)
        previous_dir = date_dirs[1]
        
        screenshot_path = previous_dir / "screenshots" / filename
        if screenshot_path.exists():
            return str(screenshot_path)
        
        return None
    
    def cleanup_old_data(self, retention_days: int = 30):
        cutoff_date = datetime.now() - timedelta(days=retention_days)
        deleted_count = 0
        
        try:
            for website_dir in self.base_results_dir.iterdir():
                if not website_dir.is_dir():
                    continue
                
                for session_dir in website_dir.iterdir():
                    if not session_dir.is_dir():
                        continue
                    
                    try:
                        session_date = datetime.strptime(session_dir.name, "%Y-%m-%d")
                        if session_date < cutoff_date:
                            shutil.rmtree(session_dir)
                            deleted_count += 1
                            self.logger.debug(f"Deleted old session: {session_dir}")
                    except ValueError:
                        continue
            
            self.logger.info(f"Cleanup completed: {deleted_count} old sessions deleted")
            return deleted_count
            
        except Exception as e:
            self.logger.error(f"Cleanup failed: {e}")
            return 0
    
    def create_backup(self, website_folder_name: str, backup_path: Optional[str] = None) -> str:
        website_dir = self.get_website_directory(website_folder_name)
        
        if backup_path is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = f"backup_{website_folder_name}_{timestamp}.zip"
        
        try:
            with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, dirs, files in os.walk(website_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        arc_path = os.path.relpath(file_path, website_dir.parent)
                        zipf.write(file_path, arc_path)
            
            self.logger.info(f"Backup created: {backup_path}")
            return backup_path
            
        except Exception as e:
            raise StorageError(f"Failed to create backup: {e}")
    
    def get_storage_stats(self) -> Dict[str, Any]:
        stats = {
            "total_websites": 0,
            "total_sessions": 0,
            "total_size_mb": 0,
            "websites": {}
        }
        
        try:
            if not self.base_results_dir.exists():
                return stats
            
            for website_dir in self.base_results_dir.iterdir():
                if not website_dir.is_dir():
                    continue
                
                website_name = website_dir.name
                website_stats = {
                    "sessions": 0,
                    "size_mb": 0,
                    "latest_session": None
                }
                
                for session_dir in website_dir.iterdir():
                    if session_dir.is_dir():
                        website_stats["sessions"] += 1
                        
                        if website_stats["latest_session"] is None or session_dir.name > website_stats["latest_session"]:
                            website_stats["latest_session"] = session_dir.name
                
                website_size = sum(
                    f.stat().st_size for f in website_dir.rglob('*') if f.is_file()
                )
                website_stats["size_mb"] = round(website_size / (1024 * 1024), 2)
                
                stats["websites"][website_name] = website_stats
                stats["total_sessions"] += website_stats["sessions"]
                stats["total_size_mb"] += website_stats["size_mb"]
            
            stats["total_websites"] = len(stats["websites"])
            stats["total_size_mb"] = round(stats["total_size_mb"], 2)
            
            return stats
            
        except Exception as e:
            self.logger.error(f"Failed to get storage stats: {e}")
            return stats
    
    def list_available_sessions(self, website_folder_name: str) -> List[str]:
        website_dir = self.get_website_directory(website_folder_name)
        sessions = []
        
        try:
            for session_dir in website_dir.iterdir():
                if session_dir.is_dir() and session_dir.name.count('-') == 2:
                    try:
                        datetime.strptime(session_dir.name, "%Y-%m-%d")
                        sessions.append(session_dir.name)
                    except ValueError:
                        continue
            
            return sorted(sessions, reverse=True)
            
        except Exception as e:
            self.logger.error(f"Failed to list sessions for {website_folder_name}: {e}")
            return []