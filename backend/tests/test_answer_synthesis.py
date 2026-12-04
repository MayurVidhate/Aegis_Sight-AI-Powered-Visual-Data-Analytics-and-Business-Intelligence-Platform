from app.services.knowledge import SearchHit, synthesize_answer


def make_hit(passage: str) -> SearchHit:
    return SearchHit(
        document_id="test-document",
        document_name="Safety_Test_Document.pdf",
        page_number=1,
        passage=passage,
        score=1.0,
    )


def test_fire_answer_includes_all_retrieved_steps():
    hit = make_hit(
        "Fire or smoke: Activate the nearest fire alarm. "
        "Use the nearest safe marked exit. "
        "Proceed to the outdoor assembly point. "
        "Report for roll call."
    )

    answer = synthesize_answer(
        "What should workers do during a fire emergency?",
        [hit],
    )

    for fact in (
        "nearest fire alarm",
        "nearest safe marked exit",
        "outdoor assembly point",
        "roll call",
    ):
        assert fact in answer.lower()

    assert "passenger lifts" not in answer.lower()


def test_fall_arrest_answer_includes_equipment_requirements():
    hit = make_hit(
        "Workers exposed to a fall hazard of 1.8 metres or more "
        "must use a full-body harness connected to an approved anchorage "
        "with compatible connectors, a lanyard or self-retracting lifeline."
    )

    answer = synthesize_answer(
        "What personal fall-arrest equipment is required?",
        [hit],
    )

    for fact in (
        "full-body harness",
        "approved anchorage",
        "compatible connectors",
        "lanyard",
        "self-retracting lifeline",
    ):
        assert fact in answer.lower()


def test_forklift_answer_includes_location_specific_speed_limits():
    hit = make_hit(
        "The maximum forklift speed inside the warehouse is 8 km/h. "
        "Reduce the speed to 5 km/h at blind corners, "
        "pedestrian crossings and loading-bay entrances."
    )

    answer = synthesize_answer(
        "What are the forklift speed limits?",
        [hit],
    )

    assert "8 km/h" in answer.lower()
    assert "5 km/h" in answer.lower()
    assert "blind corners" in answer.lower()
    assert "pedestrian crossings" in answer.lower()
    assert "loading-bay entrances" in answer.lower()


def test_chemical_exposure_answer_includes_first_aid_and_medical_evaluation():
    hit = make_hit(
        "Use the emergency shower or eyewash immediately. "
        "Flush the affected area for at least 15 minutes unless the SDS "
        "specifies otherwise. Obtain a medical evaluation."
    )

    answer = synthesize_answer(
        "What should workers do after chemical exposure?",
        [hit],
    )

    assert "emergency shower or eyewash" in answer.lower()
    assert "15 minutes" in answer.lower()
    assert "medical evaluation" in answer.lower()


def test_answer_does_not_add_instructions_absent_from_evidence():
    hit = make_hit(
        "Activate the nearest fire alarm and proceed to the outdoor assembly point."
    )

    answer = synthesize_answer(
        "What should workers do during a fire emergency?",
        [hit],
    )

    assert "nearest fire alarm" in answer.lower()
    assert "outdoor assembly point" in answer.lower()
    assert "passenger lifts" not in answer.lower()
    assert "emergency response number" not in answer.lower()


def test_empty_hits_return_insufficient_evidence():
    answer = synthesize_answer("What should workers do?", [])

    assert answer == "No supporting information found in the uploaded documents."

def test_chemical_spill_answer_includes_large_spill_actions():
    hit = make_hit(
        "Warn others, isolate the area if safe, evacuate by the designated route, "
        "activate the site emergency notification process, and contact the "
        "emergency response team."
    )

    answer = synthesize_answer(
        "What should workers do during a chemical spill?",
        [hit],
    )

    for fact in (
        "warn others",
        "isolate the area",
        "evacuate",
        "emergency response team",
    ):
        assert fact in answer.lower()


def test_damaged_hard_hat_answer_includes_ppe_register():
    hit = make_hit(
        "Remove a damaged hard hat from service immediately and replace it "
        "before work continues. Record replacements in the PPE register."
    )

    answer = synthesize_answer(
        "How should a damaged hard hat be handled?",
        [hit],
    )

    assert "remove" in answer.lower()
    assert "replace" in answer.lower()
    assert "ppe register" in answer.lower()


def test_damaged_forklift_alarm_answer_includes_all_corrective_actions():
    hit = make_hit(
        "Finding WH-014: A forklift had a damaged reversing alarm. "
        "Corrective action: remove it from service, attach an out-of-service "
        "tag, and arrange repair before reuse."
    )

    answer = synthesize_answer(
        "What corrective action is required for a forklift with a damaged reversing alarm?",
        [hit],
    )

    assert "remove it from service" in answer.lower()
    assert "out-of-service tag" in answer.lower()
    assert "arrange repair before reuse" in answer.lower()


def test_blocked_east_exit_answer_includes_all_corrective_actions():
    hit = make_hit(
        "Finding FIRE-008: The east exit was partly blocked by cartons. "
        "Corrective action: remove the obstruction, mark the route as "
        "no-storage, and verify it during weekly inspections."
    )

    answer = synthesize_answer(
        "What should workers do if the east fire exit is blocked?",
        [hit],
    )

    assert "remove the obstruction" in answer.lower()
    assert "no-storage" in answer.lower()
    assert "weekly inspections" in answer.lower()