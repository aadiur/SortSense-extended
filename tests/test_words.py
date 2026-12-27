"""Files nobody prepared for: judged by the meaning of their words, in several languages, or not at all."""
from __future__ import annotations

import pytest

import app.words as words
from app.areas import find_area
from app.document import NormalizedDocument
from app.heuristics import deterministic_analyze_document
from app.proposals import _own_title


@pytest.mark.parametrize("text, area", [
    ("Osmosis\nWater moves across the membrane\nTurgid and flaccid cells", "Education"),
    ("Deploy runbook\nTag the build\nRun migrations on staging first\nWatch the error rate", "Employment"),
    ("Meghalaya in monsoon\nLiving root bridges\nDawki river boat\nCarry a raincoat", "Travel"),
    ("How to use an inhaler\nShake well\nBreathe out fully\nHold ten seconds", "Medical"),
    ("Eggless chocolate cake\n1 cup maida, 1/2 cup cocoa\nMix wet and dry\nBake 35 minutes", "Personal"),
    ("Chit fund statement\nInstalment 8 of 20\nBid amount\nDividend share", "Finance"),
    ("The Kite Runner\nKhaled Hosseini\nBloomsbury\nI became what I am today at the age of twelve", "Books"),
    ("பத்தாம் வகுப்பு தமிழ் வினாத்தாள்\nஅனைத்து வினாக்களுக்கும் விடையளி", "Education"),
    ("कक्षा 10 हिंदी\nनिम्नलिखित प्रश्नों के उत्तर दीजिए", "Education"),
])
def test_the_meaning_of_all_words(text, area):
    assert find_area(text).category == area


@pytest.mark.parametrize("text", ["zxqv blorp, wixxle fnarq quorv", "10:00:01 INFO System booted\n10:00:02 DEBUG Memory cleared", ""])
def test_nonsense_and_logs_belong_nowhere(text):
    assert find_area(text) is None


def test_a_list_in_no_known_words_is_personal_but_noise_is_not():
    assert find_area("Shopping\nrice 5 kg\ndal 2 kg\nsoap\neggs").category == "Personal"
    assert find_area("zxqv\nblorp\nwixxle\nfnarq\nquorv\nmrrgh") is None


def test_without_the_table_the_lists_still_work(monkeypatch):
    monkeypatch.setattr(words, "_table", lambda: None)
    assert words.weigh("Tax invoice GSTIN total amount") is None
    assert find_area("Tax invoice\nGSTIN 33ABC\nTotal amount due 500").category == "Finance"


def test_a_damaged_table_is_refused():
    with pytest.raises(ValueError):
        words._Table(b"nope" + bytes(60))


def _document(name: str, text: str) -> NormalizedDocument:
    ext = name.rsplit(".", 1)[-1]
    return NormalizedDocument(file_path=f"/x/{name}", file_name=name, extension=ext, content_type="x", text=text, extraction_status="ok",
                              page_count=1, character_count=len(text))


@pytest.mark.parametrize("name, text, wanted", [
    ("lf.docx", "Dear Anu,\nThe mango tree has flowered again and Amma asks when you will visit.", "Letter_to_Anu.docx"),
    ("lv9.docx", "Respected Manager,\nI request casual leave on 21 and 22 December for a family function.", "Leave_Request_to_Manager.docx"),
    ("t8.xlsx", "Internal marks\nRoll  Name  Total\n21  Arun  35", "Internal_Marks.xlsx"),
    ("ab.pdf", "Airbnb\nReservation confirmed\nLake cottage\nCheck in Friday\nHosted by Selvi", "Hotel_Booking.pdf"),
])
def test_names_for_files_without_a_title(name, text, wanted):
    assert deterministic_analyze_document(_document(name, text)).new_filename == wanted


def test_slides_are_no_boarding_pass(tmp_path):
    analysis = deterministic_analyze_document(_document("x1.pptx", "XOR gate\nOutput 1 when inputs differ\nUsed in adders"))
    assert analysis.document_type != "Ticket"
    assert _own_title(tmp_path / "STUR (1).pptx", "STUR X9, [X10, #240]\nUnscaled offset")
    assert not _own_title(tmp_path / "notes.pptx", "Notes\nOsmosis")
