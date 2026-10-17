from app.models import SafetyRule
from app.services.rules import Box, evaluate_frame


def _rule(**kwargs) -> SafetyRule:
    defaults = dict(
        id=1,
        name="Helmet required",
        rule_key="helmet",
        description="",
        class_aliases='["helmet", "hardhat"]',
        person_aliases='["person"]',
        enabled=True,
        severity="high",
    )
    defaults.update(kwargs)
    return SafetyRule(**defaults)


def test_missing_ppe_is_potential_violation():
    person = Box("person", 0.9, 10, 10, 100, 200)
    drafts = evaluate_frame([person], [_rule()], ["person", "helmet"])
    assert len(drafts) == 1
    assert drafts[0].status == "potential_violation"


def test_associated_helmet_is_not_a_violation():
    person = Box("person", 0.9, 10, 10, 100, 200)
    helmet = Box("hardhat", 0.8, 30, 5, 70, 40)
    drafts = evaluate_frame([person, helmet], [_rule()], ["person", "helmet", "hardhat"])
    assert drafts == []


def test_missing_model_class_needs_review():
    person = Box("person", 0.9, 10, 10, 100, 200)
    drafts = evaluate_frame([person], [_rule()], ["person", "car", "dog"])
    assert len(drafts) == 1
    assert drafts[0].status == "needs_review"
    assert "does not include a class" in drafts[0].reason


def test_no_person_needs_review():
    helmet = Box("helmet", 0.8, 30, 5, 70, 40)
    drafts = evaluate_frame([helmet], [_rule()], ["person", "helmet"])
    assert len(drafts) == 1
    assert drafts[0].status == "needs_review"
    assert "No worker/person" in drafts[0].reason


def test_disabled_rule_is_skipped():
    person = Box("person", 0.9, 10, 10, 100, 200)
    drafts = evaluate_frame([person], [_rule(enabled=False)], ["person", "helmet"])
    assert drafts == []
