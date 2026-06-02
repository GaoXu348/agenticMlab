"""
Perovskite MCP Pipeline — MCP tool encapsulation framework for perovskite research.

Available tools (5 registered):
  - goldschmidt_tolerance_factor     Tolerance factor t = (rA+rX)/(√2·(rB+rX))
  - octahedral_factor                Octahedral factor μ = rB/rX
  - abx3_candidate_generator         Combinatorial ABX₃ candidate screening
  - structure_builder                Crystal structure build / supercell / substitute / export
  - materials_project_query          Materials Project database query (mock/API)
"""

__version__ = "0.1.0"
