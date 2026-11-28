import pytest
from mycelium.composer import ResponseValidator, PromptComposer

def test_response_validator():
    validator = ResponseValidator({"BANNED_PHRASES": ["as an ai", "synergy"]})
    
    # Valid
    validator.validate("Here is a story about a tree.")
    
    # Invalid
    with pytest.raises(ValueError, match="Lexical Firewall Violation: Detected banned phrase 'as an ai'"):
        validator.validate("as an ai, I cannot do that.")

def test_quoted_code_is_not_judged_as_prose():
    validator = ResponseValidator({"BANNED_PHRASES": ["delve", "here is the code"]})

    # A snippet may legitimately carry the words the prose firewall bans.
    validator.validate("Run this:\n\n```\nhere is the code = 'delve'\n```\n\nIt prints the value.")
    validator.validate("Pass the `delve` flag to the shell.")


def test_an_unclosed_fence_does_not_hide_prose():
    validator = ResponseValidator({"BANNED_PHRASES": ["delve"]})

    # Without a closing fence the text is still prose, so it cannot be used as a hiding place.
    with pytest.raises(ValueError, match="'delve'"):
        validator.validate("```\ndelve\n")


def test_prompt_composer():
    prompts = {"DEFAULT": "I am a strict biological entity.\n{self_claims}"}
    claims = {
        "claims": [
            {"text": "I am stressed.", "conditions": {"cortisol_min": 0.5}},
            {"text": "I am happy.", "conditions": {"dopamine_min": 0.8}}
        ]
    }
    
    composer = PromptComposer(prompts, claims)
    
    # Low stress
    p1 = composer.compose("Hello", {"cortisol": 0.1, "dopamine": 0.1}, {"narrative_drag": 1.0})
    assert "I am stressed." not in p1
    
    # High stress
    p2 = composer.compose("Hello", {"cortisol": 0.8, "dopamine": 0.1}, {"narrative_drag": 1.0})
    assert "- I am stressed." in p2
    assert "Stamina:" in p2


@pytest.mark.parametrize(
    ("stamina", "cortisol", "expected"),
    [
        (100, 0.1, "alert"), (70, 0.4, "alert"), (70, 0.5, None),
        (50, 0.1, None), (30, 0.1, "fatigued"), (20, 0.1, "fatigued"),
    ],
)
def test_prompt_claims_respect_stamina_and_cortisol(stamina, cortisol, expected):
    claims = {
        "claims": [
            {"text": "I am fatigued.", "conditions": {"stamina_max": 30.0}},
            {"text": "I am alert.", "conditions": {"stamina_min": 70.0, "cortisol_max": 0.4}},
        ]
    }
    composer = PromptComposer({"DEFAULT": "{self_claims}"}, claims)

    prompt = composer.compose("Hello", {"stamina": stamina, "cortisol": cortisol}, {})

    assert ("I am fatigued." in prompt) == (expected == "fatigued")
    assert ("I am alert." in prompt) == (expected == "alert")
