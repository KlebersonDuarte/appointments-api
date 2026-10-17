def test_create_a_professional_with_defaults(client):
    response = client.post("/professionals", json={"name": "Dr. Bia"})

    assert response.status_code == 201
    body = response.json()
    assert body["work_days"] == [0, 1, 2, 3, 4]
    assert body["work_start"] == "09:00:00"
    assert body["work_end"] == "17:00:00"
    assert body["slot_minutes"] == 30


def test_validation_errors_use_the_standard_error_shape(client):
    response = client.post("/professionals", json={"name": "A", "slot_minutes": 1, "work_days": [9]})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert {d["field"] for d in error["details"]} == {"name", "slot_minutes", "work_days.0"}


def test_hours_must_fit_at_least_one_slot(client):
    response = client.post(
        "/professionals", json={"name": "Dr. Bia", "work_start": "09:00", "work_end": "09:20", "slot_minutes": 30}
    )
    assert response.status_code == 422


def test_work_days_are_sorted_and_cannot_repeat(client):
    ok = client.post("/professionals", json={"name": "Dr. Bia", "work_days": [4, 2, 0]})
    assert ok.json()["work_days"] == [0, 2, 4]

    repeated = client.post("/professionals", json={"name": "Dr. Bia", "work_days": [1, 1]})
    assert repeated.status_code == 422


def test_get_update_and_delete(client, professional):
    pid = professional["id"]

    assert client.get(f"/professionals/{pid}").json()["name"] == "Dr. Ana Lima"

    updated = client.put(
        f"/professionals/{pid}",
        json={
            "name": "Dra. Ana Lima",
            "specialty": "Cardiology",
            "work_days": [0, 1, 2, 3, 4],
            "work_start": "09:00",
            "work_end": "12:00",
            "slot_minutes": 30,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Dra. Ana Lima"

    assert client.delete(f"/professionals/{pid}").status_code == 204
    assert client.get(f"/professionals/{pid}").json()["error"]["code"] == "PROFESSIONAL_NOT_FOUND"


def test_unknown_professional_is_404(client):
    response = client.get("/professionals/999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PROFESSIONAL_NOT_FOUND"


def test_list_paginates_and_searches(client):
    for name, specialty in [("Dr. Ana", "Cardiology"), ("Dr. Bruno", "Dermatology"), ("Dra. Clara", "Cardiology")]:
        client.post("/professionals", json={"name": name, "specialty": specialty})

    page = client.get("/professionals", params={"limit": 2, "page": 1}).json()
    assert [p["name"] for p in page["items"]] == ["Dr. Ana", "Dr. Bruno"]
    assert (page["total"], page["pages"], page["page"], page["limit"]) == (3, 2, 1, 2)

    page2 = client.get("/professionals", params={"limit": 2, "page": 2}).json()
    assert [p["name"] for p in page2["items"]] == ["Dra. Clara"]

    cardiology = client.get("/professionals", params={"search": "cardio"}).json()
    assert cardiology["total"] == 2

    assert client.get("/professionals", params={"limit": 1000}).status_code == 422


def test_schedule_cannot_change_with_future_appointments(client, professional, book):
    assert book("2026-10-19T09:00").status_code == 201

    payload = {**professional, "work_end": "17:00"}
    response = client.put(f"/professionals/{professional['id']}", json=payload)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "HAS_FUTURE_APPOINTMENTS"

    # Changing only the name is fine
    assert client.put(f"/professionals/{professional['id']}", json={**professional, "name": "New"}).status_code == 200


def test_professional_with_appointments_cannot_be_deleted(client, professional, book):
    book("2026-10-19T09:00")

    response = client.delete(f"/professionals/{professional['id']}")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "HAS_APPOINTMENTS"
