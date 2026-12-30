import pytest

from electeds.nominations import Action, Nomination, matching, parse


def nominee(first: str, middle: str, last: str, position: str, term: str, seq: int = 0, suffix: str | None = None) -> dict:
    return {
        "FirstName": first, "MiddleName": middle, "LastName": last, "Nominee_Sequence": seq, "Suffix": suffix,
        "Resides_At": "Hoboken", "Position": position, "Term": term, "noticeOfIntentDate": None,
    }


def action(first: str, middle: str, last: str, what: str, when: str, seq: int = 0) -> dict:
    return {"FirstName": first, "MiddleName": middle, "LastName": last, "Nominee_Sequence": seq, "NominationAction": what, "agendaDate": when}


PA = "to be a member of the Port Authority of New York and New Jersey"
NJT = "to be a member of the New Jersey Transit Corporation"
RAW = [
    [
        nominee("Joseph", " ", "Kelley", PA, "to replace Raymond Pocino, for the term prescribed by law."),
        # The same first and last name, a different middle name: a different nomination.
        nominee("Joseph", "A.", "Kelley", NJT, "for the term prescribed by law.", suffix="Jr."),
    ],
    [
        action("Joseph", " ", "Kelley", "Advise and Consent", "2/27/2023"),
        action("Joseph", " ", "Kelley", "Received and Referred to SJU", "1/30/2023"),
        action("Joseph", "A.", "Kelley", "Received and Referred to SJU", "3/6/2023"),
        action("Joseph", "A.", "Kelley", "Withdrawn", "5/1/2023"),
    ],
]


def test_parse():
    assert parse(2022, RAW) == [
        Nomination(2022, "Joseph Kelley", "Hoboken", PA, "to replace Raymond Pocino, for the term prescribed by law.", [
            Action("2023-01-30", "Received and Referred to SJU"),
            Action("2023-02-27", "Advise and Consent"),
        ]),
        Nomination(2022, "Joseph A. Kelley, Jr.", "Hoboken", NJT, "for the term prescribed by law.", [
            Action("2023-03-06", "Received and Referred to SJU"),
            Action("2023-05-01", "Withdrawn"),
        ]),
    ]
    pa, njt = parse(2022, RAW)
    assert (pa.received, pa.confirmed, pa.withdrawn) == ("2023-01-30", "2023-02-27", None)
    assert (njt.received, njt.confirmed, njt.withdrawn) == ("2023-03-06", None, "2023-05-01")


def test_matching():
    noms = parse(2022, RAW)
    assert [n.name for n in matching(noms, "port authority", None)] == ["Joseph Kelley"]
    assert [n.name for n in matching(noms, None, r"\bA\.")] == ["Joseph A. Kelley, Jr."]
    assert [n.name for n in matching(noms, "transit", "kelley")] == ["Joseph A. Kelley, Jr."]


def test_orphan_action():
    raw = [RAW[0], [action("Jane", " ", "Doe", "Advise and Consent", "1/2/2023")]]
    with pytest.raises(ValueError, match="an action for no nominee"):
        parse(2022, raw)
