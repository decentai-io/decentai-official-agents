"""The Note agent, the example: one agent that uses everything a
manifest can declare (see manifest.json and README.md).

Stateless by design: every note and secret is a record of the space,
reached through ``call.records``, and every file is read by its id and
handed over through the file proxy, so the agent itself holds nothing.
The sync REMOTE stays simulated (no network), but its connection secret
is real.

Copy this file and rename the class: the program finds the one agent
class in agents/<id>/agent.py.
"""

from standard import AgentBase

from .tools import ArchiveTool, NotesTool, SyncTool


class NoteAgent(AgentBase):
    def tools(self):
        return [NotesTool(self), ArchiveTool(self), SyncTool(self)]
