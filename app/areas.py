"""
Which part of life a document belongs to, judged by its vocabulary. This is what files a document
of a kind SortSense has no exact description of. Offline, no LLM.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.doctypes import normalize

# area -> (what such a document is called, words that all but decide, words that point there)
_AREAS: dict[str, tuple[str, str, str]] = {
    "Education": ("Study Material",
        "syllabus theorem lemma homework coursework semester exam examination examinations quiz tutorial textbook worksheet "
        "undergraduate postgraduate thesis dissertation scholarship professor lecturer hackathon olympiad gate_2 jee neet cbse icse "
        "answer_key question_paper project_report bachelor_of master_of fill_in_the_blanks laboratory_manual viva "
        "ielts toefl gre synopsis band_score formula_sheet study_material learning_outcomes class_x class_ix class_xi class_xii roll_no",
        "question questions marks answer answers student students course university college school exam lecture chapter unit module proof "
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
        "inviting_tender sealed_bids tender bids bid contractors memo backlog acceptance_criteria standard_operating_procedure hr_manager action_items project_plan press_release",
        "client customer customers project projects team manager employee employees employer company business meeting agenda proposal "
        "scope timeline deadline milestone milestones roadmap requirements strategy marketing sales quarter revenue hr designation "
        "department responsibilities role position candidate experience hiring office policy goals rating completed "
        "progress risks release deployment testing vendor product market startup traction confidential presentation "
        "objectives report weekly monthly leave reimbursements"),
    "Medical": ("Medical Document",
        "diagnosis prescription radiology pathology haemoglobin hemoglobin cholesterol echocardiogram ecg mri ultrasound biopsy "
        "serum vaccine vaccination dosage optometrist cardiology dermatology orthopaedic dental dentist root_canal surgeon "
        "physiotherapy discharge_summary blood_group blood_pressure reference_range ref_interval diagnostics immunology "
        "mbbs bds ige lvef cardiologist echocardiography radiologist gynaecologist paediatric oncology neurology symptoms allergy asthma inhaler antihistamine antibiotic antibiotics migraine arthritis hypertension "
        "diabetes diabetic insulin thyroid physically_fit",
        "patient doctor dr hospital clinic health medical medicine medicines tablet tablets tab capsule mg ml dl treatment surgery "
        "specimen sample laboratory lab impression findings scan test tests normal pain fever disease blood urine heart eye "
        "immunization paediatrician hepatitis fit tooth pharmacy appointment age sph cyl axis nurse ward admission discharge therapy care"),
    "Travel": ("Travel Document",
        "boarding pnr itinerary airline airlines airport flight baggage checkin check_in checkout check_out hotel "
        "passenger passengers visa embassy departure arrival economy_class date_of_journey seat_no homestay resort sightseeing "
        "trek trekking passport_seva sleeping_bag safari national_park date_of_visit entry_pass boarding_pass booking_reference reservation_confirmed boarding_point travel_insurance",
        "travel trip tour journey ticket booking booked reservation confirmed confirmation guests nights room train bus coach "
        "seat terminal gate destination passport tourist beach temple fort island cab departs arrives adults kids stay route km "
        "platform delhi mumbai chennai bengaluru london dubai singapore"),
    "Personal": ("Personal Document",
        "ingredients recipe wedding birthday anniversary horoscope nakshatra rasi testament lyrics chorus poem "
        "aadhaar passport_no voter driving_licence chassis_no owner_name registration_certificate family_tree diary "
        "packing_list shopping_list to_do rsvp housewarming executor revenue_department tahsildar warranty user_guide "
        "membership_card my_goals installation_guide user_manual workout chords guitar pet breed operating_instructions",
        "family mother father wife husband son daughter brother sister friends friend home house love dear mom dad baby gift party "
        "invite invited venue join celebrate marriage birth name address owner vehicle card identity garden cook bake cups cup "
        "tbsp tsp oven flour sugar milk verse song music movie hobby witnesses property complaint refund_request connect "
        "washing machine filter cleaning water dog cat power adapter button install device remote battery born moon star list socks clothes groceries"),
}


def _terms(words: str) -> frozenset[str]:
    return frozenset(w.replace("_", " ") for w in words.split())


_LEXICON = {area: (label, _terms(strong), _terms(weak)) for area, (label, strong, weak) in _AREAS.items()}
_COMMON = frozenset("the and of to in is for with on at by from this that it you we i my your our was were are be have has not as he "
                    "she they his her under or if when will can".split())


# 'f(x) = ...', 'x = 2 mod 3', 'P(A|B)', 'a^n'
_FORMULA = re.compile(r"\b[A-Za-z]{1,3}\s?\([^)]{1,12}\)\s*=|\bmod\s+\d|\bP\([^)]*\|[^)]*\)|\b[A-Za-z]\^\w|\b[a-zA-Z]\s?=\s?[\w(][^,;]*[-+*/^]")


@dataclass(frozen=True)
class Area:
    category: str
    label: str
    confidence: float
    words: tuple[str, ...]


def _hits(terms: frozenset[str], words: set[str], padded: str) -> set[str]:
    return {t for t in terms if (f" {t} " in padded if " " in t else t in words)}


def find_area(text: str) -> Area | None:
    """The area whose words a document uses most, words near the top counting double. None without any lead."""
    body = normalize(text[:20_000])
    head = normalize(" ".join([ln for ln in text[:3000].splitlines() if ln.strip()][:4]))
    body_words, head_words, padded, top = set(body.split()), set(head.split()), f" {body} ", f" {head} "
    ranked, formulas = [], sum(bool(_FORMULA.search(ln)) for ln in text[:5000].splitlines())
    for area, (label, strong, weak) in _LEXICON.items():
        found_strong, found_weak = _hits(strong, body_words, padded), _hits(weak - strong, body_words, padded)
        score = 3 * len(found_strong) + len(found_weak) + 2 * len(_hits(strong, head_words, top)) \
            + len(_hits(weak - strong, head_words, top))
        if area == "Education":
            score += min(formulas, 3)
        elif area == "Personal" and not found_strong and len(found_weak) < 3:
            score = 0  # 'address' or 'name' alone can be about a memory address or a file name
        if not found_strong and len(found_weak) + formulas < 2:
            score = min(score, 1)
        ranked.append((score, area, label, (*sorted(found_strong), *sorted(found_weak)), len(found_strong)))
    ranked.sort(key=lambda r: (r[0], r[4]), reverse=True)
    (score, area, label, words, _), (second, *_) = ranked[0], ranked[1]
    if score >= 2:
        return Area(area, label, round(min(0.68, 0.36 + 0.02 * (score - 2) + 0.02 * min(score - second, 8)), 2), words)
    written = len(body_words & _COMMON) >= 2 or sum(not w.isascii() for w in body_words) >= 6
    if written and len(body_words) >= 8:  # ordinary writing about nothing in particular, in any language
        return Area("Personal", "Personal Document", 0.36, ())
    return None
