from datetime import date, timedelta


def future(days=5):
    return (date.today() + timedelta(days=days)).isoformat()


def test_health(client, venues):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["datasets"]["dishes"] >= 20 and body["datasets"]["registered_venues"] >= 16
    assert body["models"]["live_data_fallback"] is True and body["serper"]["configured"] is False
    assert body["email"]["configured"] is False and body["email"]["problems"]


def test_auth_flow(client):
    r = client.post("/api/auth/register", json={"name": "A", "email": "a1@example.com", "password": "Password123"})
    assert r.status_code == 200
    assert client.post("/api/auth/register", json={"name": "A", "email": "a1@example.com", "password": "Password123"}).status_code == 409
    assert client.post("/api/auth/register", json={"name": "A", "email": "bad", "password": "Password123"}).status_code == 422
    assert client.post("/api/auth/login", json={"email": "a1@example.com", "password": "wrong"}).status_code == 401
    tok = client.post("/api/auth/login", json={"email": "a1@example.com", "password": "Password123"}).json()["token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"})
    assert me.status_code == 200 and me.json()["role"] == "tourist"
    assert client.get("/api/auth/me").status_code == 401


def test_catalog_filters(client, venues):
    vegan = client.get("/api/dishes", params={"diet": "vegan"}).json()["dishes"]
    assert vegan and all(d["diet"] == "vegan" for d in vegan)
    mild = client.get("/api/dishes", params={"spice_max": 2}).json()["dishes"]
    assert all(d["spice"] <= 2 for d in mild)
    assert client.get("/api/dishes/xit-kodi").json()["name"] == "Goan Fish Curry Rice"
    assert client.get("/api/dishes/nope").status_code == 404
    m = client.post("/api/dishes/by-ingredients", json={"ingredients": ["prawns", "coconut", "tamarind"]}).json()["matches"]
    assert m and m[0]["name"].startswith("Prawn")
    vlist = client.get("/api/venues", params={"diet": "vegan", "meal": "lunch"}).json()["venues"]
    assert vlist and all(v["suitable_count"] > 0 for v in vlist)
    sustainable = client.get("/api/venues", params={"sustainable": "true"}).json()["venues"]
    assert sustainable and all(v["labels"] for v in sustainable)
    detail = client.get(f"/api/venues/{venues['panjim-tavern']['id']}", params={"diet": "vegetarian"}).json()
    assert any(not i["fits_profile"] for i in detail["menu"]) and any(i["fits_profile"] for i in detail["menu"])


def test_vegetarian_never_gets_meat(client, venues):
    plan = client.post("/api/itinerary/plan", json={"days": 4, "base_area": "calangute", "profile": {"diet": "vegetarian", "spice_max": 2}}).json()
    assert plan["verification"]["verdict"] == "PASS"
    names = {i["name"] for d in plan["days"] for s in d["stops"] for i in s["items"]}
    forbidden = {"Prawn Balchao", "Pork Vindaloo", "Chicken Cafreal", "Goan Fish Curry Rice", "Sorpotel", "Recheado Mackerel", "Ambot Tik"}
    assert not (names & forbidden)
    assert all(i["diet"] in ("vegan", "vegetarian") for d in plan["days"] for s in d["stops"] for i in s["items"])
    assert all(i["spice"] <= 2 for d in plan["days"] for s in d["stops"] for i in s["items"])


def test_allergy_and_budget(client, venues):
    plan = client.post("/api/itinerary/plan", json={"days": 2, "base_area": "panjim", "budget_per_meal": 300,
                                                    "profile": {"diet": "vegan", "allergies": "cashew, tree nuts"}}).json()
    assert plan["verification"]["verdict"] == "PASS"
    assert any("Allergy note" in w for w in plan["warnings"])
    for d in plan["days"]:
        for s in d["stops"]:
            assert s["est_cost"] <= 300
            assert all(i["name"] != "Tendli Cashew Bhaji" for i in s["items"])


def test_verifier_catches_tampering(client, venues):
    from backend.services import itinerary
    plan = itinerary.plan(days=1, base_area="panjim", profile={"diet": "vegan"})
    plan["days"][0]["stops"][0]["venue"]["id"] = "totally-fake-restaurant"
    res = itinerary.verify(plan)
    assert res["verdict"] == "FAIL" and "not grounded" in res["issues"][0]["message"]
    plan2 = itinerary.plan(days=1, base_area="panjim", profile={"diet": "vegan"})
    plan2["days"][0]["stops"][1]["items"][0]["name"] = "Pork Vindaloo"
    assert itinerary.verify(plan2)["verdict"] == "FAIL"


def test_save_and_list_itineraries(client, tourist, tourist2):
    plan = client.post("/api/itinerary/plan", json={"days": 2, "base_area": "margao"}).json()
    assert client.post("/api/itineraries", json={"plan": plan}).status_code == 401
    saved = client.post("/api/itineraries", json={"plan": plan, "title": "Trip"}, headers=tourist)
    assert saved.status_code == 200
    mine = client.get("/api/itineraries", headers=tourist).json()
    assert len(mine) == 1 and mine[0]["title"] == "Trip"
    assert client.get("/api/itineraries", headers=tourist2).json() == []
    assert client.delete(f"/api/itineraries/{mine[0]['id']}", headers=tourist2).status_code == 404
    bad = dict(plan, days=[{"day": 1, "stops": [{"meal": "lunch", "time": "13:00", "venue": {"id": "fake"}, "items": [], "est_cost": 0}]}])
    assert client.post("/api/itineraries", json={"plan": bad}, headers=tourist).status_code == 400
    assert client.delete(f"/api/itineraries/{mine[0]['id']}", headers=tourist).status_code == 200


def test_booking_lifecycle_and_owner_site(client, tourist, tourist2, venues):
    tav, green = venues["panjim-tavern"], venues["panjim-greenthali"]
    body = {"venue_id": tav["id"], "date": future(), "time": "19:30", "party_size": 4, "notes": "Window table", "contact_phone": "+91 99999 00000"}
    assert client.post("/api/bookings", json=body).status_code == 401
    assert client.post("/api/bookings", json=body, headers=tourist).status_code == 400  # no explicit confirmation
    r1 = client.post("/api/bookings", json={**body, "confirm": True}, headers=tourist)
    assert r1.status_code == 200 and r1.json()["created"] is True
    ref = r1.json()["booking"]["reference"]
    import re
    assert re.fullmatch(r"KB-[A-Z2-9]{6}", ref)
    assert r1.json()["booking"]["status"] == "pending"
    r2 = client.post("/api/bookings", json={**body, "confirm": True}, headers=tourist)  # double click
    assert r2.json()["created"] is False and r2.json()["booking"]["reference"] == ref
    assert len(client.get("/api/bookings", headers=tourist).json()) == 1

    # validation
    assert client.post("/api/bookings", json={**body, "time": "09:00", "confirm": True}, headers=tourist).status_code == 400
    assert client.post("/api/bookings", json={**body, "date": "2020-01-01", "confirm": True}, headers=tourist).status_code == 400
    assert client.post("/api/bookings", json={**body, "venue_id": "nope", "confirm": True}, headers=tourist).status_code == 400
    assert client.post("/api/bookings", json={**body, "party_size": 40, "confirm": True}, headers=tourist).status_code == 422

    # another visitor cannot see, download or cancel it
    assert client.get("/api/bookings", headers=tourist2).json() == []
    assert client.post(f"/api/bookings/{ref}/cancel", headers=tourist2).status_code == 404
    assert client.get(f"/api/bookings/{ref}/pdf", headers=tourist2).status_code == 404

    # capacity: the tavern has 30 seats per hour
    big = {**body, "party_size": 12, "confirm": True}
    client.post("/api/bookings", json={**big, "notes": "a"}, headers=tourist2)
    client.post("/api/bookings", json={**big, "notes": "b", "idempotency_key": "k2"}, headers=tourist2)
    assert client.post("/api/bookings", json={**big, "idempotency_key": "k3"}, headers=tourist2).status_code == 409

    # the booking shows up on the OWNER website for that venue's owner, and only for them
    assert client.get("/api/owner/summary", headers=tourist).status_code == 403
    owner = tav["owner"]
    summary = client.get("/api/owner/summary", headers=owner).json()
    assert summary["counts"]["pending"] >= 1 and summary["venues"] == 1
    rows = client.get("/api/owner/bookings", params={"status": "pending"}, headers=owner).json()
    row = next(b for b in rows if b["reference"] == ref)
    assert row["guest_name"] == "Test Visitor" and row["guest_phone"] == "+91 99999 00000" and row["venue_name"]
    assert not any(b["venue_id"] != tav["id"] for b in rows)
    assert client.post(f"/api/owner/bookings/{row['id']}/decision", json={"decision": "confirm"}, headers=green["owner"]).status_code == 404
    ok = client.post(f"/api/owner/bookings/{row['id']}/decision", json={"decision": "confirm", "message": "See you!"}, headers=owner)
    assert ok.status_code == 200 and ok.json()["booking"]["status"] == "confirmed"
    assert client.post(f"/api/owner/bookings/{row['id']}/decision", json={"decision": "reject"}, headers=owner).status_code == 409
    mine = client.get("/api/bookings", headers=tourist).json()[0]
    assert mine["status"] == "confirmed" and mine["restaurant_message"] == "See you!"

    # emails: truthful status (no SMTP in tests -> logged_only, never "sent")
    from backend.services import email_service
    email_service.deliver_pending()
    notes = client.get("/api/notifications", headers=tourist).json()
    assert notes and all(n["status"] in ("logged_only", "queued") for n in notes)
    assert not any(n["status"] == "sent" for n in notes)
    assert any(n["kind"] == "booking_confirmed" for n in notes)
    assert "simulation" not in notes[0]["body"].lower()
    pn = client.get("/api/owner/notifications", headers=owner).json()
    assert any(n["audience"] == "restaurant" and n["kind"] == "booking_new_restaurant" for n in pn)

    # PDF download
    pdf = client.get(f"/api/bookings/{ref}/pdf", headers=tourist)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"

    c = client.post(f"/api/bookings/{ref}/cancel", headers=tourist)
    assert c.status_code == 200 and c.json()["booking"]["status"] == "cancelled"


def test_closed_day_rejected(client, tourist, venues):
    d = date.today() + timedelta(days=1)
    while d.strftime("%A") != "Monday":
        d += timedelta(days=1)
    r = client.post("/api/bookings", json={"venue_id": venues["oldgoa-kitchen"]["id"], "date": d.isoformat(), "time": "13:00", "party_size": 2, "confirm": True}, headers=tourist)
    assert r.status_code == 400 and "closed" in r.json()["detail"].lower()


def test_owner_can_stop_bookings(client, tourist, venues):
    v = venues["margao-sweets"]
    cur = client.get(f"/api/owner/venues/{v['id']}", headers=v["owner"]).json()
    body = {k: cur[k] for k in ("name", "area", "type", "cuisines", "meals", "open", "close", "closed_days", "capacity", "description")}
    assert client.put(f"/api/owner/venues/{v['id']}", json={**body, "accepting_bookings": False}, headers=v["owner"]).status_code == 200
    r = client.post("/api/bookings", json={"venue_id": v["id"], "date": future(), "time": "10:00", "party_size": 2, "confirm": True}, headers=tourist)
    assert r.status_code == 400 and "not accepting" in r.json()["detail"]
    client.put(f"/api/owner/venues/{v['id']}", json={**body, "accepting_bookings": True}, headers=v["owner"])


def test_owner_registration_and_booking_picker(client, tourist, venues):
    """A brand-new owner registers a place; it appears for visitors in the booking list straight away."""
    import uuid
    h = {"Authorization": "Bearer " + client.post("/api/auth/register-owner", json={"name": "New Owner", "email": f"new-{uuid.uuid4().hex[:6]}@example.com", "password": "Password123"}).json()["token"]}
    before = {v["id"] for v in client.get("/api/venues/options").json()}
    r = client.post("/api/owner/venues", json={"name": "Sea Breeze Cafe", "area": "vagator", "type": "cafe", "address": "Vagator Beach Road, Goa", "phone": "+91 832 555 0100"}, headers=h)
    assert r.status_code == 200, r.text
    vid = r.json()["id"]
    assert client.post("/api/owner/venues", json={"name": "Sea Breeze Cafe", "area": "vagator"}, headers=h).status_code == 409
    assert client.post("/api/owner/venues", json={"name": "Nowhere", "area": "mars"}, headers=h).status_code == 400
    opts = client.get("/api/venues/options").json()
    assert vid in {v["id"] for v in opts} and vid not in before and len(opts) == len(before) + 1
    assert any(v["id"] == vid for v in client.get("/api/venues").json()["venues"])  # listed even without a menu
    ok = client.post("/api/bookings", json={"venue_id": vid, "date": future(), "time": "13:00", "party_size": 2, "confirm": True, "contact_email": "guest@example.com"}, headers=tourist)
    assert ok.status_code == 200 and "guest@example.com" in ok.json()["message"]
    assert [b["venue_id"] for b in client.get("/api/owner/bookings", headers=h).json()] == [vid]
    # tourist accounts cannot use the owner API; owners cannot sign in on the visitor site
    assert client.get("/api/owner/venues", headers=tourist).status_code == 403
    assert client.post("/api/auth/login", json={"email": "guest@example.com", "password": "x"}).status_code == 401
    # hiding a place removes it from the booking list
    assert client.delete(f"/api/owner/venues/{vid}", headers=h).status_code == 200
    assert vid not in {v["id"] for v in client.get("/api/venues/options").json()}


def test_login_audience_check(client):
    import uuid
    e = f"aud-{uuid.uuid4().hex[:6]}@example.com"
    client.post("/api/auth/register-owner", json={"name": "O", "email": e, "password": "Password123"})
    assert client.post("/api/auth/login", json={"email": e, "password": "Password123", "audience": "tourist"}).status_code == 403
    assert client.post("/api/auth/login", json={"email": e, "password": "Password123", "audience": "owner"}).status_code == 200


def test_memory_consent_and_delete(client, tourist, venues):
    p = client.put("/api/profile", json={"consent": False, "profile": {"diet": "vegan"}}, headers=tourist).json()
    assert p["saved"] is False
    assert client.get("/api/profile", headers=tourist).json()["saved"] is False
    p = client.put("/api/profile", json={"consent": True, "profile": {"diet": "vegetarian", "exclusions": "mushroom", "spice_max": 2}}, headers=tourist).json()
    assert p["saved"] is True and p["profile"]["diet"] == "vegetarian" and p["profile"]["exclusions"] == ["mushroom"]
    assert client.post("/api/favorites", json={"venue_id": venues["panjim-greenthali"]["id"]}, headers=tourist).json()["saved"] is True
    assert client.post("/api/favorites", json={"venue_id": "nope"}, headers=tourist).json().get("error")
    w = client.get("/api/welcome", headers=tourist).json()
    assert w["returning"] is True and "Welcome back" in w["message"]
    d = client.delete("/api/memory", headers=tourist).json()
    assert d["deleted"]["memories"] >= 1
    assert client.get("/api/profile", headers=tourist).json()["saved"] is False
    assert client.get("/api/memory", headers=tourist).json()["favorites"] == []


def test_chat_fallback_without_ai_keys(client, tourist, venues):
    r = client.post("/api/chat", json={"message": "I have prawns, coconut, tamarind and red chillies. What Goan dish can I make?"}, headers=tourist)
    assert r.status_code == 200
    j = r.json()
    assert j["provider"] in ("local", "live") and j["degraded"] is True and "Prawn" in j["reply"]
    assert "No AI key is configured" in j["notice"] and "offline" not in j["notice"].lower()
    r2 = client.post("/api/chat", json={"message": "Plan 3 days in Panjim, vegetarian", "thread_id": j["thread_id"]}, headers=tourist).json()
    assert r2["plans"] and r2["plans"][0]["verification"]["verdict"] == "PASS"
    hist = client.get("/api/chat/history", params={"thread_id": j["thread_id"]}, headers=tourist).json()
    assert [m["role"] for m in hist["messages"]] == ["user", "assistant", "user", "assistant"]
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
    assert client.post("/api/chat", json={"message": ""}, headers=tourist).status_code == 422


def test_chat_does_not_leak_other_threads(client, tourist, tourist2, venues):
    a = client.post("/api/chat", json={"message": "what goes into xacuti?"}, headers=tourist).json()
    h = client.get("/api/chat/history", params={"thread_id": a["thread_id"]}, headers=tourist2).json()
    assert h["messages"] == []
