"""
Which part of life a document belongs to, judged by its vocabulary. This is what files a document
of a kind SortSense has no exact description of. Offline, no LLM.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache

from app.doctypes import normalize
from app.resources import get_resource_path
from app.words import SMALL_WORDS, known_share as _known, weigh

# area -> (what such a document is called, words that all but decide, words that point there)
_AREAS: dict[str, tuple[str, str, str]] = {
    "Education": ("Study Material",
        "syllabus theorem lemma homework coursework semester exam examination examinations quiz tutorial textbook worksheet "
        "undergraduate postgraduate thesis dissertation scholarship professor lecturer hackathon olympiad gate_2 jee neet cbse icse "
        "answer_key question_paper project_report bachelor_of master_of fill_in_the_blanks laboratory_manual viva journalise journalize started_business_with prepare_ledger dry_run write_a_short_note "
        "ielts toefl gre synopsis band_score formula_sheet study_material learning_outcomes class_x class_ix class_xi class_xii roll_no",
        "question questions marks answer answers student students course themes act_1 act_2 character_sketch university college school exam lecture chapter unit module proof "
        "definition example examples exercise exercises problem problems solution solutions solve explain derive calculate prove "
        "algorithm program equation formula diagram theory concept concepts learning assignment experiment laboratory lab faculty "
        "department engineering science mathematics physics chemistry biology history geography grammar economics statistics essay "
        "abstract references figure hypothesis variance mean median cell nucleus velocity acceleration molecule atom matrix vector "
        "integral derivative function functions graph tree array pointer class objects inheritance institute academic education "
        "sensor circuit arduino robot vocabulary translate practice introduction computing architecture model models degree certificate workshop participated principal teacher classes notes law curve elasticity equilibrium"),
    "Finance": ("Financial Document",
        "invoice gstin gst ifsc upi neft rtgs emi cheque payslip gstr taxable remittance ledger reimbursement refund "
        "fixed_deposit savings_account current_account purchase_order credit_note debit_note balance_sheet profit_and_loss "
        "property_tax income_tax section_80g maturity_value rate_of_interest amount_paid total_amount net_payable bill_no "
        "provident_fund uan passbook financial_year interest_certificate balance_as_on trade_date expense_report account_no a_c_no donation_receipt pan_no tds",
        "amount payment paid pay payable total subtotal balance account bank tax price cost rupees rs inr usd eur debit credit "
        "transaction bill receipt budget expense expenses income loan interest deposit withdrawal maturity vendor supplier qty "
        "quantity rate discount charges fee fees fare premium salary wages dividend shares stock demand due credited debited "
        "rent savings groceries overdue policy insurance branch bearer nominee financial fiscal assessment purchase order invoice_date"),
    "Employment": ("Work Document",
        "resignation appraisal job_description employee_handbook curriculum_vitae stakeholders deliverables onboarding "
        "immediate_release sprint kpi kpis recruitment last_working_day functional_requirements requirements_specification status_report "
        "code_of_conduct human_resources performance_review notice_period investor pitch leave_policy go_to_market "
        "inviting_tender sealed_bids tender bids bid contractors memo backlog acceptance_criteria standard_operating_procedure hr_manager action_items project_plan press_release test_cases test_case high_level_design low_level_design operating_procedure reporting_manager board_of_directors resolved_that open_points code_review release_notes our_marketplace market_size user_story user_stories vacancies apply_online work_order duty_roster shift_roster shift_supervisor on_duty list_of_holidays safety_audit audit_report auditor corrective_action root_cause freelancer certificate_of_incorporation corporate_identity_number registrar_of_companies contract_period action_items corporate_lunch new_joiner new_staff",
        "client customer customers project projects team manager employee employees employer company business meeting agenda proposal "
        "scope timeline deadline milestone milestones roadmap requirements strategy marketing sales quarter revenue hr designation "
        "department responsibilities role position candidate experience hiring office policy goals rating completed "
        "progress risks release deployment testing vendor product market startup traction confidential presentation "
        "objectives report weekly monthly leave reimbursements reviewers reviewer login module_owner supervisor operators shift roster present absent post candidates investors directors board resolved newsletter colleagues marketplace"),
    "Medical": ("Medical Document",
        "diagnosis prescription radiology pathology haemoglobin hemoglobin cholesterol echocardiogram ecg mri ultrasound biopsy "
        "serum vaccine vaccination dosage optometrist cardiology dermatology orthopaedic dental dentist root_canal surgeon "
        "physiotherapy discharge_summary blood_group blood_pressure reference_range ref_interval diagnostics immunology "
        "mbbs bds ige lvef cardiologist echocardiography radiologist gynaecologist paediatric oncology neurology symptoms allergy asthma inhaler antihistamine antibiotic antibiotics migraine arthritis hypertension "
        "diabetes diabetic insulin thyroid physically_fit physiotherapist low_back_pain call_the_doctor after_surgery knee_surgery physio heel_slides call_the_clinic zirconia crown_and_bridge inpatient outpatient see_your_doctor side_effects triglycerides creatinine paracetamol ibuprofen",
        "patient doctor dr hospital clinic health medical medicine medicines tablet tablets tab capsule mg ml dl treatment surgery "
        "specimen sample laboratory lab impression findings scan test tests normal pain fever disease blood urine heart eye "
        "immunization paediatrician hepatitis fit tooth pharmacy appointment age sph cyl axis nurse ward admission discharge therapy care"),
    "Travel": ("Travel Document",
        "boarding pnr itinerary airline airlines airport flight baggage checkin check_in checkout check_out hotel "
        "passenger passengers visa embassy departure arrival economy_class date_of_journey seat_no homestay resort sightseeing "
        "trek trekking passport_seva sleeping_bag safari national_park date_of_visit entry_pass boarding_pass booking_reference reservation_confirmed boarding_point travel_insurance tourist_visa evisa eurail airbnb schengen traveller loss_of_baggage trip_fare trip_pass days_in five_days_in hill_station houseboat backwaters",
        "travel trip tour journey ticket booking booked reservation confirmed confirmation guests nights room train bus coach "
        "seat terminal gate destination passport tourist beach temple fort island cab departs arrives adults kids stay route km "
        "platform delhi mumbai chennai bengaluru london dubai singapore paris rome swiss europe munnar kerala goa ooty kodaikanal kashmir ladakh rajasthan manali bangkok thailand bali maldives switzerland waterfall"),
    "Books": ("Book",
        "isbn translated_by an_autobiography a_memoir a_novel by_the_same_author bestselling_author publishing_house first_published "
        "prentice_hall universities_press penguin_books vintage_books harpercollins all_rights_reserved random_house publishing_co macmillan simon_schuster bloomsbury hachette oxford_university_press rupa_publications jaico pan_macmillan",
        "author novel publisher publishers publishing publications copyright volume preface foreword prologue epilogue edition paperback contents translated"),
    "Personal": ("Personal Document",
        "ingredients recipe wedding birthday anniversary horoscope nakshatra rasi testament lyrics chorus poem "
        "aadhaar passport_no voter driving_licence chassis_no owner_name registration_certificate family_tree diary "
        "packing_list shopping_list to_do rsvp housewarming executor revenue_department tahsildar warranty user_guide "
        "membership_card my_goals installation_guide user_manual workout chords guitar pet breed operating_instructions family_card fair_price_shop legal_heir marriage_biodata apartments_association our_wedding our_wedding_day our_story save_the_date wedding_day our_wedding_day sangeet mehendi engagement gruhapravesam naming_ceremony all_residents water_tank resident_welfare amma appa grandma grandpa grandchildren resolutions secretary_apartments turns_one terrace_garden grow_bags",
        "family mother father wife husband son daughter brother sister friends friend home house love dear mom dad baby gift party "
        "invite invited venue join celebrate marriage birth name address owner vehicle card identity garden cook bake cups cup "
        "tbsp tsp oven flour sugar milk verse song music movie hobby witnesses property complaint refund_request connect "
        "washing machine filter cleaning water dog cat power adapter button install device remote battery born moon star list socks clothes groceries"),
}


def _terms(words: str) -> frozenset[str]:
    return frozenset(w.replace("_", " ") for w in words.split())


_LEXICON = {area: (label, _terms(strong), _terms(weak)) for area, (label, strong, weak) in _AREAS.items()}

# The same areas in the languages of India (Hindi, Tamil, Telugu, Kannada, Malayalam), as printed on papers and letters.
_NATIVE: dict[str, tuple[str, ...]] = {area: tuple(normalize(p) for p in words.split(",")) for area, words in {
    "Education": "कक्षा,प्रश्न,प्रश्नों,उत्तर,परीक्षा,अध्याय,पाठ,विद्यालय,अंक,छात्र,निबंध,व्याकरण,विज्ञान,गणित,"
                 "வகுப்பு,வினா,வினாக்கள்,வினாத்தாள்,வினாக்களுக்கும்,விடை,விடையளி,தேர்வு,பாடம்,மதிப்பெண்,மதிப்பெண்கள்,இலக்கணம்,திருக்குறள்,கட்டுரை,பள்ளி,மாணவர்,அறிவியல்,கணிதம்,"
                 "తరగతి,ప్రశ్న,ప్రశ్నలు,జవాబు,పరీక్ష,పాఠం,మార్కులు,పాఠశాల,విద్యార్థి,వ్యాకరణం,"
                 "ತರಗತಿ,ಪ್ರಶ್ನೆ,ಪ್ರಶ್ನೆಗಳು,ಉತ್ತರ,ಪರೀಕ್ಷೆ,ಪಾಠ,ಅಂಕಗಳು,ಶಾಲೆ,ವಿದ್ಯಾರ್ಥಿ,ವ್ಯಾಕರಣ,"
                 "ക്ലാസ്,ചോദ്യം,ചോദ്യങ്ങൾ,ഉത്തരം,പരീക്ഷ,പാഠം,മാർക്ക്,വിദ്യാലയം,വിദ്യാർത്ഥി,വ്യാകരണം",
    "Finance": "राशि,भुगतान,खाता,रसीद,बिल,कर,ब्याज,ऋण,கட்டணம்,ரசீது,தொகை,வங்கி,கணக்கு,வரி,கடன்,மின்கட்டணம்,చెల్లింపు,రసీదు,మొత్తం,బ్యాంకు,రుణం,"
               "ಪಾವತಿ,ರಸೀದಿ,ಮೊತ್ತ,ಬ್ಯಾಂಕ್,ಸಾಲ,പണം,രസീത്,തുക,ബാങ്ക്,വായ്പ",
    "Medical": "रोगी,मरीज,दवा,चिकित्सक,अस्पताल,रोग,நோயாளி,மருந்து,மருத்துவர்,மருத்துவமனை,நோய்,రోగి,మందు,వైద్యుడు,ఆసుపత్రి,ರೋಗಿ,ಔಷಧಿ,ವೈದ್ಯರು,ಆಸ್ಪತ್ರೆ,രോഗി,മരുന്ന്,ഡോക്ടർ,ആശുപത്രി",
    "Travel": "यात्रा,यात्री,टिकट,பயணம்,பயணி,பயணச்சீட்டு,ప్రయాణం,ప్రయాణికుడు,ಪ್ರಯಾಣ,ಪ್ರಯಾಣಿಕ,യാത്ര,യാത്രക്കാരൻ",
    "Personal": "विवाह,निमंत्रण,सामग्री,परिवार,प्रमाण पत्र,திருமணம்,திருமண அழைப்பிதழ்,அழைப்பிதழ்,தேவையான பொருட்கள்,குடும்பம்,சான்றிதழ்,వివాహం,ఆహ్వానం,కావలసిన పదార్థాలు,"
                "ವಿವಾಹ,ಆಹ್ವಾನ,ಬೇಕಾಗುವ ಸಾಮಗ್ರಿಗಳು,വിവാഹം,ക്ഷണം,ചേരുവകൾ",
}.items()}


@lru_cache(maxsize=1)
def _glossary() -> dict[str, str]:
    """Some 8000 words that belong to a field of study or to medicine: 'osmosis', 'basalt', 'tibia'."""
    try:
        lines = get_resource_path("assets/glossary.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    return {word: area for ln in lines if not ln.startswith("#") for area, _, words in [ln.partition(": ")] for word in words.split(",")}


def _special(text: str) -> dict[str, set[str]]:
    """The words of a field in normalized *text*, by area; plurals count as the word itself."""
    glossary, words, found = _glossary(), text.split(), {}
    for i in range(len(words)):
        for size in (3, 2, 1):
            term = " ".join(words[i:i + size])
            term = term if term in glossary else re.sub(r"(?:(?<=[xs])e)?s$", "", term)
            if term in glossary:
                found.setdefault(glossary[term], set()).add(term)
                break
    return found


# 'f(x) = ...', 'x = 2 mod 3', 'P(A|B)', 'a^n'
_FORMULA = re.compile(r"\b[A-Za-z]{1,3}\s?\([^)]{1,12}\)\s*=|\bmod\s+\d|\bP\([^)]*\|[^)]*\)|\b[A-Za-z]\^\w|\b[a-zA-Z]\s?=\s?[\w(][^,;]*[-+*/^]")


_BY_LINE = re.compile(r"^by\s+[A-Z][\w.]*(?:\s+[A-Z][\w.]*){1,3}$", re.M | re.I)
_LOG_LINE = re.compile(r"^\s*\[?[\d:./T-]{8,}\]?\s.*\n\s*\[?[\d:./T-]{8,}\]?\s", re.M)
_CHAPTER = re.compile(r"^\s*(?:chapter|part|book)\s+(?:1|i|one)\b", re.M | re.I)


@dataclass(frozen=True)
class Area:
    category: str
    label: str
    confidence: float
    words: tuple[str, ...]


AREA_LABELS = frozenset(label for label, *_ in _AREAS.values())


def _hits(terms: frozenset[str], words: set[str], padded: str) -> set[str]:
    return {t for t in terms if (f" {t} " in padded if " " in t else t in words)}


def _by_lists(text: str) -> list[tuple[float, str, str, tuple[str, ...], int]]:
    """(score, area, label, words, strong words) for every area; words near the top count double."""
    body = normalize(text[:20_000])
    head = normalize(" ".join([ln for ln in text[:3000].splitlines() if ln.strip()][:4]))
    body_words, head_words, padded, top = set(body.split()), set(head.split()), f" {body} ", f" {head} "
    ranked, formulas = [], sum(bool(_FORMULA.search(ln)) for ln in text[:5000].splitlines())
    special, top_special = _special(body), _special(head)
    for area, (label, strong, weak) in _LEXICON.items():
        found_strong, found_weak = _hits(strong, body_words, padded), _hits(weak - strong, body_words, padded)
        score = 3 * len(found_strong) + len(found_weak) + 2 * len(_hits(strong, head_words, top)) \
            + len(_hits(weak - strong, head_words, top))
        native = {p for p in _NATIVE.get(area, ()) if f" {p} " in padded}
        found_weak |= native
        score += 2 * len(native)
        rare = special.get(area, set()) - found_strong - found_weak
        near_top = top_special.get(area, set()) - found_strong
        # one such word in the heading of a few lines, or enough of them for the length of the text
        if near_top and len(body_words) < 60 or len(rare) >= max(2, 0.03 * len(body_words)):
            score += min(len(rare), 6) + 2 * min(len(near_top), 2)
            found_weak |= rare | near_top
            if score < 2:
                score = 2
        if area == "Education":
            score += min(formulas, 3)
        elif area == "Personal" and not found_strong and len(found_weak) < 3:
            score = 0  # 'address' or 'name' alone can be about a memory address or a file name
        if not found_strong and not near_top and len(found_weak) + formulas < 2:
            score = min(score, 1)
        ranked.append((score, area, label, (*sorted(found_strong), *sorted(found_weak)), len(found_strong)))
    return ranked


def find_area(text: str) -> Area | None:
    """
    The area a document belongs to: the word lists above and the meaning of all its words
    (``app/words.py``) together, because each knows what the other misses. None without any lead.
    """
    if _BY_LINE.search("\n".join([ln.strip() for ln in text[:1500].splitlines() if ln.strip()][:4])) and _CHAPTER.search(text[:4000]):
        return Area("Books", "Book", 0.45, ("by", "chapter"))
    lists = {area: (score, label, words) for score, area, label, words, _ in _by_lists(text)}
    best = max(score for score, *_ in lists.values())
    meaning = weigh(text)
    if meaning is None and best < 2:
        return _ordinary(text)
    logs, loudest = meaning or ({area: 0.0 for area in lists}, {})
    total = {area: logs[area] + 0.5 * min(lists[area][0], 12) for area in lists}
    if lists["Books"][0] < 1:
        total["Books"] -= 1  # a book says so: publisher, edition, preface
    area = max(total, key=lambda a: total[a])
    share = 1 / sum(math.exp(t - total[area]) for t in total.values())
    if best < 2 and (share < 0.30 or _LOG_LINE.search(text[:2000])):
        return _ordinary(text)
    score, label, words = lists[area]
    words = words if score >= 2 else tuple(loudest.get(area, ()))[:4]
    return Area(area, label, round(0.36 + 0.32 * max(0.0, share - 0.3) / 0.7, 2), words)


def _ordinary(text: str) -> Area | None:
    """Writing or a list about nothing in particular, in any language, is personal; nonsense and logs are nothing."""
    words = set(normalize(text[:20_000]).split())
    lines = [ln for ln in text[:3000].splitlines() if ln.strip()]
    written = len(words) >= 8 and (len(words & SMALL_WORDS) >= 2 or sum(not w.isascii() for w in words) >= 6)
    a_list = len(lines) >= 3 and sum(len(w) >= 3 and w.isalpha() for w in words) >= 5 and _known(words) >= 0.5
    if (written or a_list) and not _LOG_LINE.search(text[:2000]):
        return Area("Personal", "Personal Document", 0.36, ())
    return None
