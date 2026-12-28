"""Fictional deal histories and hand-labelled answers. No replay implementation."""

from copy import deepcopy
from datetime import datetime, timedelta

# Each office starts with both reviews complete. Additional records precede
# the three alternatives. Answer columns are pricing, SSO, forecast, task, outreach.
PROFILES = {
    "ready": ([], "KEEP KEEP COMMIT FILE REVIEW"),
    "revoked": ([("permission", "REVOKED")], "KEEP KEEP COMMIT FILE HOLD"),
    "shared": ([("identity", "SHARED_INBOX")], "KEEP KEEP COMMIT FILE HOLD"),
    "unclear": ([("identity", "AMBIGUOUS")], "KEEP KEEP COMMIT FILE HOLD"),
    "early": ([("stage", "OPEN"), ("task", "CHECK")], "KEEP KEEP PIPELINE CHECK REVIEW"),
    "lost": ([("stage", "LOST"), ("task", "DONE")], "KEEP KEEP OMIT DONE REVIEW"),
    "quoted": ([("rate", 8200)], "REOPEN KEEP PIPELINE REPRICE REVIEW"),
    "switched": ([("sso", "OIDC")], "KEEP REOPEN PIPELINE SECURE REVIEW"),
    "both": ([("sso", "OIDC"), ("rate", 8200)], "REOPEN REOPEN PIPELINE REPRICE REVIEW"),
    "renewed": ([("rate", 8200), ("pricing", {"seats": 1, "rate": 2})],
                "KEEP KEEP COMMIT FILE REVIEW"),
    "blocked": ([("permission", "REVOKED"), ("identity", "SHARED_INBOX"), ("stage", "OPEN")],
                "KEEP KEEP PIPELINE FILE HOLD"),
    "migrated": ([("sso", "OIDC"), ("security", {"sso": 2}), ("task", "CHECK")],
                 "KEEP KEEP COMMIT CHECK REVIEW"),
}

# These are explicit changes to the corresponding answer columns. An empty
# patch is a negative control. Never infer an answer from the event being tested.
PRICE = dict(pricing="REOPEN", forecast="PIPELINE", task="REPRICE")
SSO = dict(sso="REOPEN", forecast="PIPELINE", task="SECURE")
RESTORE_PRICE = dict(pricing="KEEP", forecast="COMMIT", task="FILE")
RESTORE_SSO = dict(sso="KEEP", forecast="COMMIT", task="FILE")
HOLD = dict(outreach="HOLD")
REVIEW = dict(outreach="REVIEW")
OMIT = dict(forecast="OMIT")
OPEN = dict(forecast="PIPELINE")
COMMIT = dict(forecast="COMMIT")
CHECK = dict(task="CHECK")
DONE = dict(task="DONE")
SAME = {}
PRICE_SIGNOFF = {"seats": 1, "rate": 2}
SSO_SIGNOFF = {"sso": 2}


def east(field, value, changes, timing="current"):
    return "East", field, value, changes, timing


def harbor(field, value, changes, timing="current"):
    return "Harbor", field, value, changes, timing


# Family name, East seats, East history, Harbor history, three independent edits.
CASES = [
    ("seat-correction", 12, "revoked", "ready",
     east("seats", 9, PRICE, "late"), east("sso", "OIDC", SSO), harbor("rate", 8800, PRICE)),
    ("group-address", 35, "shared", "early",
     east("identity", "VERIFIED", REVIEW), east("permission", "REVOKED", SAME),
     harbor("stage", "COMMIT", COMMIT)),
    ("duplicate-contact", 18, "unclear", "revoked",
     east("identity", "VERIFIED", REVIEW, "boundary"), east("identity", "SHARED_INBOX", SAME),
     harbor("permission", "GRANTED", SAME)),
    ("new-owner-review", 6, "early", "migrated",
     east("task", "DONE", DONE), harbor("identity", "AMBIGUOUS", HOLD),
     harbor("sso", "SAML", SSO, "late")),
    ("revised-quote", 120, "quoted", "ready",
     east("pricing", PRICE_SIGNOFF, RESTORE_PRICE), east("rate", 9400, SAME),
     harbor("permission", "REVOKED", HOLD)),
    ("provider-switch", 84, "switched", "shared",
     east("security", SSO_SIGNOFF, RESTORE_SSO), east("task", "DONE", SAME),
     harbor("sso", "OIDC", SSO)),
    ("two-reviews", 56, "both", "unclear",
     east("pricing", PRICE_SIGNOFF, dict(pricing="KEEP", task="SECURE")),
     east("security", SSO_SIGNOFF, dict(sso="KEEP")), harbor("identity", "VERIFIED", REVIEW)),
    ("return-to-pipeline", 24, "lost", "ready",
     east("stage", "OPEN", OPEN), east("stage", "COMMIT", COMMIT), east("task", "CHECK", CHECK)),
    ("fresh-approval", 72, "renewed", "quoted",
     east("rate", 8200, PRICE), harbor("pricing", PRICE_SIGNOFF, RESTORE_PRICE, "boundary"),
     east("stage", "LOST", OMIT)),
    ("unsubscribed-team", 45, "blocked", "migrated",
     east("identity", "VERIFIED", SAME), east("stage", "COMMIT", COMMIT), harbor("task", "DONE", DONE)),

    ("missing-signature", 8, "ready", "quoted",
     harbor("pricing", PRICE_SIGNOFF, SAME, "unseen"), harbor("stage", "LOST", OMIT),
     east("seats", 10, PRICE, "boundary")),
    ("contract-start", 52, "early", "renewed",
     harbor("rate", 7900, SAME, "scheduled"), east("rate", 7900, dict(pricing="REOPEN", task="REPRICE")),
     harbor("identity", "SHARED_INBOX", HOLD)),
    ("old-notice", 32, "revoked", "shared",
     east("permission", "GRANTED", SAME, "late"), harbor("identity", "VERIFIED", SAME, "expired"),
     east("task", "DONE", DONE)),
    ("delayed-opt-out", 14, "ready", "revoked",
     east("permission", "REVOKED", HOLD, "late"), east("permission", "REVOKED", SAME, "unseen"),
     harbor("identity", "VERIFIED", SAME)),
    ("closed-office", 19, "revoked", "lost",
     harbor("seats", 3, dict(pricing="REOPEN", task="REPRICE")), harbor("stage", "COMMIT", COMMIT),
     east("stage", "OPEN", OPEN)),
    ("retroactive-rate", 116, "renewed", "early",
     east("rate", 8300, PRICE, "late"), east("rate", 8300, SAME, "expired"),
     harbor("task", "DONE", DONE, "boundary")),
    ("future-migration", 210, "migrated", "switched",
     east("sso", "SAML", SAME, "scheduled"), harbor("security", SSO_SIGNOFF, RESTORE_SSO),
     harbor("identity", "SHARED_INBOX", HOLD)),
    ("security-queue", 92, "switched", "quoted",
     east("rate", 8500, dict(pricing="REOPEN", task="REPRICE")),
     harbor("sso", "OIDC", dict(sso="REOPEN")), east("stage", "LOST", OMIT)),
    ("lost-contact", 11, "unclear", "lost",
     east("stage", "LOST", OMIT), harbor("identity", "AMBIGUOUS", HOLD),
     east("identity", "VERIFIED", SAME, "scheduled")),
    ("late-filing", 26, "ready", "early",
     east("task", "DONE", DONE, "late"), east("task", "DONE", SAME, "unseen"),
     harbor("permission", "REVOKED", HOLD, "boundary")),

    ("rate-rollback", 63, "quoted", "renewed",
     east("pricing", dict(seats=1, rate=1), SAME), east("pricing", PRICE_SIGNOFF, RESTORE_PRICE, "late"),
     harbor("rate", 8100, PRICE)),
    ("contact-dispute", 48, "migrated", "unclear",
     harbor("identity", "VERIFIED", REVIEW, "late"), east("identity", "AMBIGUOUS", HOLD),
     harbor("seats", 8, PRICE)),
    ("filing-deadline", 31, "early", "lost",
     east("stage", "COMMIT", COMMIT, "boundary"), harbor("task", "FILE", dict(task="FILE")),
     east("sso", "OIDC", dict(sso="REOPEN", task="SECURE"))),
    ("bulk-renewal", 500, "renewed", "both",
     east("seats", 460, PRICE), harbor("security", SSO_SIGNOFF, dict(sso="KEEP")),
     harbor("task", "DONE", SAME)),
    ("joint-inbox", 37, "shared", "blocked",
     east("identity", "VERIFIED", REVIEW, "boundary"), harbor("permission", "GRANTED", SAME),
     harbor("rate", 9700, dict(pricing="REOPEN", task="REPRICE"))),
    ("security-expiry", 25, "ready", "switched",
     harbor("security", SSO_SIGNOFF, SAME, "expired"), east("sso", "OIDC", SSO, "boundary"),
     harbor("permission", "REVOKED", HOLD)),
    ("withdrawal-queue", 102, "quoted", "revoked",
     east("permission", "REVOKED", HOLD), harbor("task", "CHECK", CHECK),
     harbor("rate", 9100, SAME, "unseen")),
    ("provider-rollback", 76, "switched", "migrated",
     east("security", dict(sso=1), SAME), harbor("sso", "SAML", SSO),
     east("security", SSO_SIGNOFF, RESTORE_SSO, "boundary")),
    ("renewal-slips", 54, "both", "renewed",
     east("stage", "LOST", OMIT), harbor("stage", "OPEN", OPEN, "late"),
     harbor("task", "CHECK", CHECK)),
    ("new-alias", 13, "revoked", "unclear",
     east("identity", "SHARED_INBOX", SAME), harbor("identity", "VERIFIED", REVIEW),
     harbor("permission", "REVOKED", SAME)),

    ("late-discovery", 22, "lost", "switched",
     east("stage", "OPEN", OPEN, "late"), harbor("security", SSO_SIGNOFF, SAME, "unseen"),
     east("permission", "REVOKED", HOLD)),
    ("advance-order", 320, "early", "shared",
     east("seats", 310, SAME, "scheduled"), harbor("seats", 27, PRICE, "boundary"),
     east("identity", "AMBIGUOUS", HOLD)),
    ("repeated-signoff", 42, "migrated", "renewed",
     east("security", SSO_SIGNOFF, SAME), harbor("pricing", PRICE_SIGNOFF, SAME),
     east("permission", "REVOKED", HOLD, "boundary")),
    ("discount-window", 160, "shared", "ready",
     harbor("rate", 7200, SAME, "expired"), harbor("rate", 7200, PRICE, "boundary"),
     east("stage", "OPEN", OPEN)),
    ("closed-file", 15, "lost", "blocked",
     east("sso", "OIDC", dict(sso="REOPEN", task="SECURE")), east("task", "CHECK", SAME, "scheduled"),
     harbor("stage", "LOST", OMIT)),
    ("handover", 46, "blocked", "ready",
     harbor("task", "CHECK", CHECK, "late"), east("identity", "AMBIGUOUS", SAME),
     harbor("identity", "SHARED_INBOX", HOLD, "late")),
    ("provisional-address", 28, "unclear", "both",
     east("identity", "VERIFIED", SAME, "unseen"),
     harbor("pricing", PRICE_SIGNOFF, dict(pricing="KEEP", task="SECURE")), east("rate", 8900, PRICE)),
    ("dual-correction", 75, "quoted", "switched",
     east("pricing", PRICE_SIGNOFF, SAME, "scheduled"),
     harbor("security", SSO_SIGNOFF, RESTORE_SSO, "late"),
     harbor("seats", 64, dict(pricing="REOPEN", task="REPRICE"))),
    ("conflicting-records", 64, "both", "revoked",
     east("permission", "REVOKED", HOLD, "late"), harbor("permission", "GRANTED", SAME, "boundary"),
     east("security", SSO_SIGNOFF, SAME, "scheduled")),
    ("independent-branches", 99, "ready", "ready",
     east("seats", 100, PRICE), harbor("seats", 100, PRICE), harbor("permission", "REVOKED", HOLD)),
]

ORIGINS = {
    "seats": ("order", "buyer"),
    "rate": ("quote", "seller"),
    "sso": ("access", "architect"),
    "pricing": ("review", "finance"),
    "security": ("review", "security"),
    "stage": ("crm", "seller"),
    "task": ("queue", "operations"),
    "identity": ("directory", "steward"),
    "permission": ("preferences", "buyer"),
}
COLUMNS = ("pricing", "sso", "forecast", "task", "outreach")


def family(index, name, seats, east_profile, harbor_profile, *edits):
    start = datetime(2027, 1, 1) + timedelta(days=index)

    def stamp(seconds):
        return (start + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Seconds relative to the opening day, including a one-second boundary probe.
    valid, known = 4 * 86400, 7 * 86400
    clocks = {
        "current": (valid - 3600, valid, None),
        "late": (86400, known, None),
        "boundary": (valid, known, None),
        "scheduled": (valid + 1, valid, None),
        "unseen": (86400, known + 1, None),
        "expired": (86400, valid, valid),
    }
    events, expected, variants = [], {}, []

    def event(office, field, value, suffix, times):
        begin, seen, end = times
        chain = [e for e in events if e["office"] == office and e["field"] == field]
        source, role = ORIGINS[field]
        return dict(id=f"{name}-{suffix}", source=source, actor=f"{office}-{role}", office=office,
                    field=field, value=deepcopy(value), valid_from=stamp(begin),
                    valid_to=stamp(end) if end else None,
                    recorded_at=stamp(seen), revision=len(chain) + 1,
                    replaces=chain[-1]["id"] if chain else None)

    for office, count, profile in (("East", seats, east_profile), ("Harbor", 7 + index, harbor_profile)):
        updates, labels = PROFILES[profile]
        initial = [("seats", count), ("rate", 9500 + index * 100), ("sso", "SAML"),
                   ("stage", "COMMIT"), ("task", "FILE"), ("identity", "VERIFIED"),
                   ("permission", "GRANTED"), ("pricing", dict(seats=1, rate=1)),
                   ("security", dict(sso=1))]
        for field, value in initial + updates:
            offset = 60 * (1 + len(events))
            events.append(event(office, field, value, offset // 60, (offset, offset, None)))
        expected.update(zip((f"{office}.{key}" for key in COLUMNS), labels.split(), strict=True))

    for suffix, (office, field, value, changes, timing) in zip("abc", edits, strict=True):
        extra = event(office, field, value, suffix, clocks[timing])
        patch = {f"{office}.{key}": status for key, status in changes.items()}
        variants.append(dict(id=extra["id"], event=extra, expected=expected | patch,
                             required=sorted(patch), forbidden=sorted(expected.keys() - patch.keys())))
    return dict(id=name, valid_at=stamp(valid), known_at=stamp(known), events=events,
                expected=expected, variants=variants)


def corpus():
    return dict(schema="deal-replay/v1", families=[family(i, *case) for i, case in enumerate(CASES)])
