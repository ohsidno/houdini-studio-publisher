import os
import re
import json
import sqlite3
import getpass
import urllib.request
import ssl
from datetime import datetime
import hou
from PySide2 import QtWidgets, QtCore, QtGui

# --- PIPELINE CONFIGURATION ---
STUDIO_ROOT = "YOUR FOLDER PATH"
CONFIG_PATH = f"{STUDIO_ROOT}/studio_config.json"
DATABASE_PATH = f"{STUDIO_ROOT}/pipeline_tracking.db"
DISCORD_WEBHOOK_URL = "PASTE YOUR URL" # Discord Webhook link

class AdvancedPublisherUI(QtWidgets.QWidget):
    def __init__(self):
        super(AdvancedPublisherUI, self).__init__()
        self.setParent(hou.qt.mainWindow(), QtCore.Qt.Window)
        self.setWindowTitle("Studio Publisher [Config, QA, Env, Microservices]")
        self.resize(650, 450)
        
        # 1. Load the Studio JSON Config
        self.config = self.load_studio_config()
        
        self.init_database()
        self.build_ui()
        self.populate_dynamic_projects()
        self.refresh_database_view()

    # --- NEW: JSON CONFIGURATION MANAGER ---
    def load_studio_config(self):
        """Reads rules from a JSON file. If it doesn't exist, builds a default one."""
        os.makedirs(STUDIO_ROOT, exist_ok=True)
        if not os.path.exists(CONFIG_PATH):
            default_config = {
                "studio_name": "MockStudio London",
                "required_fps": 24.0,
                "departments": ["Modeling", "Rigging", "FX", "Lighting", "LookDev", "Animation"],
                "enforce_network_paths": True
            }
            with open(CONFIG_PATH, 'w') as f:
                json.dump(default_config, f, indent=4)
                
        with open(CONFIG_PATH, 'r') as f:
            return json.load(f)

    def build_ui(self):
        main_layout = QtWidgets.QVBoxLayout(self)
        self.tabs = QtWidgets.QTabWidget()
        self.tab_publish = QtWidgets.QWidget()
        self.tab_tracker = QtWidgets.QWidget()
        self.tabs.addTab(self.tab_publish, "📤 Publish Asset")
        self.tabs.addTab(self.tab_tracker, "📊 Production Tracker")
        main_layout.addWidget(self.tabs)

        # --- TAB 1: PUBLISHER ---
        pub_layout = QtWidgets.QVBoxLayout(self.tab_publish)
        self.proj_combo = QtWidgets.QComboBox()
        pub_layout.addWidget(QtWidgets.QLabel("Select Project (Auto-scanned):"))
        pub_layout.addWidget(self.proj_combo)

        self.asset_input = QtWidgets.QLineEdit()
        self.asset_input.setPlaceholderText("e.g. Hero_Vehicle")
        pub_layout.addWidget(QtWidgets.QLabel("Asset Name:"))
        pub_layout.addWidget(self.asset_input)

        self.dept_combo = QtWidgets.QComboBox()
        # NEW: Load departments dynamically from the JSON file!
        self.dept_combo.addItems(self.config["departments"])
        pub_layout.addWidget(QtWidgets.QLabel("Department:"))
        pub_layout.addWidget(self.dept_combo)

        self.publish_btn = QtWidgets.QPushButton("RUN QA & PUBLISH")
        self.publish_btn.setStyleSheet("background-color: #2b6cb0; color: white; font-weight: bold; padding: 12px;")
        self.publish_btn.clicked.connect(self.execute_publish)
        pub_layout.addWidget(self.publish_btn)
        pub_layout.addStretch()

        # --- TAB 2: TRACKER ---
        trk_layout = QtWidgets.QVBoxLayout(self.tab_tracker)
        self.db_table = QtWidgets.QTableWidget(0, 6)
        self.db_table.setHorizontalHeaderLabels(["Date", "Artist", "Project", "Asset", "Dept", "Version"])
        self.db_table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.db_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        trk_layout.addWidget(self.db_table)
        self.refresh_btn = QtWidgets.QPushButton("🔄 Refresh Database")
        self.refresh_btn.clicked.connect(self.refresh_database_view)
        trk_layout.addWidget(self.refresh_btn)

    def populate_dynamic_projects(self):
        self.proj_combo.clear()
        folders = [f for f in os.listdir(STUDIO_ROOT) if os.path.isdir(os.path.join(STUDIO_ROOT, f))]
        self.proj_combo.addItems(folders if folders else ["No Projects Found"])

    def init_database(self):
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS publishes 
            (id INTEGER PRIMARY KEY, timestamp TEXT, artist TEXT, project TEXT, asset TEXT, department TEXT, version TEXT, file_path TEXT)''')
        conn.commit()
        conn.close()

    def refresh_database_view(self):
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT timestamp, artist, project, asset, department, version FROM publishes ORDER BY id DESC")
            records = cursor.fetchall()
        except sqlite3.OperationalError:
            records = []
        conn.close()
        self.db_table.setRowCount(len(records))
        for row_idx, row_data in enumerate(records):
            for col_idx, cell_data in enumerate(row_data):
                self.db_table.setItem(row_idx, col_idx, QtWidgets.QTableWidgetItem(str(cell_data)))

    # --- NEW: DEPENDENCY TRACKER & ADVANCED QA ---
    def run_sanity_check(self):
        # 1. Config FPS Check
        target_fps = self.config["required_fps"]
        if hou.fps() != target_fps:
            return False, f"FPS is {hou.fps()}. Studio JSON config requires {target_fps} FPS."
        
        # 2. Network Dependency Check (Texture Catcher)
        if self.config["enforce_network_paths"]:
            for node in hou.node('/').allSubChildren():
                # Check nodes that usually load external files
                if node.type().name() in ['file', 'alembic', 'texture']:
                    file_parm = node.parm('file')
                    if file_parm:
                        path = file_parm.evalAsString()
                        # If the path points to a C:/ drive but NOT our MockStudio server
                        if path and ":" in path and STUDIO_ROOT not in path.replace('\\', '/'):
                            return False, f"ILLEGAL LOCAL FILE DETECTED:\n{node.path()} is pointing to:\n{path}\n\nMove this file to {STUDIO_ROOT}!"
        return True, "Passed"

    # --- THE NATIVE HOUDINI THUMBNAIL GENERATOR ---
    def capture_thumbnail(self, save_path):
        """Uses Houdini's native Flipbook API to capture the 3D viewport."""
        try:
            # 1. Get the current Houdini workspace and find the 3D viewer
            desktop = hou.ui.curDesktop()
            scene_viewer = desktop.paneTabOfType(hou.paneTabType.SceneViewer)
            
            if scene_viewer:
                # 2. Clone the default flipbook settings so we don't mess up the artist's preferences
                settings = scene_viewer.flipbookSettings().stash()
                
                # 3. Configure it to be silent (Do not open the MPlay window!)
                settings.outputToMPlay(False)
                settings.output(save_path)
                
                # 4. Set it to a small thumbnail resolution
                settings.resolution((640, 360))
                
                # 5. Tell it to only capture the exact frame we are currently on
                curr_frame = hou.frame()
                settings.frameRange((curr_frame, curr_frame))
                
                # 6. Execute the silent capture
                scene_viewer.flipbook(scene_viewer.curViewport(), settings)
            else:
                print("No 3D viewport found to capture.")
                
        except Exception as e:
            print(f"Thumbnail failed: {e}")

    def send_discord_notification(self, artist, project, asset, dept, version):
        if not DISCORD_WEBHOOK_URL or "YOUR_WEBHOOK" in DISCORD_WEBHOOK_URL: return 
        message = f"✅ **PUBLISHED** | `{project}` | `{asset}` ({dept}) | **{version}** | *by {artist}*"
        data = json.dumps({"content": message}).encode('utf-8')
        headers = {'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'}
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        try: urllib.request.urlopen(urllib.request.Request(DISCORD_WEBHOOK_URL, data=data, headers=headers), context=ctx)
        except Exception: pass

    def get_next_version(self, directory, base_name):
        if not os.path.exists(directory): return "v001"
        files = os.listdir(directory)
        versions = [int(re.search(r'_v(\d+)', f).group(1)) for f in files if f.startswith(base_name) and f.endswith(".hip") and re.search(r'_v(\d+)', f)]
        return f"v{max(versions) + 1:03d}" if versions else "v001"

    def execute_publish(self):
        project = self.proj_combo.currentText()
        if project == "No Projects Found": return hou.ui.displayMessage("Create a project in C:/MockStudio first!")
        asset = self.asset_input.text().replace(" ", "_")
        dept = self.dept_combo.currentText()
        artist = getpass.getuser()

        if not asset: return hou.ui.displayMessage("Enter an Asset Name.", severity=hou.severityType.Error)

        # 1. Advanced QA Check
        passed, error_msg = self.run_sanity_check()
        if not passed: return hou.ui.displayMessage(f"QA FAILED:\n\n{error_msg}", severity=hou.severityType.Error)

        save_dir = f"{STUDIO_ROOT}/{project}/Assets/{asset}/{dept}"
        base_name = f"{project}_{asset}_{dept}"
        version = self.get_next_version(save_dir, base_name)
        
        final_hip_path = f"{save_dir}/{base_name}_{version}.hip"
        final_img_path = f"{save_dir}/{base_name}_{version}_thumbnail.png"

        try:
            os.makedirs(save_dir, exist_ok=True)
            
            # 2. Core Execution (Save file, take picture, log DB, send Discord)
            hou.hipFile.save(final_hip_path)
            self.capture_thumbnail(final_img_path)
            
            conn = sqlite3.connect(DATABASE_PATH)
            conn.execute('INSERT INTO publishes (timestamp, artist, project, asset, department, version, file_path) VALUES (?, ?, ?, ?, ?, ?, ?)', 
                         (datetime.now().strftime("%Y-%m-%d %H:%M"), artist, project, asset, dept, version, final_hip_path))
            conn.commit()
            conn.close()
            
            self.send_discord_notification(artist, project, asset, dept, version)
            
            # 3. NEW: Environment Variable Injection
            # This locks the artist's scene into the new server path
            hou.putenv("JOB", save_dir)
            
            self.refresh_database_view()
            hou.ui.displayMessage(f"SUCCESS!\nSaved: {version}\nEnvironment $JOB set to:\n{save_dir}")
        except Exception as e:
            hou.ui.displayMessage(f"ERROR: {str(e)}", severity=hou.severityType.Error)

# --- Launch Code ---
win = None
def launch():
    global win
    if win is None: win = AdvancedPublisherUI()
    win.show()