from typing import List

class WorkpieceBoard:
    """Board coordinate system (from original demo)"""

    def __init__(
        self,
        origin_pose_robot: List[float],
        spacing_m: float = 0.04,
        spacing_x_m: float = None,
        spacing_y_m: float = None,
    ):
        self.origin_pose_robot = origin_pose_robot
        # Si se proporcionan spacing_x y spacing_y los usa,
        # si no usa spacing_m para ambos (compatibilidad hacia atrás)
        self.spacing_x_m = spacing_x_m if spacing_x_m is not None else spacing_m
        self.spacing_y_m = spacing_y_m if spacing_y_m is not None else spacing_m 

    def logical_to_robot_pose(
        self,
        grid_col: int,
        grid_row: int,
        height_m: float,
        rot_vec: List[float]
    ) -> List[float]:
        x  = self.origin_pose_robot[0] + (grid_col - 1) * self.spacing_x_m
        y  = self.origin_pose_robot[1] + (grid_row - 1) * self.spacing_y_m
        z  = self.origin_pose_robot[2] + height_m
        rx, ry, rz = rot_vec[0], rot_vec[1], rot_vec[2]
        return [x, y, z, rx, ry, rz]
