# app/core/config.py
import math

SAFE_Z = 0.50

# ========== Robot Config ==========
ROBOT_CONNECTED = True
ROBOT_IP = "192.168.1.15"  # Robot IP address
DASHBOARD_PORT = 29999
CONTROL_PORT = 30002  # Port for sending joint positions
GRIPPER_MAX_MM = 80
GRIPPER_MAX_POS = 255

INITIAL_POSE = [math.radians(angle) for angle in [-130, -90, 90, -90, -90, -30]]
INITIAL_POSE_L = [0.31215, 0.641, 0.06244, 3.127, -0.272, 0]

# ========== Debug & Mode ==========
DEBUG = False
ROBOT_MODE = "sim"  # sim, urscript, live
ROBOT_HOST = ROBOT_IP

# ========== API Config ==========
API_HOST = "127.0.0.1"
API_PORT = 8000

# ========== Logs ==========
LOG_FILE = "log.xlsx"

# ========== Participants ==========
PARTICIPANT_ORDER_FILE = "Participant_order.xlsx"
MAX_BLOCKS = 8
SAVE_PATH = "participant_data.xlsx"

# ========== Paths ==========
SCRIPT_FILE = "exported_program.script"