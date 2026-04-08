import asyncio
from dataclasses import dataclass
from typing import Optional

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

class MyEnvV4Env:
    def __init__(self):
        self.steps = 0
        self.max_steps = 8
        self.last_message = ""

    @classmethod
    async def from_docker_image(cls, image_name: Optional[str] = None):
        """Mock environment initializer."""
        return cls()

    async def reset(self) -> StepResult:
        self.steps = 0
        self.last_message = ""
        return StepResult(
            observation=Observation(echoed_message="[Environment Initialized]"),
            reward=0.0,
            done=False
        )

    async def step(self, action: MyEnvV4Action) -> StepResult:
        self.steps += 1
        self.last_message = action.message
        done = self.steps >= self.max_steps
        
        # Simulated environment logic: echo the message, calculate reward
        reward = len(action.message) * 0.1
        return StepResult(
            observation=Observation(echoed_message=self.last_message),
            reward=reward,
            done=done
        )

    async def close(self):
        pass
