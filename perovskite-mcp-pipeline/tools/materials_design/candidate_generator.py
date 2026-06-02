from __future__ import annotations

import math
from itertools import product

from perovskite_mcp.base_tool import MCPBaseTool
from perovskite_mcp.schemas import MCPToolInput, MCPToolOutput

# A-site candidates (12-coordination Shannon radii, Å)
A_SITE_IONS: dict[str, float] = {
    "MA+": 2.17,   # methylammonium
    "FA+": 2.53,   # formamidinium
    "Cs+": 1.88,   # cesium
    "Rb+": 1.72,   # rubidium
    "K+": 1.64,    # potassium
    "EA+": 2.30,   # ethylammonium
    "GA+": 2.78,   # guanidinium
}

# B-site candidates (6-coordination Shannon radii, Å)
B_SITE_IONS: dict[str, float] = {
    "Pb2+": 1.19,
    "Sn2+": 1.18,
    "Ge2+": 0.73,
    "Mg2+": 0.72,
    "Ca2+": 1.00,
    "Sr2+": 1.18,
    "Ba2+": 1.35,
    "Mn2+": 0.83,
    "Fe2+": 0.78,
    "Co2+": 0.74,
    "Ni2+": 0.69,
    "Cu2+": 0.73,
    "Zn2+": 0.74,
    "Cd2+": 0.95,
    "Eu2+": 1.17,
    "Bi3+": 1.03,  # mixed valence for charge balance testing
    "Sb3+": 0.76,
}

# X-site candidates (6-coordination Shannon radii, Å)
X_SITE_IONS: dict[str, float] = {
    "I-": 2.20,
    "Br-": 1.96,
    "Cl-": 1.81,
    "F-": 1.33,
    "BF4-": 2.30,
    "PF6-": 2.55,
}

# Ion charges for charge balance calculation
A_CHARGES: dict[str, int] = {
    "MA+": 1, "FA+": 1, "Cs+": 1, "Rb+": 1, "K+": 1, "EA+": 1, "GA+": 1,
}
B_CHARGES: dict[str, int] = {
    "Pb2+": 2, "Sn2+": 2, "Ge2+": 2, "Mg2+": 2, "Ca2+": 2, "Sr2+": 2,
    "Ba2+": 2, "Mn2+": 2, "Fe2+": 2, "Co2+": 2, "Ni2+": 2, "Cu2+": 2,
    "Zn2+": 2, "Cd2+": 2, "Eu2+": 2,
    "Bi3+": 3, "Sb3+": 3,
}
X_CHARGES: dict[str, int] = {
    "I-": -1, "Br-": -1, "Cl-": -1, "F-": -1, "BF4-": -1, "PF6-": -1,
}

TOXIC_IONS = {"Pb2+", "Cd2+", "Hg2+", "Bi3+"}


class ABX3CandidateGenerator(MCPBaseTool):
    """Generate ABX₃ perovskite candidate materials by combinatorial enumeration.

    Enumerates all A-B-X combinations from built-in ion databases, validates
    charge balance, computes tolerance and octahedral factors, and ranks
    candidates by a composite stability score.
    """

    tool_name = "abx3_candidate_generator"
    description = (
        "Generate ABX₃ perovskite candidates by enumerating A/B/X ion combinations. "
        "Filters by charge balance, tolerance factor, octahedral factor, and toxicity. "
        "Returns scored and ranked candidate list."
    )
    version = "0.1.0"
    category = "materials_design"

    async def execute(self, input_data: MCPToolInput) -> MCPToolOutput:
        params = input_data.parameters

        a_ions = params.get("a_site_ions", list(A_SITE_IONS))
        b_ions = params.get("b_site_ions", list(B_SITE_IONS))
        x_ions = params.get("x_site_ions", list(X_SITE_IONS))
        charge_balanced_only = params.get("charge_balanced_only", True)
        filters = params.get("filters", {})

        # Resolve ion names to radii; skip unknown ions
        a_ions = [i for i in a_ions if i in A_SITE_IONS]
        b_ions = [i for i in b_ions if i in B_SITE_IONS]
        x_ions = [i for i in x_ions if i in X_SITE_IONS]

        if not a_ions or not b_ions or not x_ions:
            return self._build_output(
                success=False,
                error="At least one valid ion required for each A/B/X site",
            )

        tf_range = filters.get("tolerance_factor_range", [0.8, 1.0])
        of_range = filters.get("octahedral_factor_range", [0.44, 0.90])
        exclude_toxic = filters.get("exclude_toxic", False)

        filter_stats = {"initial": 0, "charge_balance_excluded": 0, "tf_excluded": 0,
                        "of_excluded": 0, "toxic_excluded": 0}

        candidates = []

        for a, b, x in product(a_ions, b_ions, x_ions):
            filter_stats["initial"] += 1

            # Charge balance: A+B+3X = 0
            charge = A_CHARGES.get(a, 0) + B_CHARGES.get(b, 0) + 3 * X_CHARGES.get(x, 0)
            is_balanced = charge == 0
            if charge_balanced_only and not is_balanced:
                filter_stats["charge_balance_excluded"] += 1
                continue

            # Compute tolerance factor t = (rA + rX) / (√2 * (rB + rX))
            r_a = A_SITE_IONS[a]
            r_b = B_SITE_IONS[b]
            r_x = X_SITE_IONS[x]
            tf = (r_a + r_x) / (math.sqrt(2) * (r_b + r_x))
            tf = round(tf, 4)

            # Compute octahedral factor μ = rB / rX
            mu = round(r_b / r_x, 4)

            # Filter by tolerance factor
            if not (tf_range[0] <= tf <= tf_range[1]):
                filter_stats["tf_excluded"] += 1
                continue

            # Filter by octahedral factor
            if not (of_range[0] <= mu <= of_range[1]):
                filter_stats["of_excluded"] += 1
                continue

            # Toxicity filter
            has_toxic = b in TOXIC_IONS
            if exclude_toxic and has_toxic:
                filter_stats["toxic_excluded"] += 1
                continue

            # Composite score: tf closeness to 1.0 + mu closeness to 0.7 + non-toxic bonus
            tf_score = 1.0 - abs(tf - 1.0) / 0.2  # 0 at abs(tf-1.0)=0.2
            mu_score = 1.0 - abs(mu - 0.7) / 0.35  # 0 at abs(mu-0.7)=0.35
            toxic_penalty = 0.0 if not has_toxic else 0.3
            score = round(max(0, tf_score) * 0.5 + max(0, mu_score) * 0.3 + (0.2 if not has_toxic else 0.0), 4)

            formula = f"{a.replace('+', '').replace('-', '')}{b.replace('+', '').replace('-', '')}{x.replace('-', '')}3"

            candidates.append({
                "formula": formula,
                "a_site": a, "b_site": b, "x_site": x,
                "tolerance_factor": tf,
                "octahedral_factor": mu,
                "is_charge_balanced": is_balanced,
                "contains_toxic_elements": has_toxic,
                "score": score,
            })

        # Sort by score descending
        candidates.sort(key=lambda c: c["score"], reverse=True)

        filtered_count = len(candidates)

        return self._build_output(
            success=True,
            data={
                "candidates": candidates,
                "total_generated": filter_stats["initial"],
                "filtered_count": filtered_count,
                "filter_summary": {
                    "initial_combinations": filter_stats["initial"],
                    "charge_balance_excluded": filter_stats["charge_balance_excluded"],
                    "tolerance_factor_excluded": filter_stats["tf_excluded"],
                    "octahedral_factor_excluded": filter_stats["of_excluded"],
                    "toxic_excluded": filter_stats["toxic_excluded"],
                    "final_count": filtered_count,
                },
            },
        )
