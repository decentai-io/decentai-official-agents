"""The Web Reader agent (see manifest.json).

Reads a public web page or PDF with the Documents rules: the words in
numbered sections or pages, quoted with where they came from, never
invented; and hands a copy over as a file another agent can read.
Stateless and without a credential: every call fetches afresh, and only
public internet addresses are ever fetched (tools/fetch.py).
"""

from standard import AgentBase

from .tools import PagesTool


class WebReaderAgent(AgentBase):
    def tools(self):
        return [PagesTool(self)]
