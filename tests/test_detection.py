import asyncio

from app import (
    analyze_attachments,
    detect_final_summary,
    package_completion_state,
    quota_banner_present,
    quota_continue_snapshot_state,
    trial_click_actionable,
)

CONFIG = {
    "completion_require_download_all": True,
    "completion_require_final_summary": True,
    "completion_min_sections": 2,
    "completion_sections": [
        "Umsetzung",
        "Absicherung",
        "Befehle",
        "Reihenfolge der Tickets",
    ],
}


def test_patch_and_body_attachments_are_detected_from_claude_cards():
    snapshot = {
        "cards": [
            "Issue 78 pricefile\nPATCH",
            "Issue 78 pr body\nDocument · MD",
        ],
        "downloadAll": True,
    }
    patch, body, download_all, _ = analyze_attachments(snapshot)
    assert patch is True
    assert body is True
    assert download_all is True


def test_user_example_is_not_done_when_files_exist_but_final_report_is_missing():
    snapshot = {
        "messageText": (
            "870 schnelle Tests grün (850 bisherige + 1 Importtest + 19 neue). "
            "Jetzt die UI-Tests im Endzustand."
        ),
        "cards": [
            "Issue 78 pricefile\nPATCH",
            "Issue 78 pr body\nDocument · MD",
        ],
        "downloadAll": True,
        "isStreaming": "false",
    }
    complete, _reason, artifacts_ready = package_completion_state(
        snapshot, quota=True, question=False, generating=False, config=CONFIG
    )
    assert artifacts_ready is True
    assert complete is False


def test_final_pr_report_and_artifacts_are_done_only_without_quota():
    snapshot = {
        "messageText": """Patch und PR-Text für #78 sind fertig.

Umsetzung
Die Änderung wurde umgesetzt.

Absicherung
Alle Tests liefen erfolgreich.

Befehle
Die lokalen Git- und gh-Befehle stehen bereit.

Reihenfolge der Tickets
#64 -> #78 -> #62
""",
        "cards": [
            "Issue 78 pricefile\nPATCH",
            "Issue 78 pr body\nDocument · MD",
        ],
        "downloadAll": True,
        "isStreaming": "false",
    }
    complete, _reason, artifacts_ready = package_completion_state(
        snapshot, quota=False, question=False, generating=False, config=CONFIG
    )
    assert artifacts_ready is True
    assert complete is True


def test_quota_or_question_blocks_done_even_after_final_report():
    snapshot = {
        "messageText": """Patch und PR-Text für #78 sind fertig.

Umsetzung
Done.

Absicherung
Done.

Befehle
Run the commands.
""",
        "cards": ["Patch file\nPATCH", "PR body\nDocument · MD"],
        "downloadAll": True,
        "isStreaming": "false",
    }
    complete_with_quota, _, _ = package_completion_state(
        snapshot, quota=True, question=False, generating=False, config=CONFIG
    )
    complete_with_question, _, _ = package_completion_state(
        snapshot, quota=False, question=True, generating=False, config=CONFIG
    )
    assert complete_with_quota is False
    assert complete_with_question is False


def test_final_summary_marker_and_sections_are_required():
    intermediate = "Patchdatei und PR-Body wurden erstellt. Jetzt prüfe ich die Tests."
    final = "Patch und PR-Text für #78 sind fertig. Umsetzung. Absicherung. Befehle."
    assert detect_final_summary(intermediate, CONFIG)[0] is False
    assert detect_final_summary(final, CONFIG)[0] is True


def test_current_claude_paused_turn_banner_is_detected_as_quota():
    banner = (
        "Paused when your free usage ran out. "
        "Continue to pick up where Claude stopped."
    )
    snapshot = {
        "quotaBannerText": banner,
        "quotaBannerPresent": True,
        "quotaContinueVisible": True,
        "quotaContinueEnabled": False,
        "quotaContinueCount": 1,
        "quotaContinueDisabledReason": "data-trigger-disabled-ancestor",
    }
    assert quota_banner_present("", snapshot) is True
    assert quota_continue_snapshot_state(snapshot) == (True, False, 1)


def test_wrapper_marker_alone_does_not_override_button_actionability():
    snapshot = {
        "quotaBannerPresent": True,
        "quotaContinueVisible": True,
        "quotaContinueEnabled": True,
        "quotaContinueCount": 1,
        "quotaContinueDisabledReason": "",
        "quotaContinueWrapperDisabled": True,
    }
    assert quota_continue_snapshot_state(snapshot) == (True, True, 1)


def test_playwright_trial_success_is_accepted_even_with_wrapper_marker():
    class TrialLocator:
        async def click(self, *, trial, timeout):
            assert trial is True
            assert timeout > 0

    ok, detail = asyncio.run(trial_click_actionable(TrialLocator()))
    assert ok is True
    assert detail == "trial-click-ok"


def test_playwright_trial_failure_keeps_continue_blocked():
    class BlockedLocator:
        async def click(self, *, trial, timeout):
            raise TimeoutError("element does not receive events")

    ok, detail = asyncio.run(trial_click_actionable(BlockedLocator()))
    assert ok is False
    assert detail == "trial-click-blocked:TimeoutError"


def test_quota_banner_phrase_is_detected_even_without_dom_snapshot():
    assert quota_banner_present(
        "Paused when your free usage ran out. "
        "Continue to pick up where Claude stopped."
    ) is True
