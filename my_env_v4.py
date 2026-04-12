import asyncio
from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class MyEnvV4Action:
    message: str


@dataclass
class Observation:
    echoed_message: str


@dataclass
class StepResult:
    observation: Observation
    reward: Optional[float]
    done: bool


# Difficulty profiles for each task — controls reward scaling and episode length
TASK_PROFILES: Dict[str, Dict] = {
    "git_conflict_trivial": {"max_steps": 4, "reward_scale": 0.12},
    "git_conflict_multifile": {"max_steps": 6, "reward_scale": 0.10},
    "git_conflict_semantic": {"max_steps": 8, "reward_scale": 0.08},
}

DEFAULT_PROFILE = {"max_steps": 8, "reward_scale": 0.10}


class MyEnvV4Env:
    def __init__(self):
        self.steps = 0
        self.max_steps = 8
        self.reward_scale = 0.10
        self.last_message = ""
        self.current_task = "default"

    @classmethod
    async def from_docker_image(cls, image_name: Optional[str] = None):
        """Mock environment initializer."""
        return cls()

    async def reset(self, task_id: Optional[str] = None) -> StepResult:
        """Reset environment state. Accepts a task_id to vary difficulty."""
        self.steps = 0
        self.last_message = ""
        self.current_task = task_id or "default"

        profile = TASK_PROFILES.get(self.current_task, DEFAULT_PROFILE)
        self.max_steps = profile["max_steps"]
        self.reward_scale = profile["reward_scale"]

        return StepResult(
            observation=Observation(
                echoed_message=f"[Environment Initialized — Task: {self.current_task}]"
            ),
            reward=0.0,
            done=False,
        )

    async def step(self, action: MyEnvV4Action) -> StepResult:
        self.steps += 1
        self.last_message = action.message
        done = self.steps >= self.max_steps

        # Reward proportional to message length, scaled by task difficulty
        reward = len(action.message) * self.reward_scale
        return StepResult(
            observation=Observation(echoed_message=self.last_message),
            reward=reward,
            done=done,
        )

    async def close(self):
        pass
