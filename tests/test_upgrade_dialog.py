from app import is_quota_upgrade_dialog


def test_exact_quota_upgrade_dialog_is_recognized():
    body = """Upgrade to keep chatting
    You hit your 5-hour message limit. It resets at 5:40 PM, or you can upgrade for higher limits.
    Plus, get more ways to use Claude:
    Not now
    Explore plans"""
    assert is_quota_upgrade_dialog(
        "Upgrade to keep chatting", body, ["Not now", "Explore plans"]
    ) is True


def test_upgrade_prompt_without_quota_reset_message_is_not_auto_dismissed():
    body = "Upgrade to keep chatting. Explore the plans available to you."
    assert is_quota_upgrade_dialog(
        "Upgrade to keep chatting", body, ["Not now", "Explore plans"]
    ) is False


def test_quota_prompt_without_exact_not_now_button_is_not_dismissed():
    body = "You hit your 5-hour message limit. It resets at 5:40 PM."
    assert is_quota_upgrade_dialog(
        "Upgrade to keep chatting", body, ["Close", "Explore plans"]
    ) is False


def test_unrelated_title_is_not_dismissed_even_if_text_mentions_quota():
    body = "You hit your 5-hour message limit. It resets at 5:40 PM."
    assert is_quota_upgrade_dialog(
        "Choose a plan", body, ["Not now", "Explore plans"]
    ) is False


def test_explore_plans_is_not_a_close_action():
    body = "You hit your 5-hour message limit. It resets at 5:40 PM."
    assert is_quota_upgrade_dialog(
        "Upgrade to keep chatting", body, ["Explore plans"]
    ) is False
