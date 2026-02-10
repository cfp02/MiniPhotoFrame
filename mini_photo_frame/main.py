import time
import os
import random
import sys
import pyautogui
from drive_auth import (
    authenticate_google_drive, 
    is_frozen, 
    get_base_path
)
import drive_manager
from drive_manager import (
    create_drive_service, download_photo,
    get_or_create_settings_folder, get_settings_from_folders,
    ensure_default_settings_folders, check_internet_connection,
    update_setting_folder
)
from display_manager import show_photo, show_photo_simple, show_black_screen
import cv2
import numpy as np
from screeninfo import get_monitors
from datetime import datetime, timedelta
import logging
import threading
from web_control import PhotoFrameState, WebControlServer

def move_mouse_to_corner():
    """Move mouse to bottom right corner"""
    try:
        # Get screen size
        screen_width, screen_height = pyautogui.size()
        # Move to bottom right (subtract a few pixels to ensure it triggers corner)
        pyautogui.moveTo(screen_width - 1, screen_height - 1)
    except Exception as e:
        print(f"Could not move mouse: {str(e)}")

def load_config():
    """Load configuration from config.txt file"""
    config = {
        'FOLDER_ID': None,
        'DISPLAY_INTERVAL': 45 * 60,  # 45 minutes default
        'SYNC_INTERVAL': 24 * 60 * 60,  # 24 hours/once per day default
        'SHUFFLE': True,              # Shuffle by default after showing new photos
        'LOG_LEVEL': 'INFO',          # Default logging level
        'WEB_PORT': 5000,              # Web server port
        'WEB_ENABLED': True,           # Enable web server by default
        'SLEEP_ENABLED': False,        # Sleep mode disabled by default
        'SLEEP_START_TIME': '23:00',   # Sleep start time
        'SLEEP_END_TIME': '06:00',     # Sleep end time
        'CONFIG_SYNC_MODE': 'immediate',  # Config sync mode
    }
    
    # Try to find config file in different locations
    possible_paths = [
        # Deployed mode: config.txt next to executable
        os.path.join(get_base_path(), 'config.txt'),
        # Development mode: config.txt in project root
        os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), 'config.txt'),
        # Fallback: config.txt in current directory
        'config.txt'
    ]
    
    config_path = None
    for path in possible_paths:
        if os.path.exists(path):
            config_path = path
            break
    

    # Load config file into config dictionary
    if config_path:
        print(f"Using config file: {config_path}")
        with open(config_path, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    key, value = line.split('=', 1)
                    config[key.strip()] = value.strip()
        
        # Convert values to appropriate types
        config['DISPLAY_INTERVAL'] = int(config['DISPLAY_INTERVAL'])
        config['SYNC_INTERVAL'] = int(config['SYNC_INTERVAL'])
        if 'SHUFFLE' in config:
            config['SHUFFLE'] = config['SHUFFLE'].lower() == 'true'
        if 'WEB_PORT' in config:
            config['WEB_PORT'] = int(config['WEB_PORT'])
        if 'WEB_ENABLED' in config:
            config['WEB_ENABLED'] = config['WEB_ENABLED'].lower() == 'true'
        if 'SLEEP_ENABLED' in config:
            config['SLEEP_ENABLED'] = config['SLEEP_ENABLED'].lower() == 'true'
        
        # Set logging level
        if 'LOG_LEVEL' in config:
            log_level = config['LOG_LEVEL'].upper()
            if log_level in ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']:
                logging.getLogger().setLevel(getattr(logging, log_level))
                print(f"Setting log level to: {log_level}")
    else:
        print("\nNo config.txt found. Using default settings.")
        if not is_frozen():
            print("Development mode: Create a config.txt file in the project root.")
    
    return config

def sync_drive_images(service, folder_id, local_folder, settings=None):
    """Syncs images and returns a list of any new photos downloaded"""
    # Ensure the local folder exists
    if not os.path.exists(local_folder):
        os.makedirs(local_folder)

    # Get list of photos in Google Drive (sorted by creation time)
    new_photos, all_photos = drive_manager.sync_drive_images(service, folder_id, local_folder, settings)
    return new_photos, all_photos

def validate_images_path(path):
    """Validate and create images directory if needed"""
    try:
        # Expand user path and resolve any symlinks
        path = os.path.realpath(os.path.expanduser(path))
        
        # Check if path exists
        if os.path.exists(path):
            if not os.path.isdir(path):
                return False, f"Path exists but is not a directory: {path}"
            # Check if we have write permission
            if not os.access(path, os.W_OK):
                return False, f"No write permission for directory: {path}"
        else:
            # Try to create the directory
            try:
                os.makedirs(path, exist_ok=True)
            except Exception as e:
                return False, f"Could not create directory {path}: {str(e)}"
        
        # Try to write a test file
        test_file = os.path.join(path, '.write_test')
        try:
            with open(test_file, 'w') as f:
                f.write('test')
            os.remove(test_file)
        except Exception as e:
            return False, f"Directory is not writable {path}: {str(e)}"
            
        return True, path
    except Exception as e:
        return False, f"Invalid path {path}: {str(e)}"

def get_images_path(config):
    """Get the images directory path based on configuration and environment"""
    # Check if custom path is specified in config
    if config.get('IMAGES_PATH'):
        # Handle both absolute and relative paths
        images_path = config['IMAGES_PATH']
        if not os.path.isabs(images_path):
            # Relative paths are relative to the executable/project root
            images_path = os.path.join(get_base_path(), images_path)
        
        # Validate the custom path
        is_valid, result = validate_images_path(images_path)
        if not is_valid:
            print(f"\nWarning: {result}")
            print("Falling back to default images path...")
        else:
            return result
    
    # Default paths
    if is_frozen():
        # In deployed mode, images folder is next to the executable
        default_path = os.path.join(get_base_path(), 'images')
    else:
        # In development mode, images folder is in the project directory
        default_path = os.path.join(get_base_path(), 'mini_photo_frame', 'images')
    
    # Validate default path
    is_valid, result = validate_images_path(default_path)
    if not is_valid:
        raise RuntimeError(f"Could not create or access default images directory: {result}")
    
    return result

def run_digital_picture_frame(folder_id, local_image_folder, service, settings, web_state=None):
    """Run the picture frame with the given settings"""
    # Initial sync
    new_photos, all_photos = sync_drive_images(service, folder_id, local_image_folder, settings)
    last_sync_time = time.time()
    last_settings_check = time.time()
    settings_check_interval = 60  # Check settings every minute
    last_internet_check = 0
    internet_check_interval = 30  # Check internet every 30 seconds
    is_offline = not check_internet_connection()
    
    # Track current position for back functionality
    current_index = 0
    photo_history = []
    photos_to_display = all_photos
    already_shown = set()  # Track which photos have been shown

    # Get display function based on config
    display_func = show_photo_simple if settings.get('display_mode') == 'simple' else show_photo
    
    # Initialize web state with current settings if provided
    if web_state:
        web_state.initialize_settings(settings)
        web_state.set_queue_reference(photos_to_display)

    while True:
        current_time = time.time()
        settings_updated = False
        
        # Check for web actions first (highest priority)
        if web_state:
            web_action = web_state.get_action()
            if web_action:
                if web_action == "sync":
                    # Force immediate sync (bypasses interval check)
                    last_sync_time = 0
                    last_settings_check = 0
                    print("Web: Triggering manual sync...")
                elif web_action == "exit":
                    print("Web: Exit requested")
                    return
                elif web_action == "next":
                    photo_history.append(current_index)
                    if len(photo_history) > 50:
                        photo_history.pop(0)
                    current_index += 1
                    if web_state:
                        web_state.set_current_index(current_index)
                    continue
                elif web_action == "back":
                    if photo_history:
                        current_index = photo_history.pop()
                        if photos_to_display[current_index] in already_shown:
                            already_shown.remove(photos_to_display[current_index])
                    continue
                elif web_action == "reshuffle":
                    already_shown.clear()
                    random.shuffle(photos_to_display)
                    current_index = 0
                    photo_history = []
                    if web_state:
                        web_state.set_current_index(current_index)
                    print("Web: Reshuffling photos...")
                    continue
                elif web_action == "sleep":
                    web_state._sleep_override = True
                    print("Web: Entering sleep mode (temporary)")
                elif web_action == "unsleep":
                    web_state._unsleep_override = True
                    print("Web: Waking from sleep mode (temporary)")
        
        # Check sleep mode (always check overrides, even if sleep_enabled is False)
        in_sleep_window = False
        sleep_override_active = False
        
        # Check for manual sleep override first (works even if sleep_enabled is False)
        if web_state and web_state._sleep_override:
            in_sleep_window = True
            sleep_override_active = True
        
        # Check time-based sleep if enabled
        if settings.get('sleep_enabled', False):
            current_time_str = datetime.now().strftime('%H:%M')
            sleep_start = settings.get('sleep_start_time', '23:00')
            sleep_end = settings.get('sleep_end_time', '06:00')
            
            # Handle overnight sleep (e.g., 23:00 to 06:00)
            time_based_sleep = False
            if sleep_start > sleep_end:  # Overnight
                time_based_sleep = current_time_str >= sleep_start or current_time_str < sleep_end
            else:  # Same day
                time_based_sleep = sleep_start <= current_time_str < sleep_end
            
            # Check unsleep override (can override time-based sleep)
            if web_state and web_state._unsleep_override:
                time_based_sleep = False
            
            # Combine time-based sleep with override
            if not sleep_override_active:  # Only use time-based if no manual override
                in_sleep_window = time_based_sleep
            
            # Reset overrides at boundary times (only for time-based sleep)
            if web_state and (current_time_str == sleep_start or current_time_str == sleep_end):
                if not sleep_override_active:  # Don't reset if manual override is active
                    web_state._sleep_override = False
                    web_state._unsleep_override = False
        
        # Show black screen if in sleep window
        if in_sleep_window:
            # Show black screen instead of photo
            print("Sleep mode: Displaying black screen")
            action = show_black_screen(settings['display_interval'], web_state)
            
            if action == "exit":
                return
            elif action == "unsleep":
                if web_state:
                    web_state._unsleep_override = True
                    web_state._sleep_override = False  # Clear sleep override
                    print("Waking from sleep mode")
                continue
            elif action == "sleep":
                if web_state:
                    web_state._sleep_override = True
                continue
            # Otherwise continue to next iteration (normal sleep cycle)
            continue
        
        # Check internet connectivity periodically
        if current_time - last_internet_check >= internet_check_interval:
            was_offline = is_offline
            is_offline = not check_internet_connection()
            if was_offline and not is_offline:
                print("\nInternet connection restored. Resuming normal operation.")
                # Force a sync on reconnection
                last_sync_time = 0
                last_settings_check = 0
            elif not was_offline and is_offline:
                print("\nInternet connection lost. Operating in offline mode.")
            last_internet_check = current_time
        
        # Check for web setting updates
        if web_state:
            web_settings = web_state.get_all_settings()
            config_sync_mode = settings.get('config_sync_mode', 'immediate')
            
            for key, value in web_settings.items():
                if key in settings and settings[key] != value:
                    old_value = settings[key]
                    settings[key] = value
                    print(f"Web: Updated {key}: {old_value} -> {value}")
                    
                    # Handle config persistence
                    if config_sync_mode == 'immediate' and not is_offline:
                        # Update Google Drive settings folder immediately
                        try:
                            settings_folder_id = get_or_create_settings_folder(service, folder_id)
                            # Update the setting folder in Google Drive
                            if update_setting_folder(service, settings_folder_id, key, value, settings):
                                print(f"Synced {key} to Google Drive")
                            else:
                                print(f"Could not sync {key} to Google Drive")
                        except Exception as e:
                            print(f"Error syncing setting to Google Drive: {e}")
                    else:  # 'on_sync'
                        # Add to pending changes
                        web_state.add_pending_config_change(key, value)
                    
                    # Mark as updated if it affects sync/display behavior
                    if key in ['display_interval', 'sync_interval', 'shuffle', 'display_mode', 'show_captions', 'sleep_enabled', 'sleep_start_time', 'sleep_end_time']:
                        settings_updated = True
                    # Update display function if mode changed
                    if key == 'display_mode':
                        display_func = show_photo_simple if value == 'simple' else show_photo
        
        # Check for settings updates periodically
        if not is_offline and current_time - last_settings_check >= settings_check_interval:
            try:
                settings_folder_id = get_or_create_settings_folder(service, folder_id)
                # Ensure settings folders exist
                ensure_default_settings_folders(service, settings_folder_id, settings)
                # Get current settings
                new_settings, _ = get_settings_from_folders(service, settings_folder_id, settings)
                if new_settings != settings:
                    print("\nSettings updated from Google Drive folders:")
                    if new_settings['display_interval'] != settings['display_interval']:
                        print(f"Display interval: {new_settings['display_interval'] // 60} minutes")
                    if new_settings['sync_interval'] != settings['sync_interval']:
                        print(f"Sync interval: {new_settings['sync_interval'] // 60} minutes")
                    if new_settings['shuffle'] != settings['shuffle']:
                        print(f"Shuffle mode: {new_settings['shuffle']}")
                    if new_settings.get('search') != settings.get('search'):
                        print(f"Search query updated: {new_settings.get('search', '(none)')}")
                        settings_updated = True
                    settings.update(new_settings)
                    # Update web state with new settings
                    if web_state:
                        web_state.initialize_settings(settings)
            except Exception as e:
                print(f"\nError checking settings: {str(e)}")
                print("Continuing with current settings...")
            last_settings_check = current_time
            
        # Check for new photos on interval or if settings were updated
        if not is_offline and (settings_updated or current_time - last_sync_time >= settings['sync_interval']):
            print("Checking for new photos...")
            
            # Apply pending config changes during sync if using 'on_sync' mode
            if web_state and settings.get('config_sync_mode') == 'on_sync':
                pending_changes = web_state.get_pending_config_changes()
                if pending_changes:
                    try:
                        settings_folder_id = get_or_create_settings_folder(service, folder_id)
                        # Update Google Drive settings folders with pending changes
                        for key, value in pending_changes.items():
                            if update_setting_folder(service, settings_folder_id, key, value, settings):
                                print(f"Synced pending change {key} to Google Drive")
                            else:
                                print(f"Could not sync pending change {key} to Google Drive")
                        web_state.clear_pending_config_changes()
                        print("Applied pending config changes to Google Drive")
                    except Exception as e:
                        print(f"Error applying pending config changes: {e}")
            
            new_photos, all_photos = sync_drive_images(service, folder_id, local_image_folder, settings)
            last_sync_time = current_time
            
            # Update queue reference in web_state
            if web_state:
                web_state.set_queue_reference(photos_to_display)
            
            if settings_updated:
                # If settings changed, reset everything
                photos_to_display = all_photos
            current_index = 0
            photo_history = []
            already_shown.clear()
            if web_state:
                web_state.set_current_index(current_index)
                if web_state:
                    web_state.set_queue_reference(photos_to_display)
            elif new_photos:
                # Insert new photos at current position
                photos_before = photos_to_display[:current_index]
                photos_after = photos_to_display[current_index:]
                photos_to_display = photos_before + new_photos + [p for p in photos_after if p not in new_photos]
                print(f"Added {len(new_photos)} new photos at current position in the queue")
                if web_state:
                    web_state.set_queue_reference(photos_to_display)

        # Handle end of list
        if current_index >= len(photos_to_display):
            if settings['shuffle']:
                # When reshuffling, exclude photos we've already shown this cycle
                unshown_photos = [p for p in photos_to_display if p not in already_shown]
                if unshown_photos:
                    random.shuffle(unshown_photos)
                    photos_to_display = unshown_photos
                else:
                    # If all photos shown, start fresh
                    already_shown.clear()
                    photos_to_display = all_photos.copy()
                    random.shuffle(photos_to_display)
            else:
                # For non-shuffle mode, just start over
                photos_to_display = all_photos
                already_shown.clear()
            current_index = 0
            photo_history = []

        # Display current photo
        photo_name = photos_to_display[current_index]
        photo_path = os.path.join(local_image_folder, photo_name)
        if not os.path.exists(photo_path):
            current_index += 1
            if web_state:
                web_state.set_current_index(current_index)
            continue
        
        # Update web status
        if web_state:
            web_state.set_current_index(current_index)
            web_state.update_status(
                current_photo=photo_name,
                current_index=current_index,
                total_photos=len(photos_to_display),
                is_online=not is_offline,
                last_sync_time=datetime.fromtimestamp(last_sync_time).strftime('%Y-%m-%d %H:%M:%S') if last_sync_time > 0 else None
            )
            
        print(f"Showing photo: {photo_name}")
        already_shown.add(photo_name)  # Mark this photo as shown
        show_captions = settings.get('show_captions', True)
        action = display_func(photo_path, settings['display_interval'], settings['rotation'], web_state, show_captions)
        
        if action == "exit":
            return
        elif action == "reshuffle":
            already_shown.clear()  # Reset on manual reshuffle
            random.shuffle(photos_to_display)
            current_index = 0
            photo_history = []
            print("Reshuffling photos...")
            if web_state:
                web_state.set_current_index(current_index)
                web_state.set_queue_reference(photos_to_display)
        elif action == "new":
            # Force a sync check
            last_sync_time = 0
            last_settings_check = 0
        elif action == "back":
            if photo_history:
                current_index = photo_history.pop()
                if web_state:
                    web_state.set_current_index(current_index)
                if photos_to_display[current_index] in already_shown:
                    already_shown.remove(photos_to_display[current_index])
        elif action == "sleep":
            if web_state:
                web_state._sleep_override = True
                print("Keyboard: Entering sleep mode (temporary)")
            # Continue to next iteration to check sleep mode
            continue
        elif action == "unsleep":
            if web_state:
                web_state._unsleep_override = True
                web_state._sleep_override = False  # Clear sleep override
                print("Keyboard: Waking from sleep mode (temporary)")
            # Continue to next iteration to check sleep mode
            continue
        else:  # "next" or any other key
            photo_history.append(current_index)
            if len(photo_history) > 50:  # Limit history size
                photo_history.pop(0)
            current_index += 1
            if web_state:
                web_state.set_current_index(current_index)
            
            # REMOVED: Auto-sync on 'next' keypress - this was causing 10-second delays
            # Sync now only happens:
            # - On initial startup
            # - When sync_interval has elapsed (defaults to 24 hours)
            # - When manually triggered via web server
            # - When settings are updated from Google Drive

def main():
    # Move mouse to corner at startup
    move_mouse_to_corner()
    
    # Load configuration
    config = load_config()
    
    if not config['FOLDER_ID'] or config['FOLDER_ID'] == 'your_google_drive_folder_id_here':
        print("\nPlease set your Google Drive folder ID in config.txt")
        if not is_frozen():
            print("Development mode: Edit config.txt in the project root.")
        return

    # Get the correct images path
    local_image_folder = get_images_path(config)
    print(f"\nUsing images directory: {local_image_folder}")
    
    # Initialize credentials and service regardless of internet status
    creds = authenticate_google_drive()
    if not creds:
        return
        
    service = create_drive_service(creds)
    if not service:
        return
    
    # Initialize web server if enabled
    web_state = None
    web_server = None
    if config.get('WEB_ENABLED', True):
        web_state = PhotoFrameState()
        web_server = WebControlServer(web_state, port=config.get('WEB_PORT', 5000))
        web_server.start()
        print(f"\nWeb control server started on http://0.0.0.0:{config.get('WEB_PORT', 5000)}")
    
    # Convert config to settings format
    settings = {
        'display_interval': config['DISPLAY_INTERVAL'],
        'sync_interval': config['SYNC_INTERVAL'],
        'shuffle': config.get('SHUFFLE', True),
        'filter': None,
        'display_mode': config.get('DISPLAY_MODE', 'original'),  # Default to original mode if not specified
        'rotation': int(config.get('ROTATION', '0')),  # Default to 0 if not specified
        'show_captions': config.get('SHOW_CAPTIONS', 'true').lower() == 'true' if 'SHOW_CAPTIONS' in config else True,
        'sleep_enabled': config.get('SLEEP_ENABLED', False),
        'sleep_start_time': config.get('SLEEP_START_TIME', '23:00'),
        'sleep_end_time': config.get('SLEEP_END_TIME', '06:00'),
        'config_sync_mode': config.get('CONFIG_SYNC_MODE', 'immediate')
    }
    
    print(f"\nUsing display mode: {settings['display_mode']}")
    print(f"Image rotation: {settings['rotation']} degrees")
    
    # Check internet connectivity
    if not check_internet_connection():
        print("\nNo internet connection detected. Starting in offline mode...")
        # Get list of local photos
        local_photos = []
        for root, _, files in os.walk(local_image_folder):
            for file in files:
                if file != ".gitkeep":
                    rel_path = os.path.relpath(os.path.join(root, file), local_image_folder).replace('\\', '/')
                    local_photos.append(rel_path)
        
        if not local_photos:
            print("\nNo local photos found. Please ensure there are photos in the images directory.")
            return
            
        print(f"\nFound {len(local_photos)} local photos.")
        print("\nStarting photo frame with default settings:")
        print(f"Display interval: {settings['display_interval'] // 60} minutes")
        print(f"Shuffle mode: {settings['shuffle']}")
        
        # Start the photo frame with the service object (so it can recover when internet returns)
        run_digital_picture_frame(config['FOLDER_ID'], local_image_folder, service, settings, web_state)
        return
    
    # Online mode - proceed with normal startup
    print("\nInternet connection available. Starting in online mode...")
    
    # Set up settings folders in Google Drive
    settings_folder_id = get_or_create_settings_folder(service, config['FOLDER_ID'])
    ensure_default_settings_folders(service, settings_folder_id, settings)
    
    # Get any existing settings from folders
    settings, _ = get_settings_from_folders(service, settings_folder_id, settings)
    
    print("\nStarting photo frame with settings:")
    print(f"Display interval: {settings['display_interval'] // 60} minutes")
    print(f"Sync interval: {settings['sync_interval'] // 60} minutes")
    print(f"Shuffle mode: {settings['shuffle']}")
    
    run_digital_picture_frame(config['FOLDER_ID'], local_image_folder, service, settings, web_state)

if __name__ == "__main__":
    main()



