#!/usr/bin/env python3
"""Claude PR watcher for Ubuntu: conservative DOM-based quota and completion monitoring."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import signal
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright, BrowserContext, Page

APP_NAME = "Claude PR Watcher 1.7"
HOME = Path.home()
APP_DIR = HOME / ".local" / "share" / "claude-pr-watcher"
STATE_DIR = HOME / ".local" / "state" / "claude-pr-watcher"
PROFILE_DIR = APP_DIR / "chromium-profile"
LOG_FILE = STATE_DIR / "watcher.log"
PID_FILE = STATE_DIR / "watcher.pid"
DEFAULT_CONFIG = Path(__file__).with_name("config.json")

QUOTA_PATTERNS = [
    r"out of free messages",
    r"free usage returns",
    r"free messages? (?:will )?return",
    r"usage limit (?:has been )?reached",
    r"you(?:'|’)ve reached (?:your )?(?:usage|message) limit",
    r"you are out of free messages until",
    # New Claude UI: a paused assistant turn with an in-message Continue button.
    r"paused when your free usage ran out",
    r"continue to pick up where claude stopped",
    r"paused (?:because|when) (?:your )?free usage (?:ran out|is exhausted)",
]

QUESTION_CUES = [
    r"please choose",
    r"choose one",
    r"select one",
    r"which option",
    r"which of these",
    r"what would you prefer",
    r"would you like",
    r"which approach",
    r"soll ich",
    r"welche option",
    r"bitte wähle",
    r"bitte auswählen",
]
OTHER_OPTION = re.compile(
    r"\b(?:other|something else|none of the above|sonstiges|etwas anderes|freitext)\b",
    re.IGNORECASE,
)
LIST_LINE = re.compile(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+\S+")


def setup_logging() -> logging.Logger:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("claude_pr_watcher")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s", "%Y-%m-%d %H:%M:%S"
    )
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    file_handler = RotatingFileHandler(
        LOG_FILE, maxBytes=1_000_000, backupCount=4, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(console)
    logger.addHandler(file_handler)
    return logger


logger = setup_logging()


def notify(title: str, message: str) -> None:
    """Send a desktop notification when notify-send is available."""
    try:
        subprocess.run(
            ["notify-send", "--app-name=Claude PR Watcher", title, message],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        logger.info("Benachrichtigung: %s – %s", title, message)


def load_config(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except FileNotFoundError:
        raw = {}
    defaults: dict[str, Any] = {
        "start_url": "https://claude.ai/",
        "poll_seconds": 5,
        "continue_stability_seconds": 2.5,
        "auto_click_continue": True,
        "auto_click_quota_retry": True,
        "completion_require_download_all": True,
        "completion_require_final_summary": True,
        "completion_min_sections": 2,
        "completion_sections": [
            "Umsetzung",
            "Absicherung",
            "Befehle",
            "Reihenfolge der Tickets",
        ],
        "stop_when_pr_package_ready": True,
        "quota_dialog_followup_window_seconds": 6.0,
        "quota_dialog_followup_poll_seconds": 0.5,
        "quota_dialog_max_dismissals_per_window": 5,
        "cdp_url": "http://127.0.0.1:9222",
    }
    defaults.update(raw)
    return defaults


def compile_any(patterns: list[str], text: str) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE | re.MULTILINE) for pattern in patterns)


async def safe_body_text(page: Page) -> str:
    try:
        return await page.locator("body").inner_text(timeout=2_000)
    except Exception:
        return ""


async def latest_assistant_snapshot(page: Page) -> dict[str, Any]:
    """Read the latest assistant turn and its attachment cards from Claude's visible DOM.

    The selectors are based on Claude DOM evidence supplied by the user. Unknown or
    missing attributes are treated conservatively rather than as proof of completion.
    """
    try:
        result = await page.evaluate(
            """() => {
              const visible = (el) => {
                if (!el) return false;
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 &&
                  s.display !== 'none' && s.visibility !== 'hidden';
              };
              const rows = [...document.querySelectorAll(
                'article[data-transcript-row="true"][data-perf-row="assistant"]'
              )];
              const row = rows.length ? rows[rows.length - 1] : null;

              // Claude currently renders quota-paused continuations as a message
              // warning. data-trigger-disabled is diagnostic only: the wrapper can
              // retain the marker after the actual button becomes actionable.
              // Playwright click(trial=True) is the authoritative actionability test.
              const warnings = [...document.querySelectorAll('[data-testid="message-warning"]')]
                .filter(visible);
              const warning = warnings.length ? warnings[warnings.length - 1] : null;
              const quotaBannerText = warning ? (warning.innerText || '').trim() : '';
              const quotaBannerPresent = /paused when your free usage ran out|continue to pick up where claude stopped|out of free messages|usage limit (?:has been )?reached/i.test(quotaBannerText);
              const normalize = value => (value || '').replace(/\\s+/g, ' ').trim().toLowerCase();
              const quotaContinueCandidates = warning
                ? [...warning.querySelectorAll('button')].filter(button =>
                    normalize(button.innerText || button.getAttribute('aria-label')) === 'continue' && visible(button)
                  )
                : [];
              const quotaContinue = quotaContinueCandidates.length === 1
                ? quotaContinueCandidates[0] : null;
              const quotaContinueDisabledReason = quotaContinue
                ? (quotaContinue.disabled ? 'disabled-attribute' :
                   quotaContinue.getAttribute('aria-disabled') === 'true' ? 'aria-disabled' :
                   quotaContinue.closest('[inert]') ? 'inert-ancestor' :
                   getComputedStyle(quotaContinue).pointerEvents === 'none' ? 'pointer-events-none' : '')
                : (quotaContinueCandidates.length > 1 ? 'ambiguous-continue-buttons' : 'no-visible-continue-button');
              const quotaContinueWrapperDisabled = !!quotaContinue &&
                !!quotaContinue.closest('[data-trigger-disabled]');
              const quotaContinueVisible = !!quotaContinue;
              const quotaContinueEnabled = !!quotaContinue && !quotaContinueDisabledReason;

              if (!row) return {
                messageText: '', rowText: '', isStreaming: null, replyTail: null,
                cards: [], downloadAll: false, choiceControls: 0,
                retryLabel: '', retryVisible: false, retryEnabled: false,
                quotaBannerText, quotaBannerPresent, quotaContinueVisible,
                quotaContinueEnabled, quotaContinueDisabledReason,
                quotaContinueWrapperDisabled,
                quotaContinueCount: quotaContinueCandidates.length
              };

              const msg = row.querySelector('[data-testid="assistant-message"]');
              const cards = [...row.querySelectorAll('[data-testid="file-card-block"]')]
                .filter(visible)
                .map(card => (card.innerText || '').trim());
              const downloadAll = [...row.querySelectorAll('button, a')].some(el =>
                visible(el) && /download all|alle herunterladen/i.test(
                  (el.innerText || '') + ' ' + (el.getAttribute('aria-label') || '')
                )
              );
              const choiceControls = [...row.querySelectorAll(
                'input[type="radio"], input[type="checkbox"], [role="radio"], ' +
                '[role="option"], [role="listbox"]'
              )].filter(visible).length;
              const retry = row.querySelector('[data-testid="action-bar-retry"]');
              const retryLabel = retry ? (
                retry.getAttribute('aria-label') || retry.getAttribute('title') ||
                retry.innerText || ''
              ).trim() : '';
              const retryVisible = visible(retry);
              const retryDisabledByWrapper = !!retry && !!retry.closest('[data-trigger-disabled]');
              const retryEnabled = !!retry && retryVisible && !retry.disabled &&
                retry.getAttribute('aria-disabled') !== 'true' && !retryDisabledByWrapper;
              return {
                messageText: msg && visible(msg) ? (msg.innerText || '') : (row.innerText || ''),
                rowText: row.innerText || '',
                isStreaming: msg ? msg.getAttribute('data-is-streaming') : null,
                replyTail: msg ? msg.getAttribute('data-reply-tail') : null,
                cards,
                downloadAll,
                choiceControls,
                retryLabel,
                retryVisible,
                retryEnabled,
                quotaBannerText,
                quotaBannerPresent,
                quotaContinueVisible,
                quotaContinueEnabled,
                quotaContinueDisabledReason,
                quotaContinueWrapperDisabled,
                quotaContinueCount: quotaContinueCandidates.length
              };
            }"""
        )
        return result or {}
    except Exception as exc:
        logger.debug("Konnte den letzten Assistant-Turn nicht lesen: %s", exc)
        return {}


async def is_generating(page: Page) -> bool:
    """Best-effort detection of Claude's stop-generation control."""
    try:
        controls = await page.locator("button, [role='button']").evaluate_all(
            "els => els.filter(e => { const r=e.getBoundingClientRect(); "
            "const s=getComputedStyle(e); return r.width>0 && r.height>0 && "
            "s.visibility!=='hidden' && s.display!=='none'; }).map(e => "
            "((e.getAttribute('aria-label')||'')+' '+(e.getAttribute('title')||'')+' '+"
            "(e.innerText||'')).trim())"
        )
        return any(
            re.search(
                r"\b(stop generating|stop response|stop\s*$|antwort stoppen)\b", x, re.I
            )
            for x in controls
        )
    except Exception:
        return False


def detect_question(snapshot: dict[str, Any]) -> tuple[bool, str]:
    """Detect unanswered choices in the latest assistant turn; never select one."""
    text = str(snapshot.get("messageText", ""))[-6_500:]
    controls = int(snapshot.get("choiceControls", 0) or 0)
    has_other = bool(OTHER_OPTION.search(text))
    cue = compile_any(QUESTION_CUES, text)
    listed_options = len(LIST_LINE.findall(text))
    question_mark = "?" in text[-1_800:]

    if controls >= 2:
        return True, f"{controls} sichtbare Auswahl-Steuerelemente im letzten Assistant-Turn"
    if has_other and (cue or (question_mark and listed_options >= 2)):
        return True, "Rückfrage mit Freitext-/Other-Option erkannt"
    if cue and listed_options >= 2:
        return True, "Frageformulierung mit mehreren Antwortoptionen erkannt"
    return False, ""


def analyze_attachments(snapshot: dict[str, Any]) -> tuple[bool, bool, bool, str]:
    """Return patch, PR-body, download-all, and diagnostic detail from attachment cards."""
    cards = [str(card) for card in snapshot.get("cards", [])]
    patch_card = any(
        re.search(r"\bPATCH\b|[\w.-]+\.patch\b", card, re.I) for card in cards
    )
    body_card = any(
        re.search(r"\.md\b|document\s*[·•|]\s*md|pr[\s_-]*body", card, re.I)
        for card in cards
    )
    download_all = bool(snapshot.get("downloadAll", False))
    detail = (
        f"attachment_cards={len(cards)}, patch_card={patch_card}, "
        f"pr_body_card={body_card}, download_all={download_all}"
    )
    return patch_card, body_card, download_all, detail


def detect_final_summary(text: str, config: dict[str, Any]) -> tuple[bool, str]:
    """Require a recognizable final report, not merely files created during work.

    This deliberately matches the user's stated PR-response structure. If Claude's
    final-answer format changes, configure the section names in config.json.
    """
    summary_patterns = [
        r"patch.{0,100}pr[- ](?:text|body).{0,100}(?:fertig|bereit|erstellt)",
        r"pr[- ](?:text|body).{0,100}patch.{0,100}(?:fertig|bereit|erstellt)",
        r"(?:patch|pr[- ]body).{0,100}(?:zum download|downloadbereit|bereitgestellt)",
        r"(?:patch|pr[- ]text).{0,100}are ready",
    ]
    summary_present = compile_any(summary_patterns, text)
    sections = [str(item) for item in config.get("completion_sections", [])]
    found_sections = [
        section for section in sections
        if re.search(rf"(?im)^\s*\*{{0,2}}{re.escape(section)}\*{{0,2}}\s*:?\s*$", text)
        or re.search(rf"(?i)\b{re.escape(section)}\b", text)
    ]
    min_sections = max(0, int(config.get("completion_min_sections", 2)))
    sections_ok = len(found_sections) >= min_sections
    require_summary = bool(config.get("completion_require_final_summary", True))
    ready = (summary_present or not require_summary) and sections_ok
    detail = (
        f"final_summary={summary_present}, sections={found_sections}, "
        f"min_sections={min_sections}"
    )
    return ready, detail


def package_completion_state(
    snapshot: dict[str, Any], quota: bool, question: bool,
    generating: bool, config: dict[str, Any]
) -> tuple[bool, str, bool]:
    """A package is DONE only after attachments AND a final report are present.

    The user's HTML example contains both files while Claude is still at the
    intermediate line "Jetzt die UI-Tests im Endzustand." and is rate-limited.
    That state must not be mistaken for completion.
    """
    text = str(snapshot.get("messageText", ""))
    has_patch, has_body, download_all, attachment_detail = analyze_attachments(snapshot)
    require_download = bool(config.get("completion_require_download_all", True))
    download_ok = download_all if require_download else True
    final_summary, summary_detail = detect_final_summary(text, config)
    streaming_attr = snapshot.get("isStreaming")
    streaming = streaming_attr == "true"
    no_active_generation = not generating and not streaming
    complete = (
        has_patch and has_body and download_ok and final_summary
        and no_active_generation and not quota and not question
    )
    artifacts_ready = has_patch and has_body and download_ok
    detail = (
        f"{attachment_detail}; {summary_detail}; quota={quota}, "
        f"generating={generating}, data-is-streaming={streaming_attr}, "
        f"data-reply-tail={snapshot.get('replyTail')}, question={question}"
    )
    return complete, detail, artifacts_ready


async def detect_pr_package(
    snapshot: dict[str, Any], quota: bool, question: bool,
    generating: bool, config: dict[str, Any]
) -> tuple[bool, str, bool]:
    return package_completion_state(snapshot, quota, question, generating, config)


def quota_banner_present(text: str, snapshot: dict[str, Any] | None = None) -> bool:
    """Recognize both legacy composer quota notices and the current paused-turn banner."""
    snapshot = snapshot or {}
    warning_text = str(snapshot.get("quotaBannerText", ""))
    return bool(snapshot.get("quotaBannerPresent")) or compile_any(
        QUOTA_PATTERNS, text + "\n" + warning_text
    )


def quota_continue_snapshot_state(
    snapshot: dict[str, Any]
) -> tuple[bool, bool, int]:
    """Read the DOM candidate; wrapper markers are not final actionability proof."""
    return (
        bool(snapshot.get("quotaContinueVisible", False)),
        bool(snapshot.get("quotaContinueEnabled", False)),
        int(snapshot.get("quotaContinueCount", 0) or 0),
    )


async def trial_click_actionable(
    locator: Any, timeout_ms: int = 1_800
) -> tuple[bool, str]:
    """Check Playwright actionability without dispatching a click or DOM event."""
    try:
        await locator.click(trial=True, timeout=timeout_ms)
        return True, "trial-click-ok"
    except Exception as exc:
        # Avoid logging exception text, which may contain page-specific details.
        return False, f"trial-click-blocked:{type(exc).__name__}"


async def continue_button_state(
    page: Page, snapshot: dict[str, Any] | None = None
) -> tuple[bool, bool, int]:
    """Return visible/enabled/count using Playwright actionability as authority.

    Claude's data-trigger-disabled wrapper marker can be stale after a quota
    reset. Native disabled/aria-disabled/inert states remain hard blockers. The
    final check is Playwright's trial click, which tests actionability without
    dispatching the actual click.
    """
    snapshot = snapshot if snapshot is not None else {}

    try:
        if snapshot.get("quotaBannerPresent"):
            warning = page.locator('[data-testid="message-warning"]:visible').last
            locator = warning.get_by_role(
                "button", name=re.compile(r"^\s*continue\s*$", re.I)
            )
        else:
            locator = page.get_by_role(
                "button", name=re.compile(r"^\s*continue\s*$", re.I)
            )

        count = await locator.count()
        if count != 1:
            snapshot["quotaContinueActionability"] = "ambiguous-or-missing-button"
            return count > 0, False, count
        if not await locator.is_visible():
            snapshot["quotaContinueActionability"] = "not-visible"
            return False, False, 1

        disabled_reason = await locator.evaluate("""el => {
          if (el.disabled) return 'disabled-attribute';
          if (el.getAttribute('aria-disabled') === 'true') return 'aria-disabled';
          if (el.closest('[inert]')) return 'inert-ancestor';
          if (getComputedStyle(el).pointerEvents === 'none') return 'pointer-events-none';
          return '';
        }""")
        if disabled_reason:
            snapshot["quotaContinueActionability"] = disabled_reason
            return True, False, 1

        trial_ok, trial_detail = await trial_click_actionable(locator)
        snapshot["quotaContinueActionability"] = trial_detail
        return True, trial_ok, 1
    except Exception as exc:
        snapshot["quotaContinueActionability"] = f"probe-error:{type(exc).__name__}"
        return False, False, 0


def is_quota_upgrade_dialog(
    title: str, body_text: str, button_labels: list[str]
) -> bool:
    """Identify either observed quota modal, not a generic subscription upsell.

    Claude has shown two different quota dialogs:
    1. "Upgrade to keep chatting" with "You hit your 5-hour message limit"
       and native buttons "Not now" / "Explore plans".
    2. "Keep chatting with Claude Pro" with a reset-time sentence and a
       role=button text link "Not now", alongside "Upgrade to Pro" and
       "See all plans".
    """
    normalized_title = re.sub(r"\s+", " ", title or "").strip().casefold()
    normalized_body = re.sub(r"\s+", " ", body_text or "").strip()
    labels = {
        re.sub(r"\s+", " ", item or "").strip().casefold()
        for item in button_labels
    }

    old_variant = (
        normalized_title == "upgrade to keep chatting"
        and bool(re.search(
            r"you hit your 5[- ]hour message limit.*?resets at",
            normalized_body,
            re.IGNORECASE,
        ))
        and {"not now", "explore plans"}.issubset(labels)
    )

    new_variant = (
        normalized_title == "keep chatting with claude pro"
        and bool(re.search(r"your free messages return at\b", normalized_body, re.I))
        and bool(re.search(r"or keep going now with pro\b", normalized_body, re.I))
        and {"not now", "upgrade to pro", "see all plans"}.issubset(labels)
    )
    return old_variant or new_variant


async def locate_quota_upgrade_dialog(page: Page) -> tuple[Any, Any] | None:
    """Return a verified quota modal root and its exact accessible 'Not now' action.

    The action can be either a native <button> or a text link implemented as
    <span role="button">. The heading, quota-specific reset text, and the
    complete set of variant-specific actions must belong to the same ancestor.
    This prevents clicking an unrelated 'Not now' elsewhere on the page.
    """
    try:
        headings = page.get_by_role(
            "heading",
            name=re.compile(
                r"^(?:Upgrade to keep chatting|Keep chatting with Claude Pro)$",
                re.I,
            ),
            exact=True,
        )
        for index in range(await headings.count()):
            heading = headings.nth(index)
            if not await heading.is_visible():
                continue
            root = heading.locator(
                "xpath=ancestor::*[.//*["
                "(@role='button' or self::button) and normalize-space(.)='Not now'"
                "]][1]"
            )
            if await root.count() != 1:
                continue
            title = (await heading.inner_text(timeout=1_000)).strip()
            body_text = await root.inner_text(timeout=1_500)
            labels = await root.locator("button, [role='button']").evaluate_all(
                "els => els.filter(el => { const r=el.getBoundingClientRect(); "
                "const s=getComputedStyle(el); return r.width>0 && r.height>0 && "
                "s.display!=='none' && s.visibility!=='hidden'; }).map(el => "
                "(el.innerText || el.getAttribute('aria-label') || '')"
                ".replace(/\\s+/g, ' ').trim())"
            )
            if not is_quota_upgrade_dialog(title, body_text, labels):
                continue

            not_now = root.get_by_role("button", name="Not now", exact=True)
            if await not_now.count() != 1:
                continue
            return root, not_now
    except Exception as exc:
        logger.debug("Quota-Upgrade-Dialog konnte nicht ausgewertet werden: %s", exc)
    return None


async def quota_upgrade_dialog_state(page: Page) -> dict[str, Any]:
    """Check whether the quota upgrade modal is visible and safely dismissible."""
    result: dict[str, Any] = {
        "visible": False,
        "not_now_visible": False,
        "not_now_enabled": False,
        "not_now_actionability": "dialog-not-found",
        "dialog_variant": "unknown",
    }
    located = await locate_quota_upgrade_dialog(page)
    if located is None:
        return result
    root, not_now = located
    result["visible"] = True
    try:
        title = await root.get_by_role("heading").first.inner_text(timeout=1_000)
        result["dialog_variant"] = (
            "keep-chatting-pro" if "Keep chatting with Claude Pro" in title
            else "upgrade-to-keep-chatting"
        )
        result["not_now_visible"] = await not_now.is_visible()
        if not result["not_now_visible"]:
            result["not_now_actionability"] = "not-now-not-visible"
            return result
        if not await not_now.is_enabled():
            result["not_now_actionability"] = "not-now-disabled"
            return result
        ok, detail = await trial_click_actionable(not_now, timeout_ms=1_500)
        result["not_now_enabled"] = ok
        result["not_now_actionability"] = detail
    except Exception as exc:
        result["not_now_actionability"] = f"probe-error:{type(exc).__name__}"
    return result


async def dismiss_quota_upgrade_dialog(page: Page, dry_run: bool = False) -> bool:
    """Click only the quota modal's 'Not now' button; never select 'Explore plans'."""
    state = await quota_upgrade_dialog_state(page)
    if not state["visible"]:
        return False
    if not state["not_now_enabled"]:
        logger.warning(
            "Quota-Upgrade-Dialog erkannt, aber 'Not now' ist nicht sicher klickbar (%s).",
            state["not_now_actionability"],
        )
        return False
    if dry_run:
        logger.info(
            "DRY-RUN: Quota-Upgrade-Dialog erkannt; 'Not now' wäre geklickt worden. "
            "'Explore plans' bleibt unberührt."
        )
        return False

    located = await locate_quota_upgrade_dialog(page)
    if located is None:
        logger.info("Quota-Dialog ist vor dem Klick bereits verschwunden.")
        return False
    root, not_now = located
    trial_ok, detail = await trial_click_actionable(not_now, timeout_ms=2_000)
    if not trial_ok:
        logger.warning(
            "Klick auf 'Not now' abgebrochen: Playwright-Prüfung fehlgeschlagen (%s).",
            detail,
        )
        return False
    await not_now.click(timeout=3_000)
    logger.info(
        "Quota-Upgrade-Dialog (%s) mit 'Not now' geschlossen; Upgrade-Aktionen nicht ausgewählt.",
        state.get("dialog_variant", "unknown"),
    )
    try:
        await root.wait_for(state="hidden", timeout=2_000)
        logger.info("Quota-Upgrade-Dialog ist nicht mehr sichtbar.")
    except Exception:
        logger.warning(
            "'Not now' wurde geklickt, aber genau dieser Dialog ist weiterhin sichtbar. "
            "Kein Wiederholungsklick; der Watcher prüft später erneut."
        )
        return False
    notify("Claude-Kontingent erreicht", "Upgrade-Dialog mit 'Not now' geschlossen. Der Watcher überwacht weiter.")
    return True


async def dismiss_consecutive_quota_upgrade_dialogs(
    page: Page,
    dry_run: bool = False,
    followup_window_seconds: float = 6.0,
    followup_poll_seconds: float = 0.5,
    max_dismissals: int = 5,
) -> tuple[int, dict[str, Any]]:
    """Dismiss a chain of quota dialogs and watch briefly for a follow-up variant.

    Claude can replace one quota modal with another variant after the first
    ``Not now`` click. A one-click-per-main-loop guard would then leave the next
    dialog open. This routine treats each newly visible, independently verified
    quota modal as a separate dismissal and polls quickly for a short quiet window
    after every successful close. It never clicks plan/upgrade actions.
    """
    dismissed = 0
    poll_interval = max(0.1, float(followup_poll_seconds))
    quiet_checks = max(1, int(max(0.0, followup_window_seconds) / poll_interval))
    checks_since_last_dismissal = 0
    latest_state: dict[str, Any] = {"visible": False}

    while True:
        latest_state = await quota_upgrade_dialog_state(page)
        if not latest_state.get("visible"):
            if dismissed == 0 or checks_since_last_dismissal >= quiet_checks:
                return dismissed, latest_state
            await asyncio.sleep(poll_interval)
            checks_since_last_dismissal += 1
            continue

        variant = latest_state.get("dialog_variant", "unknown")
        logger.info(
            "Quota-Upgrade-Dialog erkannt: Variante=%s, Not now sichtbar=%s, "
            "klickbar=%s, Prüfung=%s, Folge-Dialoge geschlossen=%d.",
            variant,
            latest_state.get("not_now_visible", False),
            latest_state.get("not_now_enabled", False),
            latest_state.get("not_now_actionability", "unbekannt"),
            dismissed,
        )
        if dry_run:
            await dismiss_quota_upgrade_dialog(page, dry_run=True)
            return dismissed, latest_state

        if dismissed >= max(1, int(max_dismissals)):
            logger.warning(
                "Sicherheitsgrenze erreicht: maximal %d Quota-Dialoge in einer Folge "
                "geschlossen. Weiterer Dialog bleibt unangetastet.",
                max_dismissals,
            )
            return dismissed, latest_state

        did_dismiss = await dismiss_quota_upgrade_dialog(page, dry_run=False)
        if not did_dismiss:
            return dismissed, latest_state

        dismissed += 1
        checks_since_last_dismissal = 0
        # Give React/Claude time to mount a second modal, then inspect it more
        # frequently than the normal five-second monitoring interval.
        await asyncio.sleep(poll_interval)


async def quota_retry_state(page: Page, snapshot: dict[str, Any]) -> tuple[bool, bool, str]:
    """Inspect Claude's rate-limit Retry control without confusing it with generic Retry."""
    label = str(snapshot.get("retryLabel", ""))
    visible = bool(snapshot.get("retryVisible", False))
    enabled = bool(snapshot.get("retryEnabled", False))
    explicitly_rate_limited = bool(
        re.search(r"usage limit reached|rate limit|kontingent|nutzungsgrenze", label, re.I)
    )
    if not explicitly_rate_limited:
        return False, False, label
    return visible, enabled, label


async def choose_claude_page(context: BrowserContext) -> Page | None:
    pages = context.pages
    claude_pages: list[Page] = []
    for page in pages:
        try:
            if "claude.ai" in page.url:
                claude_pages.append(page)
        except Exception:
            pass
    return claude_pages[-1] if claude_pages else (pages[-1] if pages else None)


async def classify(page: Page, config: dict[str, Any]) -> dict[str, Any]:
    text = await safe_body_text(page)
    snapshot = await latest_assistant_snapshot(page)
    question, question_reason = detect_question(snapshot)
    generating = await is_generating(page)
    continue_visible, continue_enabled, continue_count = (
        await continue_button_state(page, snapshot)
    )
    retry_visible, retry_enabled, retry_label = await quota_retry_state(page, snapshot)
    quota = quota_banner_present(text, snapshot) or retry_visible
    action_ready = (continue_visible and continue_enabled) or (retry_visible and retry_enabled)
    complete, complete_reason, artifacts_ready = await detect_pr_package(
        snapshot, quota, question, generating, config
    )

    # Safety priority: user interaction > final completion > quota recovery > work state.
    if question:
        state, reason = "NEEDS_USER", question_reason
    elif complete and bool(config.get("stop_when_pr_package_ready", True)):
        state, reason = "DONE", complete_reason
    elif quota and action_ready:
        if continue_visible and continue_enabled:
            state, reason = "QUOTA_READY", (
                "Kontingentmeldung und Playwright-Actionability-Prüfung erfolgreich; "
                f"Wrapper-Marker={snapshot.get('quotaContinueWrapperDisabled', False)}"
            )
        else:
            state, reason = "QUOTA_READY_RETRY", f"Rate-limit Retry aktiviert: {retry_label}"
    elif quota:
        state, reason = "WAITING_FOR_QUOTA", (
            f"Kontingent erschöpft; Continue sichtbar={continue_visible}, "
            f"aktiviert={continue_enabled}, Continue-Anzahl={continue_count}, "
            f"Continue-DOM-Sperre={snapshot.get('quotaContinueDisabledReason', '') or 'keine'}, "
            f"Wrapper-Marker={snapshot.get('quotaContinueWrapperDisabled', False)}, "
            f"Playwright-Trial={snapshot.get('quotaContinueActionability', 'nicht geprüft')}, "
            f"Retry sichtbar={retry_visible}, Retry aktiviert={retry_enabled}; "
            f"Quota-Banner={snapshot.get('quotaBannerText', '')!r}; {complete_reason}"
        )
    elif generating or snapshot.get("isStreaming") == "true":
        state, reason = "WORKING", "Claude generiert eine Antwort"
    elif artifacts_ready:
        state, reason = "ARTIFACTS_PENDING_FINAL", (
            "Patch und PR-Body sind angehängt, aber die abschließende Ergebnisantwort "
            f"fehlt noch; {complete_reason}"
        )
    elif not text.strip():
        state, reason = "PAGE_NOT_READY", "Seiteninhalt noch nicht verfügbar"
    elif "sign in" in text[-6_500:].casefold() or "log in" in text[-6_500:].casefold() or "anmelden" in text[-6_500:].casefold():
        state, reason = "LOGIN_REQUIRED", "Anmeldung bei Claude erforderlich"
    else:
        state, reason = "MONITORING", "Kein sicher klassifizierbarer Sonderzustand"

    return {
        "state": state,
        "reason": reason,
        "quota": quota,
        "continue_visible": continue_visible,
        "continue_enabled": continue_enabled,
        "continue_count": continue_count,
        "retry_visible": retry_visible,
        "retry_enabled": retry_enabled,
        "retry_label": retry_label,
        "generating": generating,
        "question": question,
        "complete": complete,
        "artifacts_ready": artifacts_ready,
        "snapshot": snapshot,
    }


async def stable_quota_action(
    page: Page, config: dict[str, Any], dry_run: bool, action: str
) -> bool:
    """Recheck a quota action before clicking; Continue and rate-limit Retry are distinct."""
    first_info = await classify(page, config)
    if not first_info["quota"] or first_info["question"] or first_info["complete"]:
        return False
    if action == "continue":
        if not (first_info["continue_visible"] and first_info["continue_enabled"]):
            return False
        if not bool(config.get("auto_click_continue", True)):
            logger.info("Continue erkannt, aber auto_click_continue ist deaktiviert.")
            return False
    elif action == "retry":
        if not (first_info["retry_visible"] and first_info["retry_enabled"]):
            return False
        if not bool(config.get("auto_click_quota_retry", True)):
            logger.info("Rate-limit Retry erkannt, aber auto_click_quota_retry ist deaktiviert.")
            return False
    else:
        return False

    wait_seconds = float(config.get("continue_stability_seconds", 2.5))
    await asyncio.sleep(max(0.5, wait_seconds))
    second_info = await classify(page, config)
    if not second_info["quota"] or second_info["question"] or second_info["complete"]:
        logger.info("Kontingentaktion nicht ausgeführt: Zustand hat sich geändert.")
        return False

    if action == "continue":
        ready = second_info["continue_visible"] and second_info["continue_enabled"]
    else:
        ready = second_info["retry_visible"] and second_info["retry_enabled"]
    if not ready:
        logger.info("Kontingentaktion nicht ausgeführt: Button ist nicht mehr eindeutig aktiviert.")
        return False

    if dry_run:
        logger.info("DRY-RUN: %s wäre jetzt einmal ausgeführt worden.", action)
        return False

    if action == "continue":
        warning = page.locator('[data-testid="message-warning"]:visible').last
        if await warning.count() and await warning.is_visible():
            locator = warning.get_by_role(
                "button", name=re.compile(r"^\s*continue\s*$", re.I)
            )
        else:
            locator = page.get_by_role(
                "button", name=re.compile(r"^\s*continue\s*$", re.I)
            )
        if await locator.count() != 1:
            logger.warning("Continue-Klick abgebrochen: Button ist nicht eindeutig.")
            return False
        # Repeat the non-clicking actionability test immediately before the click.
        trial_ok, trial_detail = await trial_click_actionable(
            locator, timeout_ms=3_000
        )
        if not trial_ok:
            logger.warning(
                "Continue-Klick abgebrochen: Playwright-Prüfung nicht erfolgreich (%s).",
                trial_detail,
            )
            return False
        await locator.click(timeout=5_000)
        logger.info("Continue im Kontingentbanner wurde einmal geklickt.")
        notify("Claude fortgesetzt", "Der aktivierte Continue-Button wurde einmal angeklickt.")
    else:
        locator = page.locator(
            'article[data-transcript-row="true"][data-perf-row="assistant"]'
        ).last.locator('[data-testid="action-bar-retry"]')
        await locator.click(timeout=5_000)
        logger.info("Der ausdrücklich als Usage-Limit-Retry gekennzeichnete Retry wurde einmal geklickt.")
        notify("Claude fortgesetzt", "Der aktivierte Retry nach Kontingentlimit wurde einmal angeklickt.")
    return True


def write_pid() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(f"{os.getpid()}\n", encoding="utf-8")


def remove_pid() -> None:
    try:
        if PID_FILE.exists() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_FILE.unlink()
    except OSError:
        pass


async def run(args: argparse.Namespace) -> int:
    config = load_config(Path(args.config).expanduser())
    cdp_url = str(config.get("cdp_url", "http://127.0.0.1:9222"))

    if args.dry_run:
        logger.warning("DRY-RUN aktiv: Es werden keine Continue-/Retry-Klicks ausgeführt.")

    logger.info("Starte %s ohne systemd.", APP_NAME)
    logger.info("Verbinde mit lokalem Chrome über CDP: %s", cdp_url)
    logger.info("Logdatei: %s", LOG_FILE)

    async with async_playwright() as playwright:
        try:
            browser = await playwright.chromium.connect_over_cdp(cdp_url, timeout=5_000)
        except Exception as exc:
            raise RuntimeError(
                "Keine Verbindung zu Chrome. Bitte zuerst ./open-browser.sh starten, "
                "im geöffneten Chrome bei Claude anmelden und danach ./start.sh ausführen. "
                f"CDP-Adresse: {cdp_url}"
            ) from exc

        contexts = browser.contexts
        if not contexts:
            raise RuntimeError(
                "Chrome ist erreichbar, stellt aber keinen Browser-Kontext bereit. "
                "Bitte Chrome über ./open-browser.sh neu starten."
            )
        context = contexts[0]
        page = await choose_claude_page(context)
        if page is None:
            page = await context.new_page()
        if "claude.ai" not in page.url:
            await page.goto(str(config.get("start_url", "https://claude.ai/")), wait_until="domcontentloaded")

        logger.info("Mit Chrome verbunden. Claude-Chat und Issue-Auswahl im Browser prüfen.")
        notify("Claude PR Watcher gestartet", "Der lokale Chrome-Browser wird jetzt überwacht.")
        last_state: str | None = None
        last_reason: str | None = None
        quota_cycle_clicked = False
        last_quota_identity = ""
        last_notice = 0.0

        while True:
            if not context.pages:
                logger.warning("Browserfenster wurde geschlossen. Beende Watcher.")
                return 0
            page = await choose_claude_page(context)
            if page is None:
                await asyncio.sleep(float(config.get("poll_seconds", 5)))
                continue

            # A quota limit can produce more than one modal in sequence. For
            # example, dismissing "Upgrade to keep chatting" may reveal a second
            # "Keep chatting with Claude Pro" dialog. Close every independently
            # verified "Not now" dialog and poll briefly for follow-ups before
            # classifying the underlying chat. There is deliberately no global
            # one-click guard: it previously suppressed the second modal.
            dismissed_dialogs, popup_state = await dismiss_consecutive_quota_upgrade_dialogs(
                page,
                dry_run=args.dry_run,
                followup_window_seconds=float(
                    config.get("quota_dialog_followup_window_seconds", 6.0)
                ),
                followup_poll_seconds=float(
                    config.get("quota_dialog_followup_poll_seconds", 0.5)
                ),
                max_dismissals=int(
                    config.get("quota_dialog_max_dismissals_per_window", 5)
                ),
            )
            if popup_state.get("visible"):
                state = "QUOTA_UPGRADE_DIALOG"
                reason = (
                    "Quota-Upgrade-Dialog bleibt sichtbar; "
                    f"Variante={popup_state.get('dialog_variant', 'unknown')}, "
                    f"Not now sichtbar={popup_state.get('not_now_visible', False)}, "
                    f"klickbar={popup_state.get('not_now_enabled', False)}, "
                    f"Prüfung={popup_state.get('not_now_actionability', 'unbekannt')}, "
                    f"bereits in dieser Folge geschlossen={dismissed_dialogs}"
                )
                if state != last_state or reason != last_reason:
                    logger.info("Zustand: %s | %s", state, reason)
                    last_state, last_reason = state, reason
                await asyncio.sleep(max(1.0, float(config.get("poll_seconds", 5))))
                continue
            if dismissed_dialogs:
                logger.info(
                    "Quota-Popup-Folge abgearbeitet: %d Dialog(e) mit 'Not now' geschlossen; "
                    "kein weiterer Dialog im %.1f-Sekunden-Nachlauf erkannt.",
                    dismissed_dialogs,
                    float(config.get("quota_dialog_followup_window_seconds", 6.0)),
                )
                last_state = None
                last_reason = None

            info = await classify(page, config)
            state = str(info["state"])
            reason = str(info["reason"])
            body_text = await safe_body_text(page)

            # Reset per-cycle guard only after both the banner and rate-limit retry vanish.
            if not info["quota"]:
                quota_cycle_clicked = False
                last_quota_identity = ""
            else:
                quota_lines = [
                    line.strip() for line in body_text.splitlines()
                    if compile_any(QUOTA_PATTERNS, line)
                ]
                retry_label = str(info.get("retry_label", ""))
                identity = " | ".join(quota_lines) or retry_label
                if identity and last_quota_identity and identity != last_quota_identity:
                    quota_cycle_clicked = False
                if identity:
                    last_quota_identity = identity

            if state != last_state or reason != last_reason:
                logger.info("Zustand: %s | %s", state, reason)
                last_state, last_reason = state, reason

            if state == "DONE":
                message = "Patch, PR-Body und abschließender Ergebnisbericht erkannt. Kein weiterer Klick."
                logger.info(message)
                notify("Claude-Aufgabe fertig", message)
                return 0

            if state == "NEEDS_USER":
                now = time.monotonic()
                if now - last_notice > 90:
                    notify(
                        "Rückfrage in Claude",
                        "Eine Rückfrage/Auswahl wurde erkannt. Bitte manuell beantworten; es wird nichts ausgewählt.",
                    )
                    last_notice = now

            elif state == "ARTIFACTS_PENDING_FINAL":
                now = time.monotonic()
                if now - last_notice > 180:
                    notify(
                        "PR-Dateien vorhanden – Antwort noch nicht fertig",
                        "Patch und PR-Body sind vorhanden, aber Claude hat den abschließenden Bericht noch nicht geliefert.",
                    )
                    last_notice = now

            elif state == "LOGIN_REQUIRED":
                now = time.monotonic()
                if now - last_notice > 90:
                    notify("Claude-Anmeldung erforderlich", "Bitte im geöffneten Browser anmelden.")
                    last_notice = now

            elif state in {"QUOTA_READY", "QUOTA_READY_RETRY"} and not quota_cycle_clicked:
                action = "continue" if state == "QUOTA_READY" else "retry"
                did_click = await stable_quota_action(page, config, args.dry_run, action)
                if did_click:
                    quota_cycle_clicked = True

            elif state in {"QUOTA_READY", "QUOTA_READY_RETRY"} and quota_cycle_clicked:
                logger.info("Dieser Kontingentzyklus wurde bereits bedient; warte auf Zustandswechsel.")

            await asyncio.sleep(max(2.0, float(config.get("poll_seconds", 5))))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Pfad zur JSON-Konfiguration")
    parser.add_argument("--dry-run", action="store_true", help="Erkennt Zustände, klickt aber niemals Continue/Retry")
    return parser.parse_args()


def _handle_terminate(signum: int, _frame: Any) -> None:
    logger.info("Stop-Signal (%s) empfangen; Watcher wird beendet, Chrome bleibt geöffnet.", signum)
    raise KeyboardInterrupt


def main() -> int:
    args = parse_args()
    signal.signal(signal.SIGTERM, _handle_terminate)
    write_pid()
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        logger.info("Beendet durch Benutzer (Ctrl+C).")
        return 130
    except Exception as exc:
        logger.exception("Unerwarteter Fehler: %s", exc)
        notify("Claude PR Watcher: Fehler", str(exc)[:180])
        return 1
    finally:
        remove_pid()


if __name__ == "__main__":
    raise SystemExit(main())
