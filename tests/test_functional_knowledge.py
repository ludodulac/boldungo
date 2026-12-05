import pytest

from brickhouse.functional_knowledge import (
    CLUES,
    FUNCTIONAL_CATALOG,
    functional_hypotheses,
    opening_priors_for,
)
from brickhouse.survey.reasoning import QuestionImpact


def test_catalogue_covers_requested_families_and_functional_alternatives():
    assert {family: {h.key for h in hs} for family, hs in FUNCTIONAL_CATALOG.items()} == {
        "opening": {"window", "cabinet", "ventilation", "door"},
        "staircase": {"staircase", "ramp", "intermediate_landing"},
        "raised_platform": {"terrace", "balcony", "landing"},
    }
    assert len({h.key for hs in FUNCTIONAL_CATALOG.values() for h in hs}) == 10
    with pytest.raises(ValueError, match="unknown functional family"):
        functional_hypotheses("unknown")


def test_catalogue_hypotheses_have_no_self_contradictory_clues_or_missing_questions():
    valid_resolutions = {"additional_view", "user_measurement", "user_semantic_confirmation", "cross_view_fusion"}
    all_clue_keys = set(CLUES)
    for name, candidates in FUNCTIONAL_CATALOG.items():
        for h in candidates:
            support = {x.key for x in h.supporting_clues}
            exclusion = {x.key for x in h.excluding_clues}
            assert h.family == name
            assert support and exclusion and not support & exclusion
            assert support | exclusion <= all_clue_keys
            assert h.required_relations and h.metrics and h.questions
            assert all(q.resolution_kind in valid_resolutions and isinstance(q.impact, QuestionImpact) and q.resolves for q in h.questions)
            assert all(1 <= clue.weight <= 5 for clue in (*h.supporting_clues, *h.excluding_clues))
            assert not any(c.key in {"rectangular", "large", "slender", "horizontal"} for c in h.supporting_clues)


def test_opening_priors_are_never_injected_without_applicable_opt_in():
    assert not opening_priors_for("window")
    assert not opening_priors_for("window", country_context="GB")
    assert not opening_priors_for("cabinet", country_context="FR")
    assert not opening_priors_for("ventilation", country_context="FR")
    priors = opening_priors_for("window", country_context="FR", leaf_count=2)
    assert {p.dimension for p in priors} == {"width", "height"}
    assert all(p.provenance.reference for p in priors)
