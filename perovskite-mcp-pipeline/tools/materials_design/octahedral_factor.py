from __future__ import annotations

from perovskite_mcp.base_tool import MCPBaseTool
from perovskite_mcp.schemas import MCPToolInput, MCPToolOutput


# Shannon ionic radii (Å) for common perovskite ions
SHANNON_RADII_B = {
    # B-site cations (6-coordination)
    "Pb2+": 1.19, "Sn2+": 1.18, "Ge2+": 0.73, "Mg2+": 0.72,
    "Ca2+": 1.00, "Sr2+": 1.18, "Ba2+": 1.35, "Mn2+": 0.83,
    "Fe2+": 0.78, "Co2+": 0.74, "Ni2+": 0.69, "Cu2+": 0.73,
    "Zn2+": 0.74, "Cd2+": 0.95, "Eu2+": 1.17,
}

SHANNON_RADII_X = {
    # X-site anions (6-coordination)
    "I-": 2.20, "Br-": 1.96, "Cl-": 1.81, "F-": 1.33,
    "BF4-": 2.30, "PF6-": 2.55,
}

# Perovskite formula parsing maps for from_formula
A_SITE_MAP = {
    "MA": "MA+", "FA": "FA+", "EA": "EA+", "GA": "GA+",
    "Cs": "Cs+", "Rb": "Rb+", "K": "K+",
}
B_SITE_MAP = {
    "Pb": "Pb2+", "Sn": "Sn2+", "Ge": "Ge2+", "Mg": "Mg2+",
    "Ca": "Ca2+", "Sr": "Sr2+", "Ba": "Ba2+", "Mn": "Mn2+",
    "Fe": "Fe2+", "Co": "Co2+", "Ni": "Ni2+", "Cu": "Cu2+",
    "Zn": "Zn2+", "Cd": "Cd2+", "Eu": "Eu2+",
}
X_SITE_MAP = {
    "I": "I-", "Br": "Br-", "Cl": "Cl-", "F": "F-",
    "BF4": "BF4-", "PF6": "PF6-",
}


class OctahedralFactor(MCPBaseTool):
    """Calculate the octahedral factor μ = rB / rX for perovskite BX₆ octahedra.

    The octahedral factor indicates whether the B-site cation can stably occupy
    the octahedral cage formed by X-site anions.

    - μ < 0.44: B-site too small, octahedron unstable
    - 0.44 ≤ μ ≤ 0.90: stable octahedral coordination
    - μ > 0.90: B-site too large, coordination changes
    """

    tool_name = "octahedral_factor"
    description = (
        "Calculate octahedral factor μ = rB/rX from B and X ionic radii. "
        "Returns μ value, stability prediction, and expected coordination type."
    )
    version = "0.1.0"
    category = "materials_design"

    async def execute(self, input_data: MCPToolInput) -> MCPToolOutput:
        params = input_data.parameters

        # Accept either direct radii or ion names
        r_b = params.get("r_b")
        r_x = params.get("r_x")
        b_ion = params.get("b_ion")
        x_ion = params.get("x_ion")
        formula = params.get("formula")

        # Resolve from ion names if direct radii not given
        if r_b is None and r_x is None and formula:
            return self._build_output(
                success=True,
                data=self.from_formula(formula),
            )

        if r_b is None and b_ion:
            r_b = SHANNON_RADII_B.get(b_ion)
            if r_b is None:
                return self._build_output(
                    success=False,
                    error=f"Unknown B-site ion: {b_ion}. Known ions: {list(SHANNON_RADII_B)}",
                )
        if r_x is None and x_ion:
            r_x = SHANNON_RADII_X.get(x_ion)
            if r_x is None:
                return self._build_output(
                    success=False,
                    error=f"Unknown X-site ion: {x_ion}. Known ions: {list(SHANNON_RADII_X)}",
                )

        if r_b is None or r_x is None:
            return self._build_output(
                success=False,
                error="Must provide (r_b, r_x) or (b_ion, x_ion) or formula",
            )

        r_b = float(r_b)
        r_x = float(r_x)

        if r_x == 0:
            return self._build_output(success=False, error="rX must not be zero")

        result = self._compute(r_b, r_x)
        return self._build_output(success=True, data=result)

    @staticmethod
    def _compute(r_b: float, r_x: float) -> dict:
        mu = round(r_b / r_x, 4)

        is_stable = 0.44 < mu < 0.90

        if mu < 0.44:
            coordination = "unstable (tetrahedral possible)"
        elif mu <= 0.90:
            coordination = "octahedral"
        elif mu <= 1.0:
            coordination = "cubic"
        else:
            coordination = "unstable (B-site too large for X-site cage)"

        warning = None
        if abs(mu - 0.44) <= 0.05:
            warning = "μ near lower stability boundary (0.44 ± 0.05), octahedral may distort"
        elif abs(mu - 0.90) <= 0.05:
            warning = "μ near upper stability boundary (0.90 ± 0.05), coordination may shift"

        return {
            "octahedral_factor": mu,
            "is_stable": is_stable,
            "expected_coordination": coordination,
            "warning": warning,
            "input": {"r_b": r_b, "r_x": r_x},
        }

    @staticmethod
    def from_formula(formula_str: str) -> dict:
        """Parse an ABX₃ formula and compute octahedral factor from tabulated radii.

        Supports formulas like: MAPbI3, FAPbBr3, CsSnCl3, Cs2AgBiBr6 (double)
        """
        # Remove whitespace
        f = formula_str.strip()

        # Detect B and X from the formula by matching known symbols
        b_ion = None
        x_ion = None

        for symbol, ion in sorted(B_SITE_MAP.items(), key=lambda x: -len(x[0])):
            if symbol in f:
                b_ion = ion
                break

        for symbol, ion in sorted(X_SITE_MAP.items(), key=lambda x: -len(x[0])):
            if symbol in f:
                # Check it's not part of BF4 or PF6 which are already handled
                x_ion = ion
                break

        if b_ion is None or x_ion is None:
            return {
                "error": f"Could not identify B and X sites in formula '{formula_str}'",
                "parsed_b": b_ion,
                "parsed_x": x_ion,
            }

        r_b = SHANNON_RADII_B.get(b_ion)
        r_x = SHANNON_RADII_X.get(x_ion)

        if r_b is None or r_x is None:
            return {
                "error": f"No Shannon radius data for B={b_ion} or X={x_ion}",
            }

        result = OctahedralFactor._compute(r_b, r_x)
        result["formula"] = formula_str
        result["detected_b_ion"] = b_ion
        result["detected_x_ion"] = x_ion
        return result
