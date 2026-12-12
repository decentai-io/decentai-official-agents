"""The Applications agent's program: a travel authorization asked
one step at a time, every answer and document checked as it arrives,
the record the truth, submission the person's own step. The model is
scripted; the person is a scripted asker."""
import json
from datetime import date, timedelta

from tests.harness import Chat, ChatSinks, Records, probe, run


TODAY = date.today()
DEPARTURE = (TODAY + timedelta(days=30)).isoformat()
RETURN = (TODAY + timedelta(days=37)).isoformat()
EXPIRY_OK = (TODAY + timedelta(days=4 * 365)).isoformat()
EXPIRY_SOON = (TODAY + timedelta(days=37 + 90)).isoformat()      # three months after return
PHOTO = b"\x89PNG\r\n\x1a\n fictional passport pixels"


def pdf_with_text(lines):
    """A one-page PDF with a real text layer, built by hand."""
    def escape(text):
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content = "BT /F1 12 Tf 72 720 Td " + " ".join(
        f"({escape(line)}) Tj 0 -16 Td" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = "%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


PASSPORT_OK = pdf_with_text(["PASSPORT", "Number P7654321", f"Expiry {EXPIRY_OK}"])
PASSPORT_SOON = pdf_with_text(["PASSPORT", "Number P0000001", f"Expiry {EXPIRY_SOON}"])


#: A passport the model misreads on purpose: its text is PASSPORT_OK's, and one line more.
PASSPORT_MISREAD = pdf_with_text(["PASSPORT", "Number P7654321", f"Expiry {EXPIRY_OK}", "Copy"])


async def model(messages, max_tokens, pictures):
    """The session's model, scripted: reads a PDF by its text, a photo by
    its pixels, and misreads one number on purpose. A run is given a
    file's bytes and not its name, so the model tells the passports
    apart by what their text says."""
    prompt = messages[-1]["text"]
    if pictures:
        model.pictures.append(pictures)
        return json.dumps({"passport_number": "P9988776", "expiry": EXPIRY_OK})
    if "Number P0000001" in prompt:
        return json.dumps({"passport_number": "P0000001", "expiry": EXPIRY_SOON})
    if "Copy" in prompt:
        # The number is not what the document says: assumed, not verified.
        return json.dumps({"passport_number": "P7654329", "expiry": EXPIRY_OK})
    if "Number P7654321" in prompt:
        return json.dumps({"passport_number": "P7654321", "expiry": EXPIRY_OK})
    return "{}"


model.pictures = []


def make(asker=None):
    provider = Records()
    sinks = ChatSinks(llm=model, ask=asker)
    return Chat(provider, sinks=sinks), provider


def invoke(agents, ex, name, inputs, chat_level=1):
    return run(ex.invoke(agents["applications"], name, inputs, chat_level=chat_level))


def started(agents, ex, form="travel_authorization"):
    record, status = invoke(agents, ex, "applications_start", {"form": form})
    assert status == "success", record
    return record["application_ref"]


def answer(agents, ex, ref, field, value):
    return invoke(agents, ex, "applications_answer",
                  {"application_ref": ref, "field": field, "value": value})


TRIP = [("traveller", "Omar Haddad"), ("employee_id", "SO-12345"),
        ("destination", "Riyadh, Saudi Arabia"), ("departure", DEPARTURE),
        ("return_date", RETURN), ("purpose", "Client visit"),
        ("estimated_cost", "3,450.5"), ("manager_email", "Dana@Sidra.example")]


class TestThePackage:
    def test_its_ready_names_every_declared_function(self, agents):
        agent = agents["applications"]
        assert probe(agent) == []

    def test_the_forms_are_listed_with_their_steps(self, agents):
        ex, _ = make()
        result, status = invoke(agents, ex, "forms_list", {})
        assert status == "success", result
        forms = {f["id"]: f for f in result["forms"]}
        assert set(forms) == {"travel_authorization", "equipment_request"}
        travel = forms["travel_authorization"]["steps"]
        assert [s["field"] for s in travel][:3] == ["traveller", "employee_id", "destination"]
        assert [s for s in travel if s["field"] == "itinerary"][0]["required"] is False


class TestAnswers:
    def test_each_answer_is_checked_and_the_next_step_follows(self, agents):
        ex, provider = make()
        ref = started(agents, ex)
        first, _ = invoke(agents, ex, "applications_next", {"application_ref": ref})
        assert (first["done"], first["step"]["field"], first["remaining"]) == (False, "traveller", 10)

        # A pattern refused with its hint; nothing recorded.
        refused, status = answer(agents, ex, ref, "employee_id", "12345")
        assert status == "success" and refused["accepted"] is False
        assert "two capital letters" in refused["problems"][0]
        assert refused["next"]["step"]["field"] == "traveller"

        for field, value in TRIP:
            accepted, status = answer(agents, ex, ref, field, value)
            assert status == "success" and accepted["accepted"] is True, (field, accepted)
        # Normalised as the form says: to the cent, lower-case, canonical.
        answers = {row["keys"]["field"]: row["values"]["value"]
                   for row in provider.data["answer"].values()}
        assert answers["estimated_cost"] == "3450.50"
        assert answers["manager_email"] == "dana@sidra.example"
        assert answers["purpose"] == "Client visit"
        record = provider.data["application"][ref]
        assert record["keys"]["progress"] == "8 of 10"
        after, _ = invoke(agents, ex, "applications_next", {"application_ref": ref})
        assert after["step"]["field"] == "passport" and after["remaining"] == 2

    def test_dates_choices_and_numbers_are_held_to_the_form(self, agents):
        ex, _ = make()
        ref = started(agents, ex)
        yesterday = (TODAY - timedelta(days=1)).isoformat()
        assert "past" in answer(agents, ex, ref, "departure", yesterday)[0]["problems"][0]
        assert "YYYY-MM-DD" in answer(agents, ex, ref, "departure", "12/09/2026")[0]["problems"][0]
        assert answer(agents, ex, ref, "departure", DEPARTURE)[0]["accepted"]
        before = (TODAY + timedelta(days=29)).isoformat()
        assert "after departure" in answer(agents, ex, ref, "return_date", before)[0]["problems"][0]
        assert "not one of the choices" in answer(agents, ex, ref, "purpose", "Holiday")[0]["problems"][0]
        assert answer(agents, ex, ref, "purpose", "conference")[0]["value"] == "Conference"
        assert "at most 50000" in answer(agents, ex, ref, "estimated_cost", "70000")[0]["problems"][0]
        assert "not a number" in answer(agents, ex, ref, "estimated_cost", "lots")[0]["problems"][0]
        assert "not an email" in answer(agents, ex, ref, "manager_email", "dana")[0]["problems"][0]
        assert "takes a document" in answer(agents, ex, ref, "passport", "here")[0]["problems"][0]

    def test_an_optional_step_can_be_skipped_and_a_required_one_cannot(self, agents):
        ex, _ = make()
        ref = started(agents, ex, "equipment_request")
        assert "required" in answer(agents, ex, ref, "requester", "")[0]["problems"][0]
        skipped, _ = answer(agents, ex, ref, "details", "")
        assert skipped["accepted"] is True and skipped["value"] == ""
        review, _ = invoke(agents, ex, "applications_review", {"application_ref": ref})
        assert [a for a in review["answers"] if a["field"] == "details"][0]["skipped"] is True


class TestDocuments:
    def test_a_document_is_checked_read_and_held_to_the_rules(self, agents):
        ex, provider = make()
        ref = started(agents, ex)
        for field, value in TRIP:
            answer(agents, ex, ref, field, value)

        # The wrong kind of file is refused before anything is read.
        wrong = ex.file("notes.txt", b"just words")
        refused, status = invoke(agents, ex, "applications_attach",
                                 {"application_ref": ref, "field": "passport", "file_ref": wrong})
        assert status == "success" and refused["accepted"] is False
        assert "this step takes application/pdf" in refused["problems"][0]

        # Read by the model from the text, and held to the six-month rule.
        soon = ex.file("passport-soon.pdf", PASSPORT_SOON)
        refused, _ = invoke(agents, ex, "applications_attach",
                            {"application_ref": ref, "field": "passport", "file_ref": soon})
        assert refused["accepted"] is False
        assert refused["problems"] == ["The passport must be valid for at least six months after the return date."]
        assert refused["document"]["read"]["expiry"] == {"value": EXPIRY_SOON, "status": "verified"}
        assert not provider.data.get("attachment")

        # A valid one: verified from the text, recorded, and the form moves on.
        good = ex.file("passport.pdf", PASSPORT_OK)
        accepted, _ = invoke(agents, ex, "applications_attach",
                             {"application_ref": ref, "field": "passport", "file_ref": good})
        assert accepted["accepted"] is True, accepted
        document = accepted["document"]
        assert (document["pages"], document["type"]) == (1, "application/pdf")
        assert document["read"]["passport_number"] == {"value": "P7654321", "status": "verified"}
        assert accepted["next"]["step"]["field"] == "itinerary"
        [kept] = provider.data["attachment"].values()
        # The file the person attached is kept with the application, by its id: never handed over again.
        assert kept["keys"]["file_ref"] == document["file_ref"] == good
        assert ex.files[good]["content"] == PASSPORT_OK
        assert not [f for f in ex.files if f.startswith("f_")] and "files" not in accepted
        assert json.loads(kept["values"]["read"])["expiry"]["status"] == "verified"

    def test_a_reading_the_text_does_not_carry_is_assumed_not_verified(self, agents):
        ex, provider = make()
        ref = started(agents, ex)
        for field, value in TRIP:
            answer(agents, ex, ref, field, value)
        misread = ex.file("passport-misread.pdf", PASSPORT_MISREAD)
        accepted, _ = invoke(agents, ex, "applications_attach",
                             {"application_ref": ref, "field": "passport", "file_ref": misread})
        assert accepted["accepted"] is True
        assert accepted["document"]["read"]["passport_number"]["status"] == "assumed"
        assert accepted["document"]["read"]["expiry"]["status"] == "verified"

    def test_a_photo_is_shown_to_the_model_and_everything_read_is_assumed(self, agents):
        asked = []

        async def confirms(question, choices, expects):
            asked.append(question)
            return "Yes, that is right"

        ex, provider = make(asker=confirms)
        model.pictures.clear()
        ref = started(agents, ex)
        for field, value in TRIP:
            answer(agents, ex, ref, field, value)
        photo = ex.file("passport.png", PHOTO)
        accepted, status = invoke(agents, ex, "applications_attach",
                                  {"application_ref": ref, "field": "passport", "file_ref": photo})
        assert status == "success" and accepted["accepted"] is True, accepted
        assert accepted["document"]["type"] == "image/png"
        assert accepted["document"]["read"]["passport_number"] == {"value": "P9988776", "status": "assumed"}
        # The date the six-month rule needs came from pixels: the person confirmed it before the rule ran.
        assert accepted["document"]["read"]["expiry"] == {"value": EXPIRY_OK, "status": "confirmed"}
        [question] = asked
        assert EXPIRY_OK in question and "could not be checked" in question
        # The model was shown the picture itself: its bytes.
        assert model.pictures == [[PHOTO]]


class TestTheAgentAsks:
    def test_the_agent_asks_each_step_itself_and_records_what_came_back(self, agents):
        """applications_step is the intake in one function: the question
        as a card of the right shape, the answer checked and recorded,
        one step per call — a restart between two loses nothing."""
        script = iter([
            "Omar Haddad", "SO-12345", "Riyadh, Saudi Arabia", DEPARTURE,
            "too soon",            # refused: not a date — asked again
            RETURN, "Client visit", "3450.50", "dana@sidra.example",
            "PASSPORT_FILE",       # the question for a file: a file's id comes back
            "skip",                # the optional itinerary
        ])
        asked = []
        holder = {}

        async def asker(question, choices, expects):
            asked.append((question, choices, expects))
            answer_text = next(script)
            if answer_text == "PASSPORT_FILE":
                return holder["chat"].file("passport.pdf", PASSPORT_OK)
            return answer_text

        ex, provider = make(asker=asker)
        holder["chat"] = ex
        ref = started(agents, ex)
        outcomes = []
        for _ in range(12):
            outcome, status = invoke(agents, ex, "applications_step", {"application_ref": ref})
            assert status == "success", outcome
            outcomes.append(outcome)
            if outcome["done"]:
                break
        assert outcomes[-1]["done"] is True
        assert len(outcomes) == 12 - 1                      # eleven asks, the last says done
        refused = [o for o in outcomes if not o["accepted"]]
        assert [o["field"] for o in refused] == ["return_date"]
        assert "YYYY-MM-DD" in refused[0]["problems"][0]

        # The questions had the right shape: choices to pick from, a
        # date's format in the question, the passport as a file.
        purpose = next(q for q in asked if q[0].startswith("What is the trip for"))
        assert purpose[1] == ["Client visit", "Conference", "Training", "Other"]
        departure = next(q for q in asked if q[0].startswith("Departure date"))
        assert "(YYYY-MM-DD)" in departure[0] and departure[2] == "text"
        passport = next(q for q in asked if q[0].startswith("A copy of the traveller"))
        assert passport[2] == "file" and passport[1] == []
        assert "attach a PDF or a PNG photo or a JPEG photo" in passport[0]

        review, _ = invoke(agents, ex, "applications_review", {"application_ref": ref})
        assert review["ready"] is True and review["missing"] == []
        assert review["documents"][0]["read"]["expiry"]["status"] == "verified"

    def test_a_declined_question_is_reported_as_a_decline(self, agents):
        """The question taken back with nobody's answer: that is a
        decline, said as one, with nothing recorded."""
        ex, provider = make()
        ref = started(agents, ex)
        result, status = invoke(agents, ex, "applications_step", {"application_ref": ref})
        assert status == "success", result
        assert (result["declined"], result["accepted"], result["done"], result["field"]) == (
            True, False, False, "traveller")
        assert result["problems"][0].startswith("You declined to answer")
        assert not provider.data.get("answer")


class TestSubmission:
    def test_submission_is_the_persons_own_step_and_closes_the_record(self, agents):
        ex, provider = make()
        ref = started(agents, ex)
        for field, value in TRIP:
            answer(agents, ex, ref, field, value)

        # Not ready: the passport is missing.
        review, _ = invoke(agents, ex, "applications_review", {"application_ref": ref})
        assert review["ready"] is False and review["missing"] == ["passport"]
        result, status = invoke(agents, ex, "applications_submit",
                                {"application_ref": ref}, chat_level=3)
        assert status == "error" and "missing" in result["error"], result

        good = ex.file("passport.pdf", PASSPORT_OK)
        invoke(agents, ex, "applications_attach",
               {"application_ref": ref, "field": "passport", "file_ref": good})
        # Recorded here and sent nowhere: level 1, as honest as it is.
        submitted, status = invoke(agents, ex, "applications_submit", {"application_ref": ref})
        assert status == "success", submitted
        assert submitted["reference"].startswith("APP-")
        assert submitted["sent_to"] == "nobody: recorded here only"
        keys = provider.data["application"][ref]["keys"]
        assert (keys["status"], keys["reference"]) == ("submitted", submitted["reference"])

        # Closed: nothing more is recorded.
        closed, status = answer(agents, ex, ref, "destination", "Jeddah")
        assert status == "error" and "submitted" in closed["error"], closed
        listed, _ = invoke(agents, ex, "applications_list", {"status": "submitted"})
        assert [a["reference"] for a in listed["applications"]] == [submitted["reference"]]

    def test_a_draft_can_be_withdrawn(self, agents):
        ex, _ = make()
        ref = started(agents, ex, "equipment_request")
        result, status = invoke(agents, ex, "applications_withdraw", {"application_ref": ref})
        assert status == "success" and result["status"] == "withdrawn"
        assert invoke(agents, ex, "applications_step", {"application_ref": ref})[1] == "error"


def ready_for_passport(agents, ex):
    ref = started(agents, ex)
    for field, value in TRIP:
        accepted, _ = answer(agents, ex, ref, field, value)
        assert accepted["accepted"], (field, accepted)
    return ref


def attached(agents, ex, ref, name, content):
    handed = ex.file(name, content)
    return invoke(agents, ex, "applications_attach",
                  {"application_ref": ref, "field": "passport", "file_ref": handed})


class TestTheFixesOf110:
    def test_personal_data_is_kept_in_values_never_keys(self, agents):
        from tests.conftest import ROOT
        manifest = json.loads((ROOT / "applications" / "manifest.json").read_text(encoding="utf-8"))
        storage = {(r["id"], f["id"]): f.get("storage", "values") for r in manifest["records"]["data"]
                   for f in r["fields"]}
        assert storage[("answer", "value")] == "values"
        assert storage[("attachment", "read")] == "values" and storage[("attachment", "filename")] == "values"

        ex, provider = make()
        ref = ready_for_passport(agents, ex)
        accepted, _ = attached(agents, ex, ref, "passport.pdf", PASSPORT_OK)
        assert accepted["accepted"], accepted
        keys = json.dumps([row["keys"] for kind in ("application", "answer", "attachment")
                           for row in provider.data[kind].values()])
        for personal in ("Omar Haddad", "SO-12345", "P7654321", "dana@sidra.example", "passport.pdf"):
            assert personal not in keys, personal
        # And still read back whole.
        review, _ = invoke(agents, ex, "applications_review", {"application_ref": ref})
        assert review["ready"] is True
        assert {a["field"]: a["value"] for a in review["answers"]}["traveller"] == "Omar Haddad"
        assert review["documents"][0]["read"]["passport_number"]["value"] == "P7654321"

    def test_a_changed_return_date_reruns_the_passport_rule(self, agents):
        """The passport was valid six months past the first return date.
        The return date moves later: the rule runs again, and the passport
        is open again, with why, until a valid one is attached."""
        ex, provider = make()
        ref = ready_for_passport(agents, ex)
        accepted, _ = attached(agents, ex, ref, "passport-soon.pdf", PASSPORT_SOON.replace(b"P0000001", b"P0000001"))
        assert accepted["accepted"] is False                      # too soon for RETURN already
        later_passport = pdf_with_text(["PASSPORT", "Number P7654321",
                                        f"Expiry {(TODAY + timedelta(days=37 + 200)).isoformat()}"])

        async def reads_later(messages, max_tokens, pictures):
            return json.dumps({"passport_number": "P7654321",
                               "expiry": (TODAY + timedelta(days=37 + 200)).isoformat()})
        ex.sinks.llm = reads_later
        accepted, _ = attached(agents, ex, ref, "passport-later.pdf", later_passport)
        assert accepted["accepted"] is True, accepted
        assert invoke(agents, ex, "applications_review", {"application_ref": ref})[0]["ready"] is True

        # The trip is extended by two months: 200 days after the old return is no longer six months after the new.
        moved = (TODAY + timedelta(days=37 + 60)).isoformat()
        changed, status = answer(agents, ex, ref, "return_date", moved)
        assert status == "success" and changed["accepted"] is True, changed
        assert changed["reopened"][0].startswith("passport: The passport must be valid")
        assert changed["next"]["step"]["field"] == "passport" and "problem" in changed["next"]["step"]
        review, _ = invoke(agents, ex, "applications_review", {"application_ref": ref})
        assert review["ready"] is False and review["missing"] == ["passport"]
        assert "six months" in review["documents"][0]["problem"]
        result, status = invoke(agents, ex, "applications_submit", {"application_ref": ref})
        assert status == "error" and "missing" in result["error"], result

        # A passport that holds for the new dates closes it again.
        ex.sinks.llm = model
        accepted, _ = attached(agents, ex, ref, "passport.pdf", PASSPORT_OK)
        assert accepted["accepted"] is True
        assert invoke(agents, ex, "applications_review", {"application_ref": ref})[0]["ready"] is True

    def test_a_changed_departure_reopens_a_return_date_it_breaks(self, agents):
        ex, _ = make()
        ref = ready_for_passport(agents, ex)
        later = (TODAY + timedelta(days=40)).isoformat()            # after the recorded return date
        changed, _ = answer(agents, ex, ref, "departure", later)
        assert changed["accepted"] is True
        assert [r.split(":")[0] for r in changed["reopened"]] == ["return_date"]
        nxt, _ = invoke(agents, ex, "applications_next", {"application_ref": ref})
        assert nxt["step"]["field"] == "return_date" and "was changed" in nxt["step"]["problem"]
        fixed, _ = answer(agents, ex, ref, "return_date", (TODAY + timedelta(days=45)).isoformat())
        assert fixed["accepted"] is True and "reopened" not in fixed
        assert fixed["next"]["step"]["field"] == "passport"

    def test_a_date_written_as_the_page_writes_it_is_verified(self, agents):
        expiry = TODAY + timedelta(days=4 * 365)
        months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
        written = f"{expiry.day:02d} {months[expiry.month - 1]} {expiry.year}"
        ex, _ = make()
        ref = ready_for_passport(agents, ex)
        accepted, _ = attached(agents, ex, ref, "passport.pdf",
                               pdf_with_text(["PASSPORT", "Number P7654321", f"Date of expiry {written}"]))
        assert accepted["accepted"] is True, accepted
        assert accepted["document"]["read"]["expiry"]["status"] == "verified"

    def test_a_date_the_page_does_not_carry_is_not_used_unless_the_person_confirms(self, agents):
        """The model says one date; the page says another. The rule never
        runs on the model's word: the person is asked, and a no refuses."""
        replies = iter(["No"])

        async def says_no(question, choices, expects):
            return next(replies)

        ex, provider = make(asker=says_no)
        ref = ready_for_passport(agents, ex)
        elsewhere = pdf_with_text(["PASSPORT", "Number P7654321", "Expiry 2030-01-01"])
        refused, _ = attached(agents, ex, ref, "passport.pdf", elsewhere)   # the model reads EXPIRY_OK
        assert refused["accepted"] is False
        assert refused["document"]["read"]["expiry"]["status"] == "assumed"
        assert "could not be checked against the document's text" in refused["problems"][0]
        assert not provider.data.get("attachment")

    def test_a_photo_whose_date_nobody_confirms_is_refused(self, agents):
        ex, provider = make()                              # the card declined: None
        ref = ready_for_passport(agents, ex)
        refused, status = attached(agents, ex, ref, "passport.png", PHOTO)
        assert status == "success" and refused["accepted"] is False
        assert refused["problems"] == ["You declined to confirm the expiry date; the document was not recorded."]
        assert not provider.data.get("attachment")

    def test_a_file_over_the_steps_limit_is_refused_with_its_size(self, agents):
        """The passport step takes at most 10 MB."""
        ex, _ = make()
        ref = ready_for_passport(agents, ex)
        big = b"%PDF-1.4\n" + b"0" * (11 * 1024 * 1024)
        refused, _ = attached(agents, ex, ref, "passport.pdf", big)
        assert refused["accepted"] is False and "bytes; this step takes at most" in refused["problems"][0]

    def test_submit_is_level_one_and_says_it_goes_nowhere(self, agents):
        assert agents["applications"].function("applications_submit")["level"] == 1
