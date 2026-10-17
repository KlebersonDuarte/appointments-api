from tests.conftest import MONDAY, SATURDAY


def test_lists_every_slot_of_a_free_working_day(client, professional):
    body = client.get(f"/professionals/{professional['id']}/availability", params={"date": MONDAY}).json()

    assert body["working_day"] is True
    assert body["slot_minutes"] == 30
    assert [slot["start"] for slot in body["slots"]] == [
        "09:00:00",
        "09:30:00",
        "10:00:00",
        "10:30:00",
        "11:00:00",
        "11:30:00",
    ]
    assert body["slots"][-1]["end"] == "12:00:00"


def test_non_working_day_has_no_slots(client, professional):
    body = client.get(f"/professionals/{professional['id']}/availability", params={"date": SATURDAY}).json()

    assert body["working_day"] is False
    assert body["slots"] == []


def test_booked_slots_disappear_and_come_back_when_cancelled(client, professional, book):
    appointment = book(f"{MONDAY}T10:00").json()

    def starts():
        response = client.get(f"/professionals/{professional['id']}/availability", params={"date": MONDAY})
        return [slot["start"] for slot in response.json()["slots"]]

    assert "10:00:00" not in starts()
    assert len(starts()) == 5

    assert client.post(f"/appointments/{appointment['id']}/cancel").status_code == 200
    assert "10:00:00" in starts()


def test_past_slots_of_today_are_not_offered(client, professional):
    # "Now" is Friday 10:00: the 09:00, 09:30 and 10:00 slots are gone, 10:30 onwards remain
    body = client.get(f"/professionals/{professional['id']}/availability", params={"date": "2026-10-16"}).json()

    assert [slot["start"] for slot in body["slots"]] == ["10:30:00", "11:00:00", "11:30:00"]


def test_invalid_date_is_rejected(client, professional):
    response = client.get(f"/professionals/{professional['id']}/availability", params={"date": "tomorrow"})
    assert response.status_code == 422

    assert client.get("/professionals/999/availability", params={"date": MONDAY}).status_code == 404
