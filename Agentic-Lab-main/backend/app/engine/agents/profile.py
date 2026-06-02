"""Agent profile: initial identity, prompt seed, and behavior traits."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentProfile:
    name: str
    role: str = ""
    goal: str = ""
    personality: str = ""
    background: str = ""
    interests: list[str] = field(default_factory=list)
    sociability: float = 0.5
    curiosity: float = 0.5
    talkativeness: float = 0.5
    sprite_key: str = ""

    @property
    def personality_prompt(self) -> str:
        parts = [f"你是 {self.name}。"]
        if self.role:
            parts.append(f"职位: {self.role}")
        if self.personality:
            parts.append(f"性格: {self.personality}")
        if self.background:
            parts.append(f"背景: {self.background}")
        if self.interests:
            parts.append(f"兴趣: {', '.join(self.interests)}")
        if self.goal:
            parts.append(f"目标: {self.goal}")
        return "\n".join(parts)

    def to_display_dict(self) -> dict:
        d = {
            "name": self.name,
            "title": self.role,
            "role": self.role,
            "goal": self.goal,
            "description": self.personality,
            "personality": self.personality,
            "interests": list(self.interests),
            "traits": {
                "sociability": self.sociability,
                "curiosity": self.curiosity,
                "talkativeness": self.talkativeness,
            },
        }
        if self.sprite_key:
            d["spriteKey"] = self.sprite_key
        return d
