from __future__ import annotations

import math

from perovskite_mcp.base_tool import MCPBaseTool
from perovskite_mcp.schemas import MCPToolInput, MCPToolOutput


class GoldschmidtToleranceFactor(MCPBaseTool):
    """Calculate the Goldschmidt tolerance factor for perovskite stability.

    The Goldschmidt tolerance factor is an empirical index for predicting
    the stability of perovskite crystal structures:

        t = (rA + rX) / (√2 * (rB + rX))

    where rA, rB, rX are the ionic radii of A, B, and X sites respectively.

    A perovskite is generally considered stable when 0.8 < t < 1.0.
    """

    tool_name = "goldschmidt_tolerance_factor"
    description = (
        "Calculate Goldschmidt tolerance factor from A, B, X ionic radii. "
        "Returns tolerance value, stability prediction, and perovskite type."
    )
    version = "0.1.0"
    category = "materials_design"

    async def execute(self, input_data: MCPToolInput) -> MCPToolOutput:
        params = input_data.parameters

        r_a = float(params.get("r_a", 0.0))
        r_b = float(params.get("r_b", 0.0))
        r_x = float(params.get("r_x", 0.0))

        if r_b + r_x == 0:
            return self._build_output(success=False, error="rB + rX must not be zero")

        sqrt2 = math.sqrt(2)
        t = (r_a + r_x) / (sqrt2 * (r_b + r_x))
        t = round(t, 4)

        is_stable = 0.8 < t < 1.0

        if t < 0.8:
            perovskite_type = "non-perovskite (t < 0.8, likely ilmenite or corundum)"
        elif t <= 1.0:
            perovskite_type = "ideal cubic perovskite (0.8 < t ≤ 1.0)"
        elif t <= 1.1:
            perovskite_type = "distorted perovskite (1.0 < t ≤ 1.1, tetragonal/orthorhombic)"
        else:
            perovskite_type = "non-perovskite (t > 1.1, likely hexagonal or layered)"

        return self._build_output(
            success=True,
            data={
                "tolerance_factor": t,
                "is_stable": is_stable,
                "perovskite_type": perovskite_type,
                "input_radii": {"r_a": r_a, "r_b": r_b, "r_x": r_x},
            },
        )
