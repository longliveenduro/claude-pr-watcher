import asyncio

import app


def _visible(variant):
    return {
        "visible": True,
        "not_now_visible": True,
        "not_now_enabled": True,
        "not_now_actionability": "trial-click-ok",
        "dialog_variant": variant,
    }


def _hidden():
    return {
        "visible": False,
        "not_now_visible": False,
        "not_now_enabled": False,
        "not_now_actionability": "dialog-not-found",
        "dialog_variant": "unknown",
    }


def test_second_modal_appearing_five_seconds_later_is_also_dismissed(monkeypatch):
    # First modal is dismissed. A second variant appears after ten 0.5-second
    # polls, i.e. approximately five seconds later, matching the user's logs.
    state_calls = 0
    clicked = []

    async def fake_state(_page):
        nonlocal state_calls
        state_calls += 1
        if state_calls == 1:
            return _visible("upgrade-to-keep-chatting")
        if 2 <= state_calls <= 10:
            return _hidden()
        if state_calls == 11:
            return _visible("keep-chatting-pro")
        return _hidden()

    async def fake_dismiss(_page, dry_run=False):
        assert dry_run is False
        return True

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(app, "quota_upgrade_dialog_state", fake_state)
    monkeypatch.setattr(app, "dismiss_quota_upgrade_dialog", fake_dismiss)
    monkeypatch.setattr(app.asyncio, "sleep", no_wait)

    dismissed, remaining = asyncio.run(
        app.dismiss_consecutive_quota_upgrade_dialogs(
            object(),
            followup_window_seconds=6.0,
            followup_poll_seconds=0.5,
            max_dismissals=5,
        )
    )

    assert dismissed == 2
    assert remaining["visible"] is False
    assert state_calls >= 11


def test_followup_dialog_scan_respects_maximum_dismissals(monkeypatch):
    async def always_visible(_page):
        return _visible("keep-chatting-pro")

    dismiss_count = 0

    async def fake_dismiss(_page, dry_run=False):
        nonlocal dismiss_count
        assert dry_run is False
        dismiss_count += 1
        return True

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(app, "quota_upgrade_dialog_state", always_visible)
    monkeypatch.setattr(app, "dismiss_quota_upgrade_dialog", fake_dismiss)
    monkeypatch.setattr(app.asyncio, "sleep", no_wait)

    dismissed, remaining = asyncio.run(
        app.dismiss_consecutive_quota_upgrade_dialogs(
            object(),
            followup_window_seconds=1.0,
            followup_poll_seconds=0.5,
            max_dismissals=1,
        )
    )

    assert dismissed == 1
    assert dismiss_count == 1
    assert remaining["visible"] is True


def test_dry_run_detects_dialog_but_never_dismisses(monkeypatch):
    async def visible_state(_page):
        return _visible("upgrade-to-keep-chatting")

    calls = []

    async def fake_dismiss(_page, dry_run=False):
        calls.append(dry_run)
        return False

    monkeypatch.setattr(app, "quota_upgrade_dialog_state", visible_state)
    monkeypatch.setattr(app, "dismiss_quota_upgrade_dialog", fake_dismiss)

    dismissed, remaining = asyncio.run(
        app.dismiss_consecutive_quota_upgrade_dialogs(object(), dry_run=True)
    )

    assert dismissed == 0
    assert remaining["visible"] is True
    assert calls == [True]
