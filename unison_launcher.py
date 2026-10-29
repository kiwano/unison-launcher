#!/usr/bin/env python3
"""
Unison Profile Launcher - ncurses interface for managing Unison sync profiles
"""

import curses
import os
import signal
import subprocess
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Tuple


class UnisonLauncher:
    def __init__(self):
        self.unison_dir = Path.home() / '.unison'
        self.history_file = self.unison_dir / '.launcher_history.tsv'
        self.config_file = self.unison_dir / 'launcher.conf'
        self.profiles: List[str] = []
        self.history: Dict[str, float] = {}
        self.selected = 0
        
        # Default colors (can be overridden by config)
        self.colors = {
            'title_fg': curses.COLOR_WHITE,
            'title_bg': curses.COLOR_BLACK,
            'normal_fg': curses.COLOR_WHITE,
            'normal_bg': curses.COLOR_BLACK,
            'selected_fg': curses.COLOR_BLACK,
            'selected_bg': curses.COLOR_WHITE,
            'instructions_fg': curses.COLOR_CYAN,
            'instructions_bg': curses.COLOR_BLACK,
        }
        
    def load_config(self) -> None:
        """Load color configuration from config file"""
        if not self.config_file.exists():
            return
            
        color_names = {
            'black': curses.COLOR_BLACK,
            'red': curses.COLOR_RED,
            'green': curses.COLOR_GREEN,
            'yellow': curses.COLOR_YELLOW,
            'blue': curses.COLOR_BLUE,
            'magenta': curses.COLOR_MAGENTA,
            'cyan': curses.COLOR_CYAN,
            'white': curses.COLOR_WHITE,
        }
        
        try:
            with open(self.config_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    if '=' in line:
                        key, value = line.split('=', 1)
                        key = key.strip()
                        value = value.strip().lower()
                        
                        if key in self.colors and value in color_names:
                            self.colors[key] = color_names[value]
        except IOError:
            pass
    
    def init_colors(self) -> None:
        """Initialize curses color pairs based on config"""
        curses.start_color()
        curses.use_default_colors()
        
        # Define color pairs
        curses.init_pair(1, self.colors['title_fg'], self.colors['title_bg'])
        curses.init_pair(2, self.colors['normal_fg'], self.colors['normal_bg'])
        curses.init_pair(3, self.colors['selected_fg'], self.colors['selected_bg'])
        curses.init_pair(4, self.colors['instructions_fg'], self.colors['instructions_bg'])
        
    def load_profiles(self) -> None:
        """Load all .prf files from ~/.unison directory"""
        if not self.unison_dir.exists():
            self.profiles = []
            return
            
        self.profiles = sorted([
            f.stem for f in self.unison_dir.glob('*.prf')
        ])
        
        # Keep selection in bounds after refresh
        if self.selected >= len(self.profiles):
            self.selected = max(0, len(self.profiles) - 1)
        
    def load_history(self) -> None:
        """Load the last run timestamps from TSV history file"""
        if self.history_file.exists():
            try:
                with open(self.history_file, 'r') as f:
                    for line in f:
                        line = line.strip()
                        if line and '\t' in line:
                            profile, timestamp = line.split('\t', 1)
                            try:
                                self.history[profile] = float(timestamp)
                            except ValueError:
                                # Skip malformed lines
                                pass
            except IOError:
                self.history = {}
        else:
            self.history = {}
    
    def save_history(self, profile: str) -> None:
        """Save the current timestamp for a profile"""
        timestamp = datetime.now().timestamp()
        self.history[profile] = timestamp
        try:
            with open(self.history_file, 'w') as f:
                for prof, ts in sorted(self.history.items()):
                    f.write(f"{prof}\t{ts}\n")
        except IOError:
            # If we can't save history, just continue
            pass
    
    def run_unison(self, profile: str) -> Tuple[bool, bool]:
        """Run unison with the specified profile.

        Returns (succeeded, cancelled). Ctrl-C stops unison but not the
        launcher: the terminal sends SIGINT to both, so we catch it here
        and let unison handle its own copy.
        """
        cancelled = False

        def on_sigint(signum, frame):
            nonlocal cancelled
            cancelled = True

        # A Python handler (unlike SIG_IGN) resets to the default in the
        # child, so unison still dies on Ctrl-C.
        old_handler = signal.signal(signal.SIGINT, on_sigint)
        try:
            result = subprocess.run(
                ['unison', '-auto', profile],
                check=False
            )
            return result.returncode == 0, cancelled
        except Exception:
            return False, cancelled
        finally:
            signal.signal(signal.SIGINT, old_handler)
    
    def draw_menu(self, stdscr) -> None:
        """Draw the profile selection menu"""
        stdscr.clear()
        height, width = stdscr.getmaxyx()
        
        # Draw title
        title = "Unison Profile Launcher"
        stdscr.addstr(0, (width - len(title)) // 2, title, 
                     curses.color_pair(1) | curses.A_BOLD)
        
        # Draw instructions
        instructions = "↑/↓: Navigate | Enter: Run | r: Refresh | q: Quit"
        stdscr.addstr(1, (width - len(instructions)) // 2, instructions,
                     curses.color_pair(4))
        
        # Draw separator
        stdscr.addstr(2, 0, "─" * width)
        
        # Display area starts here
        start_row = 3
        
        # Calculate visible range (scrolling support)
        max_visible = height - start_row - 1
        if len(self.profiles) > max_visible:
            # Implement scrolling
            if self.selected < max_visible // 2:
                visible_start = 0
            elif self.selected >= len(self.profiles) - max_visible // 2:
                visible_start = len(self.profiles) - max_visible
            else:
                visible_start = self.selected - max_visible // 2
            visible_end = visible_start + max_visible
        else:
            visible_start = 0
            visible_end = len(self.profiles)
        
        # Draw profiles
        if not self.profiles:
            no_profiles = "No profiles found in ~/.unison/"
            stdscr.addstr(start_row, (width - len(no_profiles)) // 2, no_profiles,
                         curses.color_pair(2))
        else:
            for idx in range(visible_start, min(visible_end, len(self.profiles))):
                profile = self.profiles[idx]
                timestamp = self.history.get(profile)
                
                # Format timestamp if it exists
                if timestamp:
                    dt = datetime.fromtimestamp(timestamp)
                    last_run = dt.strftime('%Y-%m-%d %H:%M:%S')
                else:
                    last_run = ""
                
                # Calculate positions
                row = start_row + (idx - visible_start)
                
                # Format the line
                max_profile_len = width - 25  # Leave space for timestamp
                if len(profile) > max_profile_len:
                    display_profile = profile[:max_profile_len-3] + "..."
                else:
                    display_profile = profile
                
                # Create the display line
                if last_run:
                    line = f"{display_profile:<{max_profile_len}} {last_run}"
                else:
                    line = display_profile
                
                # Ensure line fits in width
                if len(line) > width - 4:
                    line = line[:width-4]
                
                # Draw with highlight if selected
                if idx == self.selected:
                    stdscr.addstr(row, 2, line, curses.color_pair(3) | curses.A_REVERSE)
                else:
                    stdscr.addstr(row, 2, line, curses.color_pair(2))
        
        stdscr.refresh()
    
    def main_loop(self, stdscr) -> None:
        """Main event loop"""
        # Setup curses
        curses.curs_set(0)  # Hide cursor
        stdscr.keypad(True)  # Enable keypad mode
        
        # Load configuration and initialize colors
        self.load_config()
        self.init_colors()
        
        # Load data
        self.load_profiles()
        self.load_history()
        
        while True:
            self.draw_menu(stdscr)
            
            if not self.profiles:
                # No profiles, just wait for quit or refresh
                key = stdscr.getch()
                if key in (ord('q'), ord('Q'), 27):  # q or ESC
                    break
                elif key in (ord('r'), ord('R')):  # r for refresh
                    self.load_profiles()
                continue
            
            # Get user input
            key = stdscr.getch()
            
            if key == curses.KEY_UP and self.selected > 0:
                self.selected -= 1
            elif key == curses.KEY_DOWN and self.selected < len(self.profiles) - 1:
                self.selected += 1
            elif key == curses.KEY_HOME:
                self.selected = 0
            elif key == curses.KEY_END:
                self.selected = len(self.profiles) - 1
            elif key in (ord('r'), ord('R')):  # r for refresh
                self.load_profiles()
                self.load_history()
            elif key in (curses.KEY_ENTER, 10, 13):  # Enter key
                profile = self.profiles[self.selected]
                
                # Clear screen and run unison
                stdscr.clear()
                stdscr.refresh()
                curses.endwin()
                
                # Run unison
                print(f"\nRunning: unison {profile}\n")
                print("=" * 60)
                success, cancelled = self.run_unison(profile)
                print("=" * 60)

                if cancelled:
                    print(f"\n✗ Cancelled: {profile}")
                elif success:
                    print(f"\n✓ Successfully completed: {profile}")
                    self.save_history(profile)
                else:
                    print(f"\n✗ Failed to complete: {profile}")
                
                print("\nPress any key to return to launcher...")
                
                # Wait for any key press
                # Use raw terminal input to catch any key
                import termios
                import tty
                import sys
                
                fd = sys.stdin.fileno()
                old_settings = termios.tcgetattr(fd)
                try:
                    tty.setraw(fd)
                    sys.stdin.read(1)
                finally:
                    termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
                
                # Restore curses
                stdscr = curses.initscr()
                curses.noecho()
                curses.cbreak()
                stdscr.keypad(True)
                curses.curs_set(0)
                
                # Reinitialize colors after restoring curses
                self.init_colors()
                
            elif key in (ord('q'), ord('Q'), 27):  # q or ESC
                break
    
    def run(self) -> None:
        """Entry point - setup curses and run main loop"""
        try:
            curses.wrapper(self.main_loop)
        except KeyboardInterrupt:
            pass


def main():
    launcher = UnisonLauncher()
    launcher.run()


if __name__ == '__main__':
    main()
