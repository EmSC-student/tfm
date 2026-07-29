import logging
import threading
import time
from typing import List, Optional, Dict, Any

import dashboard_client
import rtde_control
import rtde_receive

from app.core.config import DASHBOARD_PORT, GRIPPER_MAX_MM, GRIPPER_MAX_POS, ROBOT_IP, INITIAL_POSE
from app.services.robot_heartbeat import RobotHeartbeat
from robotiq_gripper import RobotiqGripper

logger = logging.getLogger(__name__)
robot_lock = threading.Lock()


class RobotAdapter:
    def __init__(self, host: str = ROBOT_IP, mode: str = "sim"):
        self.robot: Optional[rtde_control.RTDEControlInterface] = None
        self.robot_state: Optional[rtde_receive.RTDEReceiveInterface] = None
        self.robot_dashboard: Optional[dashboard_client.DashboardClient] = None
        self.gripper: Optional[RobotiqGripper] = None

        self.host = host
        self.mode = mode
        self.heartbeat: Optional[RobotHeartbeat] = None
        self._last_dashboard_connected = False
        self._last_control_connected = False
        self._last_receiver_connected = False

    # ---------------------- Initialization ----------------------

    def initialize_robot(self):
        try:
            if self.mode != "live":
                return {"status": "success"}

            if self.robot is not None:
                logger.info("ℹ️ Robot already connected")
                return {"status": "success"}

            logging.getLogger('robotData').setLevel(logging.CRITICAL)
            logging.getLogger('robotEvent').setLevel(logging.CRITICAL)
            logging.getLogger('URBasic').setLevel(logging.CRITICAL)

            self.robot_dashboard = dashboard_client.DashboardClient(self.host, port=DASHBOARD_PORT)
            self.robot_dashboard.connect()
            time.sleep(2)
            self.robot_dashboard.powerOn()
            time.sleep(2)
            self.robot_dashboard.brakeRelease()
            time.sleep(2)
            self.robot_dashboard.unlockProtectiveStop()
            time.sleep(2)

            self.robot = rtde_control.RTDEControlInterface(self.host, frequency = 125)
            self.robot.setWatchdog(0.1)
            self.robot.reuploadScript()
            time.sleep(1)

            self.robot_state = rtde_receive.RTDEReceiveInterface(self.host, frequency = 125)

            self.gripper = RobotiqGripper()
            self.gripper.connect(self.host, 63352)
            self.gripper.activate()
            time.sleep(5)
            self.movej(INITIAL_POSE, 0.3, 0.4)

            logger.info(f"✅ Robot and gripper connected: {self.host}")
            # Heartbeat initialisieren und starten
            self.heartbeat = RobotHeartbeat(adapter=self, robot_lock=robot_lock, interval_sec=0.05)
            self.start_heartbeat()
            return {"status": "success"}
        except Exception as e:
            logger.error(f"❌ Robot initialization failed: {e}")
            self.robot = None
            return {"status": "error", "message": str(e)}

    # ---------------------- Motion ----------------------

    def movel(self, pose: List[float], a, v) -> bool:
        if self.mode == "sim":
            logger.info(f"[SIM] movel → {pose}")
            time.sleep(0.5)
            return True

        try:
            with robot_lock:
                self.robot.moveL(pose, a, v)
            return True
        except Exception as e:
            logger.error(f"movel failed: {e}")
            return False

    def movej(self, joints: List[float], a, v) -> bool:
        if self.mode == "sim":
            logger.info(f"[SIM] movej → {joints}")
            time.sleep(0.5)
            return True

        try:
            with robot_lock:
                self.robot.moveJ(joints, a, v)
            return True
        except Exception as e:
            logger.error(f"movej failed: {e}")
            return False

    def stop_motion(self):
        """Emergency stop immediately"""
        if self.mode == "sim":
            logger.info("[SIM] Stop Motion")
        try:
            if self.mode == "live" and self.robot:
                with robot_lock:
                    self.robot.stopJ(a=2.0)
                logger.warning("🛑 Emergency robot stop issued")
        except Exception as e:
            logger.error(f"stop_motion failed: {e}")

    # ---------------------- Gripper ----------------------

    def mm_to_pos(self, mm: float) -> int:
        mm = max(0, min(65, mm))
        return int((1 - (mm / GRIPPER_MAX_MM)) * GRIPPER_MAX_POS)

    def close_gripper(self, mm: float = 0) -> bool:
        if self.mode == "sim":
            logger.info("[SIM] gripper close")
            return True

        try:
            pos = self.mm_to_pos(mm)
            with robot_lock:
                self.gripper.move_and_wait_for_pos(pos, 50, 155)
            return True
        except Exception as e:
            logger.error(f"close_gripper failed: {e}")
            return False

    def open_gripper(self, mm: float = GRIPPER_MAX_MM) -> bool:
        if self.mode == "sim":
            logger.info("[SIM] gripper open")
            return True

        try:
            pos = self.mm_to_pos(mm)
            with robot_lock:
                self.gripper.move_and_wait_for_pos(pos, 255, 255)
            return True
        except Exception as e:
            logger.error(f"open_gripper failed: {e}")
            return False

    # ---------------------- State ----------------------

    def get_tcp_pose(self) -> List[float]:
        """Returns [x,y,z,rx,ry,rz]"""
        if self.mode == "sim":
            return [0, 0, 0, 0, 0, 0]


        return list(self.robot_state.getActualTCPPose())

    def is_in_safety_stop(self) -> bool:
        if self.mode != "live" or not self.robot_state:
            return False

        try:
            safety = self.robot_state.getSafetyMode()
            logger.info(f"[SIM] Safety mode: {safety}")
            # https://sdurobotics.gitlab.io/ur_rtde/api/api.html#_CPPv4N7ur_rtde20RTDEReceiveInterface19getSafetyStatusBitsEv
            # Safety status bits Bits 0-10: Is normal mode | Is reduced mode | Is protective stopped | Is recovery mode | Is safeguard stopped | Is system emergency stopped | Is robot emergency stopped | Is emergency stopped | Is violation | Is fault | Is stopped due to safety
            return safety not in (0, 1, 2) # 0 = normal, 1 = reduced, other values indicate protective stop or other safety states
        except Exception:
            return False

    # ----------------- Robot Status -----------------
    def get_robot_status(self) -> Dict[str, Any]:
        if self.mode == "sim":
            logger.info("[SIM] Status requested")
            status = {
                "robot_mode": "simulation",
                "safety_mode": "",
            }
            return status
        try:
            if self.robot is None:
                return {"connected": False, "error": "Robot not initialized"}

            robot_status_obj = self.robot_state.getRobotMode()
            safety_status_obj = self.robot_state.getSafetyMode()

            status = {
                "robot_mode": self._object_to_dict(robot_status_obj),
                "safety_mode": self._object_to_dict(safety_status_obj),
            }
            logger.info(status)
            return status

        except Exception as e:
            logger.error(f"❌ Failed to read robot status: {e}")
            return {"connected": False, "error": str(e)}

    def _object_to_dict(self, obj) -> Dict[str, Any]:
        """Convert URBasic status object to dictionary"""
        if isinstance(obj, dict):
            return obj
        # Wenn das Objekt `__dict__` hat
        if hasattr(obj, '__dict__'):
            return vars(obj)
        # Fallback
        return {"value": str(obj)}
    # ---------------------- Recovery ----------------------

    def unlock_protective_stop(self):
        """Unlock protective stop via dashboard"""
        if self.mode == "sim":
            logger.info("Unlock protective stop [SIM]")
            return True

        self.robot_dashboard.unlockProtectiveStop()
        time.sleep(2)
        self.robot.reuploadScript()
        self.control_reconnect()

        return None

    def reset_error(self):
        """Reset robot errors"""
        if self.mode == "sim":
            logger.info("[SIM] Robot error reset")
            return True

        if self.mode == "live" and self.robot:
            with robot_lock:
                self.robot.reuploadScript()
        return None

    def disconnect(self):
        """Disconnect robot """
        if self.mode == "sim":
            logger.info("[SIM] Robot disconnected")
            return True

        if self.mode == "live" and self.robot_state:
            with robot_lock:
                self.robot_state.disconnect()
        return None

    def restart_robot(self) -> bool:
        """Attempt to restart robot"""
        if self.mode == "sim":
            logger.info("[SIM] Robt restarted")
            return True

        try:
            logger.info("🔄 Attempting to restart robot...")

            self.robot_dashboard.stop()
            time.sleep(2)
            self.robot_dashboard.powerOff()
            time.sleep(2)
            self.robot_dashboard.powerOn()
            time.sleep(2)
            self.robot_dashboard.brakeRelease()
            time.sleep(2)

            logger.info("✅ Robot restart successful")
            return True
        except Exception as e:
            logger.error(f"❌ Robot restart failed: {e}")
            return False

    def control_reconnect(self):
        if not self.robot or not hasattr(self.robot, "isConnected"):
            return
        is_connected = self.robot.isConnected()
        if not is_connected:
            self._last_control_connected = False
            logger.warning("🔄 RTDE control disconnected, attempting to reconnect...")
            try:
                self.robot.reconnect()
                self.robot.reuploadScript()
                logger.info("✅ RTDE control reconnected")
                self._last_control_connected = True
            except Exception as e:
                logger.error(f"❌ RTDE control reconnect failed: {e}")
        elif not self._last_control_connected:
            logger.info("✅ RTDE control connected")
            self._last_control_connected = True

    def control_script(self):
        if not self.robot or not hasattr(self.robot, "isConnected"):
            return
        if not self.robot_state.getRuntimeState() != 1:
            logger.warning("🔄 RTDE control script is not running, attempting to reconnect...")
            try:
                self.robot.reuploadScript()
                logger.info("✅ RTDE control script again running")
            except Exception as e:
                logger.error(f"❌ RTDE control scrip failed: {e}")
        else:
            logger.debug("RTDE control script running")

    def receiver_reconnect(self):
        try:
            if not self.robot_state or not hasattr(self.robot_state, "isConnected"):
                self.robot_state = None
                raise RuntimeError("RTDE receive interface is not initialized")

            is_connected = self.robot_state.isConnected()
        except Exception:
            is_connected = False

        if not is_connected:
            self._last_receiver_connected = False
            logger.warning("🔄 RTDE receiver disconnected, attempting to reconnect...")
            try:
                if self.robot_state is None or not hasattr(self.robot_state, "reconnect"):
                    self.robot_state = rtde_receive.RTDEReceiveInterface(self.host, frequency=125)
                else:
                    self.robot_state.reconnect()
                logger.info("✅ RTDE receiver reconnected")
                self._last_receiver_connected = True
            except Exception as e:
                logger.error(f"❌ RTDE receiver reconnect failed: {e}")
                try:
                    if self.robot_state is not None:
                        self.robot_state.disconnect()
                except Exception:
                    pass
                self.robot_state = None
        elif not self._last_receiver_connected:
            logger.info("✅ RTDE receiver connected")
            self._last_receiver_connected = True

    def dashboard_reconnect(self):
        if not self.robot_dashboard or not hasattr(self.robot_dashboard, "isConnected"):
            return
        is_connected = self.robot_dashboard.isConnected()
        if not is_connected:
            self._last_dashboard_connected = False
            logger.warning("🔄 Dashboard disconnected, attempting to reconnect...")
            try:
                self.robot_dashboard.reconnect()
                logger.info("✅ Dashboard reconnected")
                self._last_dashboard_connected = True
            except Exception as e:
                logger.error(f"❌ Dashboard reconnect failed: {e}")
        elif not self._last_dashboard_connected:
            logger.info("✅ Dashboard connected")
            self._last_dashboard_connected = True

    # ---------------------- Heartbeat ----------------------

    def start_heartbeat(self):
        if self.mode != "live":
            return
        if not self.heartbeat:
            self.heartbeat = RobotHeartbeat(adapter=self, robot_lock=robot_lock, interval_sec=0.05)
        self.heartbeat.start()

    def stop_heartbeat(self):
        if self.heartbeat:
            self.heartbeat.stop()

    # ---------------------- Dashboard ----------------------
