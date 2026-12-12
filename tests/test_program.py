"""The standard library's side of the lines (decentai docs/7-runtime/09-calls-and-runs.md, 10-what-a-run-asks-for.md):
a call answered once, a stop answered at once, an ask's answer and refusal, a question taken back, a line held to 128
KiB; and what it writes for the runtime: a file's kind by its bytes, a table as Markdown, a record's fields where
its kind keeps them."""

import asyncio
import io
import json
import sys
import time
import zipfile

import pytest

from standard.agent import AgentBase, ResourceDenied, ToolBase
from standard.call import Call, Files, Records, markdown_table
from standard.program import Program

MANIFEST = {
    "agent_id": "lines", "functions": [{"id": "echo_say", "inputs": {"type": "object"}},
                                       {"id": "echo_wait", "inputs": {"type": "object"}},
                                       {"id": "echo_big", "inputs": {"type": "object"}},
                                       {"id": "echo_ask", "inputs": {"type": "object"}},
                                       {"id": "echo_question", "inputs": {"type": "object"}}],
    "records": {"data": [{"id": "note", "name": "Note", "fields": [
        {"id": "title", "type": "string", "storage": "keys"}, {"id": "content", "type": "string"}]}]}}


class Echo(ToolBase):
    id = "echo"

    async def say(self, call):
        return {"said": call.inputs.get("text")}

    async def wait(self, call):
        await asyncio.sleep(30)
        return {"late": True}

    async def big(self, call):
        return {"text": "x" * (130 * 1024)}

    async def ask(self, call):
        try:
            return {"read": await call.asked("records:read", {"kind": "note", "id": "r1"})}
        except ResourceDenied as refused:
            return {"refused": str(refused), "error": refused.code}

    async def question(self, call):
        return {"answer": await call.ask("Which one?", ["A", "B"])}


class Lines(AgentBase):
    def tools(self):
        return [Echo(self)]


@pytest.fixture
def program():
    kept = sys.stdout
    made = Program(MANIFEST)
    sys.stdout = kept
    made.out = io.StringIO()
    made.agent = Lines()
    yield made
    made.loop.call_soon_threadsafe(made.loop.stop)


def lines(program, count, seconds=5.0):
    """The lines written, once there are ``count`` of them."""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        written = [json.loads(line) for line in program.out.getvalue().splitlines()]
        if len(written) >= count:
            return written
        time.sleep(0.02)
    raise AssertionError(f"only these were written: {program.out.getvalue()!r}")


def test_a_call_is_answered_with_its_outputs(program):
    program.heard({"call": 1, "function": "echo_say", "inputs": {"text": "hi"}})
    assert lines(program, 1) == [{"call": 1, "outputs": {"said": "hi"}}]


def test_a_function_it_has_not_is_an_error(program):
    program.heard({"call": 1, "function": "nothing", "inputs": {}})
    assert lines(program, 1) == [{"call": 1, "error": "This agent has no function nothing."}]


def test_a_stop_is_answered_at_once_and_only_once(program):
    program.heard({"call": 4, "function": "echo_wait", "inputs": {}})
    program.heard({"call": 4, "stop": True})
    assert lines(program, 1) == [{"call": 4, "error": "Stopped."}]
    time.sleep(0.2)
    assert len(program.out.getvalue().splitlines()) == 1


def test_what_is_too_long_for_a_line_is_an_error_that_says_so(program):
    program.heard({"call": 2, "function": "echo_big", "inputs": {}})
    [said] = lines(program, 1)
    assert said["call"] == 2 and "more than a line carries" in said["error"]


def test_an_ask_and_its_answer(program):
    program.heard({"call": 3, "function": "echo_ask", "inputs": {}})
    [asked] = lines(program, 1)
    assert asked == {"ask": 1, "for": "records:read", "data": {"kind": "note", "id": "r1"}}
    program.heard({"ask": 1, "data": {"id": "r1", "keys": {"title": "T"}}})
    assert lines(program, 2)[1] == {"call": 3, "outputs": {"read": {"id": "r1", "keys": {"title": "T"}}}}


def test_a_refused_ask_raises_its_words_and_its_error(program):
    program.heard({"call": 3, "function": "echo_ask", "inputs": {}})
    lines(program, 1)
    program.heard({"ask": 1, "error": "not found", "detail": "No such record."})
    assert lines(program, 2)[1] == {"call": 3, "outputs": {"refused": "No such record.", "error": "not found"}}


def test_a_question_of_a_stopped_call_is_taken_back(program):
    program.heard({"call": 5, "function": "echo_question", "inputs": {}})
    [asked] = lines(program, 1)
    assert asked["for"] == "question" and asked["data"]["fields"][0]["options"] == ["A", "B"]
    program.heard({"call": 5, "stop": True})
    written = lines(program, 3)
    assert {"call": 5, "error": "Stopped."} in written and {"ask": 1, "stop": True} in written


def test_a_question_taken_back_by_the_runtime_is_no_answer(program):
    program.heard({"call": 5, "function": "echo_question", "inputs": {}})
    lines(program, 1)
    program.heard({"ask": 1, "error": "stopped", "detail": "The question was taken back."})
    assert lines(program, 2)[1] == {"call": 5, "outputs": {"answer": None}}


def office(part):
    written = io.BytesIO()
    with zipfile.ZipFile(written, "w") as made:
        made.writestr(f"{part}document.xml", "<x/>")
    return written.getvalue()


@pytest.mark.parametrize("data, kind", [
    (b"%PDF-1.7", "pdf"), (b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff\xe0", "jpg"),
    (office("word/"), "docx"), (office("xl/"), "xlsx"), (office("ppt/"), "pptx"), (office("other/"), "zip"),
    (b"a,b,c\n1,2,3\n", "csv"), (b"Hello there", "txt"), (b'{"a": 1}', "json"), (b"\x00\x01\xfe", "bin")])
def test_a_file_s_kind_is_read_from_its_bytes(data, kind):
    assert Files.kind(data) == kind


def test_a_table_is_written_as_markdown():
    written = markdown_table({"title": "Totals", "rows": [{"month": "May", "sum": 3}, {"month": "June|July"}]})
    assert written.splitlines() == ["**Totals**", "", "| month | sum |", "|---|---|", "| May | 3 |",
                                    "| June\\|July |  |"]


def test_each_field_is_written_where_its_kind_keeps_it(program):
    records = Records(Call(program, 1, "echo_say", {}))
    assert records.parted("note", {"title": "T", "content": "C"}) == ({"title": "T"}, {"content": "C"})
