"""The Note agent, its program started and spoken to in the lines a run and its runtime write, against records kept
in memory. Each test pins one thing the manifest declares — which is what makes this file worth copying alongside the
agent.
"""

import json
import re
from pathlib import Path

from tests.harness import Agents, Chat, ChatSinks, Records, probe, requirements, run


#: The directory the agent's own directory is in.
ROOT = Path(__file__).resolve().parents[1] / "agents"
#: A prompt to try, as a readme lists it.
TRY = re.compile(r'^- \*\*(.+?)\*\*: "(.+)"$', re.MULTILINE)


def manifest():
    return json.loads((ROOT / "note" / "manifest.json").read_text(encoding="utf-8"))


def function(doc, function_id):
    return next(f for f in doc["functions"] if f["id"] == function_id)


class TestThePackage:
    def test_its_ready_names_every_declared_function(self, agents):
        """Verified the way installation verifies: the program started by
        itself says ready, naming exactly the manifest's functions."""
        agent = agents["note"]
        assert probe(agent) == []

    def test_each_directory_is_the_agent_its_manifest_names(self):
        for agent_id, folder in Agents().folders.items():
            assert folder.name == agent_id

    def test_the_manifest_declares_everything_a_manifest_can(self):
        doc = manifest()
        assert {f["level"] for f in doc["functions"]} == {0, 1, 2, 3}
        # Safe on a schedule, and the description says so: an agent has no instructions of its own.
        assert "schedule" in function(doc, "notes_find")["description"]
        assert "model" in function(doc, "notes_summarize")["description"]
        note = next(r for r in doc["records"]["data"] if r["id"] == "note")
        assert note["user_access"] == ["create", "update"]
        # No file is a record: a file is read by its id, named in the inputs.
        assert set(doc["records"]) == {"secrets", "data"}
        assert "id" in function(doc, "archive_import")["inputs"]["properties"]["file_ref"]["description"]
        assert len(requirements(ROOT / "note")) == 2
        for f in doc["functions"]:
            assert len(f["description"]) <= 1024, f["id"]
            assert "files" in f["outputs"]["properties"], f["id"]

    def test_it_explains_itself_by_example(self):
        """Three prompts a person can send as they are, with a title
        each — what the agent's page shows first."""
        examples = TRY.findall((ROOT / "note" / "README.md").read_text(encoding="utf-8"))
        assert len(examples) >= 3
        for title, prompt in examples:
            assert title.strip() and prompt.strip()
            assert len(prompt) <= 500


class TestTheStorageSplit:
    """Where each field is kept, pinned by tests.

    `keys` are plaintext, filterable and scalar; `values` are encrypted
    at rest and may hold objects. A note's content is a plain scalar in
    keys; the sync token is encrypted in the secret's values. These tests
    fail loudly if anybody moves either."""

    def test_content_is_a_scalar_in_keys(self):
        doc = manifest()
        note = next(r for r in doc["records"]["data"] if r["id"] == "note")
        content = next(f for f in note["fields"] if f["id"] == "content")
        assert content["storage"] == "keys", (
            "the template keeps content as plain text a filter can reach")
        assert content["type"] == "string", (
            "keys are scalar; an object kept as keys is refused")

    def test_the_secret_keeps_its_token_in_values(self):
        doc = manifest()
        connection = next(s for s in doc["records"]["secrets"] if s["id"] == "connection")
        storage = {f["id"]: f.get("storage", "values") for f in connection["fields"]}
        # The contrast worth learning: a token is encrypted and never
        # shown to a person again; a note body is plain text.
        assert storage["api_token"] == "values"
        assert storage["base_url"] == "keys"

    def test_a_saved_note_can_be_read_back_whole(self, agents):
        executor = Chat(Records())

        async def scenario():
            saved, status = await executor.invoke(agents["note"], "notes_save", {
                "notebook": "work", "title": "Handoff",
                "content": "Call the customer before Thursday."})
            assert status == "success", saved
            note, status = await executor.invoke(
                agents["note"], "notes_get", {"notebook": "work", "note_ref": saved["note_ref"]})
            assert status == "success", note
            assert note["content"] == "Call the customer before Thursday."

        run(scenario())


class TestTheDependencies:
    def test_they_live_in_the_agents_own_environment(self, agents):
        """titlecase and humanize are carried in the agent's program and
        used by the code — a lowercase title comes back cased."""
        executor = Chat(Records())

        async def scenario():
            saved, status = await executor.invoke(
                agents["note"], "notes_save",
                {"notebook": "work", "title": "handoff notes"})
            assert status == "success", saved
            note, status = await executor.invoke(
                agents["note"], "notes_get", {"notebook": "work", "note_ref": saved["note_ref"]})
            assert status == "success", note
            assert note["title"] == "Handoff Notes"

        run(scenario())


class TestFiles:
    def test_a_json_round_trip_keeps_priority_and_content(self, agents):
        provider = Records()
        executor = Chat(provider)

        async def scenario():
            saved, status = await executor.invoke(agents["note"], "notes_save", {
                "notebook": "Work", "title": "Handoff", "priority": 2,
                "content": "Call the customer before Thursday."})
            assert status == "success", saved
            exported, status = await executor.invoke(
                agents["note"], "archive_export",
                {"notebook": "work", "format": "json"}, chat_level=2)
            assert status == "success", exported
            assert exported["filename"] == "work-notes.json"

            imported, status = await executor.invoke(
                agents["note"], "archive_import",
                {"notebook": "copy", "file_ref": exported["file_ref"]}, chat_level=2)
            assert status == "success", imported
            copied = provider.data["note"][imported["note_refs"][0]]["keys"]
            assert copied["priority"] == 2
            # The whole point of the storage split, checked end to end:
            # a body kept in `values` would arrive here as null.
            assert copied["content"] == "Call the customer before Thursday."

        run(scenario())

    def test_a_csv_round_trip_keeps_content_too(self, agents):
        """Byte for byte, commas and line breaks included.

        A substring assertion would pass while the body came back wrapped
        in quotes with its newlines turned into two characters, which is
        exactly what happens if the writer encodes the content a second
        time on top of csv's own escaping."""
        provider = Records()
        executor = Chat(provider)
        body = ("Call the customer before Thursday.\n"
                "Ask about the chairs, the desks, and \"the carpet\".")

        async def scenario():
            await executor.invoke(agents["note"], "notes_save", {
                "notebook": "work", "title": "Handoff", "priority": 2,
                "content": body})
            exported, status = await executor.invoke(
                agents["note"], "archive_export",
                {"notebook": "work", "format": "csv"}, chat_level=2)
            assert status == "success", exported
            imported, status = await executor.invoke(
                agents["note"], "archive_import",
                {"notebook": "copy", "file_ref": exported["file_ref"]}, chat_level=2)
            assert status == "success", imported
            copied = provider.data["note"][imported["note_refs"][0]]["keys"]
            assert copied["content"] == body

        run(scenario())

    def test_the_shipped_sample_document_can_actually_be_imported(self, agents):
        """A sample file has to be something the agent can read.

        The samples ship it for one purpose — load the samples, then ask
        to import it. This asserts the two agree: the file on disk and
        the parser in the tool."""
        sheet = json.loads(
            (ROOT / "note" / "samples.json").read_text(encoding="utf-8"))
        shipped = sheet["files"][0]
        document = ROOT / "note" / shipped["path"]
        assert document.is_file(), document
        assert document.suffix == ".csv"

        provider = Records()
        executor = Chat(provider)

        async def scenario():
            uploaded = executor.file(
                document.name, document.read_text(encoding="utf-8"))
            imported, status = await executor.invoke(
                agents["note"], "archive_import",
                {"notebook": "handover", "file_ref": uploaded},
                chat_level=2)
            assert status == "success", imported
            assert imported["imported"] == 3
            bodies = [provider.data["note"][ref]["keys"]["content"]
                      for ref in imported["note_refs"]]
            assert any("\n" in body for body in bodies), "a quoted multi-line cell survives"

        run(scenario())

    def test_a_bad_import_creates_no_notes(self, agents):
        provider = Records()
        executor = Chat(provider)

        async def scenario():
            uploaded = executor.file(
                "bad.csv",
                "title,notebook,priority,content\nGood,x,2,ok\nBad,x,nope,ok\n")
            result, status = await executor.invoke(
                agents["note"], "archive_import",
                {"notebook": "copy", "file_ref": uploaded}, chat_level=2)
            assert status == "error"
            assert "Invalid priority" in result["error"]
            # Validated whole before anything is written: a bad row must
            # not leave a half-imported notebook behind.
            assert provider.data.get("note", {}) == {}

        run(scenario())


class TestSecretsAndLevels:
    def test_the_secret_reaches_only_the_functions_that_declared_it(self, agents):
        provider = Records(secrets={
            "connection": {"base_url": "https://demo.invalid",
                                 "api_token": "test-token"}})
        executor = Chat(provider)

        async def scenario():
            connected, status = await executor.invoke(
                agents["note"], "sync_status", {}, chat_level=2)
            assert status == "success"
            assert connected == {"connected": True, "remote": "simulated://notes"}

            await executor.invoke(agents["note"], "notes_save", {
                "notebook": "Work", "title": "Secret-backed demo"})
            pushed, status = await executor.invoke(
                agents["note"], "sync_push", {"notebook": "work"}, chat_level=3)
            assert status == "success", pushed
            assert pushed["pushed"] == 1 and len(pushed["digest"]) == 64 and pushed["simulated"] is True

        run(scenario())

    def test_with_no_connection_the_members_are_asked_to_make_one(self, agents):
        """A run never makes a secret itself: it asks the members a
        question that makes one, with the fields its kind declares."""
        provider = Records()
        asked = []

        def form(kind, question):
            asked.append((kind, question))
            return {"base_url": "https://notes.example", "api_token": "t"}

        executor = Chat(provider, sinks=ChatSinks(form=form))
        pushed, status = run(executor.invoke(agents["note"], "sync_push", {"notebook": "work"}, chat_level=3))
        assert status == "success", pushed
        assert asked == [("connection", {"fields": ["base_url", "api_token"], "given": {}})]
        [kept] = provider.secrets["connection"].values()
        assert kept == {"keys": {"base_url": "https://notes.example"}, "values": {"api_token": "t"}}

        nobody = Chat(Records(), sinks=ChatSinks(form=lambda kind, question: None))
        result, status = run(nobody.invoke(agents["note"], "sync_push", {"notebook": "work"}, chat_level=3))
        assert status == "error" and "No sync connection" in result["error"], result

    def test_the_level_three_push_needs_the_chats_trust(self, agents):
        """Below its level and with nobody to approve, the executor
        refuses — the approval card is the chat's, never the agent's."""
        provider = Records(secrets={
            "connection": {"base_url": "u", "api_token": "t"}})
        executor = Chat(provider)
        result, status = run(executor.invoke(
            agents["note"], "sync_push", {"notebook": "work"}, chat_level=1))
        assert status == "error"
        assert "approv" in result["error"].lower()


class TestTheModel:
    def test_summarize_thinks_with_the_chats_model(self, agents):
        """The model is the runtime's to hand over: the run asks for it,
        and the stored key never enters the agent's process."""
        asked = []

        async def model(messages, max_tokens, pictures):
            asked.append((messages, max_tokens))
            return "Two notes about the handoff, one urgent."

        executor = Chat(Records(),
                                    sinks=ChatSinks(llm=model))

        async def scenario():
            for title, priority in (("Handoff", 1), ("Follow up", 3)):
                await executor.invoke(agents["note"], "notes_save", {
                    "notebook": "work", "title": title, "priority": priority})
            summary, status = await executor.invoke(
                agents["note"], "notes_summarize",
                {"notebook": "work", "max_words": 40})
            assert status == "success", summary
            assert summary == {"summary": "Two notes about the handoff, one urgent.",
                               "note_count": 2}

        run(scenario())
        (messages, max_tokens), = asked
        # The runtime takes a text alone: the length is asked for in it.
        assert max_tokens is None
        assert any("Handoff" in m["text"] and "at most 40 words" in m["text"] for m in messages)

    def test_the_model_is_given_the_note_bodies(self, agents):
        """Reading `content` back is what makes the summary worth having
        — and is impossible if the field sits in `values`."""
        seen = []

        async def model(messages, max_tokens, pictures):
            seen.extend(m["text"] for m in messages)
            return "A summary."

        executor = Chat(Records(),
                                    sinks=ChatSinks(llm=model))

        async def scenario():
            await executor.invoke(agents["note"], "notes_save", {
                "notebook": "work", "title": "Handoff",
                "content": "Call the customer before Thursday."})
            await executor.invoke(agents["note"], "notes_summarize",
                                  {"notebook": "work"})

        run(scenario())
        assert any("Call the customer before Thursday." in text for text in seen)

    def test_find_never_asks_the_model(self, agents):
        """find is safe on a schedule: even with a model there, it
        never asks it."""
        executor = Chat(Records(),
            sinks=ChatSinks(llm=lambda *a, **k: (_ for _ in ()).throw(
                AssertionError("must not be called"))))
        found, status = run(executor.invoke(
            agents["note"], "notes_find", {"notebook": "work"}))
        assert status == "success"
        assert found == {"notes": [], "total": 0}


class TestScheduling:
    def test_find_runs_unattended(self, agents):
        """Safe on a schedule: level 0, no model, callable at level 0."""
        executor = Chat(Records())

        async def scenario():
            await executor.invoke(agents["note"], "notes_save", {
                "notebook": "work", "title": "Handoff"})
            found, status = await executor.invoke(
                agents["note"], "notes_find", {"notebook": "work"}, chat_level=0)
            assert status == "success", found
            assert found["total"] == 1 and found["notes"][0]["title"] == "Handoff"

        run(scenario())

    def test_find_sees_every_note_past_a_page(self, agents):
        """records:list answers a page at a time; the library follows it to the end."""
        provider = Records()
        for n in range(150):
            provider.create_data("note", {"title": f"Note {n:03}", "notebook": "work"})
        found, status = run(Chat(provider).invoke(agents["note"], "notes_find", {"notebook": "work", "limit": 5}))
        assert status == "success", found
        assert found["total"] == 150 and found["notes"][0]["title"] == "Note 000"


class TestTalkingToThePerson:
    """call.ask and call.say: a question to the members, and words told to them."""

    @staticmethod
    def saved_twice(agents, asker):
        provider = Records()
        executor = Chat(provider, sinks=ChatSinks(ask=asker))

        async def scenario():
            first, _ = await executor.invoke(agents["note"], "notes_save", {
                "notebook": "work", "title": "Handoff", "content": "first"})
            second, status = await executor.invoke(agents["note"], "notes_save", {
                "notebook": "work", "title": "Handoff", "content": "second"})
            assert status == "success", second
            return first, second

        first, second = run(scenario())
        return provider, first, second

    def test_a_note_with_the_same_title_is_updated_when_the_person_says_so(self, agents):
        asked = []

        async def asker(question, choices, expects):
            asked.append((question, choices, expects))
            return "Update it"

        provider, first, second = self.saved_twice(agents, asker)
        [(question, choices, expects)] = asked
        assert "already in 'work'" in question and choices == ["Update it", "Keep both"] and expects == "choice"
        assert second == {"note_ref": first["note_ref"], "created": False}
        assert len(provider.data["note"]) == 1

    def test_with_nobody_to_answer_both_are_kept(self, agents):
        """None is an answer: a scheduled run with nobody watching, or
        a question nobody answered. The safe choice writes nothing over
        anything."""
        async def nobody(question, choices, expects):
            return None

        provider, first, second = self.saved_twice(agents, nobody)
        assert second["created"] is True and second["note_ref"] != first["note_ref"]
        assert len(provider.data["note"]) == 2

    def test_find_lists_in_the_order_the_persons_settings_say(self, agents):
        """The one `settings` record is the member's own, written by
        them; find reads it and orders what it lists. No time of a
        change is kept: "updated" is newest written first, as "created"
        is."""
        provider = Records()
        executor = Chat(provider)

        async def titles(sort_order=None):
            provider.data.pop("settings", None)
            if sort_order:
                provider.create_data(
                    "settings", {"sort_order": sort_order}, {})
            found, status = await executor.invoke(
                agents["note"], "notes_find", {"notebook": "work"})
            assert status == "success", found
            return [note["title"] for note in found["notes"]]

        async def scenario():
            for title in ("Banana", "Cherry", "Apple"):
                await executor.invoke(agents["note"], "notes_save", {
                    "notebook": "work", "title": title})
            [banana] = [ref for ref, row in provider.data["note"].items()
                        if row["keys"]["title"] == "Banana"]
            await executor.invoke(agents["note"], "notes_save", {
                "note_ref": banana, "notebook": "work", "title": "Banana",
                "content": "changed last"})
            return (await titles(), await titles("title"),
                    await titles("created"), await titles("updated"))

        as_stored, by_title, by_created, by_updated = run(scenario())
        assert as_stored == ["Banana", "Cherry", "Apple"]
        assert by_title == ["Apple", "Banana", "Cherry"]
        assert by_created == ["Apple", "Cherry", "Banana"]
        assert by_updated == ["Apple", "Cherry", "Banana"]

    def test_find_shows_its_matches_as_a_table(self, agents):
        executor = Chat(Records())

        async def scenario():
            await executor.invoke(agents["note"], "notes_save", {
                "notebook": "work", "title": "Handoff"})
            return await executor.invoke(agents["note"], "notes_find", {"notebook": "work"})

        found, status = run(scenario())
        assert status == "success", found
        # A table is written in the words, as Markdown.
        [said] = executor.said
        assert "**Notes**" in said["text"]
        assert "| title | notebook | priority |" in said["text"]
        assert "| Handoff | work |" in said["text"]

    def test_an_import_reports_what_came_in_in_its_own_name(self, agents):
        provider = Records()
        executor = Chat(provider)

        async def scenario():
            uploaded = executor.file("two.csv", "title,priority\nOne,1\nTwo,2\n")
            return await executor.invoke(
                agents["note"], "archive_import",
                {"notebook": "copy", "file_ref": uploaded}, chat_level=2)

        imported, status = run(scenario())
        assert status == "success", imported
        [said] = executor.said
        assert said["text"].startswith("Imported 2 note(s) into 'copy'.\n\n")
        assert "| title | priority |" in said["text"]
        assert "| One | 1 |" in said["text"] and "| Two | 2 |" in said["text"]

    def test_an_export_is_handed_to_the_person_as_a_file(self, agents):
        """The file is handed over through the file proxy and shared with
        the space; the output names it by its id, under file_ref and
        under files."""
        executor = Chat(Records())

        async def scenario():
            await executor.invoke(agents["note"], "notes_save", {"notebook": "work", "title": "Handoff"})
            return await executor.invoke(agents["note"], "archive_export",
                                         {"notebook": "work", "format": "csv"}, chat_level=2)

        exported, status = run(scenario())
        assert status == "success", exported
        file = executor.files[exported["file_ref"]]
        assert file["name"] == "work-notes.csv" and file["content"].startswith(b"\xef\xbb\xbftitle,notebook")
        assert exported["files"] == [{"id": exported["file_ref"], "name": "work-notes.csv"}]


class TestWhereItConnects:
    def test_it_says_it_connects_to_nothing(self):
        """An agent with no network_hosts connects to nothing: Note
        names none."""
        assert not manifest().get("network_hosts")


class TestTheFixesOf210:
    """What 2.0.0 got wrong, each pinned: the lessons an example must teach right."""

    def test_find_searches_contents_not_only_titles(self, agents):
        executor = Chat(Records())

        async def scenario():
            await executor.invoke(agents["note"], "notes_save", {
                "notebook": "suppliers", "title": "Seating quotes",
                "content": "Northlight Seating quoted twenty Aria chairs."})
            await executor.invoke(agents["note"], "notes_save", {
                "notebook": "suppliers", "title": "Desks", "content": "Cedar Office, seven days."})
            return await executor.invoke(agents["note"], "notes_find",
                                         {"notebook": "suppliers", "query": "northlight CHAIRS"})

        found, status = run(scenario())
        assert status == "success", found
        assert [n["title"] for n in found["notes"]] == ["Seating quotes"] and found["total"] == 1

    def test_find_takes_arabic_queries(self, agents):
        executor = Chat(Records())

        async def scenario():
            await executor.invoke(agents["note"], "notes_save", {
                "notebook": "work", "title": "اجتماع", "content": "تسليم المكاتب في نوفمبر"})
            return await executor.invoke(agents["note"], "notes_find", {"notebook": "work", "query": "المكاتب"})

        found, status = run(scenario())
        assert status == "success" and found["total"] == 1, found

    def test_every_note_function_takes_the_notebook(self):
        for f in manifest()["functions"]:
            if f["id"].startswith(("notes_", "archive_")) or f["id"] == "sync_push":
                assert "notebook" in f["inputs"]["required"], f["id"]

    def test_a_note_in_another_notebook_is_not_found_by_its_ref(self, agents):
        provider = Records()
        executor = Chat(provider)

        async def scenario():
            secret, _ = await executor.invoke(agents["note"], "notes_save", {
                "notebook": "hr", "title": "Salaries", "content": "private"})
            got, status = await executor.invoke(agents["note"], "notes_get",
                                                {"notebook": "work", "note_ref": secret["note_ref"]})
            assert status == "error" and "No note" in got["error"], got
            saved, status = await executor.invoke(agents["note"], "notes_save", {
                "notebook": "work", "note_ref": secret["note_ref"], "title": "Taken", "content": "overwritten"})
            assert status == "error" and "No note" in saved["error"], saved
            kept = provider.data["note"][secret["note_ref"]]["keys"]
            assert (kept["notebook"], kept["title"], kept["content"]) == ("hr", "Salaries", "private")
            got, status = await executor.invoke(agents["note"], "notes_get",
                                                {"notebook": "HR", "note_ref": secret["note_ref"]})
            assert status == "success" and got["content"] == "private", got

        run(scenario())

    def test_sync_status_reads_a_secret_so_it_is_level_two(self, agents):
        assert function(manifest(), "sync_status")["level"] == 2
        executor = Chat(Records(secrets={"connection": {"base_url": "u", "api_token": "t"}}))
        result, status = run(executor.invoke(agents["note"], "sync_status", {}, chat_level=1))
        assert status == "error" and "approv" in result["error"].lower()

    def test_an_excel_csv_with_a_byte_order_mark_imports(self, agents):
        provider = Records()
        executor = Chat(provider)
        uploaded = executor.file(
            "excel.csv",
            "﻿title,priority,content\r\nمحضر الاجتماع,1,قرار: الانتقال في نوفمبر\r\n".encode("utf-8"))
        imported, status = run(executor.invoke(agents["note"], "archive_import",
                                               {"notebook": "work", "file_ref": uploaded}, chat_level=2))
        assert status == "success", imported
        [ref] = imported["note_refs"]
        kept = provider.data["note"][ref]["keys"]
        assert (kept["title"], kept["priority"], kept["content"]) == ("محضر الاجتماع", 1, "قرار: الانتقال في نوفمبر")

    def test_a_file_that_is_not_utf8_is_refused_out_loud(self, agents):
        provider = Records()
        executor = Chat(provider)
        uploaded = executor.file("old.csv", "title\nCaf\xe9\n".encode("latin-1"))
        result, status = run(executor.invoke(agents["note"], "archive_import",
                                                   {"notebook": "work", "file_ref": uploaded}, chat_level=2))
        assert status == "error" and "not UTF-8" in result["error"]
        assert provider.data.get("note", {}) == {}

    def test_importing_the_same_file_twice_adds_nothing_the_second_time(self, agents):
        provider = Records()
        executor = Chat(provider)
        uploaded = executor.file("two.csv", "title,content\nOne,first\nTwo,second\n")

        async def scenario():
            first, status = await executor.invoke(agents["note"], "archive_import",
                                                  {"notebook": "copy", "file_ref": uploaded}, chat_level=2)
            assert status == "success" and (first["imported"], first["skipped"]) == (2, 0), first
            again, status = await executor.invoke(agents["note"], "archive_import",
                                                  {"notebook": "copy", "file_ref": uploaded}, chat_level=2)
            assert status == "success" and (again["imported"], again["skipped"]) == (0, 2), again
            # The same file into another notebook is new there.
            other, _ = await executor.invoke(agents["note"], "archive_import",
                                             {"notebook": "other", "file_ref": uploaded}, chat_level=2)
            assert other["imported"] == 2

        run(scenario())
        assert len(provider.data["note"]) == 4
        assert executor.said[1]["text"] == "Nothing new: all 2 note(s) are already in 'copy'."

    def test_an_export_imported_back_into_its_own_notebook_adds_nothing(self, agents):
        provider = Records()
        executor = Chat(provider)

        async def scenario():
            await executor.invoke(agents["note"], "notes_save", {"notebook": "work", "title": "Handoff",
                                                                  "content": "Line one\nLine two, with a comma"})
            exported, _ = await executor.invoke(agents["note"], "archive_export",
                                                {"notebook": "work", "format": "csv"}, chat_level=2)
            return await executor.invoke(agents["note"], "archive_import",
                                         {"notebook": "work", "file_ref": exported["file_ref"]}, chat_level=2)

        imported, status = run(scenario())
        assert status == "success" and imported == {"note_refs": [], "imported": 0, "skipped": 1}, imported
        assert len(provider.data["note"]) == 1
