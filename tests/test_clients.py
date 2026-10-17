def test_create_and_get_a_client(client):
    created = client.post("/clients", json={"name": "Maria", "email": "Maria@Example.com", "phone": "11 99999-0000"})

    assert created.status_code == 201
    body = created.json()
    assert body["email"] == "maria@example.com"  # emails are stored in lower case

    assert client.get(f"/clients/{body['id']}").json()["name"] == "Maria"


def test_duplicate_email_is_a_409_even_with_different_case(client):
    client.post("/clients", json={"name": "Maria", "email": "maria@example.com"})
    response = client.post("/clients", json={"name": "Other", "email": "MARIA@example.com"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


def test_invalid_email_is_rejected(client):
    response = client.post("/clients", json={"name": "Maria", "email": "not-an-email"})
    assert response.status_code == 422


def test_unknown_client_is_404(client):
    assert client.get("/clients/42").json()["error"]["code"] == "CLIENT_NOT_FOUND"


def test_search_clients_by_name_or_email(client):
    client.post("/clients", json={"name": "Maria Silva", "email": "maria@example.com"})
    client.post("/clients", json={"name": "João Souza", "email": "joao@example.com"})

    assert client.get("/clients", params={"search": "silva"}).json()["total"] == 1
    assert client.get("/clients", params={"search": "joao@"}).json()["total"] == 1
    assert client.get("/clients").json()["total"] == 2
