"""The Code agent (see manifest.json).

It keeps nothing between calls: a call writes a program, puts it
before the person, runs it in a directory made for that run, hands back
what it printed and the files it made, and removes the directory.
"""

from standard import AgentBase

from .tools import ProgramTool


class CodeRunnerAgent(AgentBase):
    def tools(self):
        return [ProgramTool(self)]
